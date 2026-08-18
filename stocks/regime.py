"""Market regime — ตลาดโดยรวมอนุญาตให้เปิดไม้ใหม่ไหม?

เจนไฟล์ `exposure_decision` ที่ skill `pre-trade-discipline-gate` ต้องการ
(ถ้าไม่มีไฟล์นี้ gate จะตอบ REVIEW_REQUIRED ตลอด = ไม่มีวันผ่าน)

เราเขียนเองแทนที่จะก๊อป skill `exposure-coach` ของ repo ต้นทาง เพราะ:
  - ต้องการแค่ 2 ตัวเลข: SPY เทียบ MA200 + breadth (% หุ้น S&P ที่อยู่เหนือ MA200 ตัวเอง)
  - ทั้งคู่คำนวณได้ฟรีจาก yfinance ที่เรามีอยู่แล้ว
"""

import json
import warnings
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

from stocks.universe import universe

warnings.filterwarnings("ignore", category=FutureWarning)

MA_WINDOW = 200
BREADTH_OK = 40.0  # ปุ่มปรับ: breadth ต่ำกว่านี้ = ดัชนีถูกอุ้มด้วยหุ้นไม่กี่ตัว → ไม่ปลอดภัย

OUT = Path(__file__).parent.parent / "reports" / "exposure_decision_latest.json"


def _above_ma200(close) -> bool:
    return bool(close.iloc[-1] > close.rolling(MA_WINDOW).mean().iloc[-1])


def decide(spy_above_ma200: bool, breadth_pct: float) -> tuple[str, str]:
    """กฎตัดสิน — pure function เทสต์ได้ไม่ต้องต่อเน็ต.

    | SPY เหนือ MA200 | breadth | ผล                | แปลว่า                            |
    |-----------------|---------|-------------------|-----------------------------------|
    | ใช่             | ≥ 40%   | NEW_ENTRY_ALLOWED | ตลาดขาขึ้นจริง กว้าง เปิดไม้ได้    |
    | ใช่             | < 40%   | REDUCE_ONLY       | ดัชนีขึ้นแต่หุ้นส่วนใหญ่ร่วง = เปราะ |
    | ไม่             | —       | CASH_PRIORITY     | ตลาดขาลง อย่าเข้า                 |
    """
    if not spy_above_ma200:
        return "CASH_PRIORITY", "SPY อยู่ใต้ MA200 — ตลาดขาลง อย่าเปิดไม้ใหม่"
    if breadth_pct < BREADTH_OK:
        return "REDUCE_ONLY", f"SPY เหนือ MA200 แต่ breadth แค่ {breadth_pct:.0f}% — ดัชนีถูกอุ้มด้วยหุ้นไม่กี่ตัว"
    return "NEW_ENTRY_ALLOWED", f"SPY เหนือ MA200 + breadth {breadth_pct:.0f}% — ขาขึ้นกว้าง"


def assess() -> dict:
    """ดึงข้อมูลจริง → ตัดสินด้วย decide()."""
    tickers = universe()
    data = yf.download(["SPY", *tickers], period="2y", auto_adjust=True, progress=False, threads=True)
    close = data["Close"]

    spy_up = _above_ma200(close["SPY"])

    ma200 = close[tickers].rolling(MA_WINDOW).mean().iloc[-1]
    last = close[tickers].iloc[-1]
    valid = ma200.notna() & last.notna()
    breadth = float((last[valid] > ma200[valid]).mean() * 100)

    rec, why = decide(spy_up, breadth)

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "recommendation": rec,
        "metrics": {
            "spy_above_ma200": spy_up,
            "breadth_pct": round(breadth, 1),
            "breadth_threshold": BREADTH_OK,
            "universe_size": int(valid.sum()),
        },
        "rationale": why,
    }


def main() -> None:
    d = assess()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

    icon = {"NEW_ENTRY_ALLOWED": "🟢", "REDUCE_ONLY": "🟡", "CASH_PRIORITY": "🔴"}[d["recommendation"]]
    print(f"{icon} {d['recommendation']}")
    print(f"   {d['rationale']}")
    print(f"💾 {OUT}")


if __name__ == "__main__":
    main()
