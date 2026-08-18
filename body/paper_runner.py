"""body/paper_runner.py — Track A orchestrator (task-6.md): senses (live feed, read-only) ->
D's box plan -> discipline gate -> paper engine (fills identical to backtest.fable.engine) ->
ledger + trader-memory-core + kill-criteria log. 1 cycle per call; cron/loop calls it
repeatedly (same convention as body/run_once.py — "cron ภายนอกเรียกซ้ำ").

NO REAL MONEY (D-03): PaperBroker never calls send()/positions() on the real broker (see its
own docstring) — this module cannot place a real order no matter what happens here.

State dedicated to Track A lives under its own directory (state/paper/, output/paper_*),
separate from state/theses/ (the shared stock-lane + real-gold state dir). Sharing that
directory would let this paper gold ledger's P&L leak into the REAL stock lane's
circuit-breaker drawdown math (or vice versa) — a correctness bug, not just tidiness.
"""
from __future__ import annotations

import json
import logging
import pathlib
from dataclasses import asdict

import pandas as pd
import yaml

from backtest.fable.engine import Bar, CostModel, DayPlan, Order, _Position
from body import kill_criteria, paper_risk
from body.paper_broker import PaperBroker
from body.paper_engine import PaperState, on_bar, start_day
from body.paper_strategy import build_today_plan

_LOGGER = logging.getLogger(__name__)

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "state" / "paper" / "runner_state.json"
THESIS_DIR = ROOT / "state" / "paper" / "theses"           # isolated — see module docstring
LEDGER_PATH = ROOT / "output" / "paper_trades.jsonl"
REPORTS_DIR = ROOT / "reports" / "paper"
PIPE_BREAK_FLAG_PATH = ROOT / "state" / "paper" / "PIPE_BREAK.flag"

# D's straddle cost model: real median spread (D-18) + task-2 §cost's stop-order slippage.
COST = CostModel(spread_usd=0.24, slippage_usd=0.05)


def _account_size_usd(config_path=None):
    """Paper account size = the real Cent balance the venue decision is anchored to
    (config/exness_cent.yml, F0) — cents -> dollars."""
    path = config_path or (ROOT / "config" / "exness_cent.yml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return round(data["account"]["balance_initial_cent"] / 100, 2)


def _iso_naive(ts):
    """Plain isoformat, no timezone — for OUR OWN state persistence (plan/position
    timestamps). Every bar time here is a tz-naive UTC Timestamp by convention
    (backtest.fable.engine.bars_from_df); a tz-aware round trip would make the deserialized
    Timestamp uncomparable against a fresh tz-naive bar.time on the next cycle."""
    return None if ts is None else pd.Timestamp(ts).isoformat()


def _iso_utc(ts):
    """ISO 8601 WITH a timezone offset — required wherever this goes into trader-memory-core
    (its date-time schema format check rejects an offset-less string). Only used for
    entry_date/exit_date args, never for our own state round-trip (see _iso_naive)."""
    if ts is None:
        return None
    ts = pd.Timestamp(ts)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return ts.isoformat()


def _ts(s):
    return None if s is None else pd.Timestamp(s)


def _serialize_plan(plan):
    return {"orders": [asdict(o) for o in plan.orders], "active_from": _iso_naive(plan.active_from),
           "cancel_after": _iso_naive(plan.cancel_after), "max_attempts": plan.max_attempts}


def _deserialize_plan(d):
    if d is None:
        return None
    return DayPlan(orders=[Order(**o) for o in d["orders"]], active_from=_ts(d["active_from"]),
                  cancel_after=_ts(d["cancel_after"]), max_attempts=d["max_attempts"])


def _serialize_position(pos):
    if pos is None:
        return None
    d = asdict(pos)
    d["open_time"] = _iso_naive(d["open_time"])
    d["exit_time"] = _iso_naive(d["exit_time"])
    return d


def _deserialize_position(d):
    if d is None:
        return None
    d = dict(d)
    d["open_time"] = _ts(d["open_time"])
    d["exit_time"] = _ts(d["exit_time"])
    return _Position(**d)


def _default_state(day):
    return {"day": day, "gated_out": False, "gated_reasons": [], "plan": None, "pending": [],
           "position": None, "attempts": 0, "thesis_id": None, "risk_dollars": None,
           "last_bar_time": None, "pipe_breaks": 0}


def load_state(state_path, day):
    """Today's runner state, or a fresh one if the file is missing/stale (a stored state from
    a past UTC day is a NEW trading day — never carry yesterday's plan/position forward)."""
    path = pathlib.Path(state_path)
    if path.exists():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
            if stored.get("day") == day:
                return stored
        except (json.JSONDecodeError, OSError):
            pass
    return _default_state(day)


def save_state(state_path, state):
    path = pathlib.Path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, default=str), encoding="utf-8")


