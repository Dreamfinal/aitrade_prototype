import pytest
from smartmoney.base import scale_forecast, cap_forecast
from smartmoney.symbol import gold_cot_code, MARKET

def test_cap_clamps_to_plus_minus_20():
    assert cap_forecast(35.0) == 20.0
    assert cap_forecast(-99.0) == -20.0
    assert cap_forecast(7.5) == 7.5

def test_cap_custom_limit():
    assert cap_forecast(5.0, cap=3.0) == 3.0

def test_scale_multiplies_then_caller_caps():
    # raw 3 * scalar 4.1 = 12.3 (ภายในช่วง, ไม่ถูก cap ที่ขั้น scale)
    assert scale_forecast(3.0, 4.1) == pytest.approx(12.3)

def test_gold_cot_code():
    assert gold_cot_code() == "088691"   # CFTC Gold (legacy futures-only)
    assert MARKET == "XAUUSD"
