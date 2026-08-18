"""backtest/fable/test_strategy_e.py — pytest wrapper around strategy_e's assert-based self-check,
plus targeted tests for the two things a mirror of strategy_b/d's _demo() pattern wouldn't otherwise
pin down: the flat/entry/exit state machine on a no-trade path, and the trials_log.jsonl dedup fix
(mission DoD #4). Run standalone:
    PYTHONUTF8=1 python -m backtest.fable.test_strategy_e
or under pytest.
"""
import json

import pandas as pd

from backtest.fable.engine import CostModel
from backtest.fable.metrics import TRIALS_LOG, load_trial_sharpes, log_trial
from backtest.fable.strategy_e import TrendHoldStrategy, _demo, _equity_metrics, _synth


def test_demo_self_check():
    _demo()


def test_flat_the_whole_window_produces_no_trades():
    """close never crosses above MA200 -> strategy stays flat, no trade, no crash on empty output."""
    day = pd.Timestamp("2020-01-06")
    rows = [[day + pd.Timedelta(days=i), 1000, 1000, 1000, 1000] for i in range(210)]
    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close"])
    trades = TrendHoldStrategy().run(df)
    assert trades == []


def test_still_open_at_data_end_is_marked_to_market():
    """Breakout with no subsequent crash under MA200 -> the run ends still LONG; the open hold is
    reported anyway (data_end), not silently dropped."""
    df = _synth()
    held_open = df.iloc[:-1]                          # drop the crash bar -> still in the trade
    trades = TrendHoldStrategy().run(held_open)
    assert len(trades) == 1
    assert trades[0]["exit_reason"] == "data_end"
    assert trades[0]["exit_time"] == str(held_open["time"].iloc[-1])


def test_equity_metrics_empty_trades_is_honest_zero():
    m = _equity_metrics([])
    assert m == {"n_trades": 0, "win_rate": 0.0, "avg_win_pct": 0.0, "avg_loss_pct": 0.0,
                "total_return_pct": 0.0, "maxdd_R": None, "maxdd_pct": 0.0,
                "longest_losing_streak": 0}


def test_trials_log_dedup_rerun_does_not_inflate_n_trials(tmp_path, monkeypatch):
    """DoD #4: a rerun of an UNCHANGED trial set must contribute the same n_trials as the first
    run — reproduces the bug (17->34 on a real rerun) against an isolated trials_log.jsonl."""
    fake_log = tmp_path / "trials_log.jsonl"
    monkeypatch.setattr("backtest.fable.metrics.TRIALS_LOG", str(fake_log))

    combos = [{"strategy": "E{'ma_n': 100}", "params": {"ma_n": 100}, "mode": "disciplined",
              "sharpe": 0.1, "n_trades": 5, "costs_final": True},
             {"strategy": "E{'ma_n': 200}", "params": {"ma_n": 200}, "mode": "disciplined",
              "sharpe": 0.2, "n_trades": 6, "costs_final": True}]
    for rec in combos:
        log_trial(rec)
    first_run = len(load_trial_sharpes())
    assert first_run == 2

    for rec in combos:                                 # simulate a second `--all` over the SAME set
        log_trial(rec)
    second_run = len(load_trial_sharpes())
    assert second_run == first_run, f"rerun inflated n_trials: {first_run} -> {second_run}"

    # the raw file DOES grow (append-only, audit trail) — only the deduped read stays flat.
    with open(fake_log, encoding="utf-8") as f:
        assert sum(1 for _ in f) == 4


def demo():
    for fn in (test_demo_self_check, test_flat_the_whole_window_produces_no_trades,
              test_still_open_at_data_end_is_marked_to_market,
              test_equity_metrics_empty_trades_is_honest_zero):
        fn()
        print("PASS", fn.__name__)
    print("all strategy_e asserts passed (run trials_log dedup test under pytest — needs tmp_path)")


if __name__ == "__main__":
    demo()
