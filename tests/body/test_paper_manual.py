"""body.paper_manual — Track R (task-9.md/task-9.1.md) manual CLI: thesis-file gate, namespace
isolation from Track A, daily-stop, bar-replay exits (not tick), close command, postmortem
overdue / feed-error surfacing, and MT5-connect-before-broker in main()."""
import os

import pandas as pd

from body import kill_criteria, paper_manual, paper_runner
from body.paper_broker import PaperBroker


class FakeRealBroker:
    def __init__(self, tick=None):
        self._tick = tick or {"bid": 2000.00, "ask": 2000.20}

    def tick(self, symbol):
        return self._tick

    def symbol_info(self, symbol):
        return {"point": 0.001, "digits": 3, "volume_min": 0.01, "volume_step": 0.01,
                "volume_max": 100.0}


class FakeProvider:
    """Matches MT5Provider.fetch_ohlcv's shape (bitkub-shaped DataFrame) — paper_manual pulls
    M1/M5 bar history through this same interface (task-9.1 item 1)."""

    def __init__(self, bars=None):
        self._bars = bars or []            # [(iso_time, o, h, l, c), ...]

    def fetch_ohlcv(self, symbol, resolution="1", count=200):
        if not self._bars:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        idx = pd.DatetimeIndex([pd.Timestamp(t) for t, *_ in self._bars])
        return pd.DataFrame(
            {"open": [b[1] for b in self._bars], "high": [b[2] for b in self._bars],
             "low": [b[3] for b in self._bars], "close": [b[4] for b in self._bars],
             "volume": [0] * len(self._bars)}, index=idx)


def _broker(tmp_path, tick=None):
    return PaperBroker(FakeRealBroker(tick), ledger_path=tmp_path / "ledger.jsonl")


def _dirs(tmp_path):
    return dict(state_path=tmp_path / "state.json", thesis_dir=tmp_path / "theses",
               reports_dir=tmp_path / "reports")


def _submit(tmp_path, broker, *, thesis_file, side="buy", sl=1990.0, tp=2020.0,
           now_iso="2026-07-22T10:00:00+00:00", account_size=1000.0, **overrides):
    kwargs = dict(symbol="XAUUSDc", side=side, sl=sl, tp=tp, thesis_file=thesis_file,
                 broker=broker, account_size=account_size, now_iso=now_iso, **_dirs(tmp_path))
    kwargs.update(overrides)
    return paper_manual.submit_order(**kwargs)


