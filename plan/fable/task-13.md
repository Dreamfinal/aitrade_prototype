# task-13 — Pending-stop entry architecture (แก้เข้าไม้ช้า, D-41)

> เจ้าของ: **Dex** (dispatch โดย Rey) · Veda QA ปิดท้าย · สถานะ: **DRAFT รอ dispatch — ห้ามเริ่มจนกว่า D-40 ledger fix ปิด (ไฟล์ชนกัน)**
> ที่มา: owner ถาม "คนอื่นเห็นสัญญาณเดียวกับเรา + เราไม่ได้เฝ้าตลอด เข้าช้าทำไง" → Rex วัดจริง + ปรึกษา Sara (2026-07-25)
> อ้าง [D-41] · หลักฐานเต็ม: latency วัดจาก M15 จริง 4,558 แท่ง (median ช้า 1 cycle = **22% ของ R**, p90 49%, p99 >100% — เทียบโมเดล 0.17%) · double-fill 1 แท่งกวาดสองขอบ = **5.07% ของวัน** (48/947) · broker probe: order_mode=127 (STOP+SL/TP ✓), expiration SPECIFIED ✓, stops_level=0
>
> **ซองพร้อมยิง (Rex เก็บไว้):** `send.ps1 -To Rey -From Rex -Project aitrade -Subject "task-13 dispatch (D-41)" -Body "Read plan/fable/task-13.md fully; stages 0-1 only; boundaries inside. Do not start before the D-40 fix is merged (same files)."`

## หลักที่เคาะแล้ว (Rex + Sara concur)

**เข้าไม้ = ของเซิร์ฟเวอร์ (pending stop) · จัดการไม้ = ของ loop M15 · ทุกขาต้องมี hard SL ฝังใน order · อะไรยัง unattended ไม่ได้ = ประกาศตรง ๆ ห้ามแกล้งได้**
Sara verdict: "approve pending stops as the entry architecture, reject the claim that pending + native-TP + 15-min loop = backtest" — ช่องที่เธอจับได้ถูกยกเป็นข้อ 0.x ทั้งหมด

## Stage 0 — แก้สเปค/โมเดลก่อนแตะ order path (ถูกสุด impact สุด — **บล็อก stage อื่นทั้งหมด**)

### 0.1 🔴 แยก `entry_expiry` ออกจาก `force_close` (บั๊กแฝงที่มีอยู่แล้ววันนี้)

`body/paper_engine.py:91` ใช้ `plan.cancel_after` (14:00Z) เป็นทั้งตัวหมดอายุ pending **และ** ตัวบังคับปิดไม้
แต่ backtest ปิด session ที่แท่งสุดท้าย ~20:00Z (`backtest/fable/engine.py:188` `is_last = i == n-1`)
= paper ตัดไม้บ่ายสอง ที่ backtest ปล่อยวิ่งถึงตีสาม — **ยังไม่เคยแสดงอาการ** (ไม้จริง 2 ใบ exit ก่อนถึงเส้น)
**แก้:** `Plan` เพิ่ม field `force_close` (20:00Z) แยกจาก `cancel_after` (14:00Z = หมดอายุ pending เท่านั้น)
· `paper_engine._manage` ใช้ `force_close` เป็น is_last · cancel ใช้ `cancel_after` เหมือนเดิม
เทสต์: ไม้เปิดอยู่เวลา 14:01Z ต้อง**ไม่**โดนปิด, 20:00Z ต้องโดนปิด · pending ที่ยังไม่ฟิลตาย 14:00Z เหมือนเดิม

### 0.2 🔴 Partial policy ที่ volume จริงทำได้ (โยง min-lot floor D-40)

Backtest partial = ปิดครึ่งที่ 1R → BE → trail แต่ **0.01 lot หารครึ่ง = 0.005 < min lot** (0.03 ก็แบ่งเท่ากันไม่ได้)
**งาน:** นิยาม rounding policy เดียว (เสนอ: `floor(vol/2 / 0.01) * 0.01`; ถ้าได้ 0 = ไม่ partial, ถือเต็มไม้ถึง TP/SL/trail)
→ **rerun expectancy ของ D ด้วยกติกา executable** (volume จริง 0.01/0.02/0.04) เทียบตัวเลขเดิมใน report
· ลง `trials_log.jsonl` เป็น **model-correction re-run** (ไม่ใช่ trial family ใหม่ — ไม่ขัด D-39; ถ้าไม่แน่ใจ หยุดถาม Rex)
· ผลต่างเกิน ±20% ของ expectancy เดิม → **หยุด แจ้ง Rex ก่อนไปต่อ** (edge 0.074R บางพอที่เรื่องนี้ฆ่าได้)

### 0.3 🟠 Trigger semantics bid/ask (ของ Sara — ต้อง calibrate ไม่ใช่เดา)

