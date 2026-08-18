# Spec — "ตามเจ้า" Gold Confluence Engine (smartmoney/)

> ## ⚠️ PIVOT 2026-06-29 (อ่านก่อน — override จุดที่ขัดด้านล่าง)
> **เปลี่ยนสมอง: ทิ้ง local LLM (Ollama) → Rex (Claude) เป็น decision layer เอง + ร่วมตัดสินใจ (ไม่ใช่แค่พากย์)**
> - **smartmoney engine (ชั้น 1–5) คงไว้ทั้งหมด** = "evidence provider": คำนวณ forecast/breakdown/sizing เป็น structured input ป้อน Rex. **ตัวเลขดิบยัง formula (INV-3 ยังศักดิ์สิทธิ์)** — Rex reason บนเลขจริง ห้ามเสกเลข
> - **ชั้น 6 (output)** เปลี่ยนจาก "LLM พากย์ไทย" → **Rex อ่าน evidence → reason (เห็นด้วย/แย้ง/ปรับ) → ตัดสิน**
> - **ลูป = Rex-in-the-loop (semi-auto)** ไม่ใช่ unattended; backtest (§7) validate ได้แค่ formula engine ไม่ใช่ Rex judgment
> - ยกเลิก: ฟรี-ก่อน-บังคับ, federated 2 เครื่อง, A/B 5 model selector (Design.md ส่วนที่ 5)
> - canonical สถานะ → STATUS.md · ส่วนล่างนี้ที่เขียน "Ollama/LLM พากย์" = ให้อ่านว่า "Rex" แทน

> **โจทย์ owner:** *"ชนะได้เพราะไม่คิดเอาชนะ — ไม่ต้องชนะทุกตลาด ชนะทองได้ก็จบ"*
> เปลี่ยนทิศ AITrade จาก "TA advisor วิเคราะห์เหรียญ" → **"อ่านรอยเท้าเจ้า (smart money) แล้วเกาะตาม"** บน **ทอง XAUUSD ตัวเดียว** ก่อน
> canonical design ภาพรวม → `Design.md` · spec นี้ = decision layer ใหม่ · backtest harness → `2026-06-25-aitrade-backtest-design.md` + `backtest/`
> วันที่ 2026-06-29 · เคาะ scope โดยคุณ Top (MT5 ทอง · เก็บของเก่าเป็นแท็บ · รอยเท้าหลายตัว + confluence · Carver framework เป็นแกน)

---

## 1. เป้าหมาย + ปรัชญา

**หลักคิด:** เราไม่ทำนายตลาด ไม่อ่านใจเจ้า — เรา**วัด "รอยเท้า" ของเงินก้อนใหญ่** (positioning/structure/value) จากหลายมุมที่อิสระต่อกัน แล้ว:
- หลายมุมชี้ทางเดียวกัน (align) → ความมั่นใจสูง → เกาะตามเจ้า
- มุมขัดกัน → forecast ใกล้ 0 → **อยู่เฉย ไม่เทรด** (= ไม่ต้องชนะทุกศึก)

**ทำไมทอง XAUUSD ตัวเดียว:** COT ทองข้อมูลแน่น (futures ใหญ่) · ทองมี volume จริงกว่า forex (CVD/footprint ใช้ได้) · safe-haven flow ของกองทุน/แบงก์ชาติชัด · ผันผวนคุ้มเทรด · 1 instrument = โฟกัส + context ไม่บาน

**แกนสถาปัตยกรรม = Robert Carver framework** (pysystemtrade, open-source, ไม่สแกม) — แต่ละ "รอยเท้า" = trading rule ที่ออก **forecast ต่อเนื่อง ±20** แล้วรวมแบบมีคณิตรองรับ (forecast weights ตาม correlation + diversification multiplier) → แก้ปัญหา "นับซ้ำ" โดยไม่ต้องเดาน้ำหนัก

## 2. ขอบเขต

### In-scope (เฟสนี้)
- ตลาดเดียว: **XAUUSD** (ทอง, ผ่าน MT5 provider ที่มีอยู่แล้ว T2)
- 3 rule แรก (อิสระกันจริง): **COT** (positioning) · **Wyckoff** (structure) · **Volume Profile/VWAP** (value/acceptance)
- **Combine engine** แบบ Carver (forecast weights + FDM + cap)
- **Sizing** = reuse vol-target จาก quant harness T5
- **Backtest** เทียบ combined vs เดี่ยว + walk-forward (ทำร่วมกับ owner — ใน plan)
- Dashboard: แท็บ "ตามเจ้า (ทอง)" (default) + แท็บ "เมนูเก่า" (TA advisor/dashboard เดิม ไม่ลบ)

