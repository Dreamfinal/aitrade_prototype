import json

from body.run_once import run_once, build_limits_state
from body.types import SensePacket
from smartmoney.sizing import Signal


def _packet():
    return SensePacket(symbol="XAUUSD", ts=1719600000,
                       numbers={"price": 4000.0, "signal": {"action": "flat"}}, charts={})


def test_stub_decide_returns_none():
    from body.strategy import decide
    assert decide(_packet()) is None


def test_run_once_no_signal_does_not_execute(tmp_path):
    called = {"place": 0}
    def fake_place(*a, **k):
        called["place"] += 1
    log = tmp_path / "trades.jsonl"
    out = run_once(sense_fn=lambda *a, **k: _packet(),
                   decide_fn=lambda p: None,
                   place_fn=fake_place, broker=object(), log_path=log)
    assert out["status"] == "no-signal"
    assert called["place"] == 0
    assert json.loads(log.read_text(encoding="utf-8").strip())["status"] == "no-signal"


def test_run_once_with_signal_calls_place_and_logs(tmp_path):
    from body.types import ExecResult
    seen = {}
    def fake_place(signal, *, key, broker, limits, state, **k):
        seen["key"] = key
        return ExecResult("filled", 7, 4000.2, 0.2, 10009, True, [])
    log = tmp_path / "trades.jsonl"
    out = run_once(sense_fn=lambda *a, **k: _packet(),
                   decide_fn=lambda p: Signal("long", 0.1, 4000.0, 3960.0, 4080.0, 2.0),
                   place_fn=fake_place, broker=object(), log_path=log)
    assert out["status"] == "filled"
    assert seen["key"] == "rex-XAUUSDm-1719600000"       # idempotency key จาก packet (XAUUSDm = Exness gold)
    assert json.loads(log.read_text(encoding="utf-8").strip())["status"] == "filled"


def test_build_limits_state_demo_default(monkeypatch):
    monkeypatch.delenv("AITRADE_MODE", raising=False)
    monkeypatch.delenv("AUTOTRADE_KILL", raising=False)
    limits, state = build_limits_state()
    assert limits["mode"] == "demo"                      # real ต้องตั้ง explicit
    assert state["kill_switch"] is False
    assert state["loss_today"] == 0.0


def test_loss_today_from_broker_trips_max_loss(monkeypatch):
    monkeypatch.delenv("AITRADE_MODE", raising=False)
    class B:
        def realized_pnl_since(self, ts):
            return -600.0                          # ขาดทุน 600 วันนี้
    limits, state = build_limits_state(broker=B())
    assert state["loss_today"] == 600.0            # -(-600)
    from body.safeguards import check
    sig = Signal("long", 0.1, 4000.0, 3960.0, 4080.0, 2.0)
    r = check(sig, limits, {**state, "market_price": 4000.0})
    assert not r.ok and any("max_loss" in x for x in r.reasons)   # 600 >= 500 -> เด้ง


def test_profit_day_is_zero_loss(monkeypatch):
    monkeypatch.delenv("AITRADE_MODE", raising=False)
    class B:
        def realized_pnl_since(self, ts):
            return 300.0                           # กำไร -> ไม่นับเป็น loss
    _, state = build_limits_state(broker=B())
    assert state["loss_today"] == 0.0


def test_broker_pnl_error_is_safe(monkeypatch):
    monkeypatch.delenv("AITRADE_MODE", raising=False)
    class B:
        def realized_pnl_since(self, ts):
            raise RuntimeError("history down")
    _, state = build_limits_state(broker=B())
    assert state["loss_today"] == 0.0              # พัง -> 0 ไม่ crash


def test_run_once_locks_profit_then_logs(tmp_path):
    # ไม้กำไรถึง trigger -> manage เลื่อน SL + log บรรทัด sl-locked (รันก่อน decide เสมอ)
    log = tmp_path / "trades.jsonl"
    out = run_once(sense_fn=lambda *a, **k: _packet(),
                   decide_fn=lambda p: None,                       # ไม่มีไม้ใหม่
                   manage_fn=lambda b, s, **k: [{"ticket": 555, "new_sl": 4000.03, "retcode": 10009}],
                   place_fn=lambda *a, **k: None, broker=object(), log_path=log)
    assert out["status"] == "no-signal"
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["status"] == "sl-locked" and lines[0]["moved"][0]["ticket"] == 555


def test_account_is_real_flows_into_state(monkeypatch):
    monkeypatch.delenv("AITRADE_MODE", raising=False)
    class B:
        def account_is_real(self): return True
        def realized_pnl_since(self, ts): return 0.0
    _, state = build_limits_state(broker=B())
    assert state["account_is_real"] is True        # ป้อน safeguards mode_guard


def test_account_is_real_error_is_safe(monkeypatch):
    monkeypatch.delenv("AITRADE_MODE", raising=False)
    class B:
        def account_is_real(self): raise RuntimeError("terminal down")
        def realized_pnl_since(self, ts): return 0.0
    _, state = build_limits_state(broker=B())
    assert state["account_is_real"] is False       # อ่านไม่ได้ -> ไม่บล็อก demo (ceiling: ดู comment ใน run_once)
