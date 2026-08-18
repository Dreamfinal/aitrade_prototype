"""backtest/fable/test_intrabar.py — proves the intrabar-pessimism rules the engine MUST obey.

These are the three cases task-2 §D calls the #1 breakout-backtest bug; if the engine fills
optimistically they silently inflate every result. Run standalone:
    PYTHONUTF8=1 python -m backtest.fable.test_intrabar
or under pytest. Costs are zeroed so the asserts pin exact R.
"""
import pandas as pd

from backtest.fable.engine import Bar, CostModel, DayPlan, Order, run_backtest

ZERO = CostModel(spread_usd=0.0, slippage_usd=0.0)
T0 = pd.Timestamp("2024-01-02 01:00:00")


def _bar(mins, o, h, l, c):
    return Bar(T0 + pd.Timedelta(minutes=mins), o, h, l, c)


class _Fixed:
    """Test harness strategy: one session, a fixed plan the engine replays."""
    name = "test"

    def __init__(self, plan, cost=ZERO):
        self._plan, self.cost = plan, cost

    def session_id(self, t):
        return "s"

    def plan(self, bars):
        return self._plan


def _run(plan, bars, cost=ZERO):
    return run_backtest(bars, _Fixed(plan, cost))[0]


def test_rule1_two_sided_bar_is_minus_1R():
    """One bar crosses BOTH the Buy Stop and the Sell Stop -> -1R, one attempt spent."""
    plan = DayPlan([Order(+1, "stop", 100, 90, "g"), Order(-1, "stop", 90, 100, "g")],
                   max_attempts=1)
    # bar1 would break out cleanly upward if attempts remained — assert it does NOT re-enter.
    trades = _run(plan, [_bar(0, 95, 101, 89, 95), _bar(15, 100, 105, 99, 104)])
    assert len(trades) == 1, trades
    assert trades[0]["exit_reason"] == "sl_entry_bar"
    assert abs(trades[0]["net_ret"] - (-1.0)) < 1e-9, trades[0]["net_ret"]


def test_rule2_sl_before_target():
    """A bar touching both +1R and the SL is a loss, not a win — SL first."""
    plan = DayPlan([Order(+1, "stop", 100, 90, "g")])
    trades = _run(plan, [_bar(0, 99, 100.2, 99, 100.1),      # fill @100, survives
                         _bar(15, 100, 111, 89, 95)])        # high>=110 target AND low<=90 SL
    assert len(trades) == 1
    assert trades[0]["exit_reason"] == "sl"
    assert abs(trades[0]["net_ret"] - (-1.0)) < 1e-9, trades[0]["net_ret"]


def test_rule3_entry_bar_far_extreme_stops():
    """The entry bar whose far extreme also reaches the SL is stopped on the entry bar."""
    plan = DayPlan([Order(+1, "stop", 100, 90, "g")])
    trades = _run(plan, [_bar(0, 95, 105, 88, 95)])          # fills @100, low 88 <= SL 90
    assert len(trades) == 1
    assert trades[0]["exit_reason"] == "sl_entry_bar"
    assert abs(trades[0]["net_ret"] - (-1.0)) < 1e-9


def test_partial_then_breakeven_trail():
    """+1R closes half (+0.5R) and moves the stop up; the runner then trails out for a profit."""
    plan = DayPlan([Order(+1, "stop", 100, 90, "g")])
    trades = _run(plan, [_bar(0, 99, 100.2, 99, 100.1),      # fill @100 (risk 10, target 110)
                         _bar(15, 100, 111, 105, 108),       # +1R -> half out, BE, swing=105
                         _bar(30, 106, 106, 99, 100)])        # trail SL to 105, runner out @105
    assert len(trades) == 1 and trades[0]["partialed"]
    assert abs(trades[0]["net_ret"] - 0.75) < 1e-9, trades[0]["net_ret"]


def test_regime_terciles_roughly_third():
    """Regime gauge returns quiet/neutral/volatile and each is near 1/3 of labelled days."""
    import os

    from backtest.fable.regime import daily_regime, tercile_fractions
    if not os.path.exists(os.path.join(os.path.dirname(__file__), "..", "data", "xauusd_sig.csv")):
        print("skip regime check: xauusd_sig.csv missing")
        return
    fr = tercile_fractions(daily_regime())
    for r, f in fr.items():
        assert 0.2 < f < 0.5, f"{r} tercile fraction {f:.3f} off (expected ~0.33)"
    print("regime terciles:", {k: round(v, 3) for k, v in fr.items()})


def demo():
    for fn in (test_rule1_two_sided_bar_is_minus_1R, test_rule2_sl_before_target,
               test_rule3_entry_bar_far_extreme_stops, test_partial_then_breakeven_trail,
               test_regime_terciles_roughly_third):
        fn()
        print("PASS", fn.__name__)
    print("all intrabar-pessimism asserts passed")


if __name__ == "__main__":
    demo()
