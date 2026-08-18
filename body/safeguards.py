"""Pure safety gate (W1–W3.2) — ตรวจ Signal ก่อนแตะ MT5. ไม่ผ่าน -> execution skip.

reasons รวมทุกข้อที่ละเมิด (ไม่ short-circuit) — คน/AI เห็นเหตุผลครบว่าทำไมไม่ยิง (fail-closed).
limits/state ฉีดเข้ามา (ไม่อ่าน config/disk เอง) -> deterministic + เทสต์ง่าย."""
from collections import namedtuple

Result = namedtuple("Result", "ok reasons")


def check(signal, limits, state):
    """Signal × limits × state -> Result(ok, reasons). reuse autotrade.state สำหรับ source ค่า state."""
    reasons = []

    if state.get("kill_switch"):                                    # W3.2 kill-switch
        reasons.append("kill_switch: trading halted")

    # hard guard: ตั้งใจ demo แต่ terminal login บัญชีเงินจริง = ลืมสลับ -> กันยิงเงินจริงโดยไม่ตั้งใจ
    if limits.get("mode") != "real" and state.get("account_is_real"):
        reasons.append("mode_guard: mode=demo แต่ terminal เป็นบัญชี REAL — ตั้ง AITRADE_MODE=real ถ้าตั้งใจ")

    if signal.action not in ("long", "short") or not signal.size > 0:   # flat/size 0 = ไม่มีไม้ให้ยิง
        reasons.append(f"flat-or-zero-size: action={signal.action} size={signal.size}")
        return Result(ok=False, reasons=reasons)                    # ตรวจต่อไม่มีความหมาย

    if signal.size > limits["max_lot"]:                             # W2 max lot
        reasons.append(f"max_lot: {signal.size} > {limits['max_lot']}")

    if state.get("loss_today", 0.0) >= limits["max_loss_today"]:    # W2 max loss/วัน
        reasons.append(f"max_loss: loss_today {state.get('loss_today', 0.0)} >= {limits['max_loss_today']}")

    # W3.1 sanity: sl/tp ต้องอยู่ถูกฝั่งของ entry ตาม action
    if signal.action == "long" and not (signal.sl < signal.entry < signal.target):
        reasons.append(f"sl/target side: long ต้อง sl<entry<target ({signal.sl}/{signal.entry}/{signal.target})")
    if signal.action == "short" and not (signal.target < signal.entry < signal.sl):
        reasons.append(f"sl/target side: short ต้อง target<entry<sl ({signal.target}/{signal.entry}/{signal.sl})")

    # W3.1 ราคาเพี้ยน: entry ห่าง market เกิน max_price_dev_pct -> ค้าง/ราคาเก่า
    mkt = state.get("market_price")
    if mkt and signal.entry > 0:
        dev = abs(signal.entry - mkt) / mkt
        if dev > limits["max_price_dev_pct"]:
            reasons.append(f"price_dev: |{signal.entry}-{mkt}|/{mkt}={dev:.3f} > {limits['max_price_dev_pct']}")

    return Result(ok=not reasons, reasons=reasons)
