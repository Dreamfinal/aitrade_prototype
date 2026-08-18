"""paper_risk: 3%/day + cross-cluster caps (pure logic) + real calls into the standing skills
(circuit-breaker/position-sizer scripts, trader-memory-core import) — task-6.md #5/#6."""
import pytest

from body import paper_risk


def test_daily_cap_dollars_is_3pct_not_5pct():
    assert paper_risk.daily_cap_dollars(100.0) == 3.0


def test_can_open_blocks_when_daily_risk_cap_exceeded():
    open_positions = [{"symbol": "XAUUSDc", "risk_dollars": 1.0},
                      {"symbol": "XAUUSDc", "risk_dollars": 1.0}]
    ok, reasons = paper_risk.can_open_new_position(
        symbol="XAUUSDc", new_risk_dollars=1.5, open_positions=open_positions, account_size=100.0)
    assert not ok
    assert any("daily_risk_cap" in r for r in reasons)


def test_can_open_allows_within_cap():
    ok, reasons = paper_risk.can_open_new_position(
        symbol="XAUUSDc", new_risk_dollars=1.0, open_positions=[], account_size=100.0)
    assert ok and reasons == []


def test_can_open_blocks_at_max_concurrent_even_under_risk_cap():
    open_positions = [{"symbol": "EURUSD", "risk_dollars": 0.1},
                      {"symbol": "GBPUSD", "risk_dollars": 0.1},
                      {"symbol": "AUDUSD", "risk_dollars": 0.1}]
    ok, reasons = paper_risk.can_open_new_position(
        symbol="XAUUSDc", new_risk_dollars=0.1, open_positions=open_positions, account_size=1000.0)
    assert not ok
    assert any("max_concurrent" in r for r in reasons)


def test_can_open_blocks_same_cluster_even_with_slots_free():
    open_positions = [{"symbol": "XAUUSDc", "risk_dollars": 0.1}]
    ok, reasons = paper_risk.can_open_new_position(
        symbol="XAUUSDc", new_risk_dollars=0.1, open_positions=open_positions, account_size=1000.0)
    assert not ok
    assert any("same_cluster_open" in r for r in reasons)


def test_committed_risk_today_sums_open_positions():
    assert paper_risk.committed_risk_today(
        [{"risk_dollars": 1.0}, {"risk_dollars": 0.5}, {}]) == 1.5


def test_check_circuit_breaker_allows_trading_with_empty_state(tmp_path):
    result = paper_risk.check_circuit_breaker(
        state_dir=tmp_path / "theses", account_size=103.89, output_dir=tmp_path / "reports")
    assert result["recommendation"] == "TRADING_ALLOWED"


def test_size_position_maps_oz_from_fixed_fractional(tmp_path):
    # $1 risk / $10 risk-per-oz (entry 2005.2, sl 1994.8 -> 10.4 -> use round number for clarity)
    result = paper_risk.size_position(
        account_size=100.0, entry=2010.0, stop=2000.0, risk_pct=1.0, output_dir=tmp_path)
    assert result["mode"] == "shares"
    assert result["final_recommended_shares"] == 0   # $1 risk / $10 per-oz risk -> 0 (below 1 oz)
    assert result["calculations"]["fixed_fractional"]["dollar_risk"] == 1.0


def test_register_and_close_thesis_round_trip(tmp_path):
    state_dir = tmp_path / "theses"
    size_report = tmp_path / "sizer_report.json"
    size_report.write_text("{}", encoding="utf-8")
    tid = paper_risk.register_signal_thesis(
        state_dir, ticker="XAUUSDc", entry=2005.2, sl=1994.8, target=2015.6, side="long",
        size_report_path=size_report)
    assert tid.startswith("th_xauusdc_pvt_")

    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    store.transition(state_dir, tid, "ENTRY_READY", reason="paper fill armed")
    store.open_position(state_dir, tid, 2005.2, "2026-07-21T06:15:00+00:00")

    closed = paper_risk.close_thesis_position(
        state_dir, tid, engine_exit_reason="sl", exit_price=1994.8,
        exit_date="2026-07-21T06:30:00+00:00")
    assert closed["status"] == "CLOSED"
    assert closed["exit"]["exit_reason"] == "stop_hit"
    assert closed["outcome"]["pnl_dollars"] == pytest.approx(-10.4)


def test_register_signal_thesis_distinct_per_trading_day(tmp_path):
    """D-40: two trading days registering the SAME attempt=1 statement used to collide on the
    same fingerprint (thesis_statement carried `attempt` but no day) — day 2 got handed back
    day 1's now-CLOSED thesis_id, and the fill that followed raised trying to transition a
    terminal thesis. `trading_day` -> thesis_data["_source_date"] must keep them distinct."""
    state_dir = tmp_path / "theses"
    size_report = tmp_path / "sizer_report.json"
    size_report.write_text("{}", encoding="utf-8")
    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()

    tid_day1 = paper_risk.register_signal_thesis(
        state_dir, ticker="XAUUSDc", entry=2005.2, sl=1994.8, target=2015.6, side="long",
        size_report_path=size_report, attempt=1, trading_day="2026-07-23")
    store.transition(state_dir, tid_day1, "ENTRY_READY", reason="paper fill armed")
    store.open_position(state_dir, tid_day1, 2005.2, "2026-07-23T06:15:00+00:00")
    paper_risk.close_thesis_position(
        state_dir, tid_day1, engine_exit_reason="sl", exit_price=1994.8,
        exit_date="2026-07-23T06:30:00+00:00")

    tid_day2 = paper_risk.register_signal_thesis(
        state_dir, ticker="XAUUSDc", entry=2005.2, sl=1994.8, target=2015.6, side="long",
        size_report_path=size_report, attempt=1, trading_day="2026-07-24")

    assert tid_day2 != tid_day1
    theses = {t["thesis_id"]: t for t in store.query(state_dir)}
    assert theses[tid_day2]["status"] != "CLOSED"
    # proves the fix, not just the id: day 2's thesis must accept the transition day 1's
    # (terminal) record would have rejected.
    store.transition(state_dir, tid_day2, "ENTRY_READY", reason="paper fill armed")
