"""body/paper_manual.py — Track R (task-9.md) manual paper CLI for Rex's interactive session.

Tests thesis D-01 (Rex-as-decision-maker, not a formula) on paper. Rex reads price himself and
issues `submit` with his own side/sl/tp + a written thesis file — this module's job is only to
run every Rex order through the SAME discipline gate Track A uses (sizer + circuit-breaker +
3%/day + concurrent cap, via body.paper_risk — imported, not copied) and log it, never to decide
anything for him.

Namespace: all Track R state lives under state/paper_rex/ (ledger under output/, reports under
reports/paper_rex/) — kept fully separate from state/paper/ (Track A). Sharing a directory would
let one track's realized P&L leak into the other's circuit-breaker drawdown math (same reasoning
as body/paper_runner.py's own module docstring).

task-9.1 (Rex review 2026-07-23): exits are BAR-replayed (M1, falling back to M5 on a >24h gap),
not tick-based — Rex only checks the market ~once/day, so a same-day touch-and-bounce past the
SL/TP would otherwise go unrecorded and systematically hide losses. `status` and `close` both
run the same bar-replay helper before doing anything else.

Spec gap (flagged, not silently decided — task-9.md doesn't say): task-9.md says fills should
go "ผ่าน paper_engine เดิม". body/paper_engine.py's on_bar()/PaperState state machine is wired
specifically to D's box strategy — a 1R take-profit is HARDCODED into how it builds a position
(`target=sig + od.side*risk`), plus a +1R-partial/breakeven/trail sequence D wants but a Rex
manual bracket does not opt into. Forcing --tp through that machinery would silently replace
Rex's own target with D's 1R rule — a correctness bug, not scope creep. Instead this module
reuses backtest.fable.engine's realized-R accounting formula directly (same math paper_engine.py
itself is built on: R = side * (exit - entry) / risk) against Rex's own sl/tp, and skips the
box/OCO/partial/trail parts that don't apply to a discretionary single order. Flag for Rey/Rex
if this should be reconsidered.

NO REAL MONEY (D-03): only ever talks to body.paper_broker.PaperBroker (read-only real feed +
local ledger) — same guarantee as Track A. `PYTHONUTF8=1` must be set in the calling shell
(paper_risk._run_script already sets it for the skill subprocess calls this module makes).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from datetime import datetime, timezone

import pandas as pd

from body import kill_criteria, paper_risk
from body.paper_broker import PaperBroker
from body.paper_runner import _account_size_usd, _iso_utc, _new_bars, _round_lot

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "state" / "paper_rex"                    # isolated — see module docstring
STATE_PATH = STATE_DIR / "runner_state.json"
THESIS_DIR = STATE_DIR / "theses"
JOURNAL_DIR = STATE_DIR / "journal"
LEDGER_PATH = ROOT / "output" / "paper_rex_trades.jsonl"
REPORTS_DIR = ROOT / "reports" / "paper_rex"

DEFAULT_SYMBOL = "XAUUSDc"
_SIDE_MAP = {"buy": 1, "long": 1, "sell": -1, "short": -1}

# task-9.1 item 2: CLI's own words (thesis_invalidated/manual) mapped to trader-memory-core's
# fixed exit_reason enum (stop_hit/target_hit/time_stop/invalidated/manual) — thesis_store.close()
# hard-validates against that enum, so the ledger keeps the CLI's own word (readable) while the
# thesis store gets the enum value it requires.
_CLOSE_REASON_TO_STORE_REASON = {"thesis_invalidated": "invalidated"}


def _normalize_side(side):
    v = _SIDE_MAP.get(str(side).lower())
    if v is None:
        raise ValueError(f"unknown side {side!r} — expected buy/long/sell/short")
    return v


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _naive_utc(value):
    """Strip tz to a naive UTC pd.Timestamp — bar times off the MT5 feed are naive-UTC by
    convention (same reasoning as body/paper_runner.py's _iso_naive: a tz-aware round trip is
    not comparable against a fresh naive bar.time), while every timestamp paper_manual itself
    hands out (_now_iso, ledger ts) is tz-aware. This is the one seam between the two."""
    ts = pd.Timestamp(value)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    return ts


def _load_state(state_path):
    path = pathlib.Path(state_path)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"open_positions": []}


def _save_state(state_path, state):
    path = pathlib.Path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, default=str), encoding="utf-8")


def _sizing_report_path(reports_dir):
    return pathlib.Path(reports_dir) / "paper_rex_last_sizing.json"


def _validate_thesis_file(thesis_file):
    """None on OK, else an error string — task-9.md #2: "ปฏิเสธถ้าไม่มี thesis file"."""
    if not thesis_file:
        return "thesis file required (--thesis-file)"
    path = pathlib.Path(thesis_file)
    if not path.exists() or not path.is_file():
        return f"thesis file not found: {thesis_file}"
    if not path.read_text(encoding="utf-8").strip():
        return f"thesis file is empty: {thesis_file}"
    return None


