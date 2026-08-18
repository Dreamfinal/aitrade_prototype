"""backtest/fable/strategy.py — the strategy contract for Fable F2 (stage 2b plugs into this).

A strategy is ONE file (A/B/C/D land here in stage 2b) that supplies two things and owns its
cost model; the engine does all order-matching, intrabar pessimism, OCO, +1R/breakeven/trail and
forced exits. Contract:

    class MyStrategy:
        name: str
        cost: CostModel                       # frictions (D overrides slippage to 0.05)
        def session_id(self, t) -> hashable | None   # bucket a bar's Timestamp into a session
                                                     #   (or None to ignore the bar); A buckets by
                                                     #   New-York date, D by UTC date
        def plan(self, session_bars: list[Bar]) -> DayPlan | None   # decide the day's orders
                                                                    #   (None = skip; D counts why)

That is the whole surface stage-2b authors implement. Everything downstream (metrics, DSR, MC,
walk-forward, trials_log) is strategy-agnostic and lives in metrics.py / run.py.
"""
import pandas as pd

from backtest.fable.engine import CostModel, DayPlan, Order


class SmokeStrategy:
    """NOT one of A/B/C/D — a trivial straddle used only to prove interface -> engine -> cost ->
    trials_log -> metrics runs end-to-end on real M15. Opening range = the session's first 4 bars;
    place a Buy Stop / Sell Stop OCO pair at the range edges; unfilled orders die at +14h; force
    close at session end (bars are limited to 00:00-19:59 UTC below)."""
    name = "smoke"

    def __init__(self, buffer=0.0, cost=None):
        self.buffer = buffer
        self.cost = cost or CostModel()

    def session_id(self, t):
        return t.date() if 0 <= t.hour < 20 else None    # trade window 00:00-19:59 UTC

    def plan(self, bars):
        if len(bars) <= 4:                               # need the range + at least one trade bar
            return None
        box = bars[:4]                                   # first hour = opening range
        hi, lo = max(b.high for b in box), min(b.low for b in box)
        if hi - lo <= 0:
            return None
        buf = self.buffer
        orders = [Order(+1, "stop", hi + buf, lo - buf, "smoke"),
                  Order(-1, "stop", lo - buf, hi + buf, "smoke")]
        return DayPlan(orders=orders, active_from=bars[4].time,      # arm AFTER the range forms
                       cancel_after=bars[0].time + pd.Timedelta(hours=14), max_attempts=1)
