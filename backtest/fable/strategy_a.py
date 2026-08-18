"""backtest/fable/strategy_a.py — Strategy A: regime-gated ORB (Fable F2, stage-2b).

Implements the strategy contract (see strategy.py) for the New-York opening-range breakout.
The engine owns all order-matching / intrabar pessimism / +1R / trail / forced exit; this file only
decides, per NY day: is today tradeable, which side, where the breakout level sits, when to arm.

Key deltas from the generic contract (task-2 §A + IC pre-check D-06/D-11):
  - session_id buckets by NEW-YORK date, DST-correct (America/New_York) — the #1 ORB backtest trap
    is a hardcoded UTC offset; bars outside the [09:30, 16:45] ET window are dropped (None);
  - A trades ONLY on regime == "quiet" days (blanket ORB IC +0.047 = FAIL; the edge is +0.138 and
    lives in quiet days alone), skips NFP/CPI/FOMC, and needs a non-zero D1 EMA bias to pick a side;
  - one CLOSE-triggered order on the bias side (a first breakout against bias = no trade).

bias / news logic mirror ic_precheck.run_i1 (that file is read-only reference). regime is read via
regime.py (one definition, one source of truth).
"""
import os
from datetime import date

import numpy as np
import pandas as pd

from backtest.fable.engine import CostModel, DayPlan, Order
from backtest.fable.regime import daily_regime, regime_on

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")
NY_TZ = "America/New_York"
OR_START = 9 * 60 + 30       # 09:30 ET opening-range bar (minute-of-day, ET)
SESSION_END = 16 * 60 + 45   # 16:45 ET force-close (last window bar)


def _load_bias(span):
    """sign(D1 close - EMA{span}) per daily bar — the pre-open trend filter (copied from
    ic_precheck.run_i1, which is read-only)."""
    g = pd.read_csv(os.path.join(DATA, "xauusd_d1.csv"), parse_dates=["time"]).sort_values("time")
    ema = g["close"].ewm(span=span, adjust=False).mean()
    g = g.assign(bias=np.sign(g["close"] - ema).astype(int))
    return g[["time", "bias"]].reset_index(drop=True)


def _news_dates():
    """NFP/CPI/FOMC dates (== date_utc for US events) — skip these days entirely."""
    n = pd.read_csv(os.path.join(DATA, "red_news.csv"))
    return set(pd.to_datetime(n["date_utc"]).dt.date)


def _bias_for(bias_df, d):
    """bias from the last D1 bar STRICTLY before NY date `d` (no lookahead)."""
    idx = bias_df["time"].searchsorted(pd.Timestamp(d), side="left") - 1
    return int(bias_df["bias"].iloc[idx]) if idx >= 0 else 0


class OrbStrategy:
    name = "A"

    def __init__(self, range_min=15, bias_ema=20, cost=None):
        # scan grid (task-2 §A): range_min {15, 30} x bias_ema {20, 50}; the runner turns these.
        self.range_min = range_min
        self.n_or = max(1, range_min // 15)      # opening-range = this many M15 bars
        self.bias_ema = bias_ema
        self.cost = cost or CostModel()
        self._reg = daily_regime()               # cache the 252-bd regime gauge once
        self._bias_df = _load_bias(bias_ema)
        self._news = _news_dates()

    def session_id(self, t):
        """NY date, but only for bars inside the ORB window [09:30, 16:45] ET (DST-correct)."""
        ny = t.tz_localize("UTC").tz_convert(NY_TZ)
        mod = ny.hour * 60 + ny.minute
        return ny.date() if OR_START <= mod <= SESSION_END else None

    def plan(self, bars):
        if len(bars) <= self.n_or:
            return None                          # no room to trade after the opening range
        d = bars[0].time.tz_localize("UTC").tz_convert(NY_TZ).date()
        if d in self._news:
            return None                          # NFP/CPI/FOMC — stand aside
        # regime as-of the session date (mission spec: regime_on(reg, session_date), no lookahead
        # beyond the pre-declared 252-bd gauge). A trades quiet days only.
        if regime_on(self._reg, d) != "quiet":
            return None
        bias = _bias_for(self._bias_df, d)
        if bias == 0:
            return None
        box = bars[:self.n_or]
        rh = max(b.high for b in box)
        rl = min(b.low for b in box)
        if rh - rl <= 0:
            return None
        if bias > 0:
            order = Order(+1, "close", rh, rl, "A")   # long on close above upper edge, SL = lower
        else:
            order = Order(-1, "close", rl, rh, "A")   # short on close below lower edge, SL = upper
        # arm AFTER the opening range forms; no cancel deadline (force-close ends the day).
        return DayPlan(orders=[order], active_from=bars[self.n_or].time, max_attempts=1)


def _demo():
    """Self-check: plan() shape on a synthetic quiet NY session (real data lookups overridden so the
    assert is deterministic). Proves gating (regime/news/bias) and the bias-side order."""
    from backtest.fable.engine import Bar

    s = OrbStrategy(range_min=15, bias_ema=20)
    s._news = set()
    s._reg = pd.DataFrame({"time": [pd.Timestamp("2024-01-03")], "regime": ["quiet"]})
    s._bias_df = pd.DataFrame({"time": [pd.Timestamp("2024-01-02")], "bias": [1]})  # long bias

    base = pd.Timestamp("2024-01-03 14:30:00")   # 09:30 ET (EST = UTC-5) — inside the window
    bars = [Bar(base + pd.Timedelta(minutes=15 * i),
                100.0, 102.0 if i == 0 else 100.5, 98.0 if i == 0 else 100.0, 100.5)
            for i in range(5)]                    # bar0 = opening range (hi 102 / lo 98)

    # session_id windowing: 09:30 ET in, 00:00 ET (05:00 UTC) out
    assert s.session_id(base) == date(2024, 1, 3)
    assert s.session_id(pd.Timestamp("2024-01-03 05:00:00")) is None

    plan = s.plan(bars)
    assert plan is not None and len(plan.orders) == 1
    o = plan.orders[0]
    assert (o.side, o.trigger, o.price, o.sl) == (1, "close", 102.0, 98.0), o
    assert plan.active_from == bars[1].time and plan.max_attempts == 1

    # short bias -> mirror order (break below lower edge)
    s._bias_df = pd.DataFrame({"time": [pd.Timestamp("2024-01-02")], "bias": [-1]})
    o = s.plan(bars).orders[0]
    assert (o.side, o.trigger, o.price, o.sl) == (-1, "close", 98.0, 102.0), o

    # gates: non-quiet regime, news day, and flat bias each stand down
    s._bias_df = pd.DataFrame({"time": [pd.Timestamp("2024-01-02")], "bias": [1]})
    s._reg = pd.DataFrame({"time": [pd.Timestamp("2024-01-03")], "regime": ["volatile"]})
    assert s.plan(bars) is None                   # regime != quiet
    s._reg = pd.DataFrame({"time": [pd.Timestamp("2024-01-03")], "regime": ["quiet"]})
    s._news = {date(2024, 1, 3)}
    assert s.plan(bars) is None                   # news day
    s._news = set()
    s._bias_df = pd.DataFrame({"time": [pd.Timestamp("2024-01-02")], "bias": [0]})
    assert s.plan(bars) is None                   # flat bias

    print("PASS strategy_a: regime-gated ORB plan shape + gates")


if __name__ == "__main__":
    _demo()