def _close_thesis(thesis_dir, thesis_id, *, exit_reason, exit_price, exit_date):
    """Close directly via thesis_store (same store paper_risk.close_thesis_position uses) so we
    can pass Track R's own exit_reason (stop_hit/target_hit) instead of Track A's engine-reason
    mapping table, which has no entry for a target hit."""
    store = paper_risk._load_thesis_store()
    return store.close(pathlib.Path(thesis_dir), thesis_id, exit_reason, exit_price, exit_date)


def cmd_plan(broker, symbol=DEFAULT_SYMBOL):
    """Read-only: current bid/ask/spread. No gate, no state — task-9.md #2 `plan`."""
    tick = broker.tick(symbol)
    if not tick:
        return {"symbol": symbol, "error": "no live tick"}
    return {"symbol": symbol, "bid": tick["bid"], "ask": tick["ask"],
           "observed_spread_usd": broker.observed_spread(symbol)}


def submit_order(*, symbol, side, sl, tp, thesis_file, broker, account_size, risk_pct=1.0,
                 state_path=None, thesis_dir=None, reports_dir=None, now_iso=None,
                 check_circuit_breaker_fn=paper_risk.check_circuit_breaker,
                 size_position_fn=paper_risk.size_position,
                 can_open_fn=paper_risk.can_open_new_position,
                 register_thesis_fn=paper_risk.register_signal_thesis,
                 open_thesis_fn=paper_risk.open_thesis_position,
                 kill_evaluate_fn=kill_criteria.evaluate_track_r):
    """One manual order -> paper_risk gate (circuit-breaker, sizer, 3%/day + concurrent cap,
    same functions Track A calls) -> ledger + trader-memory-core thesis. Rejects (no order
    placed, no state written) on: bad thesis file, kill-criteria STOP (incl. daily-stop), or any
    gate failure. Returns {"ok": bool, ...}."""
    state_path = state_path or STATE_PATH
    thesis_dir = pathlib.Path(thesis_dir or THESIS_DIR)
    reports_dir = pathlib.Path(reports_dir or REPORTS_DIR)
    now_iso = now_iso or _now_iso()
    today = now_iso[:10]

    err = _validate_thesis_file(thesis_file)
    if err:
        return {"ok": False, "error": err}

    try:
        side_int = _normalize_side(side)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    state = _load_state(state_path)

    kill_check = kill_evaluate_fn(broker.read_ledger(), account_size=account_size,
                                  pipe_breaks=0, today=today)
    if kill_check.status == "STOP":
        return {"ok": False, "error": "kill-criteria STOP: " + "; ".join(kill_check.reasons)}

    tick = broker.tick(symbol)
    if not tick:
        return {"ok": False, "error": "no live tick"}
    entry_net = tick["ask"] if side_int > 0 else tick["bid"]     # real bid/ask -> real spread
    risk_per_share = abs(entry_net - sl)
    if risk_per_share <= 0:
        return {"ok": False, "error": "degenerate stop distance (sl == current price)"}

    cb = check_circuit_breaker_fn(state_dir=thesis_dir, account_size=account_size,
                                  output_dir=reports_dir, as_of=now_iso)
    if cb.get("recommendation") != "TRADING_ALLOWED":
        return {"ok": False,
               "error": f"circuit_breaker: {cb.get('recommendation')} — {cb.get('rationale', '')}"}

    # position-sizer is a long-only stock skill (stop_price must be < entry_price) — for a short,
    # feed it a synthetic "long-shaped" stop at the same risk distance (same trick paper_runner.py
    # uses: it always sizes off D's long leg, never the short leg, because only the risk
    # MAGNITUDE matters to this calculation, not the direction).
    sizing_stop = entry_net - risk_per_share
    sizing = size_position_fn(account_size=account_size, entry=entry_net, stop=sizing_stop,
                              risk_pct=risk_pct, output_dir=reports_dir)
    calc = (sizing.get("calculations") or {}).get("fixed_fractional") or {}
    dollar_risk = calc.get("dollar_risk") or 0.0
    rps = calc.get("risk_per_share") or 0.0
    if rps <= 0:
        return {"ok": False, "error": "position-sizer: degenerate stop distance (risk_per_share <= 0)"}

    info = broker.symbol_info(symbol)
    lot = _round_lot(dollar_risk / rps, info)
    min_lot = (info or {}).get("volume_min", 0.01)
    if lot < min_lot:
        return {"ok": False,
               "error": f"sized lot {lot} below broker minimum {min_lot} "
                       f"(today's risk budget ${dollar_risk:.2f} too small for this stop distance)"}
    risk_dollars = round(lot * rps, 4)

    ok, reasons = can_open_fn(symbol=symbol, new_risk_dollars=risk_dollars,
                              open_positions=state["open_positions"], account_size=account_size)
    if not ok:
        return {"ok": False, "error": "; ".join(reasons)}

    sizing = dict(sizing)
    sizing["final_recommended_shares"] = lot
    sizing["final_risk_dollars"] = risk_dollars
    size_report_path = _sizing_report_path(reports_dir)
    size_report_path.parent.mkdir(parents=True, exist_ok=True)
    size_report_path.write_text(json.dumps(sizing, indent=2), encoding="utf-8")

    thesis_id = register_thesis_fn(thesis_dir, ticker=symbol, entry=entry_net, sl=sl, target=tp,
                                   side="long" if side_int > 0 else "short",
                                   size_report_path=size_report_path, attempt=1)
    open_thesis_fn(thesis_dir, thesis_id, entry_price=entry_net, entry_date=now_iso,
                   size_report_path=size_report_path)

    observed = broker.observed_spread(symbol)
    broker.record(symbol, "fill", side=side_int, entry=entry_net, sl=sl, target=tp,
                 risk_dollars=risk_dollars, observed_spread_usd=observed,
                 model_spread_usd=kill_criteria.SPREAD_MODEL_USD,
                 reason=f"manual entry (thesis: {thesis_file})", ts=now_iso)

    state["open_positions"].append({
        "symbol": symbol, "side": side_int, "entry": entry_net, "sl": sl, "tp": tp,
        "risk_dollars": risk_dollars, "thesis_id": thesis_id, "thesis_file": str(thesis_file),
        "open_time": now_iso,
    })
    _save_state(state_path, state)

    return {"ok": True, "thesis_id": thesis_id, "symbol": symbol, "entry": entry_net,
           "lot": lot, "risk_dollars": risk_dollars}