### Non-goals (กัน scope creep)
- ❌ ไม่ครอบหลาย instrument/หลาย market (Carver-style diversification = optional upgrade ทีหลัง เพิ่มไฟล์ ไม่รื้อ)
- ❌ ไม่ auto-trade เงินจริง (order path = T6 paused รอ owner ตามกฎเหล็ก #5)
- ❌ ไม่ทำ Order Flow/CVD ในเฟสนี้ (optional wave ทีหลัง — ทำเมื่อ 3 rule แรกพิสูจน์ว่าเวิค)
- ❌ ไม่ลบ/ไม่รื้อ decision layer เดิม — ย้ายเป็นแท็บ
- ❌ ห้าม LLM แต่งตัวเลข forecast (INV-3) — LLM "พากย์ไทย" อธิบายเท่านั้น

## 3. สถาปัตยกรรม (Carver 5 ชั้น)

```
ทุก rule รับ: OHLCV ทอง (+ COT data สำหรับ rule COT)
   │
   ▼
[ชั้น 1-2] แต่ละ rule → raw forecast → scale (|forecast|เฉลี่ย≈10) → cap ±20
   │   COT       → +20=สถาบัน long สุดขั้ว ... -20=short สุดขั้ว
   │   Wyckoff   → +20=accumulation+spring ... -20=distribution+upthrust
   │   VolProfile→ +20=ราคายืนเหนือ value+VWAP ... -20=ใต้
   ▼
[ชั้น 3] Combine: weighted sum ด้วย forecast weights (ตาม correlation matrix)
   ▼
[ชั้น 4] FDM (Forecast Diversification Multiplier, cap 2.5) → คงสเกลเฉลี่ย 10 → cap ±20
   ▼  = "combined forecast" เช่น +14/20 (เจ้าฝั่งซื้อค่อนข้างแรง)
   ▼
[ชั้น 5] Sizing: combined forecast × vol-target (reuse T5) → position size + entry/SL/target
   ▼
Output: signal + breakdown (forecast ทีละ rule ให้เห็นตัวไหน align/สวน) + LLM พากย์ไทย
```

**โครงไฟล์ (โมดูลใหม่ เกาะของเดิม):**
```
smartmoney/
  base.py            # interface: Rule.forecast(df) -> float ใน [-20, 20]; scaling helper
  rules/
    cot.py           # CFTC COT ทอง (cot_reports lib) -> forecast
    wyckoff.py       # state machine accumulation/distribution -> forecast
    volume_profile.py# POC/Value Area/VWAP -> forecast
  combine.py         # forecast weights (corr) + FDM + cap -> combined forecast
  sizing.py          # combined forecast -> position (เรียก vol-target จาก T5)
  symbol.py          # XAUUSD -> COT market code (Gold 088691) + config
output/dashboard:    # +แท็บ "ตามเจ้า (ทอง)" + breakdown panel ; แท็บ "เมนูเก่า"
```

## 4. รายละเอียดแต่ละ rule (forecast spec)

ทุก rule output `float` ใน `[-20, +20]`; ทิศ + = ตามเจ้าขึ้น, − = ตามเจ้าลง, ใกล้ 0 = ไม่ชัด

### 4.1 COT rule (positioning — น้ำหนักตั้งต้นสูงสุด, hard data)
- แหล่ง: CFTC COT (legacy futures-only, Gold code 088691) ผ่าน `cot_reports` PyPI หรือ CSV API
- สัญญาณ: **COT index** (normalize net position ของ non-commercial / commercial เทียบช่วง 1-3 ปี) → extreme + การเปลี่ยนทิศ
- raw → forecast: commercial (เจ้ามือจริง/hedger) net long สุดขั้ว = +, non-commercial (spec ฝูง) สุดขั้ว = สวน
- caveat: COT รายสัปดาห์ (delay 3 วัน) = สัญญาณช้า เหมาะ swing ไม่ใช่ scalp → forecast เปลี่ยนช้าโดยธรรมชาติ ถูกต้องแล้ว

### 4.2 Wyckoff rule (structure)
- state machine จับเฟส: range → SC/AR/ST → **spring** (accumulation) หรือ BC/AR/ST → **upthrust/UTAD** (distribution)
- raw → forecast: spring + SOS = แรงบวก, upthrust + SOW = แรงลบ, ระหว่าง range = อ่อน/0
- ใช้ price + (tick) volume; ทอง volume พอเชื่อได้

### 4.3 Volume Profile / VWAP rule (value/acceptance)
- คำนวณจาก OHLCV: POC, Value Area (70%), HVN/LVN, VWAP (rolling/anchored)
- raw → forecast: ราคายืนเหนือ VWAP + value area สูงขึ้น = +, ใต้ = − ; ราคาในกรอบ value = อ่อน
- ฟรี ไม่ต้อง data เพิ่ม

> **ความอิสระ (independence):** COT (positioning) / Wyckoff (structure) / VolProfile (value) อ่านคนละมิติ = correlate ต่ำ → confluence มีความหมาย. (Wyckoff↔SMC จะ correlate สูง จึง**ยังไม่ใส่ SMC ในเฟสนี้** — เลี่ยงนับซ้ำ; ถ้าใส่ทีหลัง ให้ forecast weights/corr matrix จัดการ)

## 5. Combine engine (ชั้น 3-4) — หัวใจ "confluence"

- **forecast weights**: ตั้งจาก correlation matrix ของ forecast แต่ละ rule (rule ที่เหมือนกัน = หารน้ำหนัก). เริ่มแบบ conservative (ใกล้ equal / handcrafted) — **ห้ามจูน weights จน fit อดีต** → ต้องผ่าน walk-forward
- **FDM**: target vol 10 ÷ vol ของ combined forecast (cap 2.5) — rule ยิ่งอิสระ FDM ยิ่งสูง = โบนัสความมั่นใจ
- **cap** combined ที่ ±20
- output ต้องคืน **breakdown** (forecast ดิบทุก rule + weight + combined) เพื่อโชว์ dashboard และ debug

## 6. Sizing (ชั้น 5)
- reuse vol-target / half-Kelly จาก T5 quant harness (`numpy`, no scipy)
- combined forecast (±20) → สัดส่วน position เทียบ vol เป้าหมาย → entry/SL(ATR)/target + RR
- forecast ใกล้ 0 (|f| < threshold) → **no-trade** (อยู่เฉย)

## 7. Backtest plan (ทำร่วมกับ owner — รายละเอียดใน implementation plan)
1. เสียบ combined signal เข้า backtest engine เดิม (trend-following entry + trailing stop ที่พิสูจน์แล้ว)
2. **เทียบ combined vs แต่ละ rule เดี่ยว** → พิสูจน์ว่า confluence ดีกว่าจริง (ไม่ใช่แค่ซับซ้อนขึ้น)
3. ผ่าน quant gate T5: **DSR ≥ 0.95** + Monte Carlo p95-DD + **walk-forward** (จูน forecast weights บน OOS เท่านั้น)
4. ข้อมูล: XAUUSD ราคาย้อนหลัง (MT5/Exness demo) + COT ทองย้อนหลัง (CFTC ฟรี)
> กฎกันพลาดเบอร์ 1: threshold/weights = จุดเริ่มมีเหตุผล ไม่ใช่จูนจนสวยกับอดีต

## 8. Testing (TDD — ทุก wave เขียน test ก่อน)
- **base/scaling**: forecast scale ให้ |avg|≈10, cap ±20 (property test ค่าขอบ)
- **แต่ละ rule**: fixture OHLCV/COT ทอง → forecast ทิศถูก + อยู่ในช่วง (รวม edge: data ว่าง/สั้น → 0 ไม่ crash)
- **combine**: 2 rule correlate สูง → weight หารกัน (ไม่นับซ้ำ) · rule อิสระ → FDM > 1 · cap ทำงาน
- **symbol map**: XAUUSD → Gold 088691
- **sizing**: |f|<threshold → no-trade · f สูง → size ใหญ่ขึ้นตาม vol-target
- ไม่มี framework เกินจำเป็น (pytest เปล่า ตามโปรเจค)

## 9. Implementation waves (แตกละเอียดใน plan — ทำทีละ wave จบในตัว, เทสเขียว, ปิด session กัน context บวม)
- **Wave 0** — scaffold `smartmoney/` + `base.py` (forecast scale/cap) + **COT rule** + symbol map · DoD: COT ทอง → forecast ถูก, เทสเขียว
- **Wave 1** — **Wyckoff rule** (state machine) · DoD: spring/upthrust → forecast, เทสเขียว
- **Wave 2** — **Volume Profile/VWAP rule** · DoD: POC/VA/VWAP → forecast, เทสเขียว
- **Wave 3** — **Combine engine** (forecast weights + FDM + cap) รวม 3 rule + breakdown · DoD: combined forecast + เทสนับซ้ำ/FDM เขียว
- **Wave 4** — **Sizing** (เชื่อม vol-target T5) → signal + no-trade gate · DoD: forecast → position/entry/SL/target
- **Wave 5** — **Backtest wiring** (ทำกับ owner): combined vs เดี่ยว + walk-forward จูน weights + DSR/MC gate · DoD: รายงานเทียบผล
- **Wave 6** — **Dashboard**: แท็บ "ตามเจ้า (ทอง)" + breakdown + แท็บ "เมนูเก่า" + LLM พากย์ไทย · DoD: eyes-on Rex
- (optional ทีหลัง) Order Flow/CVD rule · เพิ่ม instrument แบบ Carver portfolio

## 10. ความเสี่ยง / ข้อควรระวัง
1. **Overfit weights** — ความเสี่ยงเบอร์ 1 → walk-forward OOS + conservative weights (Carver doctrine)
2. **COT delay** — รายสัปดาห์ + delay 3 วัน → เหมาะ swing เท่านั้น, อย่าใช้กับ timeframe สั้น
3. **tick volume ทอง** — ดีกว่า forex แต่ยัง proxy (per-broker ต่างกัน) → ใช้เชิงสัมพัทธ์ ไม่ absolute
4. **Wyckoff context-dependent** — แต่ละ event มีความหมายตามลำดับก่อนหน้า → state machine ต้องคุมลำดับ ไม่ใช่จับ event เดี่ยว
5. **honest/disclaimer** — คงกฎเดิม: "แนะนำ ไม่การันตี" + แถบความเชื่อมั่น ; ห้ามคำการันตี (test_ac3)
6. **ฟรีก่อน** — COT/VolProfile/Wyckoff ฟรีหมด (กฎเหล็ก #1)
