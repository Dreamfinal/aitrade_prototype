"""MT5Broker — จุดเดียวที่แตะ order path ของ MT5 (order_send/positions_get/tick).

Lazy MT5 import (mirror data_provider.mt5_provider): import โมดูลนี้ headless ได้, ต่อ MT5
เฉพาะตอนใช้จริง. เทสต์ inject mt5 ปลอม -> ไม่มีเทสต์ไหนแตะ terminal จริง (เงินไม่ออก)."""


def _clamp_stops(info, is_buy, price, sl, tp):
    """ขยาย SL/TP ออกถ้าชิดราคาเกิน broker min distance (ไม่งั้น order_send -> 10016 Invalid stops).
    min = (stops_level + freeze_level + spread + buffer) * point วัดจาก entry; รวม spread เพราะ
    ฝั่ง close (ask ของ sell) ห่างจาก bid = spread (demo Exness บังคับทั้งที่ stops_level=0).
    ponytail: ขยาย SL = เพิ่ม risk เกินที่ signal ตั้งใจ — ยอมแลกให้ signal ที่ valid ยิงออก (ดีกว่า
    reject ทิ้ง) เพราะ engine ใช้ stop กว้างระดับ ATR แทบไม่แตะเพดานนี้; revisit ก่อนเงินจริงถ้าเพิ่มกลยุทธ์ stop ชิด.

    คืน (sl, tp, clamped_points) — D-36 #2: point ที่ขยายไปมากสุด (SL หรือ TP) ให้ market_request
    ส่งต่อเป็น visibility field (เสี่ยงเกิน 1% เงียบ ๆ ต้องเห็นใน ExecResult/log, ไม่ต้องทำ report แยก)."""
    if info is None or not price:
        return sl, tp, 0.0
    point = getattr(info, "point", 0.0) or 0.0
    if not point:
        return sl, tp, 0.0
    orig_sl, orig_tp = sl, tp
    d = getattr(info, "digits", 2)
    lvl = max(getattr(info, "trade_stops_level", 0), getattr(info, "trade_freeze_level", 0))
    min_dist = (lvl + getattr(info, "spread", 0) + 2) * point     # +2 point buffer
    if is_buy:
        if sl and price - sl < min_dist:
            sl = round(price - min_dist, d)
        if tp and tp - price < min_dist:
            tp = round(price + min_dist, d)
    else:
        if sl and sl - price < min_dist:
            sl = round(price + min_dist, d)
        if tp and price - tp < min_dist:
            tp = round(price - min_dist, d)
    moved = max(abs(sl - orig_sl), abs(tp - orig_tp))
    clamped_points = round(moved / point, 1) if moved else 0.0
    return sl, tp, clamped_points


