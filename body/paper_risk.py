"""body/paper_risk.py — discipline layer for the Track A paper runner (task-6.md #5, #6).

Wires the standing skills by CALLING their scripts (subprocess — arm's-length, matches
"เรียกสคริปต์" D-04) or importing their library module (trader-memory-core has no CLI
"register" subcommand at all, so registering a thesis is only reachable via Python import —
task-6.md #5 explicitly allows "import หรือ subprocess"). Nothing under .claude/skills/ is
written to; every call here only reads or shells out to the existing scripts.

Spec gap (flagged for Rey/Rex, not silently decided): task-6.md #5 names four skills to wire —
circuit-breaker / position-sizer / trader-memory / audit-card. This module wires the first
three as a BLOCKING gate. It does NOT build or wire an audit card for D, and does NOT call the
pre-trade-discipline-gate aggregator, for two reasons:
  1. No audit_card_D.json exists yet (checked: reports/ has none). Fabricating one here would
     mean inventing a sha256/provenance line for D's cost data — exactly the "เสกเลขเอง" STATUS
     forbids (rule #2). Building a real one is a separate task, not part of Track A's scope.
  2. Even a real, honest one would NO_GO every trade: D's DSR is 0.0174 (reports/fable_backtest.
     json, D-22) versus the audit card's DSR>=0.95 hard rule. That rule is the F5 real-money
     gate; gating PAPER fills on it would make Track A structurally unable to run at all, which
     contradicts D-22's own reframe (paper/forward-test is explicitly NOT how edge gets proven
     here — the math doesn't support it in this time-box). The real-money gate is untouched.
So: circuit-breaker + position-sizer + trader-memory + this module's own 3%/day and cross-
cluster caps are what actually blocks a paper entry. audit-card stays exactly where it already
is — the F5 gate before real money — unchanged by this file.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"

# task-6.md #6 (Rex 2026-07-20): total daily risk cap 3% of account, not 5% — pairs inside one
# cluster correlate 0.69-0.82 (Track B measurement), so 5 "independent" 1%-bets on a dollar-
# strength day are really one bet times five, not five.
DAILY_RISK_CAP_PCT = 3.0
# max concurrent open positions, chosen ACROSS clusters (never 3 inside the same cluster).
MAX_CONCURRENT_POSITIONS = 3
# Track B's cluster map (reports/fx_basket_screen.md §2.5) — XAUUSDc is the one instrument
# Track A trades, so this is a no-op today; it's here ready for a Phase 2 multi-instrument
# expansion (task-6.md #6 says caps must be "เข้ารหัสในโค้ด" even where they can't bind yet).
CLUSTER_OF = {"XAUUSDc": "XAU"}


def _run_script(script, args):
    """sys.executable script args with PYTHONUTF8=1 forced (STATUS gotcha #2: Thai text in
    output paths/reports breaks otherwise). Returns (returncode, stdout, stderr)."""
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run([sys.executable, str(script), *args], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", env=env)
    return proc.returncode, proc.stdout, proc.stderr


def _json_report_path(stdout):
    for line in stdout.splitlines():
        if line.startswith("JSON report: "):
            return line.split("JSON report: ", 1)[1].strip()
    return None


def check_circuit_breaker(*, state_dir, account_size, output_dir, as_of=None):
    """drawdown-circuit-breaker (reads trader-memory-core theses under state_dir for realized
    P&L — this is how a paper trade's outcome feeds back into tomorrow's gate, once
    trader-memory-core close()s the thesis below). Fail-closed: any script/parse failure ->
    HALTED, never a silent TRADING_ALLOWED."""
    script = SKILLS / "drawdown-circuit-breaker" / "scripts" / "check_circuit_breaker.py"
    args = ["--state-dir", str(state_dir), "--account-size", str(account_size),
            "--output-dir", str(output_dir), "--json-only"]
    if as_of:
        args += ["--as-of", as_of]
    code, out, err = _run_script(script, args)
    path = _json_report_path(out)
    if code != 0 or not path or not Path(path).exists():
        return {"recommendation": "HALTED", "data_quality": "SCRIPT_FAILED",
                "rationale": f"circuit-breaker script failed (rc={code}): {err or out}"}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def size_position(*, account_size, entry, stop, risk_pct, output_dir):
    """position-sizer, fixed-fractional mode. Its "shares" == oz here (config/exness_cent.yml:
    contract_size_oz_per_lot=1 for XAUUSDc) — that unit mapping is how a stock-shaped skill
    fits gold lots without touching the skill; it does not fit every account/contract spec and
    would need re-deriving if the venue ever changes."""
    script = SKILLS / "position-sizer" / "scripts" / "position_sizer.py"
    args = ["--account-size", str(account_size), "--entry", str(entry), "--stop", str(stop),
            "--risk-pct", str(risk_pct), "--output-dir", str(output_dir)]
    code, out, err = _run_script(script, args)
    path = _json_report_path(out)
    if code != 0 or not path or not Path(path).exists():
        raise RuntimeError(f"position-sizer script failed (rc={code}): {err or out}")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def committed_risk_today(open_positions):
    """Sum of risk_dollars across currently-open paper positions (today's book) — the number
    the 3%/day cap compares a new trade's risk against before allowing it."""
    return sum(p.get("risk_dollars") or 0.0 for p in open_positions)


def daily_cap_dollars(account_size):
    return round(account_size * DAILY_RISK_CAP_PCT / 100, 2)


def can_open_new_position(*, symbol, new_risk_dollars, open_positions, account_size):
    """Gate a new entry against BOTH task-6.md #6 caps. Returns (ok, reasons) — reasons is
    always a list (possibly empty) so a caller can log why, not just a bool."""
    reasons = []
    if len(open_positions) >= MAX_CONCURRENT_POSITIONS:
        reasons.append(
            f"max_concurrent: {len(open_positions)} open >= cap {MAX_CONCURRENT_POSITIONS}")
    else:
        cluster = CLUSTER_OF.get(symbol, symbol)   # unknown symbol -> its own cluster (fail-safe)
        same_cluster = [p for p in open_positions if CLUSTER_OF.get(p["symbol"], p["symbol"]) == cluster]
        # ~3 concurrent chosen ACROSS clusters (task-6.md #6): a same-cluster position doesn't
        # free up a cluster-diversity slot the way an other-cluster one does.
        if same_cluster:
            reasons.append(f"same_cluster_open: {symbol} shares cluster {cluster!r} with an open position")

    cap = daily_cap_dollars(account_size)
    committed = committed_risk_today(open_positions)
    if committed + new_risk_dollars > cap:
        reasons.append(
            f"daily_risk_cap: committed {committed:.2f} + new {new_risk_dollars:.2f} "
            f"> {DAILY_RISK_CAP_PCT}% cap {cap:.2f}")
    return not reasons, reasons


def _load_thesis_store():
    module_path = SKILLS / "trader-memory-core" / "scripts" / "thesis_store.py"
    spec = importlib.util.spec_from_file_location("thesis_store_for_paper_runner", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def register_signal_thesis(state_dir, *, ticker, entry, sl, target, side, size_report_path,
                           attempt=1, trading_day=None):
    """Register the paper signal as a trader-memory-core thesis (import — no CLI "register"
    subcommand exists) so tomorrow's circuit-breaker read of state_dir picks up this trade's
    eventual realized P&L automatically once it's closed.

    `attempt` must be distinct across same-day re-arms (D's max_attempts=2): register()'s
    idempotency key is a fingerprint of ticker+type+statement+source_date, so two attempts with
    an identical statement on the same day would collide and register() would hand back attempt
    #1's now-CLOSED thesis_id instead of a fresh one — embedding attempt in the statement is
    what keeps the fingerprint (and thesis_id) distinct per attempt.

    `trading_day` ("YYYY-MM-DD", the runner's `state["day"]" — NOT wall-clock "today") is
    threaded into thesis_data["_source_date"], which _compute_origin_fingerprint() already
    includes but this call never populated (D-40 root cause): two DIFFERENT trading days
    calling with the same attempt=1 produced the identical fingerprint (ticker+type+statement+
    "") and register() handed back the previous day's now-CLOSED thesis_id instead of a fresh
    one — store.transition() then raises "Cannot transition from terminal status CLOSED" on the
    fill that follows. Optional (default None): body/paper_manual.py's real-time manual-entry
    flow doesn't pass it and keeps relying on thesis_store's own wall-clock default, which is
    correct there (a manual order's trading day is always "right now").

    Spec gap: thesis_type is a fixed 5-value stock enum (dividend_income/growth_momentum/
    mean_reversion/earnings_drift/pivot_breakout) — none of them is "FX ORB-straddle". We use
    "pivot_breakout" (closest: entry fires on a range breakout) and require_discipline=False,
    since D is deliberately indicator-free (strategy_d.py: "NO bias/indicator by design") and
    has no boss6 evidence_6 to attach — forcing that block would be filled with na_reason
    placeholders, not real evidence. Flag if Rey/Rex want this reclassified.
    """
    store = _load_thesis_store()
    thesis_data = {
        "ticker": ticker,
        "thesis_type": "pivot_breakout",
        "thesis_statement": (f"D ORB-straddle {side} breakout on {ticker} Asian box "
                             f"(Track A paper, attempt {attempt})"),
        "entry": {"target_price": entry},
        "exit": {"stop_loss": sl, "take_profit": target},
        "origin": {"skill": "body.paper_runner", "output_file": str(size_report_path)},
    }
    if trading_day:
        thesis_data["_source_date"] = trading_day
    return store.register(Path(state_dir), thesis_data, require_discipline=False)


def open_thesis_position(state_dir, thesis_id, *, entry_price, entry_date, size_report_path):
    store = _load_thesis_store()
    store.transition(Path(state_dir), thesis_id, "ENTRY_READY", reason="paper fill armed")
    store.attach_position(Path(state_dir), thesis_id, str(size_report_path))
    return store.open_position(Path(state_dir), thesis_id, entry_price, entry_date,
                               reason="paper fill")


# paper_engine.py exit reasons (engine.py's _manage/_close_leg) -> thesis_store's fixed
# exit_reason enum (stop_hit/target_hit/time_stop/invalidated/manual). "partial" (the +1R
# half-close) isn't a full close in engine terms and never reaches close_thesis_position.
_EXIT_REASON_MAP = {"sl": "stop_hit", "sl_entry_bar": "stop_hit", "session_close": "time_stop"}


def close_thesis_position(state_dir, thesis_id, *, engine_exit_reason, exit_price, exit_date):
    store = _load_thesis_store()
    exit_reason = _EXIT_REASON_MAP.get(engine_exit_reason, "manual")
    return store.close(Path(state_dir), thesis_id, exit_reason, exit_price, exit_date)


def invalidate_unfilled_thesis(state_dir, thesis_id, *, reason="cancel_after: box never triggered"):
    """A registered thesis whose stop orders reached cancel_after with no fill (a normal D
    outcome, not an error) — terminate it INVALIDATED instead of leaving an orphan IDEA record
    that circuit-breaker/query would carry forever."""
    store = _load_thesis_store()
    return store.terminate(Path(state_dir), thesis_id, "INVALIDATED", reason)
