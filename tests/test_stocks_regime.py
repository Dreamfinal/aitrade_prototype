"""market regime — ถ้ากฎนี้พัง discipline-gate จะปล่อยไม้ผ่านตอนตลาดขาลง"""

from stocks.regime import decide


def test_uptrend_broad_allows_entry():
    rec, _ = decide(spy_above_ma200=True, breadth_pct=68.0)  # ของจริง 2026-07-11
    assert rec == "NEW_ENTRY_ALLOWED"


def test_uptrend_but_narrow_reduces_only():
    """ดัชนีขึ้นแต่หุ้นส่วนใหญ่ร่วง = ขาขึ้นเปราะ ห้ามเปิดไม้ใหม่เต็มที่"""
    rec, _ = decide(spy_above_ma200=True, breadth_pct=25.0)
    assert rec == "REDUCE_ONLY"


def test_downtrend_forces_cash():
    rec, _ = decide(spy_above_ma200=False, breadth_pct=90.0)  # breadth สูงก็ไม่ช่วย
    assert rec == "CASH_PRIORITY"


def test_breadth_exactly_at_threshold_allows():
    rec, _ = decide(spy_above_ma200=True, breadth_pct=40.0)
    assert rec == "NEW_ENTRY_ALLOWED"
