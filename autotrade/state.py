"""Daily-count + kill-switch STATE sourcing — the only impure autotrade bit besides net.

Pure DECISIONS live in guards.py (limits + state injected). This module only assembles
the `state` dict guards read: today's spend/count (reset at Asia/Bangkok midnight) and the
kill-switch flag. Asia/Bangkok = UTC+7 with no DST ever, so a fixed offset needs no tzdata.

W3 = dry-run: nothing executes yet, so there is no writer here — the day's count is seeded
by W4's order-execution path (which records fills and persists this dict). load_daily +
kill_switch_active are the read side, ready for guards to consume now.
"""
import json
from datetime import datetime, timedelta, timezone

BANGKOK = timezone(timedelta(hours=7))   # Thailand is UTC+7, no daylight saving


def bangkok_today(now=None):
    """ISO date (YYYY-MM-DD) in Asia/Bangkok — the day the cap/count reset against."""
    now = now or datetime.now(timezone.utc)
    return now.astimezone(BANGKOK).date().isoformat()


def load_daily(path, *, now=None):
    """Today's {date, spent_today, trades_today}. A stored entry from a past Bangkok day
    (or a missing/corrupt file) resets to zero — fail-safe: never carry yesterday's headroom."""
    today = bangkok_today(now)
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored.get("date") == today:
            return stored
    except (FileNotFoundError, ValueError, OSError):
        pass
    return {"date": today, "spent_today": 0, "trades_today": 0}


def kill_switch_active(*, env=None, flag_path=None):
    """True if trading is halted: env AUTOTRADE_KILL=1 OR a sentinel file exists.
    Either knob (out-of-band file, or env) flips it — fail-safe, no restart needed."""
    import os
    env = os.environ if env is None else env
    if str(env.get("AUTOTRADE_KILL", "")).lower() in ("1", "true", "yes"):
        return True
    return bool(flag_path) and flag_path.exists()
