"""paper_engine.on_bar drives the *same* engine._try_fill/_manage the backtest uses — this
proves a live paper fill is identical to what engine.py's replay would have computed on the
same bars (Track A task-6.md pass condition: "เครื่องถูกต้อง", not profit)."""
import pandas as pd

from backtest.fable.engine import Bar, CostModel, DayPlan, Order
from body.paper_engine import start_day, on_bar

COST = CostModel(spread_usd=0.24, slippage_usd=0.05)   # D-18 real spread + task-2 §cost D slippage


def _bar(hhmm, o, h, l, c, day="2026-07-21"):
    return Bar(pd.Timestamp(f"{day} {hhmm}"), o, h, l, c)


def _plan(active_from="2026-07-21 06:00", cancel_after="2026-07-21 14:00", max_attempts=1):
    orders = [Order(+1, "stop", 110.0, 90.0, "D"), Order(-1, "stop", 90.0, 110.0, "D")]
    return DayPlan(orders=orders, active_from=pd.Timestamp(active_from),
                  cancel_after=pd.Timestamp(cancel_after), max_attempts=max_attempts)


def test_no_event_before_active_from():
    state = start_day(_plan())
    events = on_bar(state, _bar("05:00", 100, 111, 89, 100), COST)
    assert events == []
    assert len(state.pending) == 2                      # still both resting


def test_buy_stop_fills_and_drops_sell_sibling_oco():
    state = start_day(_plan())
    events = on_bar(state, _bar("06:15", 105, 112, 105, 108), COST)
    assert [e["type"] for e in events] == ["fill"]
    assert events[0]["side"] == 1
    assert state.pending == []                          # OCO: sell-stop sibling dropped
    assert state.position is not None


def test_sl_hit_after_fill_closes_at_a_loss():
    state = start_day(_plan())
    on_bar(state, _bar("06:15", 105, 112, 105, 108), COST)   # fills the buy stop
    events = on_bar(state, _bar("06:30", 108, 109, 88, 95), COST)
    assert [e["type"] for e in events] == ["exit"]
    assert events[0]["reason"] == "sl"
    assert events[0]["realized_R"] < 0
    assert state.position is None
    assert state.pending == []                          # max_attempts=1 default -> no re-arm


def test_losing_trade_rearms_when_attempts_remain():
    state = start_day(_plan(max_attempts=2))
    on_bar(state, _bar("06:15", 105, 112, 105, 108), COST)   # fill long
    sl_events = on_bar(state, _bar("06:30", 108, 109, 88, 95), COST)   # sl -> loss, 1 attempt used
    assert [e["type"] for e in sl_events] == ["exit", "rearm"]         # rearm seam for a fresh thesis
    assert len(state.pending) == 2                            # re-armed (attempts=1 < max_attempts=2)
    events = on_bar(state, _bar("06:45", 92, 93, 88, 90), COST)   # sell stop (90) triggers
    assert [e["type"] for e in events] == ["fill"]
    assert events[0]["side"] == -1
    assert state.attempts == 2


def test_entry_bar_stop_pessimism_closes_same_bar_and_can_rearm():
    # one bar's high touches the buy stop AND its low touches the SL -> stopped on entry bar
    state = start_day(_plan(max_attempts=2))
    events = on_bar(state, _bar("06:15", 100, 111, 89, 95), COST)
    assert [e["type"] for e in events] == ["fill", "exit", "rearm"]
    assert events[1]["reason"] == "sl_entry_bar"
    assert events[1]["realized_R"] < 0
    assert state.position is None
    assert len(state.pending) == 2                        # re-armed (1 attempt used < max 2)


def test_cancel_after_with_no_fill_emits_cancel_and_clears_pending():
    state = start_day(_plan())
    events = on_bar(state, _bar("14:00", 100, 101, 99, 100), COST)
    assert [e["type"] for e in events] == ["cancel"]
    assert state.pending == []


def test_forced_session_close_exits_open_position():
    state = start_day(_plan(cancel_after="2026-07-21 06:45"))
    on_bar(state, _bar("06:15", 105, 112, 105, 108), COST)    # fill long
    events = on_bar(state, _bar("06:45", 108, 109, 107, 108.5), COST)
    assert [e["type"] for e in events] == ["exit"]
    assert events[0]["reason"] == "session_close"
    assert state.position is None


def test_partialed_flag_distinguishes_a_profitable_trail_exit_from_a_real_stop():
    # task-9.1 item 5 / D-34: a trade that touched +1R (partial), moved to breakeven, then got
    # trailed out logs reason=="sl" even though it's a WIN — `partialed` is what tells them apart.
    state = start_day(_plan())
    on_bar(state, _bar("06:15", 105, 112, 105, 108), COST)                 # fill long @110
    on_bar(state, _bar("06:30", 115, 132, 114, 128), COST)                 # +1R partial, breakeven, no event
    trail_events = on_bar(state, _bar("06:45", 120, 122, 112, 118), COST)  # trailed out above breakeven
    assert [e["type"] for e in trail_events] == ["exit"]
    assert trail_events[0]["reason"] == "sl"
    assert trail_events[0]["partialed"] is True
    assert trail_events[0]["realized_R"] > 0

    # a stop hit that never touched TP: partialed=False, realized_R < 0 — same reason=="sl",
    # opposite outcome, which is exactly the ambiguity `partialed` resolves.
    state2 = start_day(_plan())
    on_bar(state2, _bar("06:15", 105, 112, 105, 108), COST)
    stop_events = on_bar(state2, _bar("06:30", 108, 109, 88, 95), COST)
    assert stop_events[0]["reason"] == "sl"
    assert stop_events[0]["partialed"] is False
    assert stop_events[0]["realized_R"] < 0
