# task-10 Stage 3 — T1 (D+ATR-TP) + T2 (D+adaptive cap) trial results

> `backtest/fable/stage3_trials.py` · D-38 pre-registration, D-39 Stage-2 verdict (no new directional family) · 155 range_wide days (stage0_verify.py canonical set) · M15 85000 bars 2022-11-22 01:30:00..2026-07-16 00:15:00

## T1 — D + ATR-based TP (all days, cap relaxed)

| k_atr | n_trades | total_R | sharpe | DSR | range_wide n | range_wide total_R | range_wide exp_R |
|---|---|---|---|---|---|---|---|
| 1.0 | 759 | +48.78 | +0.0525 | 0.0004 | 126 | +17.70 | +0.1405 |
| 1.5 | 759 | +44.59 | +0.0470 | 0.0002 | 126 | +18.16 | +0.1441 |
| 2.0 | 759 | +48.26 | +0.0504 | 0.0003 | 126 | +21.01 | +0.1667 |

**best (by total_R, D-17): `{'k_atr': 1.0, 'buffer': 0.0, 'max_attempts': 1}`** — DSR=0.0004 (passes 0.95 gate: False, n_trials=39) · walk-forward eff=52.27 (unstable: is_sharpe~0) · maxDD on range_wide days=3.1% · **gate reads: FAIL**

## T2 — D + adaptive cap (rolling percentile)

| exclude_pct | n_trades | total_R | sharpe | DSR | range_wide n | range_wide total_R | range_wide exp_R |
|---|---|---|---|---|---|---|---|
| 0.1 | 607 | +55.95 | +0.1014 | 0.0470 | 63 | +9.99 | +0.1585 |
| 0.2 | 545 | +42.84 | +0.0849 | 0.0242 | 50 | +5.87 | +0.1175 |
| 0.3 | 474 | +38.26 | +0.0863 | 0.0352 | 38 | +5.82 | +0.1530 |

**best (by total_R, D-17): `{'exclude_pct': 0.1, 'buffer': 0.0, 'max_attempts': 1}`** — DSR=0.0470 (passes 0.95 gate: False, n_trials=39) · walk-forward eff=5.24 · maxDD on range_wide days=2.9% · **gate reads: FAIL**

## Gate (pre-registered, task-10.md Stage 3)

กำไรบวกหลังต้นทุนบนวัน range_wide + DD คุมได้ + day-trade จริง + ไม่พังนอกกลุ่มตัวอย่าง (OOS) — DSR รวมเข้ามาด้วยเพราะเป็นมาตรฐานเดียวกับการ์ดกลยุทธ์อื่นทุกใบในโปรเจคนี้ (D-21/D-22/run.py::_verdict()), ไม่ใช่แค่ประโยคเกณฑ์ดิบของ task-10.md เอง.

- **T1: FAIL** — profit บวกบนวัน range_wide จริง (total_R +17.70, n=126) แต่ **DSR=0.0004 << 0.95** — สถิติแยกจากบังเอิญไม่ได้ (n_trials=39)

- **T2: FAIL** — profit บวกบนวัน range_wide จริง (total_R +9.99, n=63) แต่ **DSR=0.0470 << 0.95** — เช่นเดียวกัน

**อ่านผล:** ทั้งสอง trial มี expectancy บวกหลังต้นทุนบนวัน range_wide แต่ตกเกณฑ์ DSR ขาดลอย (ไม่ใช่ borderline) ทั้งคู่ — แยกจาก "เก่งบังเอิญเพราะลองหลาย config" ไม่ได้ → ตาม pre-registration (task-10.md): **"stay flat on range_wide days" ยังเป็นคำตอบที่ valid** ไม่ใช่ failure ของกระบวนการ (D-38 ห้ามไล่หา trial ที่ 3 หลังเห็นเลข).

**Bonus (13 Track B instruments) = ข้าม** — ทั้งสอง trial ตก DSR ขาดลอยบนทองเองแล้ว ก่อนถึงคำถาม breadth (ทองอย่างเดียวหรือหลาย asset); รันเพิ่มจะไม่เปลี่ยนคำตอบ pre-registered gate ข้างบน ดุลพินิจ ponytail: ข้ามงานที่ไม่เปลี่ยนคำตอบ — ทำให้ถ้า Rex ต้องการดู breadth เพื่อเหตุผลอื่นอยู่ดี
