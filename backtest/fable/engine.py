"""backtest/fable/engine.py — intraday intrabar breakout engine (Fable F2, stage-2a scaffold).

A NEW engine, separate from backtest/engine.py (which is long-only crypto and cannot host
ORB/straddle). Replays M15 bars, session by session, and hosts the machinery shared by
strategies A (ORB) and D (ORB-straddle):

  - pending STOP orders (fill on intrabar touch) and CLOSE orders (fill when a bar closes
    beyond a level) — A enters on close-beyond-edge, D enters on stop-touch;
  - OCO: when one order fills, every sibling is cancelled (one position at a time);
  - +1R -> close half, move SL to breakeven; then trail SL under/over the latest M15 swing;
  - forced exit at session end; long AND short.

INTRABAR PESSIMISM (task-2 §D — the #1 breakout-backtest bug; proven by test_intrabar.py):
  1. one bar's high crosses a Buy Stop AND its low crosses a Sell Stop -> -1R, 1 attempt spent
     (a side fills and is immediately stopped, because the SL is the opposite edge);
  2. a bar that touches BOTH the +1R target and the SL -> SL first;
  3. the entry bar whose far extreme also touches the SL -> stopped on the entry bar.

Everything is measured in R (risk = |entry - stop| in price). Sizing is $1 / R, so per-trade
P&L in dollars == realized R; `net_ret` on each trade carries that R for the reuse utilities
(deflated_sharpe / montecarlo / walkforward all consume `t["net_ret"]`).
"""
from collections import namedtuple
from dataclasses import dataclass, field

import pandas as pd

# ------------------------------------------------------------------ cost model
COSTS_FINAL = True    # D-18 (2026-07-18): real NY-window spread confirmed from 15-day MT5 tick
                      # history ($0.24 median == the old placeholder). Verdicts may now be issued.


@dataclass
class CostModel:
    """Trading frictions. Defaults are the F0 provisional numbers from config/exness_cent.yml.
    Spread is charged once, at entry (task-2 §cost); slippage is charged on every fill (both
    sides). Strategy D overrides slippage_usd to 0.05 (stop orders fill while price runs)."""
    spread_usd: float = 0.24        # spread_typical_usd_per_oz (PROVISIONAL, pre-NY sample)
    slippage_usd: float = 0.001     # 1 point on digits=3 == $0.001/oz; D overrides to 0.05
    swap_long_pts: float = -481.6   # points/lot/night for overnight longs (swing only)
    swap_short_pts: float = 0.0
    point_usd: float = 0.001        # digits=3 -> 1 point = $0.001/oz
    final: bool = COSTS_FINAL

    def entry_fill(self, signal, side):
        """Adverse entry fill: long pays up, short sells down (spread + slippage)."""
        return signal + side * (self.spread_usd + self.slippage_usd)

    def exit_fill(self, signal, side):
        """Adverse exit fill: slippage only (spread already charged at entry)."""
        return signal - side * self.slippage_usd

    def overnight_swap_usd(self, side, nights, wednesdays=0):
        """Swap for a position held `nights` rollovers (`wednesdays` of them counted x3).
        Intraday strategies never call this (they close before rollover); swing (B) will.
        ponytail: per-lot USD — the overnight strategy converts to R with its own size."""
        pts = self.swap_long_pts if side > 0 else self.swap_short_pts
        return pts * self.point_usd * (nights + 2 * wednesdays)


# ------------------------------------------------------------------ order / plan / bar
@dataclass
class Order:
    """A resting order. trigger='stop' fills on an intrabar touch of `price` (D); trigger='close'
    fills when a bar CLOSES beyond `price` (A). `sl` is the protective stop; `group` ties OCO
    siblings together (any fill cancels the group)."""
    side: int            # +1 long, -1 short
    trigger: str         # "stop" | "close"
    price: float         # stop level, or breakout edge for close-triggered entries
    sl: float
    group: str = ""


@dataclass
class DayPlan:
    """What a strategy wants done for one session: resting orders, when they arm, an optional
    deadline after which unfilled orders are cancelled, and how many entry attempts are allowed."""
    orders: list
    active_from: pd.Timestamp = None     # ignore fills before this (arm only AFTER the range forms)
    cancel_after: pd.Timestamp = None    # cancel unfilled pendings once bar.time >= this
    max_attempts: int = 1                # D uses 2 (re-arm after a losing first trade)


Bar = namedtuple("Bar", "time open high low close")


def bars_from_df(df):
    """DataFrame(time, open, high, low, close[, volume]) -> ordered list[Bar]. `time` parsed to
    tz-naive UTC Timestamps (matches how M15 is stored)."""
    d = df.sort_values("time")
    t = pd.to_datetime(d["time"])
    return [Bar(tt, o, h, l, c) for tt, o, h, l, c in
            zip(t, d["open"].values, d["high"].values, d["low"].values, d["close"].values)]


# ------------------------------------------------------------------ position
@dataclass
class _Position:
    side: int
    entry_signal: float
    entry_net: float
    sl: float
    risk: float
    target: float
    open_time: object
    remaining: float = 1.0
    partialed: bool = False
    realized_R: float = 0.0
    swing: float = None          # last completed bar's extreme, for trailing after partial
    bars_held: int = 0
    exit_price: float = None
    exit_time: object = None
    exit_reason: str = ""