def _fetch_replay_bars(provider, symbol, since_iso, now):
    """M1 bar history since `since_iso` (task-9.1 item 1) — same feed path as
    body.paper_runner._new_bars. Exness M1 retention may not reach back past ~24h; verify
    coverage (does the earliest bar we got actually reach back to `since`?) and fall back to M5
    when it doesn't. Returns (bars, fell_back_to_m5)."""
    since_ts = _naive_utc(since_iso)
    now_ts = _naive_utc(now)
    gap_hours = max((now_ts - since_ts).total_seconds() / 3600, 0)
    count = min(max(int(gap_hours * 60) + 30, 200), 5000)
    bars = _new_bars(provider, symbol, since_ts.isoformat(), resolution="1", count=count)
    fell_back = False
    if gap_hours > 24 and (not bars or bars[0][0] > since_ts + pd.Timedelta(minutes=5)):
        m5_count = min(max(int(gap_hours * 12) + 30, 200), 5000)
        bars = _new_bars(provider, symbol, since_ts.isoformat(), resolution="5", count=m5_count)
        fell_back = True
    return bars, fell_back


def _bar_breach(pos, bars):
    """First SL/TP breach across `bars` (ascending time), by bar high/low — not the current tick
    (task-9.1 item 1: a touch-and-bounce between checks must not go unrecorded). A bar that
    breaches both in the same candle counts SL first (conservative — matches the convention
    backtest.fable.engine uses for the same intrabar-pessimism reason). Returns
    (exit_reason, exit_price, bar_time) or None."""
    sl, tp, side = pos["sl"], pos["tp"], pos["side"]
    for time_, o, h, l, c in bars:
        hit_sl = (l <= sl) if side > 0 else (h >= sl)
        hit_tp = (h >= tp) if side > 0 else (l <= tp)
        if hit_sl:
            return "stop_hit", sl, time_
        if hit_tp:
            return "target_hit", tp, time_
    return None


