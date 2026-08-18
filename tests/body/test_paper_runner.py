"""body.paper_runner integration: box-plan -> discipline gate -> paper_engine fills -> ledger +
trader-memory-core, wired with fakes for the live feed and stubs for the subprocess-backed
skills (those get their own real-call coverage in test_paper_risk.py)."""
import json

import pandas as pd

from backtest.fable.engine import DayPlan, Order
from body import paper_risk
from body.paper_broker import PaperBroker
from body.paper_runner import paper_run_once


class FakeRealBroker:
    def tick(self, symbol):
        return {"bid": 4000.00, "ask": 4000.24}

    def symbol_info(self, symbol):
        return {"point": 0.001, "digits": 3}


class FakeProvider:
    """M1 bars only — these tests inject the plan directly via build_plan_fn, so the box (M15)
    fetch that build_today_plan would normally do is bypassed."""
    def __init__(self, bars):
        self._bars = bars   # list of (time, o, h, l, c)

    def fetch_ohlcv(self, symbol, resolution="1", count=200):
        if not self._bars:
            return None
        idx = pd.DatetimeIndex([b[0] for b in self._bars])
        return pd.DataFrame({"open": [b[1] for b in self._bars], "high": [b[2] for b in self._bars],
                             "low": [b[3] for b in self._bars], "close": [b[4] for b in self._bars]},
                            index=idx)


def _plan(max_attempts=1, day="2026-07-21"):
    orders = [Order(+1, "stop", 2010.0, 1990.0, "D"), Order(-1, "stop", 1990.0, 2010.0, "D")]
    return DayPlan(orders=orders, active_from=pd.Timestamp(f"{day} 06:00"),
                  cancel_after=pd.Timestamp(f"{day} 14:00"), max_attempts=max_attempts)


class FakeStrat:
    skips = {}


def _common(tmp_path, plan, bars):
    """Real check_circuit_breaker/size_position (paper_run_once's own defaults) run against an
    empty tmp thesis_dir — that's already covered against a live script call in
    test_paper_risk.py, so exercising it here too is real wiring, not a stub."""
    return dict(
        symbol="XAUUSDc", provider=FakeProvider(bars),
        broker=PaperBroker(FakeRealBroker(), ledger_path=tmp_path / "ledger.jsonl"),
        state_path=tmp_path / "state.json", thesis_dir=tmp_path / "theses",
        reports_dir=tmp_path / "reports", account_size=103.89,
        build_plan_fn=lambda provider, symbol, day: (plan, FakeStrat()),
    )


def test_before_box_closes_does_nothing(tmp_path):
    calls = {"cb": 0}
    kwargs = _common(tmp_path, _plan(), [])
    kwargs["check_circuit_breaker_fn"] = lambda **k: calls.__setitem__("cb", calls["cb"] + 1) or \
        {"recommendation": "TRADING_ALLOWED"}
    out = paper_run_once(now=pd.Timestamp("2026-07-21 03:00"), **kwargs)
    assert out["gated_out"] is False
    assert calls["cb"] == 0                              # never even checked — box not closed yet


def test_gated_out_when_circuit_breaker_blocks(tmp_path):
    kwargs = _common(tmp_path, _plan(), [])
    kwargs["check_circuit_breaker_fn"] = lambda **k: {"recommendation": "HALTED", "rationale": "test"}
    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:05"), **kwargs)
    assert out["gated_out"] is True
    assert any("circuit_breaker" in r for r in out["gated_reasons"])


def test_gated_out_when_strategy_declines(tmp_path):
    kwargs = _common(tmp_path, _plan(), [])
    kwargs["build_plan_fn"] = lambda provider, symbol, day: (None, FakeStrat())
    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:05"), **kwargs)
    assert out["gated_out"] is True
    assert any("strategy declined" in r for r in out["gated_reasons"])


def test_arm_fill_and_sl_exit_records_ledger_and_closes_thesis(tmp_path):
    bars = [
        ("2026-07-21 06:15", 2005, 2012, 2005, 2008),     # fills the buy stop (2010)
        ("2026-07-21 06:30", 2008, 2009, 1985, 1990),     # sl hit -> loss
    ]
    bars = [(pd.Timestamp(t), o, h, l, c) for t, o, h, l, c in bars]
    kwargs = _common(tmp_path, _plan(max_attempts=1), bars)
    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:35"), **kwargs)

    assert out["gated_out"] is False
    types = [e["type"] for e in out["events"]]
    assert types == ["fill", "exit"]

    ledger = kwargs["broker"].read_ledger()
    assert [r["event"] for r in ledger] == ["fill", "exit"]
    assert ledger[1]["pnl_dollars"] < 0                   # sl -> loss, risk $1 -> negative pnl

    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    theses = store.query(kwargs["thesis_dir"])
    assert len(theses) == 1 and theses[0]["status"] == "CLOSED"


def test_rearm_uses_a_fresh_thesis_not_the_closed_one(tmp_path):
    bars = [
        ("2026-07-21 06:15", 2005, 2012, 2005, 2008),     # fill long (attempt 1)
        ("2026-07-21 06:30", 2008, 2009, 1985, 1990),     # sl -> loss, rearm (max_attempts=2)
        ("2026-07-21 06:45", 1992, 1993, 1988, 1989),     # fill short (attempt 2)
    ]
    bars = [(pd.Timestamp(t), o, h, l, c) for t, o, h, l, c in bars]
    kwargs = _common(tmp_path, _plan(max_attempts=2), bars)
    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:50"), **kwargs)

    types = [e["type"] for e in out["events"]]
    assert types == ["fill", "exit", "rearm", "fill"]

    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    theses = store.query(kwargs["thesis_dir"])
    assert len(theses) == 2                               # attempt 1 (CLOSED) + attempt 2 (ACTIVE)
    statuses = sorted(t["status"] for t in theses)
    assert statuses == ["ACTIVE", "CLOSED"]