def _thesis_file(tmp_path, text="thesis: box broke up, invalidation: close back inside range, confidence: 60%",
                 name="thesis.md"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


# --------------------------------------------------------------------- namespace isolation

def test_track_r_paths_are_isolated_from_track_a():
    assert paper_manual.STATE_DIR != paper_runner.STATE_PATH.parent
    assert "paper_rex" in str(paper_manual.STATE_DIR)
    assert "paper_rex" not in str(paper_runner.STATE_PATH)
    assert paper_manual.LEDGER_PATH != paper_runner.LEDGER_PATH
    assert paper_manual.THESIS_DIR != paper_runner.THESIS_DIR
    assert paper_manual.REPORTS_DIR != paper_runner.REPORTS_DIR


# --------------------------------------------------------------------- plan (read-only)

def test_plan_is_read_only_and_reports_tick(tmp_path):
    broker = _broker(tmp_path)
    result = paper_manual.cmd_plan(broker, "XAUUSDc")
    assert result["bid"] == 2000.00 and result["ask"] == 2000.20
    assert broker.read_ledger() == []                       # no side effects


# --------------------------------------------------------------------- submit: thesis gate

def test_submit_rejects_missing_thesis_file(tmp_path):
    broker = _broker(tmp_path)
    result = _submit(tmp_path, broker, thesis_file=str(tmp_path / "nope.md"))
    assert result["ok"] is False
    assert "thesis file" in result["error"]
    assert broker.read_ledger() == []


def test_submit_rejects_empty_thesis_file(tmp_path):
    broker = _broker(tmp_path)
    empty = tmp_path / "empty.md"
    empty.write_text("   \n", encoding="utf-8")
    result = _submit(tmp_path, broker, thesis_file=str(empty))
    assert result["ok"] is False
    assert "empty" in result["error"]


def test_submit_rejects_missing_thesis_file_arg(tmp_path):
    broker = _broker(tmp_path)
    result = _submit(tmp_path, broker, thesis_file=None)
    assert result["ok"] is False


# --------------------------------------------------------------------- submit: happy path

def test_submit_happy_path_fills_and_registers_thesis(tmp_path):
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    result = _submit(tmp_path, broker, thesis_file=str(thesis))

    assert result["ok"] is True
    assert result["lot"] > 0
    assert result["risk_dollars"] > 0

    ledger = broker.read_ledger()
    assert [r["event"] for r in ledger] == ["fill"]
    assert ledger[0]["entry"] == 2000.20                     # buy fills at ask, real spread
    assert ledger[0]["model_spread_usd"] == kill_criteria.SPREAD_MODEL_USD   # item 3: model, not observed

    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    theses = store.query(_dirs(tmp_path)["thesis_dir"])
    assert len(theses) == 1 and theses[0]["status"] == "ACTIVE"

    state = paper_manual._load_state(_dirs(tmp_path)["state_path"])
    assert len(state["open_positions"]) == 1
    assert state["open_positions"][0]["thesis_id"] == result["thesis_id"]


def test_submit_short_fills_at_bid(tmp_path):
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    result = _submit(tmp_path, broker, thesis_file=str(thesis), side="sell", sl=2020.0, tp=1980.0)
    assert result["ok"] is True
    ledger = broker.read_ledger()
    assert ledger[0]["entry"] == 2000.00                      # sell fills at bid


def test_submit_blocked_by_circuit_breaker(tmp_path):
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    result = _submit(tmp_path, broker, thesis_file=str(thesis),
                     check_circuit_breaker_fn=lambda **k: {"recommendation": "HALTED", "rationale": "test"})
    assert result["ok"] is False
    assert "circuit_breaker" in result["error"]
    assert broker.read_ledger() == []


# --------------------------------------------------------------------- daily-stop (submit gate)

def test_daily_stop_blocks_submit_after_two_losing_trades_today(tmp_path):
    broker = _broker(tmp_path)
    today = "2026-07-22"
    broker.record("XAUUSDc", "exit", pnl_dollars=-1.0, ts=f"{today}T08:00:00+00:00")
    broker.record("XAUUSDc", "exit", pnl_dollars=-1.0, ts=f"{today}T09:00:00+00:00")

    thesis = _thesis_file(tmp_path)
    result = _submit(tmp_path, broker, thesis_file=str(thesis), now_iso=f"{today}T10:00:00+00:00")

    assert result["ok"] is False
    assert "daily stop" in result["error"]
    fills = [r for r in broker.read_ledger() if r["event"] == "fill"]
    assert fills == []                                        # no order placed


def test_daily_stop_does_not_block_a_different_day(tmp_path):
    broker = _broker(tmp_path)
    broker.record("XAUUSDc", "exit", pnl_dollars=-1.0, ts="2026-07-21T08:00:00+00:00")
    broker.record("XAUUSDc", "exit", pnl_dollars=-1.0, ts="2026-07-21T09:00:00+00:00")

    thesis = _thesis_file(tmp_path)
    result = _submit(tmp_path, broker, thesis_file=str(thesis), now_iso="2026-07-22T10:00:00+00:00")
    assert result["ok"] is True


# --------------------------------------------------------------------- status: bar-replay exits (item 1)

def test_status_bar_replay_closes_stop_hit_touch_and_bounce(tmp_path):
    """test 1 — a bar that touches SL then bounces back must still close as stop_hit, at the
    SL level, ts = the breaching bar's time — even though the CURRENT tick never moved."""
    broker = _broker(tmp_path)                              # tick stays in-range the whole time
    thesis = _thesis_file(tmp_path)
    submitted = _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
                        now_iso="2026-07-22T10:00:00+00:00")
    assert submitted["ok"] is True

    provider = FakeProvider(bars=[
        ("2026-07-22T10:05:00", 2000.0, 2001.0, 1985.0, 1998.0),   # low breaches SL, bounces back
    ])
    result = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=provider,
                                       account_size=1000.0, now_iso="2026-07-22T10:10:00+00:00",
                                       **_dirs(tmp_path))

    assert result["open_positions"] == []
    assert len(result["closed_now"]) == 1
    closed = result["closed_now"][0]
    assert closed["reason"] == "stop_hit"
    assert closed["exit_price"] == 1990.0                    # SL level, not the bar's low
    assert closed["exit_date"].startswith("2026-07-22T10:05:00")   # bar time, not now_iso
    assert closed["pnl_dollars"] < 0

    ledger = broker.read_ledger()
    assert [r["event"] for r in ledger] == ["fill", "exit"]

    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    theses = store.query(_dirs(tmp_path)["thesis_dir"])
    assert theses[0]["status"] == "CLOSED"
    full = store._load_thesis(_dirs(tmp_path)["thesis_dir"], theses[0]["thesis_id"])
    assert full["exit"]["exit_reason"] == "stop_hit"


