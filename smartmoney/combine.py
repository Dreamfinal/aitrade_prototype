"""Carver combine engine (ชั้น 3-4): forecast weights + FDM + cap.

รวม forecast หลาย rule เป็น combined forecast เดียวแบบมีคณิตรองรับ:
weighted sum ตามน้ำหนัก → คูณ FDM (โบนัสเมื่อ rule อิสระกัน, floor 1.0) → cap ±20.
แก้ปัญหา "นับซ้ำ": rule ที่ correlate สูงจะถูก FDM ลดทอนผ่าน w@C@w."""
from dataclasses import dataclass

import numpy as np

from smartmoney.base import cap_forecast


@dataclass
class CombineResult:
    combined: float            # capped [-20, 20]
    breakdown: dict[str, float]  # raw forecast ต่อ rule (ไม่แก้ค่า)
    fdm: float                 # forecast diversification multiplier ที่ใช้จริง


def combine(forecasts: dict[str, float],
            weights: dict[str, float] | None = None,
            corr=None,
            fdm_cap: float = 2.5) -> CombineResult:
    """รวม forecast หลาย rule -> CombineResult.

    forecasts: {rule_name: forecast ใน [-20,20]}.
    weights: น้ำหนักต่อ rule (จะ normalize ให้รวม=1); default = เท่ากันหมด.
    corr: correlation matrix เรียงตาม sorted(forecasts) keys (np.ndarray หรือ nested list);
          default = identity (ถือว่าอิสระต่อกัน).
          # ponytail: corr ถูก "ส่งเข้ามา" ไม่ได้ประเมินจาก history ที่นี่ —
          #           Wave 5 walk-forward จะ estimate corr จากอดีตแล้วป้อนเข้ามา.
    fdm_cap: เพดาน FDM (floor=1.0 เสมอ, ไม่ลงทอนต่ำกว่า baseline)."""
    if not forecasts:
        return CombineResult(0.0, {}, 1.0)

    names = sorted(forecasts.keys())
    breakdown = {n: float(forecasts[n]) for n in names}
    f = np.array([breakdown[n] for n in names], dtype="float64")
    n = len(names)

    if weights is None:
        w = np.full(n, 1.0 / n, dtype="float64")
    else:
        w = np.array([float(weights[name]) for name in names], dtype="float64")
        s = w.sum()
        # ponytail: weights รวมเป็น 0/ไม่ finite -> normalize ไม่ได้ ตกกลับ equal weights
        w = (w / s) if (np.isfinite(s) and s != 0.0) else np.full(n, 1.0 / n, dtype="float64")

    C = np.identity(n) if corr is None else np.asarray(corr, dtype="float64")

    weighted_sum = float(w @ f)

    # ponytail: corr ที่ป้อนเข้ามาอาจ degenerate (non-PSD/anti-corr) -> q<=0 หรือ NaN/inf
    #           => FDM ตกกลับ 1.0 (neutral baseline) ไม่ปล่อย NaN/inf ทะลุเป็นสัญญาณ ±20 ปลอม
    q = float(w @ C @ w)
    fdm = 1.0 if (not np.isfinite(q) or q <= 0.0) else max(1.0, min(fdm_cap, 1.0 / np.sqrt(q)))

    combined = cap_forecast(fdm * weighted_sum)
    return CombineResult(combined, breakdown, fdm)
