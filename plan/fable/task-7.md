# Phase 1 · Track B (ขั้น 3–4) — FX basket breadth test

> เจ้าของ: Dex (ลงมือ) · Rex (สมองอ่าน/ตัดสิน) · เกิดจาก D-23 (owner มอบอำนาจ Rex 2026-07-20)
> **ขั้น 1–2 เสร็จแล้ว** (Rex ลงมือ 07-20 — ต้อง login MT5 เทอร์มินัลจริง, headless ทำไม่ได้) → ห้ามทำซ้ำ
> เอกสารเต็ม: `../../reports/fx_basket_screen.md` · ที่มา mission: `mailbox/done/aitrade/m-20260719-173724-943*` (Rex เขียนใหม่ 07-20)

## ทำไม Track นี้เกิด

D-22 พิสูจน์ว่า forward-test บนทองอย่างเดียวพิสูจน์ edge ไม่ได้เชิงคณิต (ต้องการ ~610 ไม้ = ~3.5 ปี ที่อัตรา 177 ไม้/ปี) → Track B ดึงกำลังสถิติจาก**ความกว้าง (breadth)** แทนเวลา: รัน D บนหลายตราสารพร้อมกัน ได้ n หลักพันจากข้อมูล 3.65 ปีที่มีอยู่แล้ว ไม่ต้องรอ

## ขั้น 1–2 (เสร็จแล้ว — บริบทเท่านั้น อย่าทำซ้ำ)

- Bars: `../../backtest/data/fx/<SYM>_m15.csv` × 27 ตัว + `_manifest.csv` (sha256 ต่อไฟล์) — fetch ด้วย `backtest/fetch_mt5_fx.py`
- สเปรดจริงต่อคู่วัดแล้ว: `../../backtest/data/fx/_spread.csv` — sampler `backtest/sample_spread_fx.py`
- ⚠️ **broker depth ไม่เท่ากัน:** FX เริ่ม 2024-03-26 (2.3 ปี), ทองมี 3.6 ปี → **ตัดทุกตราสาร (รวมทอง) ให้เริ่ม 2024-03-26** ไม่งั้นทองดูดีเกินจริงเพราะ box กว้างขึ้นตามเวลา (D-12)

## ขอบเขตงาน (ขั้น 3–4 เท่านั้น)

รัน strategy D บน **13 ตราสารนี้เท่านั้น** (12 คู่ FX ที่ผ่านค่าต๋ง + ทอง — อีก 14 ตัวถูกตัดแล้วด้วยค่าต๋งจริง ≥9%, silver 17%, USDHKD 33% — เหตุผล+ตัวเลขอยู่ใน `fx_basket_screen.md` แล้ว ไม่ใช่การตัดทิ้งแบบไม่บอกเหตุผล):

```
XAUUSDc, USDJPYc, EURJPYc, EURUSDc, EURAUDc, GBPUSDc, AUDUSDc,
NZDJPYc, GBPNZDc, CHFJPYc, EURNZDc, GBPAUDc, GBPJPYc
```

### กติกาบังคับ (ห้ามยืดหยุ่นเอง)

1. **สเปรดต้องมาจาก `_spread.csv` ของตราสารนั้นเป๊ะ** — ห้าม fallback ไปใช้ค่าทองของ D-18 ($0.24) กับคู่อื่น เด็ดขาด ตราสารไหนไม่มีสเปรดวัดจริง = **ไม่ออก verdict ให้ตัวนั้น** (ปล่อยเป็น "ไม่มีข้อมูล" ไม่ใช่เดา)
2. **box filter ของ D ต้อง relative (%/ATR)** — ห้าม hardcode เป็น $ ตายตัว (D-12: box ทองกว้าง $7→$51 ใน 3 ปี, threshold $ ตายตัวจะไม่ generalize ข้ามคู่)
3. **ทุก trial (พารามิเตอร์ที่ลอง) ต้องลง `trials_log.jsonl`** — ห้ามขยาย search space เงียบ ๆ (D-12 บทเรียนเดิม)
4. cutoff วันที่: ทุกตราสาร (รวมทอง) เริ่ม **2024-03-26** ให้เท่ากัน (ดูขั้น 1–2 ด้านบน)
5. Track B **ห้ามแตะไฟล์ของ Track A** (`body/*`, paper-trade runner ใหม่) — คนละไฟล์ กันชน

## ผลลัพธ์ที่ต้องส่งมอบ

1. **MATRIX ต่อตราสาร:** n_trades, expectancy_R, total_R, maxDD, สเปรดที่ใช้, verdict หลังต้นทุน (pass/fail)
2. **⚠️ effective breadth ไม่ใช่ raw count** — Rex วัด daily-return correlation ของ 13 ตัวแล้ว: **~3.9 independent bets เท่านั้น** (5 คู่ JPY correlate 0.69 กันเอง, EURUSD/GBPUSD 0.81, EURAUD/EURNZD 0.82, GBPNZD/GBPAUD 0.80, ทอง correlate 0.05 กับทุกตัว = ตัวเดียวที่อิสระจริง) → **จัดกลุ่มผลตาม correlation cluster แล้วนับ cluster ไม่ใช่นับคู่** — "8/13 คู่กำไร" เป็นพาดหัวไร้ความหมายถ้า 6 ตัวเป็น JPY cross ตัวเดียวกันซ่อนอยู่
3. อ่านผลตามกรอบที่ Rex วางไว้ล่วงหน้า (เขียนไว้ก่อนเห็นเลข กันตีความเข้าข้างทีหลัง):
   - กำไรหลังต้นทุนใน **หลาย cluster ที่ไม่สัมพันธ์กัน** → edge เชิงโครงสร้าง (หลักฐานแข็งที่สุดที่มี)
   - กำไรแค่ **cluster เดียว หรือทองอย่างเดียว** → overfit ระดับ asset — ต้องระแวง +48% ของทองหนักขึ้น
   - **ไม่กำไรเลยทุกตัว รวมทอง** → หยุด รายงาน Rex ก่อนลงแรงต่อ (นี่คือคำตอบที่ใช้ได้ ไม่ใช่ความล้มเหลว — ดู D-24)

## แหล่งข้อมูล

- `../../reports/fx_basket_screen.md` (ขั้น 1–2 เต็ม), `../../backtest/data/fx/` (bars+manifest+spread)
- Engine/strategy D เดิม: `../../backtest/fable/engine.py`, `strategy_d.py`, `metrics.py`, `run.py` (ของเดิมจาก F2 — ต่อยอด ไม่เขียนใหม่)
- DECISION_LOG.md: D-12 (relative filter), D-17 (total_R เกณฑ์อันดับ), D-22 (เลข D จริง), D-23 (breadth), D-24 (ทุน)

## เกณฑ์เสร็จ (definition of done)

- matrix ครบ 13 ตราสาร (หรือระบุชัดว่าตัวไหนไม่มี verdict + เพราะอะไร)
- cluster grouping + นับ effective breadth ตามข้อ 2 ด้านบน
- `trials_log.jsonl` มีทุก trial ที่รัน, ไม่มี hardcode $ ในโค้ด filter
- `PYTHONUTF8=1` ทุกรัน, ทุกเลขอ้างแหล่งไฟล์ได้ (กฎ #2)
- ส่งซองผลกลับ `to: Rey` (project: aitrade) แนบ path ของ matrix/report + สรุป 3 เส้นทางอ่านผลข้อไหนที่ตรงกับที่เจอ
