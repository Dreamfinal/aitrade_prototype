"""W3 daily-count + kill-switch STATE sourcing — the only impure autotrade bit (disk+clock).

Pure DECISIONS stay in guards.py; this module just assembles the `state` dict guards read.
Daily count resets at Asia/Bangkok midnight (UTC+7, no DST). W3 = dry-run: nothing executes
yet, so tests seed the JSON directly to prove rollover. Red until autotrade/state.py lands.
"""
from datetime import datetime, timezone

import json

from autotrade import state                                    # <- red until the module lands


# ── Asia/Bangkok = UTC+7 (no DST): late-UTC rolls into the next Bangkok day ───
def test_bangkok_today_rolls_at_utc_plus_7():
    near_midnight = datetime(2026, 6, 24, 17, 30, tzinfo=timezone.utc)  # 00:30 Bangkok next day
    assert state.bangkok_today(near_midnight) == "2026-06-25"
    midday = datetime(2026, 6, 24, 5, 0, tzinfo=timezone.utc)           # 12:00 Bangkok same day
    assert state.bangkok_today(midday) == "2026-06-24"


# ── load resets count/spend when the stored Bangkok day is stale ─────────────
def test_load_resets_on_new_bangkok_day(tmp_path):
    p = tmp_path / "daily.json"
    p.write_text(json.dumps({"date": "2026-06-23", "spent_today": 1200.0, "trades_today": 3}))
    now = datetime(2026, 6, 24, 5, 0, tzinfo=timezone.utc)              # Bangkok 2026-06-24
    st = state.load_daily(p, now=now)
    assert st["date"] == "2026-06-24"
    assert st["spent_today"] == 0 and st["trades_today"] == 0


def test_load_keeps_same_bangkok_day(tmp_path):
    p = tmp_path / "daily.json"
    p.write_text(json.dumps({"date": "2026-06-24", "spent_today": 800.0, "trades_today": 2}))
    now = datetime(2026, 6, 24, 5, 0, tzinfo=timezone.utc)
    st = state.load_daily(p, now=now)
    assert st["spent_today"] == 800.0 and st["trades_today"] == 2


def test_load_missing_file_is_fresh_today(tmp_path):
    now = datetime(2026, 6, 24, 5, 0, tzinfo=timezone.utc)
    st = state.load_daily(tmp_path / "nope.json", now=now)
    assert st == {"date": "2026-06-24", "spent_today": 0, "trades_today": 0}


# ── kill-switch: env flag OR a sentinel file flips trading off (fail-safe) ────
def test_kill_switch_env_flag():
    assert state.kill_switch_active(env={"AUTOTRADE_KILL": "1"}) is True
    assert state.kill_switch_active(env={}) is False


def test_kill_switch_sentinel_file(tmp_path):
    flag = tmp_path / "AUTOTRADE_KILL"
    assert state.kill_switch_active(env={}, flag_path=flag) is False
    flag.write_text("halt")
    assert state.kill_switch_active(env={}, flag_path=flag) is True
