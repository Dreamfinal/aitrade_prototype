"""backtest/fable/strategy_d.py — Strategy D: ORB-straddle (Fable F2, stage-2b).

Implements the strategy contract (see strategy.py) for the direction-agnostic Asian-box straddle.
The engine owns all order-matching / intrabar pessimism / OCO / +1R / trail / forced exit; this file
only decides, per UTC day: is today tradeable, and where the two stop orders sit.

D's question is "does NOT guessing direction survive?" (task-2 §D) — so it has NO bias/indicator by
design; do not add one. Key deltas from the contract:
  - session_id buckets by UTC date (deliberately no DST — the Asian box needs none);
  - cost overrides slippage to $0.05/side (stop orders fill while price runs — task-2 §cost);
  - the daily filter is RELATIVE, not a hardcoded $ box (D-12): range must be >= max(% of price,
    10x spread) and <= % of price. A fixed $15 cap accepted only 0.7% of 2026 days; % scales;
  - skip-reasons are counted per instance for coverage reporting (D-15): self.skips.

The threshold %s and buffer/attempts are params the stage-3 runner turns (each choice is a trial it
appends to trials_log — not this file's job).
"""
import os
from collections import Counter

import pandas as pd

from backtest.fable.engine import CostModel, DayPlan, Order

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")


def _news_dates():
    """NFP/CPI/FOMC dates (== date_utc for US events) — skip these days entirely (as A does)."""
    n = pd.read_csv(os.path.join(DATA, "red_news.csv"))
    return set(pd.to_datetime(n["date_utc"]).dt.date)


class StraddleStrategy:
    name = "D"

    def __init__(self, buffer=0.0, max_attempts=1, range_floor_pct=0.0015,
                 range_cap_pct=0.010, cost=None):
        # scan grid (task-2 §D): buffer {0, 0.20} x attempts {1, 2}; the % thresholds are the
        # relative replacement for the old $3/$15 box — each choice is a runner trial.
        self.buffer = buffer
        self.max_attempts = max_attempts
        self.range_floor_pct = range_floor_pct   # box must span >= this fraction of price (D-12)
        self.range_cap_pct = range_cap_pct       # ...and <= this fraction (no hardcoded $, D-12)
        self.cost = cost or CostModel(slippage_usd=0.05)   # stop-order slippage (task-2 §cost)
        self._news = _news_dates()
        self.skips = Counter()                   # coverage skip-reasons (D-15): read by the runner

    def session_id(self, t):
        """UTC date for bars in the trade window [00:00, 20:00] UTC (no DST; force-close before the
        21:00 rollover = no swap)."""
        if t.hour < 20 or (t.hour == 20 and t.minute == 0):
            return t.date()
        return None

    def plan(self, bars):
        day = bars[0].time.normalize()
        if day.date() in self._news:
            self.skips["news"] += 1
            return None
        box = [b for b in bars if b.time.hour < 6]     # 00:00-05:59 UTC Asian range
        if len(box) < 2:
            self.skips["no_box"] += 1
            return None
        hi = max(b.high for b in box)
        lo = min(b.low for b in box)
        rng = hi - lo
        ref_price = box[-1].close                       # price at the 06:00 decision
        floor = max(self.range_floor_pct * ref_price, 10 * self.cost.spread_usd)   # relative floor
        cap = self.range_cap_pct * ref_price                                       # relative cap
        if rng < floor:
            self.skips["range_narrow"] += 1             # SL too tight -> spread eats the edge
            return None
        if rng > cap:
            self.skips["range_wide"] += 1               # already trending / size too small
            return None
        buf = self.buffer
        orders = [Order(+1, "stop", hi + buf, lo - buf, "D"),   # buy stop, SL = lower edge - buf
                  Order(-1, "stop", lo - buf, hi + buf, "D")]   # sell stop, SL = upper edge + buf
        # SL_distance = range + 2*buf, equal both sides; OCO via shared group; arm 06:00, kill 14:00.
        return DayPlan(orders=orders, active_from=day + pd.Timedelta(hours=6),
                       cancel_after=day + pd.Timedelta(hours=14), max_attempts=self.max_attempts)


def _demo():
    """Self-check: OCO shape when the relative filter passes, and skip-counting when it doesn't
    (news / narrow / wide). Real news lookup overridden so the assert is deterministic."""
    from backtest.fable.engine import Bar

    s = StraddleStrategy(buffer=0.20, max_attempts=2)
    s._news = set()
    day = pd.Timestamp("2024-03-05")
    box = [Bar(day + pd.Timedelta(minutes=15 * i), 2000.0, 2005.0, 1995.0, 2000.0)
           for i in range(24)]                          # 00:00-05:45, range 10 (ref 2000)
    tail = [Bar(day + pd.Timedelta(hours=6) + pd.Timedelta(minutes=15 * i),
                2000.0, 2001.0, 1999.0, 2000.0) for i in range(4)]
    bars = box + tail
    # floor = max(0.0015*2000=3.0, 10*0.24=2.4) = 3.0 ; cap = 0.010*2000 = 20 ; range 10 passes

    # session_id windowing: 00:00 / 06:00 / 20:00 in, 20:15 / 21:00 out
    assert s.session_id(day) == day.date()
    assert s.session_id(day + pd.Timedelta(hours=20)) == day.date()
    assert s.session_id(day + pd.Timedelta(hours=20, minutes=15)) is None
    assert s.session_id(day + pd.Timedelta(hours=21)) is None

    plan = s.plan(bars)
    assert plan is not None and len(plan.orders) == 2
    assert {o.group for o in plan.orders} == {"D"}                 # OCO
    buy = next(o for o in plan.orders if o.side == 1)
    sell = next(o for o in plan.orders if o.side == -1)
    assert (buy.trigger, buy.price, buy.sl) == ("stop", 2005.2, 1994.8), buy
    assert (sell.trigger, sell.price, sell.sl) == ("stop", 1994.8, 2005.2), sell
    assert plan.active_from == day + pd.Timedelta(hours=6)
    assert plan.cancel_after == day + pd.Timedelta(hours=14)
    assert plan.max_attempts == 2

    # narrow box -> skip("range_narrow")
    s.skips.clear()
    narrow = [Bar(day + pd.Timedelta(minutes=15 * i), 2000.0, 2000.4, 1999.6, 2000.0)
              for i in range(24)]                        # range 0.8 < floor 3.0
    assert s.plan(narrow + tail) is None and s.skips["range_narrow"] == 1

    # wide box -> skip("range_wide")
    s.skips.clear()
    wide = [Bar(day + pd.Timedelta(minutes=15 * i), 2000.0, 2030.0, 1980.0, 2000.0)
            for i in range(24)]                          # range 50 > cap 20
    assert s.plan(wide + tail) is None and s.skips["range_wide"] == 1

    # news day -> skip("news")
    s.skips.clear()
    s._news = {day.date()}
    assert s.plan(bars) is None and s.skips["news"] == 1

    print("PASS strategy_d: ORB-straddle OCO shape + relative filter + skip-reasons")


if __name__ == "__main__":
    _demo()
