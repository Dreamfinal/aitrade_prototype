"""backtest/fable/strategy_d_adaptive_cap.py — task-10 Stage 3 T2: D + adaptive cap (D-38
pre-registration).

D-12's original intent was a RELATIVE cap (% of price, not a frozen $ number) so the box filter
tracks the market's own scale — but `range_cap_pct=0.010` (1%) is itself a constant tuned to
2023-24 box widths, and D-38 measured that the median 2026 box already exceeds it (D skips 58.3%
of 2026 days). T2 keeps D's mechanics IDENTICAL (box breakout entries, 1R TP, OCO, trail) and only
replaces the FIXED %-cap with a ROLLING percentile of the last `window` days' OWN box range —
excluding only the widest `exclude_pct` of those days — so the filter tracks the regime instead of
a frozen constant.

No engine change needed (TP stays coupled to risk, exactly like the unmodified StraddleStrategy) —
only the ONE line that decides pass/range_wide differs, so this subclasses StraddleStrategy and
overrides `plan()` by copy (same pattern run.py's `OrbPriorDayRegime(OrbStrategy)` uses to vary one
line without editing strategy_a.py/strategy_d.py)."""
import pandas as pd

from backtest.fable.engine import DayPlan, Order
from backtest.fable.strategy_d import StraddleStrategy
from backtest.fable.strategy_d_atr import daily_ohlc   # reused: same M15->daily-session helper


def box_range_series(m15_df):
    """UTC-date-indexed Series of the 00:00-05:59Z box range (hi-lo) — the same quantity
    StraddleStrategy.plan() computes per day, precomputed once over the whole file."""
    d = m15_df.copy()
    d["time"] = pd.to_datetime(d["time"])
    d["day"] = d["time"].dt.normalize()
    d["h"] = d["time"].dt.hour
    box = d[d["h"] < 6].groupby("day").agg(hi=("high", "max"), lo=("low", "min"))
    return (box["hi"] - box["lo"]).sort_index()


def rolling_cap_asof_map(m15_df, window=60, exclude_pct=0.20):
    """{date: box-range cap (price units) known BEFORE that date} — the (1-exclude_pct) quantile
    of the trailing `window` days' own box range, shift(1) so today's own box never leaks into its
    own cap (D-11 no-lookahead). First `window` days of the dataset have no cap yet (insufficient
    trailing history) -> caller must treat a missing/NaN map entry as "skip"."""
    rng = box_range_series(m15_df)
    cap = rng.rolling(window).quantile(1.0 - exclude_pct).shift(1)
    return dict(zip(rng.index.date, cap))


class StraddleAdaptiveCap(StraddleStrategy):
    name = "D_adaptive_cap"

    def __init__(self, cap_map, window=60, exclude_pct=0.20, **kw):
        super().__init__(**kw)
        self.cap_map = cap_map
        self.window = window
        self.exclude_pct = exclude_pct

    def plan(self, bars):
        day = bars[0].time.normalize()
        if day.date() in self._news:
            self.skips["news"] += 1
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
        cap = self.cap_map.get(day.date())
        if cap is None or pd.isna(cap):
            self.skips["no_cap_history"] += 1          # first `window` days of the dataset
            return None
        if rng > cap:                                   # <-- the ONE line that differs from D
            self.skips["range_wide"] += 1
            return None
        buf = self.buffer
        orders = [Order(+1, "stop", hi + buf, lo - buf, "D_adaptive_cap"),
                  Order(-1, "stop", lo - buf, hi + buf, "D_adaptive_cap")]
        return DayPlan(orders=orders, active_from=day + pd.Timedelta(hours=6),
                       cancel_after=day + pd.Timedelta(hours=14), max_attempts=self.max_attempts)


def _demo():
    """Self-check: a box that the FIXED 1% cap would reject as range_wide must PASS once the
    rolling cap has adapted to a wider recent regime (the whole point of T2)."""
    from backtest.fable.engine import Bar

    day = pd.Timestamp("2024-03-05")
    tail = [Bar(day + pd.Timedelta(hours=6) + pd.Timedelta(minutes=15 * i),
                2000.0, 2001.0, 1999.0, 2000.0) for i in range(4)]

    def _box(hi, lo):
        return [Bar(day + pd.Timedelta(minutes=15 * i), 2000.0, hi, lo, 2000.0) for i in range(24)]

    wide_box = _box(2030.0, 1980.0)   # range 50 = 2.5% of 2000 -> range_wide under the fixed 1% cap
    bars = wide_box + tail

    s_fixed = StraddleStrategy()
    s_fixed._news = set()
    assert s_fixed.plan(bars) is None and s_fixed.skips["range_wide"] == 1   # fixed 1% cap rejects it

    s_adaptive = StraddleAdaptiveCap(cap_map={day.date(): 60.0})   # regime has widened -> cap=60
    s_adaptive._news = set()
    plan = s_adaptive.plan(bars)
    assert plan is not None and len(plan.orders) == 2, s_adaptive.skips   # adaptive cap admits it
    assert "range_wide" not in s_adaptive.skips

    s_no_history = StraddleAdaptiveCap(cap_map={})
    s_no_history._news = set()
    assert s_no_history.plan(bars) is None and s_no_history.skips["no_cap_history"] == 1

    print("PASS strategy_d_adaptive_cap: fixed cap rejects a wide box the rolling cap admits")


if __name__ == "__main__":
    _demo()
