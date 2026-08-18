"""place(signal) -> ExecResult: send -> confirm -> reconcile, "ออเดอร์ไม่หลุด".

ลำดับ: (1) safeguard gate (2) idempotency: เจอ position magic เดียวกันแล้ว -> คืนของเดิม
ไม่ยิงซ้ำ (3) send + retry บน retcode ที่ retry ได้ (4) confirm ด้วย positions_get (MT5 จริง =
source of truth; ack หาย -> ยังไป confirm) (5) reconcile. ทุก path คืน ExecResult ไม่ raise.

ระบุไม้ด้วย magic (int) ไม่ใช่ comment — MQL5 doc: magic = "unique ID when sending a trading
request". comment ถูกโบรกตัด (Exness ตัดเหลือ 16 ตัว) -> match comment พังจริง (confirm หลุด +
idempotency double-fire). magic เป็น int ไม่ถูกตัด = id ที่เชื่อได้. comment ยังส่งไว้อ่านบน terminal.

INV: execution ไม่คำนวณ entry/sl/tp เอง — รับจาก Signal มาทั้งดุ้น (เลขมาจาก formula).

F4 gate (D-36 #1): ไม้ filled แต่ reconciled=False (sl/tp ไม่ติด) ห้ามเดินเปลือยเงียบ ๆ — retry
modify_sl <=3 ครั้ง ยังไม่ติด -> ปิดไม้ทันที + flag file (เหมือน paper_runner._raise_pipe_break_flag
pattern, execution.py ไม่ import paper_runner กัน boundary ข้าม track จึงมี flag helper ของตัวเอง)."""
import hashlib
import json
import logging
import pathlib
import time
from datetime import datetime, timezone

from body.safeguards import check
from body.types import ExecResult

RET_DONE = 10009            # TRADE_RETCODE_DONE
RET_REQUOTE = 10004         # requote
RET_PRICE_OFF = 10021       # no/off quotes
RET_PRICE_CHANGED = 10020   # price changed
RETRYABLE = {RET_REQUOTE, RET_PRICE_OFF, RET_PRICE_CHANGED}

_LOGGER = logging.getLogger(__name__)
NAKED_POSITION_FLAG_PATH = pathlib.Path(__file__).parent.parent / "state" / "NAKED_POSITION.flag"


