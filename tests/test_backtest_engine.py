"""backtest engine — money path: entry/exit, fee, win/loss, SL-first, stats/equity."""
import pandas as pd
import pytest

from analysis.ta_advisor import FEE_PCT
from backtest import engine


def _df(close, high, low, atr, volume=None, n=5):
    idx = pd.to_datetime([f"2026-01-{d:02d}" for d in range(1, n + 1)])
    return pd.DataFrame({
        "close": close, "high": high, "low": low,
        "volume": volume or [100] * n, "ATR14": atr,
    }, index=idx)


# bar0: close 100k + ATR 2k + ok volume -> 'trade' (target 109,503.76 / SL 96,000); later bars ATR 0 -> no new trade
_BASE = dict(close=[100_000, 0, 100_000, 100_000, 100_000], atr=[2_000, 0, 0, 0, 0])


def test_win_exits_at_target_with_fee():
    df = _df(high=[100_000, 110_000, 100_000, 100_000, 100_000],
             low=[100_000, 99_000, 100_000, 100_000, 100_000], **_BASE)
    res = engine.simulate(df, stake=1_000.0)
    assert len(res["trades"]) == 1
    t = res["trades"][0]
    assert t["outcome"] == "win"
    # net return matches the round-trip-fee formula exactly
    expected = (t["exit"] * (1 - FEE_PCT)) / (t["entry"] * (1 + FEE_PCT)) - 1
    assert abs(t["net_ret"] - expected) < 1e-9
    assert t["net_pnl"] > 0


def test_loss_exits_at_stop():
    df = _df(high=[100_000, 96_500, 100_000, 100_000, 100_000],
             low=[100_000, 95_000, 100_000, 100_000, 100_000], **_BASE)
    t = engine.simulate(df)["trades"][0]
    assert t["outcome"] == "loss" and t["net_pnl"] < 0


def test_straddle_counts_as_loss_sl_first():
    df = _df(high=[100_000, 110_000, 100_000, 100_000, 100_000],
             low=[100_000, 95_000, 100_000, 100_000, 100_000], **_BASE)
    assert engine.simulate(df)["trades"][0]["outcome"] == "loss"


def test_no_signal_no_trades():
    # ATR 0 everywhere -> compute_levels always 'wait' -> zero trades, honest empty stats
    df = _df(close=[100_000] * 5, high=[100_000] * 5, low=[100_000] * 5, atr=[0] * 5)
    res = engine.simulate(df)
    assert res["trades"] == [] and res["stats"]["n_trades"] == 0 and res["equity"] == []


def test_fee_drags_net_return_below_zero_fee():
    df = _df(high=[100_000, 110_000, 100_000, 100_000, 100_000],
             low=[100_000, 99_000, 100_000, 100_000, 100_000], **_BASE)
    with_fee = engine.simulate(df, fee=FEE_PCT)["trades"][0]["net_ret"]
    no_fee = engine.simulate(df, fee=0.0)["trades"][0]["net_ret"]
    assert with_fee < no_fee   # fee eats into the win


def test_entry_trigger_gates_entries():
    df = _df(high=[100_000, 110_000, 100_000, 100_000, 100_000],
             low=[100_000, 99_000, 100_000, 100_000, 100_000], **_BASE)
    # trigger that never fires -> no trades even though the raw signal would enter
    assert engine.simulate(df, entry_trigger=lambda d, i: False)["trades"] == []
    # trigger that always fires -> same as no trigger (one trade)
    assert len(engine.simulate(df, entry_trigger=lambda d, i: True)["trades"]) == 1


def test_macd_cross_up_trigger_fires_on_cross():
    from backtest import triggers
    df = pd.DataFrame({"MACD": [-1.0, 0.5, 2.0]})
    assert triggers.macd_cross_up(df, 1)               # -1 -> 0.5 crosses up through 0
    assert not triggers.macd_cross_up(df, 2)           # 0.5 -> 2.0 already above zero
    assert not triggers.macd_cross_up(df, 0)           # no previous bar


def test_trailing_lets_winner_run_past_2R():
    # price spikes to +20% then pulls back; trailing stop (peak - 2*ATR = 116,000) locks a gain
    # far beyond the fixed 2:1 target (which would have capped the exit at ~109,504).
    df = _df(close=[100_000, 118_000, 100_000, 100_000, 100_000],
             high=[100_000, 120_000, 116_500, 100_000, 100_000],
             low=[100_000, 100_000, 115_000, 100_000, 100_000],
             atr=[2_000, 0, 0, 0, 0])
    t = engine.simulate(df, exit_mode="trail")["trades"][0]
    assert t["exit"] == 116_000 and t["outcome"] == "win"
    assert t["rr"] >= 3.5      # realized R well past the 2:1 cap


def test_trailing_stops_out_below_entry_is_loss():
    # never rallies; trailing stop stays at the initial SL and a dip through it is a net loss
    df = _df(close=[100_000, 97_000, 100_000, 100_000, 100_000],
             high=[100_000, 100_500, 100_000, 100_000, 100_000],
             low=[100_000, 95_000, 100_000, 100_000, 100_000],
             atr=[2_000, 0, 0, 0, 0])
    t = engine.simulate(df, exit_mode="trail")["trades"][0]
    assert t["exit"] == 96_000 and t["outcome"] == "loss"


def test_altdata_triggers_read_columns():
    from backtest import triggers as T
    df = pd.DataFrame({"FNG": [10, 50, None], "FUNDING": [-0.001, 0.002, -0.001]})
    assert T.fng_below(25)(df, 0) and not T.fng_below(25)(df, 1)
    assert not T.fng_below(25)(df, 2)                       # NaN -> False (no fabricated entry)
    assert T.funding_below(0)(df, 0) and not T.funding_below(0)(df, 1)
    assert T.both(T.fng_below(25), T.funding_below(0))(df, 0)      # both fire
    assert not T.both(T.fng_below(25), T.funding_below(0))(df, 1)  # one fails -> AND False


def test_stats_and_equity_track_trades():
    df = _df(high=[100_000, 110_000, 100_000, 100_000, 100_000],
             low=[100_000, 99_000, 100_000, 100_000, 100_000], **_BASE)
    res = engine.simulate(df, stake=1_000.0)
    s = res["stats"]
    assert s["n_trades"] == 1 and s["win_rate"] == 100.0 and s["n_wins"] == 1
    assert len(res["equity"]) == 1
    assert res["equity"][0]["equity"] == round(1_000.0 + res["trades"][0]["net_pnl"], 2)
