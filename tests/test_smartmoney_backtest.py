"""Wave 5 — backtest core: simulate_sm (long+short, no-lookahead) on a synthetic signal df.

The signal df carries OHLCV + ATR14 + one or more fc_<rule> forecast columns; simulate_sm
combines the fc_* columns with given weights each bar, opens long/short on conviction, and
exits from the NEXT bar (target/SL, SL-first on a straddle). These tests use a single fc column
so combined == that bar's forecast — no real rule needed.
"""
import pandas as pd

from backtest.smartmoney_bt import cot_forecast_asof, simulate_sm


def _df(rows):
    """rows: list of dicts with open/high/low/close/volume/ATR14/fc_test, indexed by day."""
    idx = pd.to_datetime([f"2024-01-{i + 1:02d}" for i in range(len(rows))])
    return pd.DataFrame(rows, index=idx)


def test_long_win_exits_at_target():
    # bar0: fc=10 (>threshold) -> long; entry=100, stop=atr_k*ATR=4, target=100+rr*4=108, sl=96
    # bar1: high 108 hits target (low 97 doesn't hit sl) -> win
    df = _df([
        {"open": 100, "high": 100, "low": 100, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 10},
        {"open": 100, "high": 108, "low": 97, "close": 105, "volume": 1, "ATR14": 2, "fc_test": 0},
        {"open": 105, "high": 105, "low": 105, "close": 105, "volume": 1, "ATR14": 2, "fc_test": 0},
    ])
    res = simulate_sm(df, threshold=2.0, atr_k=2.0, rr=2.0, fee=0.0)
    assert len(res["trades"]) == 1, res["trades"]
    t = res["trades"][0]
    assert t["action"] == "long" and t["outcome"] == "win" and t["net_ret"] > 0, t


def test_short_win_exits_at_target():
    # bar0: fc=-10 -> short; entry=100, sl=104, target=92
    # bar1: low 92 hits target (high 103 doesn't hit sl) -> win
    df = _df([
        {"open": 100, "high": 100, "low": 100, "close": 100, "volume": 1, "ATR14": 2, "fc_test": -10},
        {"open": 100, "high": 103, "low": 92, "close": 95, "volume": 1, "ATR14": 2, "fc_test": 0},
        {"open": 95, "high": 95, "low": 95, "close": 95, "volume": 1, "ATR14": 2, "fc_test": 0},
    ])
    res = simulate_sm(df, threshold=2.0, atr_k=2.0, rr=2.0, fee=0.0)
    assert len(res["trades"]) == 1, res["trades"]
    t = res["trades"][0]
    assert t["action"] == "short" and t["outcome"] == "win" and t["net_ret"] > 0, t


def test_weak_forecast_no_trade():
    # fc=1 < threshold 2 -> flat, never opens
    df = _df([
        {"open": 100, "high": 110, "low": 90, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 1},
        {"open": 100, "high": 110, "low": 90, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 1},
    ])
    assert simulate_sm(df, threshold=2.0)["trades"] == []


def test_no_lookahead_ignores_entry_bar_extremes():
    # bar0 opens long; its OWN high (999) would hit target if we peeked -> must be ignored.
    # bar1 doesn't reach target; bar2 high 108 is the real exit -> bars_held == 2, not 0.
    df = _df([
        {"open": 100, "high": 999, "low": 100, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 10},
        {"open": 100, "high": 107, "low": 97, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 0},
        {"open": 100, "high": 108, "low": 100, "close": 108, "volume": 1, "ATR14": 2, "fc_test": 0},
    ])
    res = simulate_sm(df, threshold=2.0, atr_k=2.0, rr=2.0, fee=0.0)
    assert len(res["trades"]) == 1, res["trades"]
    assert res["trades"][0]["bars_held"] == 2, res["trades"][0]


def test_cot_asof_excludes_unreleased_reports():
    # COT is published ~3 days after its (Tuesday) report_date. At a bar date before a report's
    # release we MUST NOT see it (lookahead). Here the newest report (C) flips the forecast sign:
    # excluding it -> index 0 -> -20 ; including it -> index 100 -> +20.
    cot = pd.DataFrame({
        "date": pd.to_datetime(["2024-01-02", "2024-01-09", "2024-01-16"]),
        "net": [-100.0, -300.0, -50.0],
    })
    # 2024-01-18: C (2024-01-16) not yet released (+3d = 2024-01-19) -> only A,B visible
    f_before = cot_forecast_asof(cot, pd.Timestamp("2024-01-18"), lag_days=3)
    # 2024-01-20: C released -> A,B,C visible
    f_after = cot_forecast_asof(cot, pd.Timestamp("2024-01-20"), lag_days=3)
    # signs are OPPOSITE -> seeing C (or not) materially changes the forecast (proves no-lookahead).
    # COT fades commercials: A,B latest=min -> bullish(+) ; +C latest=max -> bearish(-).
    assert f_before > 0 and f_after < 0, (f_before, f_after)


def test_cot_asof_no_data_is_neutral():
    cot = pd.DataFrame({"date": pd.to_datetime(["2024-01-09"]), "net": [-100.0]})
    # bar before any report is released -> no signal, not a crash
    assert cot_forecast_asof(cot, pd.Timestamp("2024-01-05"), lag_days=3) == 0.0


def test_straddle_is_stop_loss_first():
    # bar1 hits BOTH target (108) and sl (96) -> conservative SL-first -> loss
    df = _df([
        {"open": 100, "high": 100, "low": 100, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 10},
        {"open": 100, "high": 108, "low": 96, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 0},
        {"open": 100, "high": 100, "low": 100, "close": 100, "volume": 1, "ATR14": 2, "fc_test": 0},
    ])
    res = simulate_sm(df, threshold=2.0, atr_k=2.0, rr=2.0, fee=0.0)
    assert res["trades"][0]["outcome"] == "loss", res["trades"][0]
