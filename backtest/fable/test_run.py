"""backtest/fable/test_run.py — proves the stage-3 wiring (ablation gates, prior-day-regime arm,
HTML renders from JSON) without paying for a full --all run over 85k M15 bars. Run standalone:
    PYTHONUTF8=1 python -m backtest.fable.test_run
or under pytest.
"""
import pandas as pd

from backtest.fable.engine import Bar, CostModel, DayPlan, Order
from backtest.fable.regime import regime_on
from backtest.fable.run import (OrbPriorDayRegime, _cot_extreme_apply, _day_a, _day_d,
                                _FilterWrap, _structure_apply)
from backtest.fable.strategy_a import NY_TZ


def _plan_two_sided():
    return DayPlan(orders=[Order(+1, "stop", 105, 95, "g"), Order(-1, "stop", 95, 105, "g")],
                   active_from=pd.Timestamp("2024-01-02"), max_attempts=2)


def test_structure_apply_neutral_signal_is_a_noop():
    p = _plan_two_sided()
    assert _structure_apply(p, 0.0) is p
    assert _structure_apply(p, 0.3) is p                  # below the |0.5| conviction threshold


def test_structure_apply_keeps_only_the_agreeing_side():
    p = _plan_two_sided()
    bullish = _structure_apply(p, 5.0)
    assert [o.side for o in bullish.orders] == [1]
    bearish = _structure_apply(p, -5.0)
    assert [o.side for o in bearish.orders] == [-1]


def test_structure_apply_vetoes_when_no_side_agrees():
    p = DayPlan(orders=[Order(+1, "stop", 105, 95, "g")])   # A-shaped: one order, bearish structure
    assert _structure_apply(p, -5.0) is None


def test_cot_extreme_apply_threshold():
    p = _plan_two_sided()
    assert _cot_extreme_apply(p, 9.9) is None
    assert _cot_extreme_apply(p, 10.0) is p
    assert _cot_extreme_apply(p, -12.0) is p


def test_filterwrap_delegates_contract_and_vetoes_via_apply_fn():
    class _Stub:
        name, cost = "X", CostModel()

        def session_id(self, t):
            return "s"

        def plan(self, bars):
            return _plan_two_sided()

    w = _FilterWrap(_Stub(), lambda bars: "2024-01-02", lambda day: -5.0, _structure_apply, "+structure")
    assert w.name == "X+structure" and w.cost is _Stub.cost
    assert w.session_id(None) == "s"
    p = w.plan([])
    assert [o.side for o in p.orders] == [-1]


def test_day_a_and_day_d_agree_on_a_plain_utc_day():
    # 14:30 UTC = 09:30 ET (winter) -> NY date == UTC date on a non-DST-boundary day
    t = pd.Timestamp("2024-01-03 14:30:00")
    bar = Bar(t, 100.0, 100.0, 100.0, 100.0)
    assert _day_a([bar]) == t.date()
    assert _day_d([bar]) == t.date()


def test_orb_prior_day_regime_reads_yesterdays_regime_not_todays():
    """Same fixture shape as strategy_a._demo(): override cached lookups so plan() only differs
    from OrbStrategy in which day's regime it reads."""
    s = OrbPriorDayRegime(range_min=15, bias_ema=20)
    s._news = set()
    s._bias_df = pd.DataFrame({"time": [pd.Timestamp("2024-01-02")], "bias": [1]})
    # 2024-01-03 (today) is volatile; 2024-01-02 (yesterday) is quiet -> the prior-day arm must
    # trade (reads yesterday=quiet) while the default same-day OrbStrategy would stand down.
    s._reg = pd.DataFrame({"time": [pd.Timestamp("2024-01-02"), pd.Timestamp("2024-01-03")],
                           "regime": ["quiet", "volatile"]})
    assert regime_on(s._reg, pd.Timestamp("2024-01-03").date()) == "volatile"          # sanity

    base = pd.Timestamp("2024-01-03 14:30:00")             # 09:30 ET
    bars = [Bar(base + pd.Timedelta(minutes=15 * i),
                100.0, 102.0 if i == 0 else 100.5, 98.0 if i == 0 else 100.0, 100.5)
            for i in range(5)]

    plan = s.plan(bars)
    assert plan is not None and len(plan.orders) == 1, "prior-day regime (quiet) must arm the trade"
    o = plan.orders[0]
    assert (o.side, o.trigger, o.price, o.sl) == (1, "close", 102.0, 98.0), o

    from backtest.fable.strategy_a import OrbStrategy
    same_day = OrbStrategy(range_min=15, bias_ema=20)
    same_day._news, same_day._bias_df, same_day._reg = s._news, s._bias_df, s._reg
    assert same_day.plan(bars) is None, "same-day regime (volatile) must stand down (control)"