def _record_exit(pos, broker, *, exit_price, exit_reason, ts, thesis_dir, store_exit_reason=None):
    """Shared by `status`'s bar-replay auto-close and `close`'s bar-replay/manual close (task-9.1
    item 2: "reuse the exit helper from item 1, don't copy it")."""
    risk = abs(pos["entry"] - pos["sl"])
    realized_R = pos["side"] * (exit_price - pos["entry"]) / risk
    pnl_dollars = round(realized_R * pos["risk_dollars"], 4)
    observed = broker.observed_spread(pos["symbol"])
    broker.record(pos["symbol"], "exit", side=pos["side"], exit_price=exit_price,
                 realized_R=round(realized_R, 6), observed_spread_usd=observed,
                 model_spread_usd=kill_criteria.SPREAD_MODEL_USD,
                 risk_dollars=pos["risk_dollars"], pnl_dollars=pnl_dollars,
                 reason=exit_reason, ts=ts)
    _close_thesis(thesis_dir, pos["thesis_id"], exit_reason=store_exit_reason or exit_reason,
                 exit_price=exit_price, exit_date=ts)
    return {**pos, "exit_price": exit_price, "pnl_dollars": pnl_dollars, "reason": exit_reason,
           "exit_date": ts}


def _postmortem_overdue(closed_positions, now):
    """task-9.1 item 4: thesis closed >24h ago whose journal (the same --thesis-file the entry
    was submitted with) hasn't been touched since close. mtime check only — never parses the
    file content (ponytail: that's Rex's postmortem to write, not ours to grade)."""
    overdue = []
    for cp in closed_positions:
        exit_date, thesis_file = cp.get("exit_date"), cp.get("thesis_file")
        if not exit_date or not thesis_file:
            continue
        exit_ts = pd.Timestamp(exit_date)
        if now - exit_ts <= pd.Timedelta(hours=24):
            continue
        path = pathlib.Path(thesis_file)
        mtime = path.stat().st_mtime if path.exists() else None
        if mtime is None or mtime < exit_ts.timestamp():
            overdue.append({"thesis_id": cp.get("thesis_id"), "exit_date": exit_date,
                           "journal_path": str(path)})
    return overdue


