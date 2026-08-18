"""🔒 lock-profit — เลื่อน SL ไป "จุดที่กำไร" ครั้งเดียวเมื่อไม้กำไรถึง trigger.

ไม่ใช่ trailing: SL ขยับไปจุดล็อก (entry ± lock_pts) ครั้งเดียวแล้วนิ่ง ไม่วิ่งตามราคาต่อ.
ตัวเลขเป็น "จุด" ของโบรก (point) เช่น ทอง 2 หลัก point=0.01 -> 20 จุด = 0.20.
manage_positions never-raise (เหมือน execution) — broker/terminal พังต้องไม่ทำ runner ตาย."""


def lock_profit_sl(*, is_buy, entry, current_price, current_sl, point, trigger_pts, lock_pts):
    """กำไรถึง trigger_pts -> คืน SL ใหม่ที่ entry ± lock_pts (ล็อกกำไร). ยังไม่ถึง/ล็อกแล้ว -> None.
    ล็อกแล้ว = SL อยู่ฝั่งกำไรเท่ากับ/ดีกว่า target -> ไม่ขยับซ้ำ (one-shot ไม่ trail)."""
    # round 6dp กัน float dust ที่ boundary (4000.20-4000.00 ไม่ลงตัวเป๊ะใน double)
    profit_pts = round(((current_price - entry) if is_buy else (entry - current_price)) / point, 6)
    if profit_pts < trigger_pts:
        return None
    target = round(entry + lock_pts * point if is_buy else entry - lock_pts * point, 8)
    if current_sl:                                      # 0/None = ยังไม่มี stop -> ต้องตั้ง
        locked = current_sl >= target if is_buy else current_sl <= target
        if locked:
            return None
    return target


def manage_positions(broker, symbol, *, trigger_pts, lock_pts):
    """สแกนไม้เปิด -> ถ้ากำไรถึง trigger เลื่อน SL ล็อกกำไรครั้งเดียว. never-raise. คืน list ไม้ที่ขยับ."""
    moved = []
    try:
        info = broker.symbol_info(symbol)
        if not info or not info.get("point"):
            return moved
        point, digits = info["point"], info["digits"]
        t = broker.tick(symbol)
        if not t:
            return moved
        for p in broker.positions(symbol):
            is_buy = getattr(p, "type", 0) == 0
            cur = t["bid"] if is_buy else t["ask"]      # ราคาฝั่งปิดไม้ (กำไรจริงที่ออกได้)
            new_sl = lock_profit_sl(is_buy=is_buy, entry=p.price_open, current_price=cur,
                                    current_sl=p.sl, point=point,
                                    trigger_pts=trigger_pts, lock_pts=lock_pts)
            if new_sl is None:
                continue
            new_sl = round(new_sl, digits)
            # ponytail: ถ้า broker min-distance reject (10016) modify จะคืน retcode error -> log ไว้
            # รอบหน้าลองใหม่ (SL ยังไม่ขยับ); ไม่ clamp ที่นี่ เพราะ lock อยู่ในกำไรห่างราคาพออยู่แล้ว
            res = broker.modify_sl(symbol, p.ticket, new_sl, p.tp)
            moved.append({"ticket": p.ticket, "new_sl": new_sl,
                          "retcode": getattr(res, "retcode", None)})
    except Exception:
        pass
    return moved
