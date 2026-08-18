"""lock-profit: เลื่อน SL ไปจุดกำไร "ครั้งเดียว" เมื่อไม้กำไรถึง trigger (ไม่ใช่ trailing)."""
from body.manage import lock_profit_sl, manage_positions
from tests.body.fakes import FakeBroker, FakePosition

# gold: point 0.01, entry 4000.00; trigger 20 จุด = +0.20, lock 3 จุด = SL ที่ 4000.03
PT = 0.01


# ---- pure lock_profit_sl ----

def test_long_at_trigger_returns_locked_sl():
    sl = lock_profit_sl(is_buy=True, entry=4000.00, current_price=4000.20, current_sl=3990.0,
                        point=PT, trigger_pts=20, lock_pts=3)
    assert sl == 4000.03                              # entry + 3*point (ล็อกกำไร 3 จุด)


def test_long_below_trigger_returns_none():
    sl = lock_profit_sl(is_buy=True, entry=4000.00, current_price=4000.19, current_sl=3990.0,
                        point=PT, trigger_pts=20, lock_pts=3)
    assert sl is None                                 # กำไร 19 จุด < trigger 20 -> ยังไม่ขยับ


def test_long_already_locked_returns_none():
    # SL อยู่ที่ 4000.03 แล้ว (>= target) -> one-shot ไม่ขยับซ้ำ ไม่ trail ตามราคา
    sl = lock_profit_sl(is_buy=True, entry=4000.00, current_price=4000.50, current_sl=4000.03,
                        point=PT, trigger_pts=20, lock_pts=3)
    assert sl is None


def test_long_no_stop_yet_moves_when_triggered():
    sl = lock_profit_sl(is_buy=True, entry=4000.00, current_price=4000.20, current_sl=0.0,
                        point=PT, trigger_pts=20, lock_pts=3)
    assert sl == 4000.03                              # SL=0 (ไม่มี stop) + ถึง trigger -> ตั้งให้


def test_short_at_trigger_returns_locked_sl():
    sl = lock_profit_sl(is_buy=False, entry=4000.00, current_price=3999.80, current_sl=4010.0,
                        point=PT, trigger_pts=20, lock_pts=3)
    assert sl == 3999.97                              # entry - 3*point


# ---- manage_positions (never-raise integration) ----

def test_manage_moves_sl_on_profitable_long():
    b = FakeBroker(tick={"bid": 4000.20, "ask": 4000.22})
    b.positions_after = [FakePosition(ticket=555, volume=0.1, price_open=4000.00,
                                      sl=3990.0, tp=4080.0, comment="rex", magic=7, type=0)]
    moved = manage_positions(b, "XAUUSDm", trigger_pts=20, lock_pts=3)
    assert len(moved) == 1 and moved[0]["ticket"] == 555
    assert b.modified == [{"symbol": "XAUUSDm", "ticket": 555, "sl": 4000.03, "tp": 4080.0}]


def test_manage_skips_position_below_trigger():
    b = FakeBroker(tick={"bid": 4000.10, "ask": 4000.12})       # กำไร 10 จุด < 20
    b.positions_after = [FakePosition(ticket=555, volume=0.1, price_open=4000.00,
                                      sl=3990.0, tp=4080.0, comment="rex", type=0)]
    moved = manage_positions(b, "XAUUSDm", trigger_pts=20, lock_pts=3)
    assert moved == [] and b.modified == []


def test_manage_never_raises_on_bad_broker():
    moved = manage_positions(object(), "XAUUSDm", trigger_pts=20, lock_pts=3)
    assert moved == []                                # broker พัง -> ไม่ crash runner