def check_status(*, symbol, broker, provider, account_size, state_path=None, thesis_dir=None,
                 reports_dir=None, now_iso=None, kill_evaluate_fn=kill_criteria.evaluate_track_r):
    """task-9.1 item 1: manages every open position against BAR history (M1, falling back to M5
    on a >24h gap Exness M1 retention can't cover) since each position's open_time/last-check —
    not the current tick, so a touch-and-bounce between checks still closes the position, at the
    SL/TP level, with ts = the breaching bar's time (daily-stop must count against the day the
    loss actually happened). Then reports ledger + open positions + kill-criteria +
    postmortem_overdue (item 4) + feed_errors (item 4)."""
    state_path = state_path or STATE_PATH
    thesis_dir = pathlib.Path(thesis_dir or THESIS_DIR)
    reports_dir = pathlib.Path(reports_dir or REPORTS_DIR)
    now_iso = now_iso or _now_iso()
    now = pd.Timestamp(now_iso)

    state = _load_state(state_path)
    still_open, closed_now, fallback_flags, feed_errors = [], [], [], []
    for pos in state["open_positions"]:
        if not broker.tick(pos["symbol"]):
            feed_errors.append(pos["symbol"])

        since_iso = pos.get("last_checked") or pos["open_time"]
        bars, fell_back = _fetch_replay_bars(provider, pos["symbol"], since_iso, now)
        if fell_back:
            fallback_flags.append({"thesis_id": pos["thesis_id"], "symbol": pos["symbol"],
                                   "resolution": "5"})

        hit = _bar_breach(pos, bars)
        if hit is None:
            updated = dict(pos)
            if bars:
                updated["last_checked"] = _iso_utc(bars[-1][0])
            still_open.append(updated)
            continue

        exit_reason, exit_price, bar_time = hit
        closed = _record_exit(pos, broker, exit_price=exit_price, exit_reason=exit_reason,
                              ts=_iso_utc(bar_time), thesis_dir=thesis_dir)
        closed_now.append(closed)

    state["open_positions"] = still_open
    state["closed_positions"] = state.get("closed_positions", []) + closed_now
    _save_state(state_path, state)

    ledger = broker.read_ledger()
    today = now_iso[:10]
    kill_check = kill_evaluate_fn(ledger, account_size=account_size, pipe_breaks=0, today=today)
    return {"symbol": symbol, "ledger_rows": len(ledger), "open_positions": still_open,
           "closed_now": closed_now, "kill_check": kill_check,
           "postmortem_overdue": _postmortem_overdue(state["closed_positions"], now),
           "feed_errors": sorted(set(feed_errors)), "bar_history_fallback": fallback_flags}


def close_position(*, thesis_id, reason, broker, provider, account_size, state_path=None,
                   thesis_dir=None, reports_dir=None, now_iso=None):
    """task-9.1 item 2: `close --thesis-id <id> --reason thesis_invalidated|manual`. Always
    bar-replays the position FIRST (item 1's helper, reused not copied) so a position that
    already hit its SL/TP before this call closes as stop_hit/target_hit, not the requested
    reason. No matching open position -> a clear error, nothing written."""
    state_path = state_path or STATE_PATH
    thesis_dir = pathlib.Path(thesis_dir or THESIS_DIR)
    now_iso = now_iso or _now_iso()
    now = pd.Timestamp(now_iso)

    state = _load_state(state_path)
    pos = next((p for p in state["open_positions"] if p["thesis_id"] == thesis_id), None)
    if pos is None:
        return {"ok": False, "error": f"no open position with thesis_id {thesis_id!r}"}

    since_iso = pos.get("last_checked") or pos["open_time"]
    bars, fell_back = _fetch_replay_bars(provider, pos["symbol"], since_iso, now)
    hit = _bar_breach(pos, bars)
    if hit is not None:
        exit_reason, exit_price, bar_time = hit
        closed = _record_exit(pos, broker, exit_price=exit_price, exit_reason=exit_reason,
                              ts=_iso_utc(bar_time), thesis_dir=thesis_dir)
    else:
        tick = broker.tick(pos["symbol"])
        if not tick:
            return {"ok": False, "error": "no live tick"}
        exit_price = tick["bid"] if pos["side"] > 0 else tick["ask"]
        closed = _record_exit(pos, broker, exit_price=exit_price, exit_reason=reason, ts=now_iso,
                              thesis_dir=thesis_dir,
                              store_exit_reason=_CLOSE_REASON_TO_STORE_REASON.get(reason, reason))

    state["open_positions"] = [p for p in state["open_positions"] if p["thesis_id"] != thesis_id]
    state["closed_positions"] = state.get("closed_positions", []) + [closed]
    _save_state(state_path, state)

    return {"ok": True, "bar_history_fallback": fell_back, **closed}


