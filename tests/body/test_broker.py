def test_importing_broker_does_not_eagerly_import_mt5():
    # lazy: a fresh broker has NOT loaded MetaTrader5 (import lives inside _m(), called at use time)
    from body.broker import MT5Broker
    assert MT5Broker(mt5=None)._mt5 is None


def test_broker_send_delegates_to_injected_mt5():
    calls = {}

    class FakeMt5:
        def order_send(self, req):
            calls["req"] = req
            return "RESULT"
        def positions_get(self, **kw):
            calls["pos"] = kw
            return []
        def symbol_info_tick(self, sym):
            return type("T", (), {"bid": 1.0, "ask": 2.0})()

    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    assert b.send({"x": 1}) == "RESULT"
    assert calls["req"] == {"x": 1}
    assert b.positions("XAUUSD") == []
    assert calls["pos"] == {"symbol": "XAUUSD"}
    assert b.tick("XAUUSD") == {"bid": 1.0, "ask": 2.0}


def test_normalize_volume_rounds_to_step_and_clamps():
    class Info:
        volume_min, volume_step, volume_max, filling_mode, digits = 0.01, 0.01, 10.0, 2, 2
    class FakeMt5:
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    assert b.normalize_volume("XAUUSD", 0.123) == 0.12     # round to 0.01 step
    assert b.normalize_volume("XAUUSD", 0.004) == 0.01     # clamp up to min
    assert b.normalize_volume("XAUUSD", 999) == 10.0       # clamp to max


def test_market_request_uses_mt5_enums_and_price():
    class Tick: bid, ask = 4000.0, 4000.5
    class Info: filling_mode = 2
    sel = {}
    class FakeMt5:
        TRADE_ACTION_DEAL = 1; ORDER_TYPE_BUY = 0; ORDER_TYPE_SELL = 1
        ORDER_TIME_GTC = 0; ORDER_FILLING_IOC = 1; ORDER_FILLING_FOK = 2
        def symbol_select(self, s, v): sel["call"] = (s, v)
        def symbol_info_tick(self, s): return Tick()
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    req = b.market_request(symbol="XAUUSD", side="long", volume=0.1,
                           sl=3960.0, tp=4080.0, comment="rex-x")
    assert req["action"] == 1 and req["type"] == 0        # DEAL + BUY enums
    assert req["price"] == 4000.5                         # buy at ask
    assert req["type_filling"] == 1                       # IOC (filling_mode bit 2)
    assert req["comment"] == "rex-x"
    assert sel["call"] == ("XAUUSD", True)                # symbol pulled into Market Watch


def test_market_request_widens_too_close_stops():
    # regression: SL/TP ชิดราคาเกิน broker min -> order_send 10016. ต้องถูกขยายออกก่อนส่ง.
    class Tick: bid, ask = 4000.0, 4000.24
    class Info:
        filling_mode = 2; point = 0.001; digits = 3; spread = 240
        trade_stops_level = 0; trade_freeze_level = 0
    class FakeMt5:
        TRADE_ACTION_DEAL = 1; ORDER_TYPE_BUY = 0; ORDER_TYPE_SELL = 1
        ORDER_TIME_GTC = 0; ORDER_FILLING_IOC = 1; ORDER_FILLING_FOK = 2
        def symbol_select(self, s, v): pass
        def symbol_info_tick(self, s): return Tick()
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    min_dist = (0 + 240 + 2) * 0.001                      # 0.242 from entry (bid 4000.0)
    req = b.market_request(symbol="XAUUSDm", side="short", volume=0.01,
                           sl=4000.001, tp=3999.999, comment="x")   # both 1 point away = too close
    assert req["sl"] >= 4000.0 + min_dist - 1e-9          # SL widened above min
    assert req["tp"] <= 4000.0 - min_dist + 1e-9          # TP widened below min


def test_market_request_widened_stops_expose_clamped_points():
    # D-36 #2: การขยาย SL/TP ต้องมองเห็นได้ (เสี่ยงเกิน 1% เงียบ ๆ) — market_request แปะ _sl_clamped_points
    class Tick: bid, ask = 4000.0, 4000.24
    class Info:
        filling_mode = 2; point = 0.001; digits = 3; spread = 240
        trade_stops_level = 0; trade_freeze_level = 0
    class FakeMt5:
        TRADE_ACTION_DEAL = 1; ORDER_TYPE_BUY = 0; ORDER_TYPE_SELL = 1
        ORDER_TIME_GTC = 0; ORDER_FILLING_IOC = 1; ORDER_FILLING_FOK = 2
        def symbol_select(self, s, v): pass
        def symbol_info_tick(self, s): return Tick()
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    req = b.market_request(symbol="XAUUSDm", side="short", volume=0.01,
                           sl=4000.001, tp=3999.999, comment="x")
    assert req["_sl_clamped_points"] > 0