BUY_STOP ทริกที่ **ask** แต่แท่ง/box ของเราเป็น **bid** → stop ที่ box_high (bid) ทริกเร็วกว่าโมเดล ~1 spread
**งาน:** ใช้ tick จาก `reports/paper/spread_samples.csv` + `spread_ny_history.csv` วัดผลต่างเวลา/ราคาทริกจริง
→ verdict สั้น ๆ ใน report: "negligible" หรือตัวแก้ (เช่น วาง BUY_STOP ที่ box_high − spread) — จดอย่างเดียว ยังไม่แก้ level

### DoD Stage 0
ทุกข้อมีเทสต์ fail-ก่อน-ผ่าน-หลัง · full suite เขียว · report expectancy ฉบับ executable อยู่ `reports/` · **ยังไม่มีโค้ด order จริงเกิดใน stage นี้**

## Stage 1 — Pending-order lifecycle (paper first, ไฟล์ใหม่ `body/pending_orders.py`)

- **วางคู่ confirm-or-rollback:** BUY_STOP@box_high + SELL_STOP@box_low, แต่ละขาฝัง SL (=ขอบตรงข้าม) + expiration `ORDER_TIME_SPECIFIED` 14:00Z · ขาสองล้ม → ถอนขาแรกทันที; ถอนไม่สำเร็จ/verify ไม่ได้ → **halt + flag** (pattern `_raise_pipe_break_flag`)
- **ห้ามฝัง TP เต็มใบ** (native TP ปิดทั้งไม้ = คนละกลยุทธ์) — TP/partial/trail เป็นของ loop M15 ตาม 0.2
- **Idempotency บน pending book:** magic กำหนดแน่นอนต่อวัน/ขา (เช่น hash(date+leg)) · ก่อน place/retry ทุกครั้ง reconcile กับ `orders_get()` + `positions_get()` + history — บทเรียน D-40 ตรง ๆ (ของเดิมเช็คแต่ positions)
- **มาสาย = ข้าม:** ถ้าราคาข้ามขอบไปแล้วตอนจะ arm (order โดน reject หรือกลายเป็นไล่ราคา) → skip วันนั้น + จด `late_arm_skip` ลง ledger — **ห้าม market-chase เงียบ ๆ**
- **Double-fill incident state:** เจอ position 2 ฝั่งพร้อมกัน → ถอน order ที่เหลือทั้งหมด, ปิดทั้งคู่ทันที, ห้าม re-arm, จด `double_fill` + flag แจ้ง — วันนั้น void
- **Armed-risk cap:** ก่อน arm เช็ค `2 × risk/ขา ≤ เพดานขาดทุน/วัน` — ไม่ผ่าน = ไม่วางคู่ (จด `gated_out: armed_risk_cap`)
- Reconcile-on-start เสมอ: state โบรกชนะ state local (ครอบคลุมตื่นมาเจอ ฟิล/หมดอายุ/โดนถอน/ฟิลสองขา)
- Paper mode: จำลอง lifecycle เดียวกันบน paper broker (ไม่ส่ง order จริง) + shadow เทียบ fill ที่คาดกับ M1 จริง

### DoD Stage 1
TDD ครบทุก bullet (โดยเฉพาะ: ขาสอง reject → ขาแรกถูกถอน; double-fill → flatten+void; cap ไม่ผ่าน → ไม่ arm) · full suite เขียว · ยังไม่แตะเงินจริง (D-03)

## Stage 2-3 — โครงไว้ก่อน (dispatch แยกทีหลัง)

- **S2:** OCO watchdog 1–2 วิ ตอนออนไลน์ (หน้าที่เดียว: เห็นฟิล→ถอนขาที่เหลือ) — ตัด double-fill เหลือ ~0 เมื่อคอมเปิด
- **S3:** Cent จิ๋ว (D-09, owner เคาะแยก): pending + hard SL + watchdog + cap · เงื่อนไขประกาศตรง: **20:00Z ต้องมี loop ตื่น** · EA/VPS steward = รอ revisit D-36 อย่างเป็นทางการ ห้ามลักไก่

## ⛔ Boundaries

- **ห้ามเริ่มก่อน D-40 fix merge** (`paper_risk.py`/`paper_runner.py` ชนกัน) · งาน `body/*` ต้องลงในหน้าต่างที่ Track A หยุด — ถ้า Track A resume แล้ว ให้ขอ carve-out จาก Rex เป็นรอบ ๆ (แบบ D-34/D-35)
- `.claude/skills/` ห้ามแตะ (D-04) · `backtest/fable/engine.py` แตะได้เฉพาะ 0.1 ถ้าจำเป็นจริง — ทำ minimal, task-10 ใช้ร่วม; เกินนั้น หยุดแจ้ง Rey
- เงินจริงทุกบาท = owner เคาะแยก (D-03) — task นี้จบที่ paper/infra เท่านั้น