def magic_from_key(key):
    """key -> magic int คงที่ (31-bit). deterministic (hashlib ไม่ใช่ hash() ที่ salt ต่อ process)
    -> รัน/retry ซ้ำได้ magic เดิม = idempotency ทน. ปลอดภัยในช่วง ulong ของ MT5 magic."""
    return int(hashlib.sha1(key.encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def _find(broker, symbol, magic):
    """หา position ที่ magic == magic. คืน object หรือ None."""
    for p in broker.positions(symbol):
        if getattr(p, "magic", None) == magic:
            return p
    return None


def _safe_find(broker, symbol, magic):
    """_find ที่ไม่ raise — terminal ล่ม/positions_get พัง -> None (place() ต้องไม่ raise, INV)."""
    try:
        return _find(broker, symbol, magic)
    except Exception:
        return None


def _reconcile(pos, signal):
    """ค่าใน position ตรงกับ signal ไหม: volume ใกล้ size + sl/tp ติด (ไม่ใช่ 0)."""
    vol_ok = abs(getattr(pos, "volume", 0.0) - signal.size) <= 1e-6 + 0.01 * signal.size
    levels_ok = getattr(pos, "sl", 0.0) and getattr(pos, "tp", 0.0)
    return bool(vol_ok and levels_ok)


def _confirmed(pos, signal, retcode, sl_clamped_points=0.0):
    """position -> ExecResult(filled) + slippage = price_open - signal.entry."""
    fill = float(getattr(pos, "price_open", 0.0))
    return ExecResult(status="filled", ticket=int(getattr(pos, "ticket", 0)),
                      fill_price=fill, slippage=fill - signal.entry,
                      retcode=retcode, reconciled=_reconcile(pos, signal),
                      sl_clamped_points=sl_clamped_points)


def _raise_naked_position_flag(flag_path, *, detail, ticket, now_iso, resolved):
    """ไม้เปลือย (sl/tp ติดไม่ได้แม้ retry) — flag ให้ Rey/Rex เห็นก่อนถึงรอบ checkpoint (place() เองส่ง
    mailbox กลางรันไม่ได้; pattern เดียวกับ paper_runner._raise_pipe_break_flag). resolved=True = ปิดไม้
    สำเร็จแล้ว (informational) · resolved=False = ปิดไม่สำเร็จ ยังเปลือยอยู่ -> place() ห้ามเข้าไม้ใหม่จนคนเคลียร์
    ไฟล์นี้ (ไม่มี retry อัตโนมัติรอบถัดไป, magic หมุนทุก tick หา idempotency เดิมไม่เจอ — ดู run_once.py:84)."""
    _LOGGER.error("execution.place naked position ticket=%s resolved=%s: %s", ticket, resolved, detail)
    flag_path = pathlib.Path(flag_path)
    flag_path.parent.mkdir(parents=True, exist_ok=True)
    flag_path.write_text(json.dumps({
        "ts": now_iso, "ticket": ticket, "detail": detail, "resolved": resolved,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def _naked_halt_reason(flag_path):
    """flag ค้างแบบ resolved=False (ปิดไม่สำเร็จรอบก่อน) -> ห้ามเข้าไม้ใหม่จนคนเคลียร์ไฟล์.
    อ่านไฟล์พังทุกกรณี (ไม่มี/parse ไม่ได้) -> ไม่ halt (place() ต้องไม่ raise, INV)."""
    flag_path = pathlib.Path(flag_path)
    if not flag_path.exists():
        return None
    try:
        data = json.loads(flag_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if data.get("resolved", True):
        return None
    return f"halted: unresolved naked position ticket={data.get('ticket')}: {data.get('detail')}"


def _protect_naked(broker, symbol, signal, pos, last_ret, sleep, flag_path, sl_clamped_points):
    """pos filled แต่ reconciled=False (sl/tp ไม่ติด) -> retry modify_sl <=3 ครั้ง (backoff) ->
    ถ้าติดระหว่างทาง คืน filled/reconciled=True ตามปกติ -> ถ้ายังเปลือยหมด 3 ครั้ง ปิดไม้ + verify ปิดจริง
    (re-fetch by magic เหมือน modify_sl ด้านบน) ก่อน claim สำเร็จ:
    - ปิดจริง (หายจาก positions) -> flag resolved=True (informational), status="protected"
    - ปิดไม่สำเร็จ/verify ไม่ได้ (close raise, re-fetch raise, หรือยังเจอ position) -> flag resolved=False
      (halt เข้าไม้ใหม่รอบถัดไปผ่าน _naked_halt_reason), status="unprotected" (ไม่ reuse "protected" —
      โกหกว่าปลอดภัยไม่ได้)."""
    ticket = int(getattr(pos, "ticket", 0))
    magic = getattr(pos, "magic", 0)
    for attempt in range(3):
        sleep(min(5, 2 ** attempt))
        try:
            broker.modify_sl(symbol, ticket, signal.sl, signal.target)
        except Exception:
            continue                                    # terminal ล่มชั่วคราว -> ลองรอบถัดไป
        fresh = _safe_find(broker, symbol, magic) or pos
        if _reconcile(fresh, signal):
            return _confirmed(fresh, signal, last_ret or RET_DONE, sl_clamped_points)
        pos = fresh

    fill = float(getattr(pos, "price_open", 0.0))
    is_buy = signal.action == "long"
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        broker.close_position(symbol, ticket, getattr(pos, "volume", signal.size), is_buy)
        still_naked = _find(broker, symbol, magic) is not None   # verify closed, don't trust the call alone
    except Exception:
        still_naked = True                              # close/verify failed -> assume worst, never claim success

    if still_naked:
        detail = f"{symbol} ticket={ticket}: sl/tp unreachable after 3 retries, close failed, still naked"
        _raise_naked_position_flag(flag_path, ticket=ticket, now_iso=now_iso, detail=detail, resolved=False)
        return ExecResult(status="unprotected", ticket=ticket, fill_price=fill,
                          slippage=fill - signal.entry, retcode=last_ret, reconciled=False,
                          reasons=[detail], sl_clamped_points=sl_clamped_points)

    detail = f"{symbol} ticket={ticket}: sl/tp unreachable after 3 retries"
    _raise_naked_position_flag(flag_path, ticket=ticket, now_iso=now_iso, detail=detail, resolved=True)
    return ExecResult(status="protected", ticket=ticket, fill_price=fill,
                      slippage=fill - signal.entry, retcode=last_ret, reconciled=False,
                      reasons=["naked position closed: sl/tp could not be attached after 3 retries"],
                      sl_clamped_points=sl_clamped_points)



def place(signal, *, key, broker, limits, state, symbol="XAUUSDm",   # ponytail: Exness gold symbol (locked broker); change if broker changes
          retries=3, sleep=time.sleep, confirm_tries=5, flag_path=None):
    """ยิง signal เป็นออเดอร์จริงแบบ idempotent + ยืนยันเข้าจริง. คืน ExecResult เสมอ."""
    gate = check(signal, limits, state)
    if not gate.ok:
        return ExecResult("skipped", None, None, 0.0, 0, False, list(gate.reasons))

    flag_path = flag_path or NAKED_POSITION_FLAG_PATH
    halt_reason = _naked_halt_reason(flag_path)   # ไม้เปลือยรอบก่อนปิดไม่สำเร็จ -> ห้ามเข้าไม้ใหม่จนคนเคลียร์
    if halt_reason:
        return ExecResult("skipped", None, None, 0.0, 0, False, [halt_reason])

    magic = magic_from_key(key)        # ระบุไม้ด้วย magic (int, ไม่ถูกตัด) ไม่ใช่ comment

    # idempotency: ไม้นี้ (magic เดียวกัน) เปิดอยู่แล้ว -> คืนของเดิม ไม่ยิงซ้ำ
    existing = _safe_find(broker, symbol, magic)
    if existing is not None:
        result = _confirmed(existing, signal, RET_DONE)
        if result.reconciled:
            return result
        return _protect_naked(broker, symbol, signal, existing, RET_DONE, sleep, flag_path, 0.0)

    try:
        vol = broker.normalize_volume(symbol, signal.size)   # Signal.size = lots -> ปัดเข้าสเต็ปโบรก
    except Exception:
        vol = signal.size                                    # normalize พัง (terminal ล่ม) -> ใช้ค่าดิบ; place() ต้องไม่ raise (INV)
    last_ret = 0
    sl_clamped_points = 0.0
    for attempt in range(retries):
        if attempt > 0:                          # idempotency holds across retries: a prior attempt
            prior = _safe_find(broker, symbol, magic)  # may have silently filled despite a requote ack
            if prior is not None:
                return _confirmed(prior, signal, RET_DONE)   # never send a 2nd order (no double-fire)
        try:
            req = broker.market_request(symbol=symbol, side=signal.action, volume=vol,
                                        sl=signal.sl, tp=signal.target, comment=key, magic=magic)  # fresh price each try
            sl_clamped_points = req.pop("_sl_clamped_points", 0.0)   # broker.py D-36 #2: visibility only, not part of the MT5 request
            res = broker.send(req)
            last_ret = getattr(res, "retcode", 0)
            if last_ret == RET_DONE:
                break
            if last_ret in RETRYABLE:
                sleep(min(5, 2 ** attempt))      # next attempt rebuilds request w/ refreshed price
                continue
            return ExecResult("rejected", None, None, 0.0, last_ret, False,
                              [f"retcode {last_ret}: {getattr(res, 'comment', '')}"],
                              sl_clamped_points=sl_clamped_points)
        except Exception:                        # timeout/ack หาย -> ไป confirm (อาจเข้าแล้ว)
            break

    # confirm: source of truth = positions_get (ไม่เชื่อ ack)
    for _ in range(confirm_tries):
        pos = _safe_find(broker, symbol, magic)
        if pos is not None:
            result = _confirmed(pos, signal, last_ret or RET_DONE, sl_clamped_points)
            if result.reconciled:
                return result
            return _protect_naked(broker, symbol, signal, pos, last_ret, sleep, flag_path, sl_clamped_points)
        sleep(0.5)

    # ไม่เจอใน positions หลัง confirm -> unconfirmed: ห้ามยิงซ้ำ (อาจค้างใน server)
    return ExecResult("unconfirmed", None, None, 0.0, last_ret, False,
                      ["sent but not found in positions; manual check"],
                      sl_clamped_points=sl_clamped_points)