def _round_lot(raw_lot, info):
    """Round a raw oz amount to the broker's volume_step and clamp [min, max] — mirrors
    body.broker.MT5Broker.normalize_volume's rounding without touching a real order path
    (PaperBroker only exposes read-only symbol_info, by design; see its module docstring)."""
    if not info or not info.get("volume_step"):
        return round(raw_lot, 2)
    step = info["volume_step"]
    v = round(raw_lot / step) * step
    v = max(info["volume_min"], min(v, info.get("volume_max", v)))
    return round(v, 8)


def _sizing_report_path(reports_dir):
    return pathlib.Path(reports_dir) / "paper_last_sizing.json"


def _raise_pipe_break_flag(flag_path, *, detail, pipe_breaks, now_iso):
    """First pipe break of the run needs eyes on it NOW, not at next week's checkpoint (task-8.md
    #2: "break แรกคือข้อมูลสำคัญสุด" for a track whose whole point is proving the pipe works).
    ERROR-log it and drop a flag file Rey/Rex can check between checkpoints — the runner itself
    stays headless and can't send a mailbox envelope mid-run."""
    _LOGGER.error("paper_runner pipe break #%s: %s", pipe_breaks, detail)
    flag_path = pathlib.Path(flag_path)
    flag_path.parent.mkdir(parents=True, exist_ok=True)
    flag_path.write_text(json.dumps({
        "first_seen": now_iso, "pipe_breaks": pipe_breaks, "detail": detail,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def _try_arm_today(state, *, symbol, provider, broker, account_size, thesis_dir, reports_dir,
                   now_iso, check_circuit_breaker_fn, size_position_fn, can_open_fn,
                   register_thesis_fn, build_plan_fn):
    """Decide ONCE per day whether to arm D's two OCO stop orders (task-6.md #5/#6 gate). After
    arming, fills flow deterministically through paper_engine — gating a fill after the fact
    would break the "identical to backtest" guarantee body/paper_engine.py exists for."""
    day = pd.Timestamp(state["day"])
    plan, strat = build_plan_fn(provider, symbol, day)
    if plan is None:
        state["gated_out"] = True
        state["gated_reasons"] = [f"strategy declined today: {dict(strat.skips)}"]
        return state

    cb = check_circuit_breaker_fn(state_dir=thesis_dir, account_size=account_size,
                                  output_dir=reports_dir, as_of=now_iso)
    if cb.get("recommendation") != "TRADING_ALLOWED":
        state["gated_out"] = True
        state["gated_reasons"] = [f"circuit_breaker: {cb.get('recommendation')} — {cb.get('rationale', '')}"]
        return state

    long_leg = next(o for o in plan.orders if o.side == 1)
    sizing = size_position_fn(account_size=account_size, entry=long_leg.price, stop=long_leg.sl,
                              risk_pct=1.0, output_dir=reports_dir)   # plan rule #1: $1/1% fixed

    # position-sizer's own "final_recommended_shares" is int() — fine for whole stock shares,
    # useless for a $1 gold risk budget (int(dollar_risk/risk_per_share) floors to 0 on almost
    # every realistic D box range). Re-derive the FRACTIONAL oz from the raw calculation instead
    # and round to the broker's real 0.01 step — this is the actual "shares == oz" unit mapping
    # (paper_risk.py's docstring), not the skill's own rounded headline number.
    calc = (sizing.get("calculations") or {}).get("fixed_fractional") or {}
    dollar_risk = calc.get("dollar_risk") or 0.0
    risk_per_share = calc.get("risk_per_share") or 0.0
    if risk_per_share <= 0:
        state["gated_out"] = True
        state["gated_reasons"] = ["position-sizer: degenerate stop distance (risk_per_share <= 0)"]
        return state
    info = broker.symbol_info(symbol)
    lot = _round_lot(dollar_risk / risk_per_share, info)
    min_lot = (info or {}).get("volume_min", 0.01)
    if lot < min_lot:
        state["gated_out"] = True
        state["gated_reasons"] = [
            f"position-sizer: sized lot {lot} below broker minimum {min_lot} — "
            f"today's risk budget (${dollar_risk:.2f}) is too small for this stop distance"]
        return state
    risk_dollars = round(lot * risk_per_share, 4)

    ok, reasons = can_open_fn(symbol=symbol, new_risk_dollars=risk_dollars, open_positions=[],
                             account_size=account_size)
    if not ok:
        state["gated_out"] = True
        state["gated_reasons"] = reasons
        return state

    sizing = dict(sizing)
    sizing["final_recommended_shares"] = lot
    sizing["final_position_value"] = round(lot * long_leg.price, 2)
    sizing["final_risk_dollars"] = risk_dollars
    sizing["final_risk_pct"] = round(risk_dollars / account_size * 100, 4)
    size_report_path = _sizing_report_path(reports_dir)
    size_report_path.parent.mkdir(parents=True, exist_ok=True)
    size_report_path.write_text(json.dumps(sizing, indent=2), encoding="utf-8")
    thesis_id = register_thesis_fn(thesis_dir, ticker=symbol, entry=long_leg.price, sl=long_leg.sl,
                                   target=long_leg.price + long_leg.price - long_leg.sl,
                                   side="oco", size_report_path=size_report_path, attempt=1,
                                   trading_day=state["day"])

    paper_state = start_day(plan)
    state["plan"] = _serialize_plan(plan)
    state["pending"] = [asdict(o) for o in paper_state.pending]
    state["thesis_id"] = thesis_id
    state["risk_dollars"] = risk_dollars
    return state


def _new_bars(provider, symbol, since_iso, *, resolution="1", count=200):
    df = provider.fetch_ohlcv(symbol, resolution=resolution, count=count)
    if df is None or df.empty:
        return []
    frame = df.reset_index()
    frame = frame.rename(columns={frame.columns[0]: "time"})
    since = _ts(since_iso)
    rows = [(pd.Timestamp(r.time), r.open, r.high, r.low, r.close) for r in frame.itertuples()
           if since is None or pd.Timestamp(r.time) > since]
    rows.sort(key=lambda r: r[0])
    return rows


def paper_run_once(*, symbol="XAUUSDc", provider, broker, now=None, state_path=None,
                   thesis_dir=None, reports_dir=None, account_size=None, flag_path=None,
                   check_circuit_breaker_fn=paper_risk.check_circuit_breaker,
                   size_position_fn=paper_risk.size_position,
                   can_open_fn=paper_risk.can_open_new_position,
                   register_thesis_fn=paper_risk.register_signal_thesis,
                   open_thesis_fn=paper_risk.open_thesis_position,
                   close_thesis_fn=paper_risk.close_thesis_position,
                   invalidate_thesis_fn=paper_risk.invalidate_unfilled_thesis,
                   build_plan_fn=build_today_plan):
    """One cycle. `broker` must be a body.paper_broker.PaperBroker (read-only real feed +
    ledger) — never a real order-placing broker. Returns a summary dict for logging."""
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="UTC").tz_localize(None)
    day = now.normalize().isoformat()[:10]
    state_path = state_path or STATE_PATH
    thesis_dir = pathlib.Path(thesis_dir or THESIS_DIR)
    reports_dir = pathlib.Path(reports_dir or REPORTS_DIR)
    account_size = account_size if account_size is not None else _account_size_usd()
    flag_path = flag_path or PIPE_BREAK_FLAG_PATH

    state = load_state(state_path, day)

    # D's box is [00:00, 06:00) UTC (strategy_d.py) — arming before it closes would plan off a
    # partial/incomplete range. Nothing to gate or log yet; just wait for the next cycle.
    box_closed = now >= (pd.Timestamp(day) + pd.Timedelta(hours=6))

    pipe_break = False
    pipe_break_detail = None
    try:
        if box_closed and state["plan"] is None and not state["gated_out"]:
            state = _try_arm_today(
                state, symbol=symbol, provider=provider, broker=broker, account_size=account_size,
                thesis_dir=thesis_dir, reports_dir=reports_dir, now_iso=now.isoformat(),
                check_circuit_breaker_fn=check_circuit_breaker_fn, size_position_fn=size_position_fn,
                can_open_fn=can_open_fn, register_thesis_fn=register_thesis_fn,
                build_plan_fn=build_plan_fn)
    except Exception as exc:                                    # never crash the cron loop
        pipe_break = True
        pipe_break_detail = f"pipe_break at arm: {exc!r}"
        state["gated_out"] = True
        state["gated_reasons"] = [pipe_break_detail]

    events = []
    if state["plan"] is not None:
        plan = _deserialize_plan(state["plan"])
        pstate_pending = [Order(**o) for o in state["pending"]]
        pstate_position = _deserialize_position(state["position"])
        pstate = PaperState(plan=plan, pending=pstate_pending, position=pstate_position,
                            attempts=state["attempts"])

        try:
            new_bars = _new_bars(provider, symbol, state["last_bar_time"])
        except Exception as exc:
            pipe_break = True
            pipe_break_detail = f"pipe_break at feed fetch: {exc!r}"
            new_bars = []
            events.append({"type": "pipe_break", "detail": repr(exc)})

        for time_, o, h, l, c in new_bars:
            for ev in on_bar(pstate, Bar(time_, o, h, l, c), COST):
                events.append(ev)
                observed = None
                try:
                    observed = broker.observed_spread(symbol)
                except Exception:
                    pass                                          # visibility only, never blocks
                # pstate (fill/exit/cancel bookkeeping) was already fully mutated inside on_bar()
                # above, before this event was even yielded — so no matter what happens below,
                # the state["plan"/"pending"/"position"/"attempts"/"last_bar_time"] save after
                # this loop reflects it. That's what keeps the invariant true: a ledger/thesis-
                # store failure here can never leave save_state() unreached (D-40 root cause —
                # the old unguarded exception propagated out of paper_run_once entirely, so the
                # SAME already-recorded fill replayed on every following cron cycle). "never
                # crash the cron loop" — same doctrine _try_arm_today's try/except already uses.
                try:
                    if ev["type"] == "fill":
                        broker.record(symbol, "fill", side=ev["side"], entry=ev["entry"], sl=ev["sl"],
                                     target=ev["target"], risk_dollars=state["risk_dollars"],
                                     observed_spread_usd=observed, reason="box breakout", ts=_iso_utc(ev["time"]))
                        open_thesis_fn(thesis_dir, state["thesis_id"], entry_price=ev["entry"],
                                       entry_date=_iso_utc(ev["time"]),
                                       size_report_path=_sizing_report_path(reports_dir))
                    elif ev["type"] == "exit":
                        pnl_dollars = round(ev["realized_R"] * (state["risk_dollars"] or 0.0), 4)
                        broker.record(symbol, "exit", side=ev["side"], exit_price=ev["exit_price"],
                                     realized_R=ev["realized_R"], observed_spread_usd=observed,
                                     risk_dollars=state["risk_dollars"], pnl_dollars=pnl_dollars,
                                     reason=ev["reason"], ts=_iso_utc(ev["time"]),
                                     partialed=ev["partialed"])
                        if ev["reason"] != "partial" and state["thesis_id"]:
                            close_thesis_fn(thesis_dir, state["thesis_id"], engine_exit_reason=ev["reason"],
                                            exit_price=ev["exit_price"], exit_date=_iso_utc(ev["time"]))
                    elif ev["type"] == "cancel":
                        broker.record(symbol, "cancel", reason=ev["reason"], ts=_iso_utc(ev["time"]))
                        if state["thesis_id"]:
                            invalidate_thesis_fn(thesis_dir, state["thesis_id"])
                    elif ev["type"] == "rearm":
                        # the just-closed thesis is terminal (CLOSED) — attempt #2 needs its OWN
                        # thesis, not a re-open of a terminal record (thesis_store.transition()
                        # raises on a terminal thesis; see paper_risk.py docstring for the taxonomy).
                        long_leg = next(o for o in plan.orders if o.side == 1)
                        size_report_path = _sizing_report_path(reports_dir)
                        state["thesis_id"] = register_thesis_fn(
                            thesis_dir, ticker=symbol, entry=long_leg.price, sl=long_leg.sl,
                            target=long_leg.price + long_leg.price - long_leg.sl, side="oco",
                            size_report_path=size_report_path, attempt=pstate.attempts + 1,
                            trading_day=state["day"])
                except Exception as exc:                          # never crash the cron loop
                    pipe_break = True
                    pipe_break_detail = f"pipe_break at thesis path ({ev['type']}): {exc!r}"
                    events.append({"type": "pipe_break", "detail": repr(exc)})

        if new_bars:
            state["last_bar_time"] = _iso_naive(new_bars[-1][0])
        state["plan"] = _serialize_plan(plan)
        state["pending"] = [asdict(o) for o in pstate.pending]
        state["position"] = _serialize_position(pstate.position)
        state["attempts"] = pstate.attempts

    if pipe_break:
        was_first = state.get("pipe_breaks", 0) == 0
        state["pipe_breaks"] = state.get("pipe_breaks", 0) + 1
        if was_first:
            _raise_pipe_break_flag(flag_path, detail=pipe_break_detail,
                                   pipe_breaks=state["pipe_breaks"], now_iso=now.isoformat())

    save_state(state_path, state)

    kill_check = kill_criteria.evaluate(broker.read_ledger(), account_size=account_size,
                                        pipe_breaks=state["pipe_breaks"])
    return {"day": day, "gated_out": state["gated_out"], "gated_reasons": state["gated_reasons"],
           "events": events, "kill_check": kill_check}


if __name__ == "__main__":
    from body.broker import MT5Broker
    real = MT5Broker()
    pb = PaperBroker(real, ledger_path=LEDGER_PATH)
    from data_provider.registry import get_provider
    print(paper_run_once(provider=get_provider("metals"), broker=pb))
