"""map instrument -> CFTC COT market code. เฟสนี้ทองตัวเดียว."""
MARKET = "XAUUSD"
# CFTC commodity code: GOLD - COMMODITY EXCHANGE INC. (legacy futures-only)
_GOLD_COT_CODE = "088691"

def gold_cot_code() -> str:
    return _GOLD_COT_CODE
