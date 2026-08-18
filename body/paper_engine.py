"""body/paper_engine.py — live paper-trade equivalent of backtest/fable/engine.py's per-bar
replay (Track A, task-6.md #2: "port D's straddle logic... เลือกทางที่สะอาดที่สุด").

Reuses backtest.fable.engine's Order/DayPlan/CostModel + the *same* _try_fill/_manage fill
functions the backtest engine uses (imported, not duplicated) so a paper fill is provably
identical to what the backtest engine would compute given the same bar sequence — that
identity is the "the machine is correct" proof Track A needs (task-6.md pass condition),
and it means a future fix to fill/OCO/+1R/trail semantics in engine.py is inherited here for
free instead of drifting out of sync with a hand-copied version.

This module never touches a broker or MT5 — it is pure state transition (bar in, events out).
body/paper_broker.py supplies bars/ticks; body/paper_runner.py wires the two together.
"""
from dataclasses import dataclass, field

from backtest.fable.engine import DayPlan, _Position, _close_leg, _manage, _try_fill


@dataclass
class PaperState:
    """One open trading day's book: resting orders (OCO group) + at most one open position.
    Construct via start_day() for a fresh day; body/paper_runner.py reconstructs one directly
    (all 4 fields explicit) when resuming from persisted state — never rely on a default here,
    an empty `pending` is ambiguous between "not yet armed" and "already filled/cancelled"."""
    plan: DayPlan
    pending: list = field(default_factory=list)
    position: object = None
    attempts: int = 0


def start_day(plan):
    """New PaperState armed with `plan`'s two OCO stop orders (task-6.md D straddle)."""
    return PaperState(plan=plan, pending=list(plan.orders))


def _exit_event(pos):
    return {"type": "exit", "side": pos.side, "reason": pos.exit_reason,
            "realized_R": round(pos.realized_R, 6), "exit_price": pos.exit_price,
            "entry_price": pos.entry_net, "risk": pos.risk, "time": pos.exit_time,
            "partialed": pos.partialed}


def _fill_event(pos):
    return {"type": "fill", "side": pos.side, "entry": pos.entry_net, "sl": pos.sl,
           "target": pos.target, "risk": pos.risk, "time": pos.open_time}


def on_bar(state, bar, cost):
    """Advance `state` by one live-closed bar (task-6.md D straddle, engine-identical fill
    logic). Returns a list of events this bar produced: {} (nothing), one "fill", or a "fill"
    followed immediately by "exit" (entry-bar stop, same pessimism rule engine.py applies),
    or a lone "exit" for an already-open position, or a "cancel" when cancel_after passes
    with nothing filled. A losing exit with attempts remaining also emits a trailing "rearm"
    (new pending orders are live again) — body/paper_runner.py needs that seam to register a
    fresh trader-memory-core thesis for the new attempt instead of reopening the closed one."""
    events = []
    plan = state.plan

    if state.position is None:
        if plan.active_from is not None and bar.time < plan.active_from:
            return events                                    # box still forming — not armed yet
        if plan.cancel_after is not None and bar.time >= plan.cancel_after:
            if state.pending:
                events.append({"type": "cancel", "reason": "cancel_after", "time": bar.time})
            state.pending = []
            return events

        filled = next(((od,) + r for od in state.pending if (r := _try_fill(od, bar))), None)
        if not filled:
            return events
        od, sig, stopped_same_bar = filled
        state.pending = []                                    # OCO: fill drops every sibling
        risk = abs(sig - od.sl)
        if risk <= 0:
            return events                                      # degenerate order, nothing to do
        pos = _Position(side=od.side, entry_signal=sig, entry_net=cost.entry_fill(sig, od.side),
                        sl=od.sl, risk=risk, target=sig + od.side * risk, open_time=bar.time)
        state.attempts += 1
        events.append(_fill_event(pos))
        if stopped_same_bar:                                  # entry-bar SL (engine pessimism rule 3)
            _close_leg(pos, od.sl, cost, "sl_entry_bar")
            pos.exit_time = bar.time
            events.append(_exit_event(pos))
            if pos.realized_R < 0 and state.attempts < plan.max_attempts:
                state.pending = list(plan.orders)             # re-arm (D uses max_attempts=2)
                events.append({"type": "rearm", "time": bar.time})
        else:
            state.position = pos
        return events

    is_last = plan.cancel_after is not None and bar.time >= plan.cancel_after
    if _manage(state.position, bar, cost, is_last):
        pos = state.position
        events.append(_exit_event(pos))
        state.position = None
        if pos.realized_R < 0 and state.attempts < plan.max_attempts:
            state.pending = list(plan.orders)                 # re-arm after a losing trade
            events.append({"type": "rearm", "time": bar.time})
    return events