class MT5Broker:
    def __init__(self, mt5=None):
        self._mt5 = mt5            # injected in tests; None -> lazy-load the real module

    def _m(self):
        if self._mt5 is None:
            import MetaTrader5 as mt5   # lazy: keep terminal off the import path
            self._mt5 = mt5
        return self._mt5

    def account_is_real(self):
        """True ถ้าบัญชีที่ terminal login เป็นเงินจริง (ACCOUNT_TRADE_MODE_REAL=2). อ่านไม่ได้ -> False."""
        m = self._m()
        a = m.account_info()
        return a is not None and a.trade_mode == m.ACCOUNT_TRADE_MODE_REAL

    def tick(self, symbol):
        """{'bid','ask'} ราคาปัจจุบัน หรือ None ถ้าไม่มี."""
        t = self._m().symbol_info_tick(symbol)
        return None if t is None else {"bid": t.bid, "ask": t.ask}

    def send(self, request):
        """order_send ดิบ — ส่ง request dict, คืน result object (มี .retcode/.order/.price/.comment)."""
        return self._m().order_send(request)

    def positions(self, symbol):
        """positions_get(symbol=...) -> list (เป็น tuple จาก MT5; ว่าง -> [])."""
        return list(self._m().positions_get(symbol=symbol) or [])

    def symbol_info(self, symbol):
        """{'volume_min','volume_step','volume_max','filling_mode','digits','point'} หรือ None."""
        i = self._m().symbol_info(symbol)
        return None if i is None else {
            "volume_min": i.volume_min, "volume_step": i.volume_step,
            "volume_max": i.volume_max, "filling_mode": i.filling_mode,
            "digits": i.digits, "point": getattr(i, "point", None)}

    def modify_sl(self, symbol, ticket, new_sl, tp):
        """เลื่อน SL ของไม้ที่เปิดอยู่ (TRADE_ACTION_SLTP). ส่ง tp เดิมไปด้วยกัน MT5 ล้าง TP เป็น 0."""
        mt5 = self._m()
        return mt5.order_send({"action": mt5.TRADE_ACTION_SLTP, "symbol": symbol,
                               "position": ticket, "sl": new_sl, "tp": tp})

    def close_position(self, symbol, ticket, volume, is_buy):
        """ปิด position ทันทีด้วย deal ฝั่งตรงข้าม (TRADE_ACTION_DEAL + position ticket ระบุไม้ที่จะปิด).
        D-36 #1: ทางเดียวที่ execution.place() มีให้เลิกถือไม้เปลือย (sl/tp ติดไม่ได้แม้ retry)."""
        mt5 = self._m()
        t = mt5.symbol_info_tick(symbol)
        price = (t.bid if is_buy else t.ask) if t is not None else 0.0   # close a buy at bid, a sell at ask
        return mt5.order_send({
            "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": volume,
            "type": mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY,
            "position": ticket, "price": price, "deviation": 20,
            "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_IOC,
        })

    def normalize_volume(self, symbol, volume):
        """ปัด volume เป็นล็อตจริง: round เข้า step แล้ว clamp [min,max]. ไม่มี info/step=0 -> คืนเดิม."""
        info = self.symbol_info(symbol)
        if not info or not info["volume_step"]:
            return volume
        step = info["volume_step"]
        v = round(volume / step) * step
        v = max(info["volume_min"], min(v, info["volume_max"]))
        return round(v, 8)

    def realized_pnl_since(self, ts):
        """ผลรวม profit+swap+commission ของ deal ตั้งแต่ unix ts ถึงตอนนี้. ไม่มี deal -> 0.0."""
        import datetime
        deals = self._m().history_deals_get(
            datetime.datetime.fromtimestamp(ts), datetime.datetime.now())
        if not deals:
            return 0.0
        return float(sum(d.profit + d.swap + d.commission for d in deals))

    def market_request(self, *, symbol, side, volume, sl, tp, comment, deviation=20, magic=0):
        """request order_send จริงของ MT5: enum + price จาก tick + filling mode ที่โบรกอนุญาต.
        side: 'long'|'short'. ราคา deal = ask(buy)/bid(sell). ไม่มี tick -> price 0.0 (โบรกจะ reject เอง).
        ensure symbol อยู่ Market Watch (real: ถ้าซ่อน -> tick None -> reject) + ขยาย SL/TP กัน 10016."""
        mt5 = self._m()
        mt5.symbol_select(symbol, True)       # real: symbol อาจไม่อยู่ Market Watch -> tick None; idempotent
        is_buy = side == "long"
        t = mt5.symbol_info_tick(symbol)
        price = (t.ask if is_buy else t.bid) if t is not None else 0.0
        filling = mt5.ORDER_FILLING_IOC
        info = mt5.symbol_info(symbol)
        if info is not None:
            fm = info.filling_mode            # bitmask: 1=FOK, 2=IOC (SYMBOL_FILLING_*)
            if fm & 1:
                filling = mt5.ORDER_FILLING_FOK
            elif fm & 2:
                filling = mt5.ORDER_FILLING_IOC
        sl, tp, clamped_points = _clamp_stops(info, is_buy, price, sl, tp)   # widen ถ้าชิดราคาเกิน broker min (10016)
        req = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": volume,
            "type": mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL,
            "price": price, "sl": sl, "tp": tp, "deviation": deviation,
            "magic": magic, "comment": comment[:29],   # ponytail: MT5 binding rejects comment >29 chars (order_send -> None, last_error -2); identity = magic so truncation is harmless
            "type_time": mt5.ORDER_TIME_GTC, "type_filling": filling,
        }
        if clamped_points:   # D-36 #2: visibility only — execution.place() pops this before send() (not a real MT5 request field)
            req["_sl_clamped_points"] = clamped_points
        return req
