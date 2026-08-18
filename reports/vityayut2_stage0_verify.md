# วิทยายุทธ 2 — Stage 0 verify (Dex, 2026-07-24 · mission m-20260723-103955-065)

> ตัวเลข canonical → `reports/vityayut2_stage0_verify.json` (ห้ามจดต่อมือ — regenerate:
> `PYTHONUTF8=1 python -m backtest.fable.stage0_verify`) · โค้ด: `backtest/fable/stage0_verify.py`
> · ข้อมูลเดียวกับ Rex: `backtest/data/xauusd_m15.csv` (85,000 แท่ง, 2022-11-22 → 2026-07-16)

## ผล: verify ผ่าน ±10 จุด → **GO Stage 1** (ไม่ต้อง check-in กับ Rey ก่อน ตามเกณฑ์ dispatch)

เรียก `StraddleStrategy().plan()` จริงทีละ session (ผ่าน `strat.session_id`) แล้วนับ `self.skips` —
ต่างจาก Rex's `regime_scan.py` ตรงที่ **ตัดวันข่าวจริง** (news NFP/CPI/FOMC) และไม่ประมาณด้วย pandas
groupby แต่เดินโค้ดสตรัทเทจีจริง:

| ปี | วัน | pass | news | range_narrow | range_wide |
|---|---|---|---|---|---|
| 2022 | 28 | 85.7% | 10.7% | – | 3.6% |
| 2023 | 257 | 86.8% | 12.1% | 0.4% | 0.8% |
| 2024 | 259 | 81.9% | 12.0% | 0.8% | 5.4% |
| 2025 | 258 | 62.8% | 12.0% | – | 25.2% |
| **2026** | 139 | 34.5% | 12.2% | 0.7% | **52.5%** |

**2026: Dex 52.5% vs Rex 58.3% → diff −5.8pt → WITHIN ±10pt tolerance.** ทิศทางต่างเป็นไปตามที่ Rex
เตือนไว้ (caveat ใน `vityayut2_stage0_regime.md`): ตัดวันข่าวออก → pct ที่เหลือให้ D เล่นจริงต่ำกว่า
เดิม และ pct_range_wide (สัดส่วนของฐานที่รวมวันข่าวด้วย) ก็ต่ำลงตามไปด้วย ไม่ใช่ความขัดแย้ง — regime
shift (D-38) ยังคงยืนยันเหมือนเดิม (2023=0.8% → 2026=52.5%, โต ~65 เท่า)

Stage 1 ใช้ชุดวัน `range_wide` จากโค้ดจริงนี้ (155 วันทั้งชุดข้อมูล, ดู `range_wide_days` ใน json) ไม่ใช่
ตัวเลขประมาณของ Rex
