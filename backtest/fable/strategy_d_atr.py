"""backtest/fable/strategy_d_atr.py — task-10 Stage 3 T1: D + ATR-based TP (D-38 pre-registration,
extends D-32's finding).

D-32 proved D's TP (=1R=box width) becomes mathematically unreachable on wide-box days: the
post-box move required to hit it can exceed the box's own width. T1 decouples the TP from box
width entirely — same box-breakout entries/stops as strategy_d.py's StraddleStrategy, but the
target is `k * ATR` (a stable distance independent of today's box) instead of the risk (box
range) itself. Per the mission this variant runs on EVERY day INCLUDING range_wide (the 1% cap
is intentionally absent here — relaxing it is the point of the trial).

engine.py's Order/DayPlan/_replay_session hardcode target=entry+side*risk and can't express an
independent TP without editing that file (boundaries: engine.py off-limits) — see engine_atr.py.
"""
import os
from collections import Counter

import pandas as pd

from backtest.fable.engine import CostModel
from backtest.fable.engine_atr import DayPlanATR, OrderATR

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")


def _news_dates():
    n = pd.read_csv(os.path.join(DATA, "red_news.csv"))
    return set(pd.to_datetime(n["date_utc"]).dt.date)


def daily_ohlc(m15_df):
    """M15 bars -> one row per UTC session day (00:00 to 20:00Z, the same window
    StraddleStrategy.session_id uses) with high/low/close — the base series ATR is computed from.
    Computed from M15 directly (not xauusd_d1.csv) so the same helper works for any instrument's
    M15 file unchanged (breadth bonus, task-10.md Stage 3)."""
    d = m15_df.copy()
    d["time"] = pd.to_datetime(d["time"])
    d["day"] = d["time"].dt.normalize()
    h, minute = d["time"].dt.hour, d["time"].dt.minute
    sess = d[(h < 20) | ((h == 20) & (minute == 0))]
    g = (sess.sort_values("time").groupby("day")
             .agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
             .reset_index().rename(columns={"day": "time"}))
    return g


def atr_asof_map(m15_df, period=14):
    """{date: ATR known BEFORE that date's session} — simple (non-Wilder) rolling mean of true
    range over `period` prior days, shift(1) so today's own session never leaks into its own TP
    distance (D-11 no-lookahead). ponytail: plain rolling mean, not Wilder RMA smoothing — simpler
    and standard-enough for a TP-distance knob; upgrade to RMA only if T1 clears the gate and this
    becomes a real lane."""
    d = daily_ohlc(m15_df).sort_values("time").reset_index(drop=True)
    prev_close = d["close"].shift(1)
    tr = pd.concat([d["high"] - d["low"], (d["high"] - prev_close).abs(),
                    (d["low"] - prev_close).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean().shift(1)
    return dict(zip(d["time"].dt.date, atr))


class StraddleATR:
    """D's box/breakout/OCO entry mechanics unchanged; TP = k*ATR instead of 1R; NO range_cap
    check (T1 runs range_wide days too — the point of the trial)."""
    name = "D_atr"

    def __init__(self, atr_map, k_atr=1.0, buffer=0.0, max_attempts=1, range_floor_pct=0.0015,
                 cost=None):
        self.atr_map = atr_map
        self.k_atr = k_atr
        self.buffer = buffer
        self.max_attempts = max_attempts
        self.range_floor_pct = range_floor_pct
        self.cost = cost or CostModel(slippage_usd=0.05)   # same stop-order slippage as D (task-2 §cost)
        self._news = _news_dates()
        self.skips = Counter()

    def session_id(self, t):
        if t.hour < 20 or (t.hour == 20 and t.minute == 0):
            return t.date()
        return None

    def plan(self, bars):
        day = bars[0].time.normalize()
        d = day.date()
        if d in self._news:
            self.skips["news"] += 1
            return None
        atr = self.atr_map.get(d)
        if atr is None or pd.isna(atr) or atr <= 0:
            self.skips["no_atr_history"] += 1        # first `period` days of the dataset
            return None
        box = [b for b in bars if b.time.hour < 6]
        if len(box) < 2:
            self.skips["no_box"] += 1
            return None
        hi = max(b.high for b in box)
        lo = min(b.low for b in box)
        rng = hi - lo
        ref_price = box[-1].close
        floor = max(self.range_floor_pct * ref_price, 10 * self.cost.spread_usd)
        if rng < floor:
            self.skips["range_narrow"] += 1
            return None
        # NOTE: no range_cap check here — T1 deliberately relaxes it (runs range_wide days too)
        tp_dist = self.k_atr * atr
        buf = self.buffer
        orders = [OrderATR(+1, "stop", hi + buf, lo - buf, tp_dist, "D_atr"),
                  OrderATR(-1, "stop", lo - buf, hi + buf, tp_dist, "D_atr")]
        return DayPlanATR(orders=orders, active_from=day + pd.Timedelta(hours=6),
                          cancel_after=day + pd.Timedelta(hours=14), max_attempts=self.max_attempts)


def _demo():
    """Self-check: ATR lookup gates trading (no history -> skip), and the TP distance actually
    scales with k_atr regardless of the day's own box width (the T1 decoupling, at the strategy
    level this time — engine_atr.py's _demo() proves it at the replay level)."""
    from backtest.fable.engine import Bar

    day = pd.Timestamp("2024-03-05")
    box = [Bar(day + pd.Timedelta(minutes=15 * i), 2000.0, 2005.0, 1995.0, 2000.0)
          for i in range(24)]                         # box range 10 (ref 2000)
    tail = [Bar(day + pd.Timedelta(hours=6) + pd.Timedelta(minutes=15 * i),
                2000.0, 2001.0, 1999.0, 2000.0) for i in range(4)]
    bars = box + tail

    s = StraddleATR(atr_map={}, k_atr=2.0)
    s._news = set()
    assert s.plan(bars) is None and s.skips["no_atr_history"] == 1   # no ATR entry for this day -> skip

    s2 = StraddleATR(atr_map={day.date(): 20.0}, k_atr=2.0)          # ATR=20 -> tp_distance=40
    s2._news = set()
    plan = s2.plan(bars)
    assert plan is not None and len(plan.orders) == 2
    buy = next(o for o in plan.orders if o.side == 1)
    assert buy.tp_distance == 40.0, buy              # k_atr*ATR = 2.0*20 = 40, NOT the box range (10)
    assert (buy.trigger, buy.price, buy.sl) == ("stop", 2005.0, 1995.0), buy

    # a WIDE box that unmodified D would skip as range_wide (>1% of price=20) must still trade here
    wide = [Bar(day + pd.Timedelta(minutes=15 * i), 2000.0, 2030.0, 1980.0, 2000.0)
            for i in range(24)]                        # range 50 > 1% cap (20) -> range_wide under D
    s3 = StraddleATR(atr_map={day.date(): 20.0}, k_atr=1.0)
    s3._news = set()
    assert s3.plan(wide + tail) is not None            # no cap check -> trades the range_wide day too
    assert "range_wide" not in s3.skips

    print("PASS strategy_d_atr: ATR-gated history, TP decoupled from box width, no range_wide skip")


if __name__ == "__main__":
    _demo()
