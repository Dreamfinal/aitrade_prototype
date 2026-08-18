"""task-11 item 3 (D-36): monte_carlo_drawdown()'s `stake*r` model assumes r is a fraction of
`stake` (backtest/engine.py's stock-lane contract, DEFAULT_STAKE=1000). fable's net_ret is an
R-multiple where 1R == $1 (rule #7, fixed $1 risk/trade) — feeding it raw produced impossible
mc_p95_dd_pct like 660.1/876.5 (>100%). Regression: full_report()'s mc block must stay on the
same $100 fixed-stake baseline trade_metrics()/_max_drawdown() already use."""
import pytest

from backtest.fable.metrics import full_report


def test_mc_p95_dd_matches_max_drawdown_stake_model_for_single_trade():
    # n=1 trade -> reshuffle is a no-op (only one ordering exists) and slippage_pct=0 (no jitter)
    # -> every one of the 1000 MC sims is identical -> p95_dd is exact, hand-computable:
    # stake=100, one trade of -23R (-> -$23) -> dd = (100-77)/100*100 = 23%.
    trades = [{"net_ret": -23.0}]
    rep = full_report(trades, strategy="test-mc-fix", params={}, mode="test", costs_final=True, log=False)
    assert rep["mc"]["p95_dd"] == pytest.approx(23.0, abs=1e-6)


def test_mc_p95_dd_stays_under_100_percent_for_realistic_r_trades():
    # regression guard for the exact symptom found in reports/fable_backtest.json (D straddle:
    # mc_p95_dd_pct=660.1, A ORB: 876.5) — a drawdown can never exceed 100% of a fixed stake.
    import random
    rng = random.Random(0)
    trades = [{"net_ret": rng.uniform(-2.0, 3.0)} for _ in range(646)]   # ~D's n_trades, R-scale
    rep = full_report(trades, strategy="test-mc-fix-bulk", params={}, mode="test",
                      costs_final=True, log=False)
    assert rep["mc"]["p95_dd"] <= 100.0


def test_mc_fix_does_not_touch_trade_metrics_maxdd():
    # the fix only rescales the copy of `trades` fed into monte_carlo_drawdown — trade_metrics()
    # (D-27 kill-criteria source: maxdd_pct/streak) must be computed from the ORIGINAL trades untouched.
    trades = [{"net_ret": 1.0}, {"net_ret": -0.5}, {"net_ret": -0.3}, {"net_ret": 2.0}]
    rep = full_report(trades, strategy="test-mc-fix-untouched", params={}, mode="test",
                      costs_final=True, log=False)
    assert rep["metrics"]["n_trades"] == 4
    assert rep["metrics"]["expectancy_R"] == pytest.approx(sum(t["net_ret"] for t in trades) / 4)