def _build_argparser():
    p = argparse.ArgumentParser(
        prog="paper_manual",
        description="Track R (task-9.md) manual paper CLI for Rex's interactive session.")
    sub = p.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="read-only current price/spread")
    p_plan.add_argument("--symbol", default=DEFAULT_SYMBOL)

    p_submit = sub.add_parser("submit", help="submit a manual paper order (requires a thesis file)")
    p_submit.add_argument("--symbol", default=DEFAULT_SYMBOL)
    p_submit.add_argument("--side", required=True, choices=["buy", "sell", "long", "short"])
    p_submit.add_argument("--sl", required=True, type=float)
    p_submit.add_argument("--tp", required=True, type=float)
    p_submit.add_argument("--thesis-file", required=True)
    p_submit.add_argument("--risk-pct", type=float, default=1.0)

    p_status = sub.add_parser("status", help="ledger + open positions + kill-criteria")
    p_status.add_argument("--symbol", default=DEFAULT_SYMBOL)

    p_close = sub.add_parser("close", help="close a position by thesis id (bar-replay runs first)")
    p_close.add_argument("--thesis-id", required=True)
    p_close.add_argument("--reason", required=True, choices=["thesis_invalidated", "manual"])

    return p


def _kill_check_json(kc):
    return {"status": kc.status, "reasons": kc.reasons}


def main(argv=None):
    args = _build_argparser().parse_args(argv)

    from body import broker as broker_module
    from data_provider import mt5_provider
    from data_provider.registry import get_provider

    # task-9.1 item 0: MT5Broker never called mt5.initialize() — plan/submit/status returned a
    # misleading "no live tick" even with the terminal open and logged in. Connect HERE (not
    # inside MT5Broker, which would pull the MetaTrader5 import into the path of tests that
    # deliberately inject a fake mt5) so a failed connect is reported for what it is.
    try:
        mt5_provider.ensure_connected()
    except Exception as exc:
        print(json.dumps({"error": f"MT5 terminal not running / not logged in ({exc})"},
                         indent=2, default=str))
        return 1

    broker = PaperBroker(broker_module.MT5Broker(), ledger_path=LEDGER_PATH)
    provider = get_provider("metals")
    account_size = _account_size_usd()

    if args.command == "plan":
        print(json.dumps(cmd_plan(broker, args.symbol), indent=2, default=str))
        return 0

    if args.command == "submit":
        result = submit_order(symbol=args.symbol, side=args.side, sl=args.sl, tp=args.tp,
                              thesis_file=args.thesis_file, broker=broker,
                              account_size=account_size, risk_pct=args.risk_pct)
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("ok") else 1

    if args.command == "status":
        result = check_status(symbol=args.symbol, broker=broker, provider=provider,
                              account_size=account_size)
        result["kill_check"] = _kill_check_json(result["kill_check"])
        print(json.dumps(result, indent=2, default=str))
        return 0

    if args.command == "close":
        result = close_position(thesis_id=args.thesis_id, reason=args.reason, broker=broker,
                                provider=provider, account_size=account_size)
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("ok") else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