def test_status_bar_breaching_both_levels_in_one_bar_counts_as_stop_hit(tmp_path):
    """test 2 — a bar whose range crosses BOTH sl and tp -> stop_hit wins (conservative)."""
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
           now_iso="2026-07-22T10:00:00+00:00")

    provider = FakeProvider(bars=[
        ("2026-07-22T10:05:00", 2000.0, 2025.0, 1985.0, 2010.0),   # high>=tp AND low<=sl
    ])
    result = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=provider,
                                       account_size=1000.0, now_iso="2026-07-22T10:10:00+00:00",
                                       **_dirs(tmp_path))
    assert result["closed_now"][0]["reason"] == "stop_hit"


def test_status_leaves_position_open_when_bar_history_does_not_breach(tmp_path):
    """Inverted from the old tick-based version (task-9.1): feed bar history that genuinely
    doesn't breach either level."""
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
           now_iso="2026-07-22T10:00:00+00:00")

    provider = FakeProvider(bars=[
        ("2026-07-22T10:05:00", 2000.0, 2005.0, 1995.0, 2001.0),   # stays inside [sl, tp]
    ])
    result = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=provider,
                                       account_size=1000.0, now_iso="2026-07-22T10:10:00+00:00",
                                       **_dirs(tmp_path))
    assert len(result["open_positions"]) == 1
    assert result["closed_now"] == []


def test_status_reports_kill_check(tmp_path):
    broker = _broker(tmp_path)
    result = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=FakeProvider(),
                                       account_size=1000.0, now_iso="2026-07-22T11:00:00+00:00",
                                       **_dirs(tmp_path))
    assert result["kill_check"].status == "OK"


def test_status_falls_back_to_m5_when_m1_history_does_not_cover_the_gap(tmp_path):
    """Non-trivial branch (ponytail self-check): M1 retention doesn't reach back >24h -> fall
    back to M5 and flag it in the result."""
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
           now_iso="2026-07-19T10:00:00+00:00")               # >24h before the check below

    class ShortHistoryProvider:
        def fetch_ohlcv(self, symbol, resolution="1", count=200):
            if resolution == "1":                              # M1 only has a very recent bar
                return pd.DataFrame(
                    {"open": [2000.0], "high": [2001.0], "low": [1999.0], "close": [2000.5],
                    "volume": [0]}, index=pd.DatetimeIndex([pd.Timestamp("2026-07-21T09:59:00")]))
            return pd.DataFrame(                                # M5 reaches back far enough
                {"open": [2000.0], "high": [2001.0], "low": [1985.0], "close": [1998.0],
                "volume": [0]}, index=pd.DatetimeIndex([pd.Timestamp("2026-07-20T09:00:00")]))

    result = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=ShortHistoryProvider(),
                                       account_size=1000.0, now_iso="2026-07-21T10:00:00+00:00",
                                       **_dirs(tmp_path))
    assert result["bar_history_fallback"] != []
    assert result["closed_now"][0]["reason"] == "stop_hit"     # found via the M5 fallback bar


