"""FakeBroker — สคริปต์ผล order_send + positions ให้เทสต์ execution โดยไม่แตะ MT5 จริง."""


class FakeResult:
    def __init__(self, retcode, order=0, price=0.0, comment=""):
        self.retcode = retcode
        self.order = order
        self.price = price
        self.comment = comment


class FakePosition:
    def __init__(self, ticket, volume, price_open, sl, tp, comment, magic=0, type=0):
        self.ticket = ticket
        self.volume = volume
        self.price_open = price_open
        self.sl = sl
        self.tp = tp
        self.comment = comment      # โบรกจริงตัดสั้น (Exness 16 ตัว) — ไม่ใช้ระบุไม้
        self.magic = magic          # int ระบุไม้ (ไม่ถูกตัด)
        self.type = type            # 0=buy 1=sell (POSITION_TYPE_*)


class FakeBroker:
    """send_results = คิวผลตอบ order_send (pop ทีละตัว); ใส่ None = จำลอง timeout/ไม่ตอบ.
    positions_after = list ของ FakePosition ที่ positions() คืน (set ได้ระหว่างเทส).
    close_fails=True = จำลอง close_position สั่งปิดไม่สำเร็จแบบเงียบ (order_send -> None, broker.py:137
    last_error -2) — ไม่ raise, แค่ไม่ตัด position ออกจาก positions_after (ไม้ยังเปลือยจริง)."""
    def __init__(self, send_results=None, positions_after=None, tick=None, close_fails=False):
        self.send_results = list(send_results or [])
        self.positions_after = list(positions_after or [])
        self._tick = tick or {"bid": 4000.0, "ask": 4000.2}
        self.close_fails = close_fails
        self.sent = []
        self.modified = []
        self.closed = []

    def tick(self, symbol):
        return self._tick

    def send(self, request):
        self.sent.append(request)
        if not self.send_results:
            return FakeResult(10009, order=1, price=4000.2)   # default DONE
        r = self.send_results.pop(0)
        if r is None:
            raise TimeoutError("no response")                 # network/timeout
        return r

    def positions(self, symbol):
        return list(self.positions_after)

    def realized_pnl_since(self, ts):
        return 0.0

    def symbol_info(self, symbol):
        return {"point": 0.01, "digits": 2, "volume_min": 0.01,
                "volume_step": 0.01, "volume_max": 100.0, "filling_mode": 1}

    def modify_sl(self, symbol, ticket, new_sl, tp):
        self.modified.append({"symbol": symbol, "ticket": ticket, "sl": new_sl, "tp": tp})
        return FakeResult(10009)

    def close_position(self, symbol, ticket, volume, is_buy):
        self.closed.append({"symbol": symbol, "ticket": ticket, "volume": volume, "is_buy": is_buy})
        if self.close_fails:
            return None                     # order_send -> None, silent fail; position stays open
        self.positions_after = [p for p in self.positions_after if getattr(p, "ticket", None) != ticket]
        return FakeResult(10009)

    def normalize_volume(self, symbol, volume):
        return volume                                   # เทส: ไม่ปัด (พิสูจน์ logic อื่น)

    def market_request(self, *, symbol, side, volume, sl, tp, comment, deviation=20, magic=0):
        return {"symbol": symbol, "side": side, "volume": volume,
                "sl": sl, "tp": tp, "comment": comment, "magic": magic}  # echo ที่ test ตรวจได้
