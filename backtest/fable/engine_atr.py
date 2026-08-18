"""backtest/fable/engine_atr.py — session-replay variant for task-10 Stage 3 T1 (D-38): decouples
the take-profit distance from risk (SL distance).

engine.py's `_replay_session` hardcodes `target = entry + side*risk` (risk = SL distance) inside
`Position` construction — there is no extension point to override just the TP leg without editing
that file. Boundaries (plan/fable/task-10.md Stage 3) say engine.py is off-limits, so this is a new
file that re-implements ONLY the session-replay loop with an independent `tp_distance` per order;
every other piece (intrabar pessimism rules, cost model, OCO-drop-on-fill, partial/breakeven/trail,
forced session close) is IMPORTED from engine.py unchanged, not copied, so a fix there can't
silently diverge here.
"""
from dataclasses import dataclass

from backtest.fable.engine import _Position, _close_leg, _manage, _mk_trade, _try_fill


@dataclass
class OrderATR:
    """Same shape as engine.Order, plus `tp_distance` (price units) — the independent TP leg
    that is THE point of T1 (D-32: box-width-linked TP is unreachable on wide-box days)."""
    side: int
    trigger: str
    price: float
    sl: float
    tp_distance: float
    group: str = ""


@dataclass
class DayPlanATR:
    """Same shape as engine.DayPlan (kept as a separate dataclass since its `orders` are OrderATR,
    not Order)."""
    orders: list
    active_from: object = None
    cancel_after: object = None
    max_attempts: int = 1


def _replay_session_atr(bars, plan, cost, strat, session):
    """Identical control flow to engine._replay_session — only the `target=` line differs (uses
    `od.tp_distance` instead of `risk`)."""
    trades, pending, pos, attempts = [], list(plan.orders), None, 0
    n = len(bars)
    for i, bar in enumerate(bars):
        is_last = i == n - 1
        if pos is None:
            if plan.active_from is not None and bar.time < plan.active_from:
                continue
            if plan.cancel_after is not None and bar.time >= plan.cancel_after:
                pending = []
            filled = next(((od,) + r for od in pending if (r := _try_fill(od, bar))), None)
            if not filled:
                continue
            od, sig, stopped = filled
            pending = []
            risk = abs(sig - od.sl)
            if risk <= 0:
                continue
            pos = _Position(side=od.side, entry_signal=sig, entry_net=cost.entry_fill(sig, od.side),
                            sl=od.sl, risk=risk, target=sig + od.side * od.tp_distance,
                            open_time=bar.time)
            attempts += 1
            if stopped:
                _close_leg(pos, od.sl, cost, "sl_entry_bar")
                pos.exit_time = bar.time
                trades.append(_mk_trade(pos, strat, session))
                if pos.realized_R < 0 and attempts < plan.max_attempts:
                    pending = list(plan.orders)
                pos = None
            continue
        if _manage(pos, bar, cost, is_last):
            trades.append(_mk_trade(pos, strat, session))
            if pos.realized_R < 0 and attempts < plan.max_attempts:
                pending = list(plan.orders)
            pos = None
    return trades


def run_backtest_atr(bars, strat):
    """Identical control flow to engine.run_backtest, calling `_replay_session_atr` instead."""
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
        trades.extend(_replay_session_atr(sb, plan, strat.cost, strat.name, sid))
    return trades, skipped


def _demo():
    """Self-check: TP fires at entry + tp_distance (NOT at +1R/risk) — the decoupling T1 needs.
    Entry@105, sl=95 (risk=10), tp_distance=5 -> target=110. A bar reaching 111 (past 110, the
    tp_distance target) but NOT 115 (entry+risk, the unmodified-D 1R target) must still trigger
    the +TP partial here — proof the target used is tp_distance, not risk."""
    import pandas as pd

    from backtest.fable.engine import Bar, CostModel

    class _Stub:
        name, cost = "T1_demo", CostModel(spread_usd=0.0, slippage_usd=0.0)

        def session_id(self, t):
            return t.date()

    strat = _Stub()
    day = pd.Timestamp("2024-03-05")
    plan = DayPlanATR(orders=[OrderATR(+1, "stop", 105, 95, 5.0, "g"),
                              OrderATR(-1, "stop", 95, 105, 5.0, "g")],
                      active_from=day, max_attempts=1)
    bars = [
        Bar(day, 100.0, 104.0, 96.0, 100.0),                                    # no fill yet
        Bar(day + pd.Timedelta(minutes=15), 105.0, 106.0, 104.0, 105.5),        # long fills @105
        Bar(day + pd.Timedelta(minutes=30), 105.5, 111.0, 104.0, 110.5),        # >110 (tp) but <115 (1R)
        Bar(day + pd.Timedelta(minutes=45), 105.0, 105.5, 105.0, 105.2),        # settles back to breakeven
    ]
    trades = _replay_session_atr(bars, plan, strat.cost, strat.name, day.date())
    assert len(trades) == 1, trades
    t = trades[0]
    # partial booked 0.5R (half position @ tp_distance=5/risk=10) then the rest closed flat at
    # breakeven -> total 0.25R. An unmodified-D (target=115) would NEVER have partialed on bar 2
    # (111 < 115) and this whole trade would show ~0R instead — that gap IS the T1 decoupling.
    assert abs(t["net_ret"] - 0.25) < 1e-9, t
    assert t["partialed"], t

    print("PASS engine_atr: TP fires at tp_distance (decoupled from risk), not at +1R")


if __name__ == "__main__":
    _demo()