def _close_leg(pos, signal, cost, reason, *, full=True, frac=None):
    """Close `frac` (or all remaining) of the position at price `signal` (cost-adjusted).
    Accrues realized R = fraction * side * (exit_net - entry_net) / risk."""
    fr = pos.remaining if full else frac
    exit_net = cost.exit_fill(signal, pos.side)
    pos.realized_R += fr * pos.side * (exit_net - pos.entry_net) / pos.risk
    pos.remaining -= fr
    pos.exit_price = exit_net
    pos.exit_reason = reason


def _try_fill(order, bar):
    """(fill_signal, stopped_same_bar) if `order` fills on `bar`, else None. stopped_same_bar is
    the entry-bar SL check (pessimism rule 3): the bar's far extreme already reached the stop."""
    s = order.side
    if order.trigger == "stop":
        if s > 0 and bar.high >= order.price:
            return order.price, bar.low <= order.sl
        if s < 0 and bar.low <= order.price:
            return order.price, bar.high >= order.sl
    else:  # close
        if s > 0 and bar.close > order.price:
            return bar.close, bar.low <= order.sl
        if s < 0 and bar.close < order.price:
            return bar.close, bar.high >= order.sl
    return None


def _manage(pos, bar, cost, is_last):
    """Advance an open position one bar. Returns True if the position closed. Order of checks
    encodes pessimism rule 2 (SL before the +1R partial) and the trail-then-check sequence."""
    s = pos.side
    # trail: after the partial, tighten SL toward the last completed swing (never loosen)
    if pos.partialed and pos.swing is not None:
        pos.sl = max(pos.sl, pos.swing) if s > 0 else min(pos.sl, pos.swing)
    # SL first
    hit_sl = bar.low <= pos.sl if s > 0 else bar.high >= pos.sl
    if hit_sl:
        _close_leg(pos, pos.sl, cost, "sl")
        pos.exit_time = bar.time
        return True
    # +1R -> partial + move to breakeven
    if not pos.partialed:
        hit_t = bar.high >= pos.target if s > 0 else bar.low <= pos.target
        if hit_t:
            _close_leg(pos, pos.target, cost, "partial", full=False, frac=pos.remaining / 2)
            pos.partialed = True
            pos.sl = pos.entry_signal            # breakeven
    pos.swing = bar.low if s > 0 else bar.high    # swing for next bar's trail
    pos.bars_held += 1
    if is_last:                                   # forced session exit
        _close_leg(pos, bar.close, cost, "session_close")
        pos.exit_time = bar.time
        return True
    return False


def _mk_trade(pos, strat, session):
    return {"strategy": strat, "session": str(session), "side": pos.side,
            "entry": pos.entry_net, "exit": pos.exit_price,
            "entry_time": str(pos.open_time), "exit_time": str(pos.exit_time),
            "net_ret": pos.realized_R, "r": pos.realized_R,   # net_ret = realized R (reuse utils)
            "exit_reason": pos.exit_reason, "partialed": pos.partialed,
            "bars_held": pos.bars_held}


def _replay_session(bars, plan, cost, strat, session):
    """Replay one session's bars against a plan. One position at a time; OCO on fill; re-arm the
    plan after a losing trade while attempts remain (strategy D, attempts=2)."""
    trades, pending, pos, attempts = [], list(plan.orders), None, 0
    n = len(bars)
    for i, bar in enumerate(bars):
        is_last = i == n - 1
        if pos is None:
            if plan.active_from is not None and bar.time < plan.active_from:
                continue                                  # range still forming — orders not armed
            if plan.cancel_after is not None and bar.time >= plan.cancel_after:
                pending = []
            filled = next(((od,) + r for od in pending if (r := _try_fill(od, bar))), None)
            if not filled:
                continue
            od, sig, stopped = filled
            pending = []                                  # OCO: drop every sibling
            risk = abs(sig - od.sl)
            if risk <= 0:
                continue
            pos = _Position(side=od.side, entry_signal=sig, entry_net=cost.entry_fill(sig, od.side),
                            sl=od.sl, risk=risk, target=sig + od.side * risk, open_time=bar.time)
            attempts += 1
            if stopped:                                   # entry-bar SL (pessimism rule 3 / rule 1)
                _close_leg(pos, od.sl, cost, "sl_entry_bar")
                pos.exit_time = bar.time
                trades.append(_mk_trade(pos, strat, session))
                if pos.realized_R < 0 and attempts < plan.max_attempts:
                    pending = list(plan.orders)           # re-arm
                pos = None
            continue
        if _manage(pos, bar, cost, is_last):
            trades.append(_mk_trade(pos, strat, session))
            if pos.realized_R < 0 and attempts < plan.max_attempts:
                pending = list(plan.orders)
            pos = None
    return trades


def run_backtest(bars, strat):
    """Group `bars` into the strategy's sessions and replay each. Returns (trades, skipped) where
    `skipped` lists the session ids the strategy declined (for D's coverage reporting)."""
    trades, skipped, sessions = [], [], []
    cur_id, cur = object(), []
    for b in bars:
        sid = strat.session_id(b.time)
        if sid is None:
            continue
        if sid != cur_id:
            if cur:
                sessions.append((cur_id, cur))
            cur_id, cur = sid, [b]
        else:
            cur.append(b)
    if cur:
        sessions.append((cur_id, cur))
    for sid, sb in sessions:
        plan = strat.plan(sb)
        if plan is None:
            skipped.append(sid)
            continue
        trades.extend(_replay_session(sb, plan, strat.cost, strat.name, sid))
    return trades, skipped
