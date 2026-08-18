from body.safeguards import check
from smartmoney.sizing import Signal

LIMITS = {"max_lot": 1.0, "max_loss_today": 500.0, "max_price_dev_pct": 0.02, "mode": "demo"}
STATE = {"kill_switch": False, "loss_today": 0.0, "market_price": 4000.0}


def _long(size=0.1, entry=4000.0, sl=3960.0, target=4080.0):
    return Signal("long", size, entry, sl, target, 2.0)


def test_clean_long_passes():
    assert check(_long(), LIMITS, STATE).ok


def test_kill_switch_blocks():
    r = check(_long(), LIMITS, {**STATE, "kill_switch": True})
    assert not r.ok and any("kill_switch" in x for x in r.reasons)


def test_oversize_lot_blocks():
    r = check(_long(size=5.0), LIMITS, STATE)
    assert not r.ok and any("max_lot" in x for x in r.reasons)


def test_daily_loss_cap_blocks():
    r = check(_long(), LIMITS, {**STATE, "loss_today": 600.0})
    assert not r.ok and any("max_loss" in x for x in r.reasons)


def test_flat_signal_blocks():
    r = check(Signal("flat", 0.0, 4000, 4000, 4000, 0.0), LIMITS, STATE)
    assert not r.ok and any("flat" in x or "size" in x for x in r.reasons)


def test_sl_on_wrong_side_for_long_blocks():
    # long: sl ต้องต่ำกว่า entry, target ต้องสูงกว่า — ใส่กลับด้านต้องโดนจับ
    r = check(_long(sl=4080.0, target=3960.0), LIMITS, STATE)
    assert not r.ok and any("sl" in x or "target" in x for x in r.reasons)


def test_sl_on_wrong_side_for_short_blocks():
    # short: target ต้องต่ำกว่า entry, sl ต้องสูงกว่า — ใส่กลับด้านต้องโดนจับ
    bad = Signal("short", 0.1, 4000.0, 3960.0, 4080.0, 2.0)   # sl<entry<target = ผิดสำหรับ short
    r = check(bad, LIMITS, STATE)
    assert not r.ok and any("sl" in x or "target" in x for x in r.reasons)


def test_clean_short_passes():
    # short ที่ถูกต้อง: target<entry<sl
    good = Signal("short", 0.1, 4000.0, 4040.0, 3920.0, 2.0)
    assert check(good, LIMITS, STATE).ok


def test_price_far_from_market_blocks():
    # entry ห่าง market เกิน 2% -> ราคาเพี้ยน/ค้าง -> บล็อก
    r = check(_long(entry=4000.0), LIMITS, {**STATE, "market_price": 4200.0})
    assert not r.ok and any("price_dev" in x for x in r.reasons)


def test_all_breaches_aggregate():
    r = check(_long(size=5.0), LIMITS, {**STATE, "kill_switch": True, "loss_today": 600.0})
    assert len(r.reasons) >= 3


def test_demo_mode_on_real_account_blocks():
    # mode=demo (default) แต่ terminal login บัญชีเงินจริง -> ลืมสลับ -> ห้ามยิงเด็ดขาด
    r = check(_long(), LIMITS, {**STATE, "account_is_real": True})
    assert not r.ok and any("mode_guard" in x for x in r.reasons)


def test_real_mode_on_real_account_passes():
    # ตั้งใจ real + บัญชีจริง -> ตรงกัน -> ผ่าน
    r = check(_long(), {**LIMITS, "mode": "real"}, {**STATE, "account_is_real": True})
    assert r.ok


def test_demo_mode_on_demo_account_passes():
    # demo + บัญชี demo -> ตรงกัน -> ผ่าน (กรณีปกติตอนนี้)
    assert check(_long(), LIMITS, {**STATE, "account_is_real": False}).ok