def test_daily_stop_counts_against_breach_day_not_run_day(tmp_path):
    """test 3 — the daily-stop must count against the day the breaching bar happened, not the
    day `status` happened to be run."""
    broker = _broker(tmp_path)

    thesis1 = _thesis_file(tmp_path, text="thesis 1", name="thesis1.md")
    s1 = _submit(tmp_path, broker, thesis_file=str(thesis1), sl=1990.0, tp=2020.0,
                now_iso="2026-07-20T10:00:00+00:00")
    assert s1["ok"] is True

    bar1 = FakeProvider(bars=[("2026-07-21T09:00:00", 2000.0, 2001.0, 1985.0, 1998.0)])
    r1 = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=bar1,
                                   account_size=1000.0, now_iso="2026-07-21T12:00:00+00:00",
                                   **_dirs(tmp_path))
    assert r1["closed_now"][0]["reason"] == "stop_hit"

    # opposite side from thesis1 — register_signal_thesis's idempotency fingerprint is
    # ticker+side+today's real date (attempt is always 1 here, and the store stamps its own
    # "today", not our fictional now_iso), so a same-side second submit in the same test process
    # would collide with thesis1's now-CLOSED thesis_id. The breach itself still lands on the
    # same day (2026-07-21) for both, which is what this test is actually about.
    thesis2 = _thesis_file(tmp_path, text="thesis 2", name="thesis2.md")
    s2 = _submit(tmp_path, broker, thesis_file=str(thesis2), side="sell", sl=2020.0, tp=1980.0,
                now_iso="2026-07-20T10:30:00+00:00")
    assert s2["ok"] is True

    bar2 = FakeProvider(bars=[("2026-07-21T09:05:00", 1998.0, 2025.0, 1997.0, 2010.0)])   # short's SL (2020)
    r2 = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=bar2,
                                   account_size=1000.0, now_iso="2026-07-22T10:00:00+00:00",
                                   **_dirs(tmp_path))
    assert r2["closed_now"][0]["reason"] == "stop_hit"

    ledger = broker.read_ledger()
    exits = [r for r in ledger if r["event"] == "exit"]
    assert len(exits) == 2
    assert all(r["ts"].startswith("2026-07-21") for r in exits)   # breach day, not run day (07-22)

    check_breach_day = kill_criteria.evaluate_track_r(ledger, account_size=1000.0, today="2026-07-21")
    assert check_breach_day.status == "STOP"
    assert any("daily stop" in reason for reason in check_breach_day.reasons)

    check_run_day = kill_criteria.evaluate_track_r(ledger, account_size=1000.0, today="2026-07-22")
    assert check_run_day.status == "OK"


# --------------------------------------------------------------------- close command (item 2)

def test_close_command_records_requested_reason_when_no_bar_breach(tmp_path):
    """test 4 — `close --reason thesis_invalidated` with no bar breach found closes at the
    current tick, with the requested reason, in both the ledger and the thesis store."""
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    submitted = _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
                        now_iso="2026-07-22T10:00:00+00:00")

    provider = FakeProvider(bars=[("2026-07-22T10:05:00", 2000.0, 2005.0, 1995.0, 2001.0)])  # no breach
    result = paper_manual.close_position(thesis_id=submitted["thesis_id"], reason="thesis_invalidated",
                                         broker=broker, provider=provider, account_size=1000.0,
                                         now_iso="2026-07-22T10:10:00+00:00", **_dirs(tmp_path))

    assert result["ok"] is True
    assert result["reason"] == "thesis_invalidated"

    ledger = broker.read_ledger()
    assert [r["event"] for r in ledger] == ["fill", "exit"]
    assert ledger[-1]["reason"] == "thesis_invalidated"

    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    full = store._load_thesis(_dirs(tmp_path)["thesis_dir"], submitted["thesis_id"])
    assert full["exit"]["exit_reason"] == "invalidated"      # thesis_store's enum word


def test_close_command_prefers_bar_replay_result_over_requested_reason(tmp_path):
    """test 5 — a position that bar-replay finds already stopped closes as stop_hit, not the
    "manual" reason the caller asked for."""
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    submitted = _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
                        now_iso="2026-07-22T10:00:00+00:00")

    provider = FakeProvider(bars=[("2026-07-22T10:05:00", 2000.0, 2001.0, 1985.0, 1998.0)])  # already hit SL
    result = paper_manual.close_position(thesis_id=submitted["thesis_id"], reason="manual",
                                         broker=broker, provider=provider, account_size=1000.0,
                                         now_iso="2026-07-22T10:10:00+00:00", **_dirs(tmp_path))

    assert result["ok"] is True
    assert result["reason"] == "stop_hit"                     # NOT "manual"
    assert result["exit_date"].startswith("2026-07-22T10:05:00")   # bar time, not now_iso


