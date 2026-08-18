import json

import pytest

from body.execution import place, RET_DONE, magic_from_key
from body.safeguards import Result
from body.types import ExecResult
from smartmoney.sizing import Signal
from tests.body.fakes import FakeBroker, FakeResult, FakePosition

KEY = "rex-XAUUSD-1719600000"
MAGIC = magic_from_key(KEY)
LIMITS = {"max_lot": 1.0, "max_loss_today": 500.0, "max_price_dev_pct": 0.02, "mode": "demo"}
STATE = {"kill_switch": False, "loss_today": 0.0, "market_price": 4000.0}


def _sig(size=0.1):
    return Signal("long", size, 4000.0, 3960.0, 4080.0, 2.0)


def _pos(comment=KEY, price=4000.2, vol=0.1, magic=MAGIC):
    return FakePosition(ticket=555, volume=vol, price_open=price, sl=3960.0, tp=4080.0,
                        comment=comment, magic=magic)


def test_happy_path_filled_and_reconciled():
    broker = FakeBroker(send_results=[FakeResult(RET_DONE, order=555, price=4000.2)],
                        positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert r.ticket == 555
    assert r.reconciled is True
    assert r.slippage == pytest.approx(0.2, abs=1e-6)   # fill 4000.2 - intended 4000.0


def test_safeguard_skip_never_sends():
    broker = FakeBroker(send_results=[FakeResult(RET_DONE)])
    r = place(_sig(size=5.0), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "skipped"
    assert broker.sent == []                            # ไม่แตะ MT5 เลย
    assert any("max_lot" in x for x in r.reasons)


def test_idempotency_existing_position_returns_without_sending():
    # ก่อนยิง เจอ position comment เดียวกันอยู่แล้ว -> ไม่ยิงซ้ำ คืนของเดิม filled
    broker = FakeBroker(send_results=[FakeResult(RET_DONE)], positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert broker.sent == []                            # idempotent: ไม่ส่งซ้ำ
    assert r.ticket == 555


def test_ack_lost_but_position_present_is_filled():
    # send โยน timeout (ack หาย) แต่ positions เจอไม้เรา -> filled ไม่ใช่ unconfirmed
    broker = FakeBroker(send_results=[None], positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert r.ticket == 555


def test_reject_no_money_stops():
    broker = FakeBroker(send_results=[FakeResult(10019, comment="no money")],  # NO_MONEY
                        positions_after=[])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "rejected"
    assert r.retcode == 10019
    assert len(broker.sent) == 1                        # ไม่ retry reject


# --- Task 4: resilience tests ---

def test_requote_then_done_fills_after_retry():
    # รอบแรก REQUOTE, รอบสอง DONE -> filled, ส่ง 2 ครั้ง
    # positions ว่างตอนต้น (ไม่ trigger idempotency); เติมหลัง DONE สำเร็จ ให้ confirm เจอ
    class FillAfterDone(FakeBroker):
        def send(self, request):
            r = super().send(request)
            if getattr(r, "retcode", 0) == RET_DONE:
                self.positions_after = [_pos(price=4000.5)]
            return r
    broker = FillAfterDone(
        send_results=[FakeResult(10004), FakeResult(RET_DONE, order=555, price=4000.5)])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert len(broker.sent) == 2


def test_retryable_exhausted_then_confirmed_via_positions():
    # REQUOTE ทุกรอบจนหมด retries แต่จริง ๆ ไม้เข้า (positions เจอ) -> filled ไม่ใช่ unconfirmed
    broker = FakeBroker(
        send_results=[FakeResult(10004), FakeResult(10004), FakeResult(10004)],
        positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE,
              retries=3, sleep=lambda s: None)
    assert r.status == "filled"


def test_unconfirmed_when_sent_but_no_position():
    # ack หาย (timeout) และ positions ว่างตลอด -> unconfirmed, ไม่ยิงซ้ำ
    broker = FakeBroker(send_results=[None], positions_after=[])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE,
              confirm_tries=2, sleep=lambda s: None)
    assert r.status == "unconfirmed"
    assert len(broker.sent) == 1                        # ไม่ยิงซ้ำหลังไม่ยืนยัน


def _naked_pos():
    return FakePosition(ticket=555, volume=0.1, price_open=4000.2, sl=0.0, tp=0.0, comment=KEY, magic=MAGIC)


# --- task-11 item 1 (D-36): reconciled=False must act, not just log ---

def test_naked_position_heals_after_retry():
    # ไม้เข้าแต่ sl/tp ไม่ติดตอนแรก -> modify_sl รอบ 2 สำเร็จ (positions_get คืนไม้ที่ sl/tp ติดแล้ว)
    # -> ต้องคืน filled + reconciled=True ปกติ ไม่ต้องปิดไม้
    class HealOnSecondModify(FakeBroker):
        def modify_sl(self, symbol, ticket, new_sl, tp):
            super().modify_sl(symbol, ticket, new_sl, tp)
            if len(self.modified) >= 2:
                self.positions_after = [_pos()]     # sl/tp ติดแล้ว
            return FakeResult(10009)
    broker = HealOnSecondModify(send_results=[FakeResult(RET_DONE, order=555)],
                                positions_after=[_naked_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert r.reconciled is True
    assert len(broker.modified) == 2
    assert broker.closed == []                        # ติดได้แล้ว ไม่ต้องปิด


def test_naked_position_closed_and_flagged_when_sltp_never_attaches(tmp_path):
    # SL/TP ไม่มีวันติด (modify_sl ไม่เปลี่ยน position เลย) -> retry ครบ 3 -> ปิดไม้ + flag file + status="protected"
    broker = FakeBroker(send_results=[FakeResult(RET_DONE, order=555)], positions_after=[_naked_pos()])
    flag_path = tmp_path / "NAKED_POSITION.flag"
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE,
              sleep=lambda s: None, flag_path=flag_path)
    assert r.status == "protected"
    assert r.reconciled is False
    assert r.ticket == 555
    assert len(broker.modified) == 3                  # retry <=3 ครั้งตามสเปก
    assert len(broker.closed) == 1
    assert broker.closed[0] == {"symbol": "XAUUSDm", "ticket": 555, "volume": 0.1, "is_buy": True}
    assert flag_path.exists()
    data = json.loads(flag_path.read_text(encoding="utf-8"))
    assert data["ticket"] == 555
    assert "naked position closed" in r.reasons[0]


def test_naked_position_close_fails_silently_reports_unprotected_and_halts_next_tick(tmp_path):
    # close_position "succeeds" (no raise) but position never actually leaves positions_after —
    # order_send -> None silently (broker.py:137 failure mode). Must NOT claim "protected"; must
    # flag resolved=False; must halt the *next* place() call (different key/magic) too, since
    # there's no automatic retry next tick (magic rotates every tick per run_once.py:84).
    broker = FakeBroker(send_results=[FakeResult(RET_DONE, order=555)],
                        positions_after=[_naked_pos()], close_fails=True)
    flag_path = tmp_path / "NAKED_POSITION.flag"
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE,
              sleep=lambda s: None, flag_path=flag_path)
    assert r.status == "unprotected"                 # not "protected" — close never actually verified
    assert r.reconciled is False
    assert r.ticket == 555
    assert len(broker.modified) == 3                 # still retried modify_sl <=3 times first
    assert len(broker.closed) == 1                    # attempted the close
    assert flag_path.exists()
    data = json.loads(flag_path.read_text(encoding="utf-8"))
    assert data["resolved"] is False
    assert "still naked" in data["detail"]

    # next tick, a fresh unrelated signal — must be halted, not sent, until the flag is cleared
    broker2 = FakeBroker(send_results=[FakeResult(RET_DONE, order=999)])
    r2 = place(_sig(), key="rex-XAUUSD-1719600999", broker=broker2, limits=LIMITS, state=STATE,
               sleep=lambda s: None, flag_path=flag_path)
    assert r2.status == "skipped"
    assert broker2.sent == []                         # halted before ever touching the broker
    assert any("halted" in x for x in r2.reasons)


def test_naked_existing_position_also_protected(tmp_path):
    # idempotency path (ไม้เก่าเจอตั้งแต่ก่อนส่ง) ก็ต้องผ่านการป้องกันเดียวกัน — ไม้เปลือยห้ามรอด "ทางไหน" ก็ตาม
    broker = FakeBroker(send_results=[FakeResult(RET_DONE)], positions_after=[_naked_pos()])
    flag_path = tmp_path / "NAKED_POSITION.flag"
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE,
              sleep=lambda s: None, flag_path=flag_path)
    assert r.status == "protected"
    assert broker.sent == []                          # idempotency: ไม่ยิงออเดอร์ใหม่
    assert len(broker.closed) == 1
    assert flag_path.exists()


def test_requote_then_silent_fill_does_not_double_fire():
    # attempt 0 -> REQUOTE but the order silently filled; before attempt 1 the position must be
    # detected -> no second send (no double-fire). Core "ไม่หลุด/ไม่ดับเบิล" guarantee.
    class FillOnFirstSend(FakeBroker):
        def send(self, request):
            r = super().send(request)
            self.positions_after = [_pos()]      # the requote actually filled
            return r
    broker = FillOnFirstSend(send_results=[FakeResult(10004), FakeResult(RET_DONE)])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert len(broker.sent) == 1                 # only the first send; retry guard caught the fill


def test_confirms_by_magic_when_broker_truncates_comment():
    # regression: Exness ตัด comment เหลือ 16 ตัว -> comment บน position != key เต็ม
    # match comment พังจะคืน unconfirmed ทั้งที่ filled. match magic ต้องเจอ -> filled
    # ไม้โผล่ "หลัง" ส่ง (positions ว่างตอน idempotency check) + comment ถูกตัด แต่ magic ครบ
    class FillTruncatedAfterDone(FakeBroker):
        def send(self, request):
            r = super().send(request)
            if getattr(r, "retcode", 0) == RET_DONE:
                self.positions_after = [_pos(comment=KEY[:16])]   # โบรกเก็บ comment สั้น, magic ครบ
            return r
    broker = FillTruncatedAfterDone(
        send_results=[FakeResult(RET_DONE, order=555, price=4000.2)], positions_after=[])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert r.ticket == 555
    assert broker.sent[0]["magic"] == MAGIC        # ส่ง magic ไปด้วยจริง


def test_idempotent_by_magic_even_if_comment_truncated():
    # ไม้เปิดอยู่แล้ว (magic ตรง, comment โดนตัด) -> ต้องไม่ยิงซ้ำ (กัน double-fire ตัวจริง)
    broker = FakeBroker(send_results=[FakeResult(RET_DONE)], positions_after=[_pos(comment=KEY[:16])])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert broker.sent == []                        # idempotent: magic match -> ไม่ส่งซ้ำ


def test_place_does_not_raise_when_normalize_volume_fails():
    # normalize_volume พัง (terminal ล่ม) ต้องไม่ทำให้ place() raise — ยังคืน ExecResult
    class BadNormalize(FakeBroker):
        def normalize_volume(self, symbol, volume):
            raise RuntimeError("terminal down")
    broker = BadNormalize(send_results=[FakeResult(RET_DONE, order=555, price=4000.2)],
                          positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"          # ใช้ raw size แล้วเดินต่อได้ ไม่ raise