def test_report_html_renders_a_minimal_fixture_without_raising():
    from backtest.fable.report_html import render

    def rep(n=10, sharpe=0.1, exp=0.02, dsr=0.3, costs_final=False):
        return {"sharpe": sharpe, "costs_final": costs_final,
               "metrics": {"n_trades": n, "expectancy_R": exp, "maxdd_R": 1.0, "maxdd_pct": 5.0,
                          "longest_losing_streak": 2},
               "dsr": {"dsr": dsr, "n_trials": 14, "passes": dsr >= 0.95},
               "mc": {"p95_dd": 12.3}}

    card = {"strategy_id": "A (test)", "1_vs_benchmark": {"beats_cfd_buy_and_hold": True},
           "2_overfitting": {"dsr": 0.3}, "3_costs_included": {"spread": True},
           "4_max_drawdown": {"r_multiple": 1.0}, "5_data_provenance": ["x | sha256:abc | src"],
           "6_sample_size": {"n_trades": 10}, "7_invalidation": {"rule": "HALT if x<=-1 y"},
           "verdict": "WITHHELD", "verdict_reason": "costs_final=False"}
    c_card = {"strategy_id": "C (test)", "verdict": "n/a",
             "full_window": {"cfd": {"cfd_return_pct": 1.0}},
             "matched_window": {"cfd": {"cfd_return_pct": 1.0}}}

    fixture = {
        "generated_at": "2026-07-18T00:00:00+00:00", "note": "test fixture", "n_trials_total": 14,
        "cards": {"A": card, "B": card, "D": card, "C": c_card},
        "scan": {"A": [{"params": {"range_min": 15, "bias_ema": 20}, "sharpe": 0.1, "n_trades": 10,
                       "expectancy_R": 0.02, "dsr": 0.3}], "D": []},
        "ablation": {"A+structure": {"rep": rep()}},
        "raw_vs_disciplined": {"note": "test", "A": {"delta_expectancy_R": 0.01},
                               "D": {"delta_expectancy_R": -0.01}},
        "trend_proxy": {"window_return_pct": 5.0, "full_return_pct": 10.0,
                        "corr_A": {"corr": 0.1, "n": 20}, "corr_D": {"corr": None, "n": 3}},
        "boss6_matrix": [{"family": "1 habit", "we_use": "x", "where": "y",
                         "ic": {"ic": 0.05, "n": 100}, "ablation_dR": {"A": 0.01}, "verdict": "v"},
                        {"family": "5 fundamentals", "na_reason": "queued", "verdict": "na"}],
        "equity_curves": {"A": [0.0, 1.0, 0.5], "B": [], "D": [1.0]},
    }
    out = render(fixture)
    assert "<html" in out and "Boss-6 Coverage Matrix" in out and "WITHHELD" in out
    assert "1 habit" in out and "no trades" in out          # B's empty equity curve -> sparkline fallback


def demo():
    for fn in (test_structure_apply_neutral_signal_is_a_noop,
              test_structure_apply_keeps_only_the_agreeing_side,
              test_structure_apply_vetoes_when_no_side_agrees,
              test_cot_extreme_apply_threshold,
              test_filterwrap_delegates_contract_and_vetoes_via_apply_fn,
              test_day_a_and_day_d_agree_on_a_plain_utc_day,
              test_orb_prior_day_regime_reads_yesterdays_regime_not_todays,
              test_report_html_renders_a_minimal_fixture_without_raising):
        fn()
        print("PASS", fn.__name__)
    print("all run.py wiring asserts passed")


if __name__ == "__main__":
    demo()