def test_cancel_after_with_no_fill_invalidates_thesis(tmp_path):
    bars = [(pd.Timestamp("2026-07-21 14:00"), 2000, 2001, 1999, 2000)]   # cancel_after, no fill
    kwargs = _common(tmp_path, _plan(max_attempts=1), bars)
    out = paper_run_once(now=pd.Timestamp("2026-07-21 14:05"), **kwargs)

    assert [e["type"] for e in out["events"]] == ["cancel"]
    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    theses = store.query(kwargs["thesis_dir"])
    assert len(theses) == 1 and theses[0]["status"] == "INVALIDATED"


def test_state_persists_across_calls_same_day_no_double_register(tmp_path):
    kwargs = _common(tmp_path, _plan(max_attempts=1), [])
    paper_run_once(now=pd.Timestamp("2026-07-21 06:05"), **kwargs)
    paper_run_once(now=pd.Timestamp("2026-07-21 06:10"), **kwargs)   # same day, no new bars

    from body.paper_risk import _load_thesis_store
    store = _load_thesis_store()
    theses = store.query(kwargs["thesis_dir"])
    assert len(theses) == 1                              # arm ran exactly once, not twice


def test_kill_check_included_and_ok_by_default(tmp_path):
    kwargs = _common(tmp_path, _plan(), [])
    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:05"), **kwargs)
    assert out["kill_check"].status == "OK"


def test_pipe_break_raises_flag_on_first_occurrence(tmp_path):
    kwargs = _common(tmp_path, _plan(max_attempts=1), [])
    kwargs["provider"].fetch_ohlcv = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("feed down"))
    flag_path = tmp_path / "PIPE_BREAK.flag"
    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:35"), flag_path=flag_path, **kwargs)

    assert out["kill_check"].status == "OK"                   # pipe_breaks=1 alone < MAX_PIPE_BREAKS
    assert flag_path.exists()
    flagged = json.loads(flag_path.read_text(encoding="utf-8"))
    assert flagged["pipe_breaks"] == 1
    assert "feed down" in flagged["detail"]


def test_pipe_break_flag_only_written_once(tmp_path):
    kwargs = _common(tmp_path, _plan(max_attempts=1), [])
    kwargs["provider"].fetch_ohlcv = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("feed down"))
    flag_path = tmp_path / "PIPE_BREAK.flag"
    paper_run_once(now=pd.Timestamp("2026-07-21 06:35"), flag_path=flag_path, **kwargs)
    written_at_first = flag_path.read_text(encoding="utf-8")
    paper_run_once(now=pd.Timestamp("2026-07-21 06:40"), flag_path=flag_path, **kwargs)

    assert flag_path.read_text(encoding="utf-8") == written_at_first   # not overwritten on repeat


def test_thesis_path_exception_never_duplicates_the_ledger_row(tmp_path):
    """D-40 invariant: after ANY exception in the thesis path, either the ledger row is absent,
    or the state advanced — never a ledger row with unadvanced state (the old bug: the
    exception propagated out of paper_run_once entirely, so save_state() was never reached and
    the next cycle replayed + re-recorded the same fill on every call)."""
    bars = [("2026-07-21 06:15", 2005, 2012, 2005, 2008)]      # fills the buy stop (2010)
    bars = [(pd.Timestamp(t), o, h, l, c) for t, o, h, l, c in bars]
    kwargs = _common(tmp_path, _plan(max_attempts=1), bars)
    kwargs["open_thesis_fn"] = lambda *a, **k: (_ for _ in ()).throw(ValueError("thesis store down"))
    flag_path = tmp_path / "PIPE_BREAK.flag"

    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:20"), flag_path=flag_path, **kwargs)
    assert [e["type"] for e in out["events"]] == ["fill", "pipe_break"]   # never crashed

    ledger_after_first = kwargs["broker"].read_ledger()
    assert [r["event"] for r in ledger_after_first] == ["fill"]          # exactly one row

    # same call again, no new bars -- if last_bar_time didn't advance this would re-fill/re-record
    out2 = paper_run_once(now=pd.Timestamp("2026-07-21 06:25"), flag_path=flag_path, **kwargs)
    assert out2["events"] == []
    assert kwargs["broker"].read_ledger() == ledger_after_first          # no duplicate


def test_daily_risk_cap_blocks_arming(tmp_path):
    kwargs = _common(tmp_path, _plan(), [])
    # entry=2010/stop=1990 -> risk_per_share=20; dollar_risk=100 -> 5.0 oz -> $100 risk, way over
    # the 3%*$100=$3 cap (this stub stands in for a mis-set risk_pct, not a normal Track A day).
    kwargs["size_position_fn"] = lambda **k: {
        "mode": "shares", "final_recommended_shares": 5,
        "calculations": {"fixed_fractional": {"dollar_risk": 100.0, "risk_per_share": 20.0}}}
    kwargs["account_size"] = 100.0
    out = paper_run_once(now=pd.Timestamp("2026-07-21 06:05"), **kwargs)
    assert out["gated_out"] is True
    assert any("daily_risk_cap" in r for r in out["gated_reasons"])
