"""body/kill_criteria.py — Track A kill criteria (task-6.md #8), Rex-approved numbers (D-27,
2026-07-22) — live paper runs off these. Pure function over the paper ledger — no side effects
— so the runner and any report generator share one source of truth instead of re-deriving the
numbers by hand (STATUS rule #2: never re-type a number by hand).

All four thresholds trace to a real measurement or an explicit Rex decision:
  - SPREAD_P99_USD $0.26 / SPREAD_MODEL_USD $0.24 — D-18, 238k real MT5 ticks, NY window
  - MAX_DRAWDOWN_PCT 22.9%, MAX_LOSING_STREAK 9 — reports/fable_backtest.json (D-22)
  - MAX_PIPE_BREAKS 3 — task-6.md #8's own number (operational, not a backtest stat)
  - SPREAD_PERSISTENCE_N = 2 (D-27) — draft proposed 3, Rex cut it to 2: D fires 0-2 fills/week,
    so waiting for 3 would take 2-3 weeks to ever trip; D-18's spread sat dead flat, so 2
    consecutive fills over p99 is already ~0.01% likely by chance, not a false-alarm risk.

A kill trigger here is the system working as designed (task-6.md #8: "kill trigger ไม่ใช่ความ
ล้มเหลว — คือระบบทำงานถูก"). evaluate() only reports STOP; it has no side effects and halts
nothing by itself — body/paper_runner.py decides what a STOP does.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone

SPREAD_MODEL_USD = 0.24
SPREAD_P99_USD = 0.26            # D-18
SPREAD_PERSISTENCE_N = 2         # D-27 (Rex approved 2026-07-22, was draft 3)
MAX_DRAWDOWN_PCT = 22.9          # backtest maxDD (D-22)
MAX_LOSING_STREAK = 9            # backtest longest losing streak (D-22)
MAX_PIPE_BREAKS = 3              # task-6.md #8

# Track R (task-9.md #C, Rex-set 2026-07-22) — items 2/3 of the D-27 set above are backtest
# numbers that don't apply to Rex's discretionary judgment (no backtest to trace them to).
# Items 1 (spread) and 4 (pipe breaks) are unchanged and reused as-is.
TRACK_R_DRAWDOWN_PCT = 15.0       # halts the WHOLE track pending a conversation with Rex —
                                  # more conservative than 22.9% precisely because there's no
                                  # backtest behind it
TRACK_R_DAILY_LOSS_LIMIT = 2      # 2 losing trades in one day -> that day is closed (distinct
                                  # from Track A's all-time 9-trade losing-streak)


@dataclass
class KillCheck:
    status: str                  # "OK" | "STOP"
    reasons: list = field(default_factory=list)


def _drawdown_pct(realized_pnls, account_size):
    """Peak-to-trough drawdown over the cumulative realized-P&L curve, as % of account_size —
    same definition the backtest's maxDD (22.9%) uses, so the two numbers are comparable."""
    equity = peak = account_size
    max_dd = 0.0
    for pnl in realized_pnls:
        equity += pnl
        peak = max(peak, equity)
        if peak > 0:
            max_dd = max(max_dd, (peak - equity) / peak * 100)
    return max_dd


def _longest_losing_streak(realized_pnls):
    streak = longest = 0
    for pnl in realized_pnls:
        streak = streak + 1 if pnl < 0 else 0
        longest = max(longest, streak)
    return longest


def evaluate(ledger_rows, *, account_size, pipe_breaks=0):
    """ledger_rows: body.paper_broker.PaperBroker.read_ledger() output (oldest first).
    Returns a KillCheck — STOP on ANY breach, and reasons lists every breach found (fail-loud,
    not just the first one)."""
    reasons = []

    observed = [r["observed_spread_usd"] for r in ledger_rows if r.get("observed_spread_usd") is not None]
    recent = observed[-SPREAD_PERSISTENCE_N:]
    if len(recent) >= SPREAD_PERSISTENCE_N and all(s > SPREAD_P99_USD for s in recent):
        reasons.append(
            f"observed spread > p99 (${SPREAD_P99_USD}) on the last {SPREAD_PERSISTENCE_N} "
            f"fills ({recent}) — cost model (${SPREAD_MODEL_USD}) is wrong")

    realized = [r["pnl_dollars"] for r in ledger_rows
               if r.get("event") == "exit" and r.get("pnl_dollars") is not None]
    dd = _drawdown_pct(realized, account_size)
    if dd > MAX_DRAWDOWN_PCT:
        reasons.append(f"drawdown {dd:.1f}% > backtest maxDD {MAX_DRAWDOWN_PCT}%")

    streak = _longest_losing_streak(realized)
    if streak > MAX_LOSING_STREAK:
        reasons.append(f"losing streak {streak} > backtest max {MAX_LOSING_STREAK}")

    if pipe_breaks >= MAX_PIPE_BREAKS:
        reasons.append(f"pipe broke {pipe_breaks} times >= {MAX_PIPE_BREAKS}")

    return KillCheck(status="STOP" if reasons else "OK", reasons=reasons)


def _losses_today(ledger_rows, today):
    return sum(1 for r in ledger_rows if r.get("event") == "exit"
              and (r.get("pnl_dollars") or 0) < 0 and str(r.get("ts", ""))[:10] == today)


def evaluate_track_r(ledger_rows, *, account_size, pipe_breaks=0, today=None):
    """Track R (task-9.md) kill criteria — same ledger shape as evaluate(). Reuses items 1
    (spread persistence) and 4 (pipe breaks) verbatim from the D-27 set; replaces items 2/3
    (backtest-derived drawdown/streak) with Rex's own conservative numbers since Track R has
    no backtest to trace a threshold to (task-9.md #C)."""
    reasons = []

    observed = [r["observed_spread_usd"] for r in ledger_rows if r.get("observed_spread_usd") is not None]
    recent = observed[-SPREAD_PERSISTENCE_N:]
    if len(recent) >= SPREAD_PERSISTENCE_N and all(s > SPREAD_P99_USD for s in recent):
        reasons.append(
            f"observed spread > p99 (${SPREAD_P99_USD}) on the last {SPREAD_PERSISTENCE_N} "
            f"fills ({recent}) — cost model (${SPREAD_MODEL_USD}) is wrong")

    realized = [r["pnl_dollars"] for r in ledger_rows
               if r.get("event") == "exit" and r.get("pnl_dollars") is not None]
    dd = _drawdown_pct(realized, account_size)
    if dd > TRACK_R_DRAWDOWN_PCT:
        reasons.append(f"drawdown {dd:.1f}% > Track R halt {TRACK_R_DRAWDOWN_PCT}% — stop, discuss with Rex")

    today = today or datetime.now(timezone.utc).date().isoformat()
    losses_today = _losses_today(ledger_rows, today)
    if losses_today >= TRACK_R_DAILY_LOSS_LIMIT:
        reasons.append(
            f"daily stop: {losses_today} losing trade(s) today >= {TRACK_R_DAILY_LOSS_LIMIT} — day closed")

    if pipe_breaks >= MAX_PIPE_BREAKS:
        reasons.append(f"pipe broke {pipe_breaks} times >= {MAX_PIPE_BREAKS}")

    return KillCheck(status="STOP" if reasons else "OK", reasons=reasons)
