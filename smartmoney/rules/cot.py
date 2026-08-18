"""COT index: normalize net position ของกลุ่มเทรดเดอร์เทียบ min-max ในกรอบเวลา.
0 = short สุดในกรอบ, 100 = long สุดในกรอบ, 50 = กลาง."""
import io
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import urlopen

import pandas as pd

from smartmoney.base import cap_forecast, scale_forecast
from smartmoney.symbol import gold_cot_code


def cot_index(net_series: pd.Series, window: int = 156) -> float:
    s = net_series.dropna().tail(window)
    lo, hi = s.min(), s.max()
    if hi == lo:
        return 50.0
    latest = s.iloc[-1]
    return float((latest - lo) / (hi - lo) * 100.0)


# index 0..100 -> center 50 -> raw -1..+1 -> scale ~ (20/1) ให้ขอบแตะ ±20
_INDEX_SCALAR = 20.0

# ทิศต่อกลุ่ม (Wave5 backtest ตัดสิน): commercials = hedgers (ผู้ผลิตทอง short) -> สุดขั้ว = CONTRARIAN
# จึง FADE (sign -1); noncommercials = speculators สายเทรนด์ -> FOLLOW (sign +1).
# follow="commercial" + fade คือ config ที่ผ่าน backtest ดีสุด (cot-only +91% vs +(-109%) ตอนตามทิศเดิม)
_GROUP_SIGN = {"commercial": -1.0, "noncommercial": +1.0}


@dataclass
class CotRule:
    name: str = "cot"
    follow: str = "commercial"   # "commercial"(fade) | "noncommercial"(follow)

    def _forecast_from_index(self, index: float) -> float:
        raw = (index - 50.0) / 50.0 * _GROUP_SIGN[self.follow]   # -1..+1, sign ตามกลุ่ม
        f = scale_forecast(raw, _INDEX_SCALAR)
        return cap_forecast(f)

    def forecast(self, df: "pd.DataFrame | None" = None) -> float:
        net = fetch_cot_net(self.follow)
        return self._forecast_from_index(cot_index(net))


_COT_COLS = {
    "commercial":    ("comm_positions_long_all",  "comm_positions_short_all"),
    "noncommercial": ("noncomm_positions_long_all", "noncomm_positions_short_all"),
}


def fetch_cot_net(follow: str = "commercial") -> pd.Series:
    """ดึง COT ทองจาก CFTC Socrata API (CSV) -> net position series รายสัปดาห์.
    ฟรี ไม่ต้อง key. ponytail: urllib+pandas ไม่เพิ่ม dep."""
    if follow not in _COT_COLS:
        raise ValueError(f"follow ต้องเป็น {list(_COT_COLS)}, ได้ {follow!r}")
    long_col, short_col = _COT_COLS[follow]
    base = "https://publicreporting.cftc.gov/resource/6dca-aqww.csv"
    # DESC+limit ดึง 400 สัปดาห์ "ล่าสุด" (ASC เดิม = บั๊ก ดึงปี 1986!) แล้ว sort ascending คืน
    # เพื่อ cot_index().tail() เห็นข้อมูลปัจจุบัน (Wave5 fix)
    q = {"cftc_contract_market_code": gold_cot_code(),
         "$select": f"report_date_as_yyyy_mm_dd,{long_col},{short_col}",
         "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": "400"}
    with urlopen(f"{base}?{urlencode(q)}", timeout=30) as r:
        df = pd.read_csv(io.BytesIO(r.read()))
    df = df.sort_values("report_date_as_yyyy_mm_dd").reset_index(drop=True)
    return (df[long_col] - df[short_col]).astype("float64")