def test_market_request_untouched_stops_carry_no_clamp_key():
    # ไม่ขยาย -> ไม่แปะ key เลย (ไม่ใช่ field ของ MT5 order request จริง ต้อง pop ทิ้งก่อน send เสมอ)
    class Tick: bid, ask = 4000.0, 4000.24
    class Info:
        filling_mode = 2; point = 0.001; digits = 3; spread = 240
        trade_stops_level = 0; trade_freeze_level = 0
    class FakeMt5:
        TRADE_ACTION_DEAL = 1; ORDER_TYPE_BUY = 0; ORDER_TYPE_SELL = 1
        ORDER_TIME_GTC = 0; ORDER_FILLING_IOC = 1; ORDER_FILLING_FOK = 2
        def symbol_select(self, s, v): pass
        def symbol_info_tick(self, s): return Tick()
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    req = b.market_request(symbol="XAUUSDm", side="short", volume=0.01,
                           sl=4050.0, tp=3900.0, comment="x")   # ห่างมาก ไม่ชน min_dist
    assert "_sl_clamped_points" not in req


def test_close_position_builds_opposite_side_deal():
    sent = {}
    class Tick: bid, ask = 4000.0, 4000.24
    class FakeMt5:
        TRADE_ACTION_DEAL = 1; ORDER_TYPE_BUY = 0; ORDER_TYPE_SELL = 1
        ORDER_TIME_GTC = 0; ORDER_FILLING_IOC = 1
        def symbol_info_tick(self, s): return Tick()
        def order_send(self, req): sent["req"] = req; return "OK"
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    assert b.close_position("XAUUSDm", 555, 0.1, True) == "OK"    # closing a BUY
    assert sent["req"]["type"] == 1                                # -> SELL deal
    assert sent["req"]["position"] == 555
    assert sent["req"]["price"] == 4000.0                          # close a buy at bid
    assert sent["req"]["volume"] == 0.1


def test_market_request_keeps_wide_stops_untouched():
    # stop กว้างพออยู่แล้ว (engine ATR-based) -> ไม่แตะ
    class Tick: bid, ask = 4000.0, 4000.24
    class Info:
        filling_mode = 2; point = 0.001; digits = 3; spread = 240
        trade_stops_level = 0; trade_freeze_level = 0
    class FakeMt5:
        TRADE_ACTION_DEAL = 1; ORDER_TYPE_BUY = 0; ORDER_TYPE_SELL = 1
        ORDER_TIME_GTC = 0; ORDER_FILLING_IOC = 1; ORDER_FILLING_FOK = 2
        def symbol_select(self, s, v): pass
        def symbol_info_tick(self, s): return Tick()
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    req = b.market_request(symbol="XAUUSDm", side="short", volume=0.01,
                           sl=4050.0, tp=3900.0, comment="x")   # ห่างมาก
    assert req["sl"] == 4050.0 and req["tp"] == 3900.0


def test_symbol_info_exposes_point():
    class Info:
        volume_min, volume_step, volume_max, filling_mode, digits, point = 0.01, 0.01, 10.0, 2, 2, 0.01
    class FakeMt5:
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    assert MT5Broker(mt5=FakeMt5()).symbol_info("XAUUSD")["point"] == 0.01


def test_modify_sl_builds_sltp_request():
    sent = {}
    class FakeMt5:
        TRADE_ACTION_SLTP = 6
        def order_send(self, req): sent["req"] = req; return "OK"
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    assert b.modify_sl("XAUUSDm", 555, 4000.03, 4080.0) == "OK"
    assert sent["req"] == {"action": 6, "symbol": "XAUUSDm",
                           "position": 555, "sl": 4000.03, "tp": 4080.0}   # tp preserved (ไม่ล้าง TP)


def test_market_request_truncates_long_comment_to_29():
    # regression: MT5 binding rejects comment >29 chars (order_send -> None, last_error -2).
    # identity = magic, so a long key must be truncated before send (not block the order).
    class Tick: bid, ask = 4000.0, 4000.5
    class Info: filling_mode = 2
    class FakeMt5:
        TRADE_ACTION_DEAL = 1; ORDER_TYPE_BUY = 0; ORDER_TYPE_SELL = 1
        ORDER_TIME_GTC = 0; ORDER_FILLING_IOC = 1; ORDER_FILLING_FOK = 2
        def symbol_select(self, s, v): pass
        def symbol_info_tick(self, s): return Tick()
        def symbol_info(self, s): return Info()
    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    long_key = "rex-XAUUSDm-livetest-1782789999"   # 31 chars -> would be rejected raw
    req = b.market_request(symbol="XAUUSDm", side="short", volume=0.01,
                           sl=4050.0, tp=3900.0, comment=long_key)
    assert len(req["comment"]) <= 29
    assert req["comment"] == long_key[:29]
