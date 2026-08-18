"""backtest/fable/test_stage3_trials.py — task-10 Stage 3 (T1/T2) test coverage: wraps each new
module's _demo() self-check as a pytest test, plus no-lookahead/day-boundary regression tests for
the map builders (atr_asof_map / rolling_cap_asof_map) and stage3_trials' own small helpers — the
pieces the strategy-level _demo()s don't already exercise.
"""
import datetime

import pandas as pd

from backtest.fable import engine_atr, strategy_d_adaptive_cap, strategy_d_atr
from backtest.fable.stage3_trials import _rank_by_total_r, subset_metrics


def test_engine_atr_demo():
    engine_atr._demo()


def test_strategy_d_atr_demo():
    strategy_d_atr._demo()


def test_strategy_d_adaptive_cap_demo():
    strategy_d_adaptive_cap._demo()


def _synthetic_m15(n_days):
    return pd.DataFrame({
        "time": pd.date_range("2024-01-01", periods=n_days * 4, freq="6h"),  # 4 bars/day: 0/6/12/18h
        "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0,
    })


def test_atr_asof_map_has_no_lookahead():
    """ATR for the last day must be computed ONLY from days strictly before it -- blowing up the
    last day's own range must not change the last day's own ATR entry (D-11 no-lookahead)."""
    m15 = _synthetic_m15(20)
    altered = m15.copy()
    last_day_mask = altered["time"].dt.normalize() == altered["time"].dt.normalize().max()
    altered.loc[last_day_mask, "high"] = 500.0

    base_map = strategy_d_atr.atr_asof_map(m15, period=14)
    altered_map = strategy_d_atr.atr_asof_map(altered, period=14)
    last_day = m15["time"].dt.normalize().max().date()
    assert base_map[last_day] == altered_map[last_day], "today's own range leaked into today's ATR"


def test_rolling_cap_asof_map_has_no_lookahead():
    """Same guard for T2's cap: widening the last day's own 00:00-05:59Z box must not change the
    last day's own adaptive-cap threshold."""
    m15 = _synthetic_m15(90)
    altered = m15.copy()
    last_day_mask = altered["time"].dt.normalize() == altered["time"].dt.normalize().max()
    altered.loc[last_day_mask & (altered["time"].dt.hour == 0), "high"] = 900.0

    base_map = strategy_d_adaptive_cap.rolling_cap_asof_map(m15, window=60, exclude_pct=0.20)
    altered_map = strategy_d_adaptive_cap.rolling_cap_asof_map(altered, window=60, exclude_pct=0.20)
    last_day = m15["time"].dt.normalize().max().date()
    assert base_map[last_day] == altered_map[last_day], "today's own box leaked into today's cap"


def test_subset_metrics_filters_by_day_set():
    trades = [{"session": "2024-01-01", "net_ret": 1.0}, {"session": "2024-01-02", "net_ret": -0.5}]
    m, sub = subset_metrics(trades, {datetime.date(2024, 1, 1)})
    assert m["n_trades"] == 1 and len(sub) == 1 and sub[0]["session"] == "2024-01-01"


def test_rank_by_total_r_prefers_higher_total_R():
    scanned = [{"params": {"a": 1}, "total_R": 5.0}, {"params": {"a": 2}, "total_R": 10.0}]
    ranked = _rank_by_total_r(scanned)
    assert ranked[0]["params"]["a"] == 2   # D-17: rank by total_R, not per-trade expectancy


def demo():
    for fn in (test_engine_atr_demo, test_strategy_d_atr_demo, test_strategy_d_adaptive_cap_demo,
              test_atr_asof_map_has_no_lookahead, test_rolling_cap_asof_map_has_no_lookahead,
              test_subset_metrics_filters_by_day_set, test_rank_by_total_r_prefers_higher_total_R):
        fn()
        print("PASS", fn.__name__)
    print("all stage3_trials wiring asserts passed")


if __name__ == "__main__":
    demo()
