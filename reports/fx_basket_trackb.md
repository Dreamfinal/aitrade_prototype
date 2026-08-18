# Track B ขั้น 3-4 — D บน 13 ตราสาร FX+ทอง (breadth test result)

> mission: `m-20260721-090001-trkb` · params เดียวกันทุกตราสาร: `{'buffer': 0.0, 'max_attempts': 1}` (F2 winner, `reports/fable_backtest.json`) · cutoff `2024-03-26` ทุกตัวรวมทอง

## MATRIX ต่อตราสาร

| symbol | n_trades | expectancy_R | total_R | maxDD% | spread_usd | slippage_usd | verdict |
|---|---|---|---|---|---|---|---|
| XAUUSDc | 354 | +0.1270 | +44.96 | 6.6% | 0.24000 | 0.05000 | profitable |
| USDJPYc | 439 | +0.0349 | +15.33 | 13.0% | 0.01000 | 0.00208 | profitable |
| EURJPYc | 439 | -0.0093 | -4.08 | 24.4% | 0.01600 | 0.00333 | unprofitable |
| EURUSDc | 338 | -0.0458 | -15.49 | 30.5% | 0.00008 | 0.00002 | unprofitable |
| EURAUDc | 453 | -0.0910 | -41.21 | 43.5% | 0.00017 | 0.00004 | unprofitable |
| GBPUSDc | 378 | -0.0134 | -5.08 | 18.4% | 0.00010 | 0.00002 | unprofitable |
| AUDUSDc | 471 | -0.0570 | -26.83 | 35.2% | 0.00009 | 0.00002 | unprofitable |
| NZDJPYc | 451 | -0.0229 | -10.32 | 28.5% | 0.01400 | 0.00292 | unprofitable |
| GBPNZDc | 447 | -0.0421 | -18.81 | 26.1% | 0.00024 | 0.00005 | unprofitable |
| CHFJPYc | 435 | -0.0132 | -5.76 | 27.0% | 0.02100 | 0.00437 | unprofitable |
| EURNZDc | 456 | -0.0592 | -26.99 | 39.8% | 0.00022 | 0.00005 | unprofitable |
| GBPAUDc | 462 | -0.0104 | -4.80 | 22.6% | 0.00021 | 0.00004 | unprofitable |
| GBPJPYc | 445 | -0.0150 | -6.67 | 28.0% | 0.02700 | 0.00562 | unprofitable |

## Cluster grouping (effective breadth, ไม่ใช่นับคู่ดิบ)

**Effective breadth = 3.9 ตัวเดิมพันอิสระ** (`reports/fx_basket_screen.md` §2.5, Rex วัด daily-return correlation ไว้ก่อนรัน — ไม่ใช่เลขที่คำนวณในไฟล์นี้)

| cluster | members tested | n_profitable | cluster total_R | cluster verdict |
|---|---|---|---|---|
| JPY family (avg corr 0.69) | 5 | 1 | -11.49 | mixed |
| EURUSD/GBPUSD (corr 0.81) | 2 | 0 | -20.56 | unprofitable |
| EURAUD/EURNZD (corr 0.82) | 2 | 0 | -68.19 | unprofitable |
| GBPNZD/GBPAUD (corr 0.80) | 2 | 0 | -23.61 | unprofitable |
| AUDUSDc (independent) | 1 | 0 | -26.83 | unprofitable |
| XAUUSDc (independent, corr ~0.05 to all) | 1 | 1 | +44.96 | profitable |

**1/6 clusters profitable** (2/13 instruments tested profitable: ['XAUUSDc', 'USDJPYc'])

## สรุปเส้นทางอ่านผล (ตั้งไว้ก่อนเห็นเลข, task-7.md ข้อ 3)

**กำไรกระจุกอยู่กลุ่มเดียว (หรือทองอย่างเดียว) -> overfit ระดับ asset (path 2 ของ task-7.md) — ระแวง +48% ของทองหนักขึ้น**

## หมายเหตุ/สมมติฐานที่ต้อง flag

- **slippage ของคู่ FX = derived ไม่ใช่ measured**: ใช้ ratio 0.2083 (= gold slippage $0.05 / gold spread $0.24, task-2 §cost) คูณกับ spread ที่วัดจริงของคู่นั้น (ไม่ใช่เอาค่า $ ของทองไปใช้ตรงๆ — กัน gate #1) เพราะไม่มีการวัด stop-order slippage แยกต่อคู่ FX; **ควรวัดจริงถ้า Track B ผ่านและเดินต่อ Phase 2**

- box filter (range_floor_pct/range_cap_pct) ใช้ค่า default เดิมของ `strategy_d.py` (relative %, ไม่แก้) ทุกตราสาร — ไม่ได้ปรับต่อคู่ (breadth test ต้องใช้ท่าเดียวกันทุกตัว ไม่งั้นกลายเป็น curve-fit ราย instrument)