def test_close_command_no_matching_thesis_id_returns_clear_error(tmp_path):
    broker = _broker(tmp_path)
    result = paper_manual.close_position(thesis_id="nope", reason="manual", broker=broker,
                                         provider=FakeProvider(), account_size=1000.0,
                                         **_dirs(tmp_path))
    assert result["ok"] is False
    assert "nope" in result["error"]


# --------------------------------------------------------------------- status: postmortem_overdue / feed_errors (item 4)

def test_status_reports_postmortem_overdue_when_journal_stale(tmp_path):
    """test 6 — a thesis closed >24h ago whose journal file wasn't touched since close shows up
    in postmortem_overdue; writing to the journal clears it."""
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    os.utime(thesis, (0, 0))                                  # force "never touched since creation"

    submitted = _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
                        now_iso="2026-07-20T10:00:00+00:00")

    provider = FakeProvider(bars=[("2026-07-20T10:05:00", 2000.0, 2001.0, 1985.0, 1998.0)])
    closed = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=provider,
                                       account_size=1000.0, now_iso="2026-07-20T11:00:00+00:00",
                                       **_dirs(tmp_path))
    assert closed["closed_now"][0]["reason"] == "stop_hit"

    result = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=FakeProvider(),
                                       account_size=1000.0, now_iso="2026-07-22T12:00:00+00:00",
                                       **_dirs(tmp_path))
    overdue = result["postmortem_overdue"]
    assert len(overdue) == 1
    assert overdue[0]["thesis_id"] == submitted["thesis_id"]

    # writing the postmortem touches the journal's mtime to "now" -> no longer overdue
    thesis.write_text(thesis.read_text(encoding="utf-8") + "\n## Postmortem\nheld.", encoding="utf-8")
    result2 = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=FakeProvider(),
                                        account_size=1000.0, now_iso="2026-07-22T12:05:00+00:00",
                                        **_dirs(tmp_path))
    assert result2["postmortem_overdue"] == []


def test_status_reports_feed_errors_when_tick_returns_none(tmp_path):
    """test 7 — a dead feed (tick() -> None) surfaces in feed_errors instead of silently
    skipping the position."""
    broker = _broker(tmp_path)
    thesis = _thesis_file(tmp_path)
    _submit(tmp_path, broker, thesis_file=str(thesis), sl=1990.0, tp=2020.0,
           now_iso="2026-07-22T10:00:00+00:00")

    broker._real._tick = None
    result = paper_manual.check_status(symbol="XAUUSDc", broker=broker, provider=FakeProvider(),
                                       account_size=1000.0, now_iso="2026-07-22T10:10:00+00:00",
                                       **_dirs(tmp_path))
    assert result["feed_errors"] == ["XAUUSDc"]
    assert len(result["open_positions"]) == 1                 # not silently dropped


# --------------------------------------------------------------------- main(): MT5 connect (item 0)

def test_main_calls_ensure_connected_before_building_broker(monkeypatch, tmp_path):
    from body import broker as broker_module
    from data_provider import mt5_provider

    calls = []
    monkeypatch.setattr(mt5_provider, "ensure_connected", lambda: calls.append("ensure_connected"))

    class FakeMT5Broker:
        def __init__(self):
            calls.append("MT5Broker")

        def tick(self, symbol):
            return {"bid": 2000.0, "ask": 2000.2}

        def symbol_info(self, symbol):
            return {"point": 0.001, "digits": 3, "volume_min": 0.01, "volume_step": 0.01,
                    "volume_max": 100.0}

    monkeypatch.setattr(broker_module, "MT5Broker", FakeMT5Broker)
    monkeypatch.setattr(paper_manual, "LEDGER_PATH", tmp_path / "ledger.jsonl")

    rc = paper_manual.main(["plan"])
    assert rc == 0
    assert calls == ["ensure_connected", "MT5Broker"]


def test_main_reports_clear_error_when_mt5_not_connected(monkeypatch, capsys):
    from data_provider import mt5_provider

    def boom():
        raise mt5_provider.MT5ConnectionError("initialize failed")
    monkeypatch.setattr(mt5_provider, "ensure_connected", boom)

    rc = paper_manual.main(["plan"])
    assert rc == 1
    out = capsys.readouterr().out
    assert "MT5 terminal not running / not logged in" in out
    assert "no live tick" not in out
