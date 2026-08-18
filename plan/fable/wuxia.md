# วิทยายุทธ — Edge-Craft Playbook (AITrade gold)

> เอกสารออกแบบ/แผน (design doc) — **ตำราวิทยายุทธฝั่งบุก (offensive edge-craft) canonical ของ lane Fable**: กลยุทธ์รบจริงบนทอง + วิธีพิสูจน์ว่า edge มีจริงก่อนเสี่ยงเงิน — คู่ตรงข้ามของชั้นวินัยฝั่งรับที่สร้างเสร็จแล้ว (regime → circuit-breaker → position-sizer → trader-memory → discipline-gate, 617 tests)
> ผู้อ่านเป้าหมาย: owner + worker ที่ไม่มี context เดิม — อ่านจบต้องตอบได้ว่า "ตีด้วยท่าอะไร · สูตรอะไร · ใช้ data อะไรจากไหน · วัดยังไงว่าท่าใช้ได้จริง · เรียงงานลำดับไหน"
> ความสัมพันธ์กับไฟล์อื่น: spec-of-record ของการ implement F2 = `task-2.md` · คำตอบต่อบอส = `boss6.md` · ประตูความจริง = `task-1.md` · เข็มทิศ = `overview.md` — ไฟล์นี้ยกกฎสำคัญมา**เต็ม**เพื่อให้อ่านจบในไฟล์เดียว; ถ้าจะแก้ spec ให้แก้ที่ task file แล้ว sync กลับมาที่นี่ · ขัดกันเมื่อไหร่ task files ชนะ
> ⛔ ไฟล์นี้เป็น "แผน" — ไม่มีคำสั่งแก้โค้ดในนี้ งาน implement แตกเป็น task ตาม §11

---

## 0. หลักวิชา (Doctrine) — ก่อนจับดาบ

### 0.1 edge คืออะไรในตำรานี้

- **edge = expectancy บวกหลังหักต้นทุนจริง ที่รอด out-of-sample และชนะทั้ง buy&hold และ cheap-beta trend proxy** — ไม่ใช่ win rate สวย ไม่ใช่ equity curve ในอดีต ไม่ใช่ความรู้สึกว่า "อ่านตลาดออก"
- ทฤษฎีแม่ (ยึดทั้งเล่ม): **Grinold's Fundamental Law — IR = IC × √Breadth** — ผลตอบแทนปรับความเสี่ยง (Information Ratio) โตจาก 2 ทางเท่านั้น: (ก) ความแม่นของสัญญาณต่อครั้ง (IC — Information Coefficient) และ (ข) จำนวนการตัดสินใจอิสระ (Breadth) → edge ที่ทนคือ **หลายครอบครัวหลักฐานที่ correlation ต่ำ ประกอบกัน** ไม่ใช่สัญญาณเดี่ยวเทพ ๆ (ห้องสมุด: `crypto-trading-edge-research` — "เวิร์ก = รวมสัญญาณไม่สัมพันธ์กัน")
- Boss-6 คือการแตก edge เป็น 6 ครอบครัวพอดี: นิสัยราคา / โครงสร้าง / อารมณ์ตลาด / ข่าว / พื้นฐาน / จิตวิทยา — ตำรานี้แปลงแต่ละครอบครัวเป็น "กระบวนท่า" ที่นิยามได้ระดับสูตร วัดได้ และฆ่าทิ้งได้เมื่อพิสูจน์ว่าไม่จริง
- เหตุผลลึกที่ต้องหลายครอบครัว: A/B/C/D ทั้งหมดเป็น **price-only** และ "edge จากราคาล้วนโดน arbitrage หมดแล้ว" (คำเตือน Quantopian Q&A ใน task-2) — ครอบครัว 3/4/5 คือการเติม **ข้อมูลที่ไม่ใช่ราคา** เข้า decision ทีละชั้นแบบวัดได้

**คณิต Breadth บนทองตัวเดียว (ทำไมท่า day-trade นำทัพ):**

| แหล่งสัญญาณ | ความถี่ตัดสินใจ | Breadth/ปี (ประมาณ) | นัยตาม IR = IC × √B |
|---|---|---|---|
| ORB / Straddle (รายวัน) | ~1 ไม้/วัน | 150–250 | √B ≈ 12–16 → IC เล็ก ๆ (0.03–0.05) ก็สะสมเป็น IR ใช้ได้ |
| Swing trend (D1) | ~8–16 ไม้/ปี | 8–16 | √B ≈ 3–4 → ต้องการ IC สูงกว่า ~4 เท่าถึงจะได้ IR เท่ากัน |
| COT / macro (รายสัปดาห์) | 52 จุด/ปี, extreme หายาก | มีผลจริง ~10–26 event/ปี | √B ≈ 3–5 → **ไม่มีวันเป็นท่าบุกเดี่ยว — เป็นบริบท/veto เท่านั้น** |

→ ยุทธศาสตร์บังคับเอง: **ครอบครัว 1 (นิสัยราคา) = ท่าบุกหลัก** เพราะเป็นครอบครัวเดียวที่มี resolution ระดับ "จังหวะเข้าไม้" · ครอบครัวอื่นเสริมความแม่น (IC) ผ่านการกรอง ไม่ใช่เพิ่มไม้

### 0.2 สนามที่ตายมาแล้ว (บทเรียนที่จ่ายค่าเรียนแล้ว — ห้ามเดินซ้ำ)

| ทางที่ตาย | หลักฐาน | บทเรียนที่เก็บ |
|---|---|---|
| TA ดิบ / จูน combo อินดิเคเตอร์ | backtest P0–P8 ของเราเองขาดทุน + Sullivan-Timmermann-White (data-snooping) | อินดิเคเตอร์เพิ่ม = trial เพิ่ม = DSR โหดขึ้น โดยไม่มีเหตุผลเศรษฐกิจรองรับ |
| ML ทำนายราคาดิบ / news NLP | ห้องสมุด: XGBoost +73.5%/ปี gross → **−64%/ปี net หลังต้นทุน** | อะไรที่ fit กับอดีตได้เก่ง = overfit เก่ง · social sentiment เสี่ยง leakage |
| smartmoney เป็นสัญญาณเดี่ยว (COT/Wyckoff/VP standalone) | Wave 5: DSR ≤0.92 แพ้ buy&hold +208% | โครงสร้าง/อารมณ์ = **บริบทและตัวกรอง** ไม่ใช่ปุ่มซื้อ |
| grid / martingale / hedge ค้าง | บทวิเคราะห์ EA ของ owner (task-2 §D): กองไม้ทบ O(n²) + ถือไม้ลบไม่ตัด + จ่าย spread/swap สองต่อ | ถอดแก่นที่ทดสอบได้ (straddle+SL จริง) ทิ้งกลไกฆ่าพอร์ต |
| ให้ LLM ปั้นคะแนน (Flow 72% ฯลฯ) | ห้องสมุด: `aitrade-design-theory-least-resistance` §2.2 — ตัวอย่าง XAU ที่ ChatGPT "คำนวณ" Up 38/Down 64 จากตาเปล่า | ทุกคะแนนต้องมาจากสูตร deterministic + data จริง — LLM (รวมถึง Rex) ห้ามเสกเลข |

### 0.3 คณิตต้นทุน — ภาษีที่จ่ายทุกไม้ (รู้ภูมิประเทศก่อนเลือกท่า)

พอร์ต $100 เสี่ยง $1/ไม้ → ขนาดไม้ (oz) = 1 / SL_distance(USD/oz) → **ต้นทุนคิดเป็น % ของ R แปรผกผันกับระยะ SL**:

```text
cost_R% = (spread + slippage_รวม) [USD/oz] ÷ SL_distance [USD/oz]
ตัวอย่าง ORB: SL $4/oz, spread $0.30, slippage $0.05×2 → cost = 0.40/4 = 10% ของ R ทุกไม้
→ กลยุทธ์ win 45% / avg win 1.4R / avg loss 1R: expectancy ดิบ = 0.08R → หลังต้นทุน = −0.02R = ตาย
   เลขชุดเดียวกันแต่ SL $8/oz: cost 5% → expectancy net = +0.03R = เส้นยาแดงผ่าแปด
```

| ท่า | ระยะ SL ทั่วไป | ขนาดไม้ (oz) | ต้นทุน/รอบ (placeholder — จริงรอ F0) | ต้นทุนเป็น %R | นัย |
|---|---|---|---|---|---|
| ORB (A) | ~$3–8/oz | 0.12–0.33 | spread $0.30 + slippage $0.05×2 ≈ $0.40/oz | **~5–13%** | expectancy ดิบต้อง ≥ ~0.1R แค่ "เสมอตัว" |
| Straddle (D — stop entry) | range+2×buffer | ตาม range | spread $0.30 + slippage $0.05/ข้าง ทั้ง entry และ SL ≈ $0.40–0.50/oz | ~5–15% | filter `range ≥ max($3,10×spread)` มีไว้กดเพดานต้นทุนตรงนี้โดยตรง |
| Swing (B) | $20–40/oz | 0.025–0.05 | ~$0.40/oz + swap รายคืน (ถือ 14–42 คืน) | ~1–2% + swap ~1–3% | ภาษีต่อไม้ถูกกว่า แต่ Breadth ต่ำ (ดู §0.1) |
| Scalp M1 (แบนถาวร) | <$1/oz | >1 oz | เท่าเดิม | **>40%** | ตายตั้งแต่คณิต — นี่คือเหตุผลที่แบน ไม่ใช่รสนิยม |

→ กฎภูมิประเทศ: **SL ยิ่งชิด โบรกยิ่งได้ส่วนแบ่ง edge เยอะ** — ทุก verdict ดูเลขหลังต้นทุนเท่านั้น (audit card ช่อง 3 บังคับ: spread & slippage = true เสมอ, swap = true ถ้าถือข้ามคืน)

### 0.4 ความคาดหวังที่ซื่อสัตย์ (prior — เขียนก่อนเห็นผล กัน moving goalposts)

- base rate รายย่อย day-trade: ขาดทุนเป็นส่วนใหญ่อย่างท่วมท้น (ห้องสมุด: บราซิล 97% ขาดทุน · ไต้หวัน <1% กำไรสม่ำเสมอ · BIS 73–81% ฝั่ง crypto)
- ORB มี evidence บนหุ้นสหรัฐ (Zarattini & Aziz 2023, SSRN 4416622) — **บนทองยังเป็นสมมติฐาน** และทองเทรด ~23 ชม./วัน ทำให้ "การเปิดตลาด" มีความหมายเชิงโครงสร้างอ่อนกว่าหุ้น (ไม่มี overnight halt ให้ข้อมูลสะสม)
- edge จากราคาล้วนโดน arbitrage — A/B/D เป็น price-only ทั้งหมด → ต่อให้ผ่านวันนี้ก็ต้องมี kill criteria + decay watch (McLean & Pontiff 2016: ผลตอบแทน anomaly ลดลง ~26% out-of-sample และ ~58% หลังตีพิมพ์)
- **ผลที่น่าจะเป็นที่สุดของ F2 อย่าง honest: ไม่มีตัวไหนชนะ buy&hold หลังต้นทุน** — ถ้าออกมาแบบนั้นจริง คำแนะนำ "ไม่เทรด เงินอยู่เฉย ๆ หรือซื้อถือ" คือชัยชนะของกระบวนการ (ปกป้องทั้งเงินและเวลา owner) — เขียนไว้ตรงนี้เพื่อไม่ให้ใครขยับเสาประตูตอนเห็นผล
- ประเมินตรง ๆ: P(มีอย่างน้อย 1 กลยุทธ์ผ่าน audit card เต็มรูป) ≈ 20–35% — ต่ำแต่ไม่ศูนย์ และการรู้คำตอบด้วยเงิน $0 (backtest+demo) คือดีลที่ดีที่สุดในตลาด

*(มั่นใจในหลักวิชา §0: 90% — ทุกข้อยืนบนไฟล์ canonical + ห้องสมุดที่มีอ้างอิง)*

---

## 1. กระบวนท่า ๑ — นิสัยของราคา (price habit) — ท่าบุกหลัก

### 1.1 สัญญาณระดับสูตร (ยกกฎมาเต็ม — spec-of-record: task-2)

**ท่า A — ORB NY (Opening Range Breakout):**

```text
เงื่อนไขรายวัน (ตัดสินก่อนตลาดเปิด — mechanical ทั้งหมด):
  bias  = LONG  ถ้า close D1 เมื่อวาน > EMA20(D1)     [v2 ของ scan: EMA50]
        = SHORT ถ้า close D1 เมื่อวาน < EMA20(D1)
  news_ok = วันนี้ไม่มี NFP/CPI/FOMC (backtest/data/red_news.csv)
กติกาไม้:
  1. opening_range = high/low ของ 15 นาทีแรกนับจาก NY equities open 09:30 ET
     [v2 ของ scan: 30 นาที] — นิยาม session ด้วย America/New_York เท่านั้น (DST แกว่งเอง)
  2. เข้าเมื่อ M15 close ทะลุขอบ range ฝั่งเดียวกับ bias (ทะลุสวน bias = ไม่เข้า)
  3. SL = ขอบ range ฝั่งตรงข้าม · size = $1 / SL_distance
  4. +1R → ปิดครึ่ง เลื่อน SL มา entry · ที่เหลือ trail ใต้/เหนือ swing M15 ล่าสุด
  5. 16:45 ET → ปิดทุกไม้ (ไม่ถือข้ามคืน — ไม่มี swap)
  6. เข้าได้วันละ 1 ไม้ (สัญญาณแรกเท่านั้น)
scan ที่อนุญาต: range {15m, 30m} × bias {EMA20, EMA50} = 4 combos — ทุก combo ลง trials_log.jsonl
```

**ท่า D — Asian-range Straddle (OCO ดักสองฝั่ง — ไม่เดาทิศโดยเจตนา):**

```text
ใช้ UTC ล้วน (Asian session ไม่มีปัญหา DST):
  range = high/low ของแท่ง M15 ช่วง 00:00–05:59 UTC
  06:00 UTC ตรวจ filter รายวัน (ตกข้อเดียว = ไม่เทรด นับลง days_skipped แยกตามสาเหตุ):
    - news_ok เหมือน A
    - range ≥ max($3, 10×spread)    # กรอบแคบ = spread กินสัดส่วน R ใหญ่เกิน (คณิต §0.3)
    - range ≤ $15                    # กรอบกว้าง = เทรนด์ไปแล้ว + size เล็กกว่า min lot
  ผ่าน → วางคู่ pending:
    Buy Stop  @ range_high + buffer · SL = range_low  − buffer
    Sell Stop @ range_low  − buffer · SL = range_high + buffer
    (SL_distance = range + 2×buffer เท่ากันสองฝั่ง)
  size = $1 / SL_distance ปัดลง step 0.01 cent-lot; ปัดแล้วได้ 0 → ข้ามวัน (ห้ามปัดขึ้น)
  ไม้ใด fill → ยกเลิกอีกฝั่งทันที (OCO) — ห้ามถือสองฝั่งพร้อมกันทุกกรณี
  จัดการไม้ = ลอก A ข้อ 4 ทุกอย่าง (จงใจ — ให้ผลต่างมาจาก "วิธีเข้า" ล้วน ๆ)
  14:00 UTC: pending ไม่ fill → ยกเลิก · 20:00 UTC: บังคับปิดทุกไม้ (ก่อน rollover — ไม่มี swap)
scan ที่อนุญาต: buffer {$0, $0.20} × attempts/วัน {1, 2} = 4 combos → trials_log
  attempts=2: โดน SL ไม้แรก → วางคู่ใหม่อีก 1 รอบ · แพ้ 2 ไม้ = จบวัน (= daily breaker −$2 พอดี)
⛔ ห้ามเติม bias/indicator ให้ D "ดีขึ้น" — จะกลายเป็น A ซ้ำและทำลายคำถามของการทดลอง
   (A ตอบ "เดาทิศแล้วตามน้ำรอดไหม" · D ตอบ "ไม่เดาทิศเลยรอดไหม")
```

**กติกาความกำกวม intrabar (บังคับทั้ง A และ D — M15 ไม่บอกลำดับเหตุการณ์ในแท่ง ให้ตัดสินแบบแพ้เสมอ):**

- แท่งเดียวแตะทั้ง Buy Stop และ Sell Stop → นับ −1R หนึ่งไม้ กิน 1 attempt
- แท่งแตะทั้งระดับ +1R และ SL → ถือว่าโดน SL ก่อน
- แท่ง entry ที่ extreme อีกด้านแตะ SL ด้วย → โดน SL
- ไม่เขียน 3 ข้อนี้ = engine จะ fill แบบมองโลกในแง่ดี = บั๊กคลาสสิกอันดับหนึ่งของ backtest breakout

**Trend filter D1 (ส่วนประกอบของ A ไม่ใช่ท่าแยก):** EMA20/50 D1 = นิสัยแนวโน้ม — เทรดตามน้ำเท่านั้น

### 1.2 Data — แหล่ง วิธีได้มา และกับดัก

| ชุด | แหล่ง | ค่าใช้จ่าย | ความถี่ | วิธีได้มา (ปฏิบัติ) |
|---|---|---|---|---|
| XAUUSD M15 ≥3 ปี (เป้า 5 ปี) | **(หลัก — หลัง F0)** MT5 Exness: View → Symbols → Bars หรือสคริปต์ MQL5 export | ฟรี | M15 | ตรงกับ feed โบรกที่เทรดจริง — ดีสุด |
| " | **(สำรอง — เริ่มก่อน F0 ได้)** Dukascopy historical tick/M1 → resample M15 | ฟรี | tick/M1 | Dukascopy = UTC · resample ด้วย pandas `resample('15min')` OHLC — จด timezone ทุกขั้น |
| " | ได้ 2 แหล่งแล้ว **cross-check**: เทียบ close M15 ช่วงซ้อน — แท่งที่ต่าง >0.1% เกิน 1% ของจำนวนแท่ง = สอบสวนก่อนใช้ | | | ผลเทียบจดลง provenance |
| XAUUSD D1 | มีแล้ว `backtest/data/xauusd_d1.csv` | – | D1 | ใช้ต่อ (bias/B/C) |
| ทุกไฟล์ | เก็บ UTC index + `sha256` + ที่มา → audit card ช่อง 5 | | | ไฟล์ไม่มี hash = card NO_GO อัตโนมัติ |

### 1.3 บทบาท: **standalone entry trigger — ครอบครัวเดียวที่กดปุ่มเข้าไม้ได้** (เหตุผล: §0.1 Breadth + เป็นครอบครัวเดียวที่มี resolution ระดับนาที)

### 1.4 วัดยังไงว่าท่าจริง (metric + threshold — เขียนก่อนรัน)

- **IC pre-check** (Quantopian ข้อ 1 ใน task-2): Spearman rank-correlation ระหว่าง "ทิศสัญญาณเข้า" (+1 long / −1 short) กับ forward return จากจุดเข้าจนปิด session — คำนวณบนทุกวันที่มีสัญญาณ · นี่คือ **single-asset time-series proxy ไม่ใช่ IC cross-sectional แท้** — จดใน card ช่อง 5 เสมอ
- **เกณฑ์ promote (เขียนก่อนรัน):** จำนวนวันสัญญาณ ~700–900 → standard error ของ corr ≈ 1/√n ≈ 0.035 → ผ่านเมื่อ **IC ≥ 0.05 (≈1.5σ) และเครื่องหมายเดียวกัน ≥4/6 walk-forward folds** — Grinold ชี้มืออาชีพอยู่กันที่ IC 0.02–0.10 อย่าตั้งเกณฑ์เพ้อฝัน
- **ธงแดงบังคับ:** IC ≈ 0 แต่ backtest กำไรบวก = ผลมาจาก variance/ต้นทุนเอียง ไม่ใช่ edge → verdict ต้องระวังเป็นพิเศษ (กติกา task-2)
- backtest เต็ม + DSR + benchmark คู่ → เดินพิธี §9 ครบทุกขั้น

### 1.5 จุดที่ตำราแตกบนทอง (failure modes)

1. **ทองไม่มี overnight halt จริง** — ตลาดเดิน ~23 ชม. "NY open 09:30 ET" คือมรดกจาก COMEX pit ไม่ใช่จุด information release แบบหุ้น → สมมติฐาน ORB อาจล้มทั้งยวง — นี่คือคำถามที่ F2 มีหน้าที่ตอบด้วยเลข ไม่ใช่เถียงกัน
2. **DST** — 09:30 ET = 20:30 ไทยหน้าร้อน / 21:30 หน้าหนาว · hardcode offset = วัดกล่องผิดแท่ง = ทดสอบกลยุทธ์คนละตัวโดยไม่รู้ตัว (กับดักอันดับหนึ่ง — task-2 ประกาศแล้ว)
3. **Intrabar ambiguity** — แก้ด้วยกติกาแพ้เสมอ (§1.1)
4. **วันครึ่งวัน (CME early close)** — วันหยุดสหรัฐ (Thanksgiving, Christmas Eve ฯลฯ) session พิการ → ทำลิสต์ half-days แล้ว exclude นับลง days_skipped
5. **Breakout คือสไตล์ที่คนเล่นแน่นสุดในตลาด** — คาด edge บางหรือศูนย์หลังต้นทุน · ถ้ารอด = decay watch เข้มสุดในทำเนียบ (§10)

*(มั่นใจ 85% ว่านี่คือวิธีทดสอบที่ถูก · มั่นใจเพียง ~30–40% ว่าท่านี้จะ "ผ่าน" จริงบนทอง — และนั่นแหละคือเหตุผลที่ต้องวัดก่อนเชื่อ)*

---

## 2. กระบวนท่า ๒ — โครงสร้างของราคา (price structure) — เรขาคณิตของไม้ + ตัวกรอง

### 2.1 สัญญาณระดับสูตร

| ท่า | นิยาม (formula-level) | บทบาท |
|---|---|---|
| **Swing geometry** | swing high บน M15 = แท่งที่ high สูงกว่าเพื่อนบ้าน k=2 แท่งทั้งสองข้าง (fractal) · swing low กลับด้าน → SL วางใต้/เหนือ swing ล่าสุด · trail เลื่อนตาม swing ใหม่ที่ยืนยันแล้วเท่านั้น (ไม่เลื่อนถอย) | **เรขาคณิตทางออก** — อยู่ในทุกกลยุทธ์แล้ว (A ข้อ 4 / B / D) |
| **Range เป็นโครงสร้างอ้างอิง** | SL ของ A/D = ขอบกรอบฝั่งตรงข้ามเสมอ — โครงสร้างกำหนดจุดออก ไม่ใช่อารมณ์ | เรขาคณิต — อยู่แล้ว |
| **Wyckoff phase** | state machine จาก `smartmoney/rules/wyckoff.py` (accumulation / markup / distribution / markdown — โค้ด Wave 0–5) — **freeze พารามิเตอร์เดิมทั้งหมด ห้าม re-tune** (re-tune = trial ใหม่แอบแฝง ไม่ลงบัญชี = โกง DSR) | **ตัวกรอง binary**: ห้ามเข้าไม้สวน phase (เช่น ห้าม long ใหม่ใน markdown, ห้าม short ใหม่ใน markup) |
| **Volume Profile POC/HVN/LVN** | `smartmoney/rules/volume_profile.py` (freeze เดิม) — POC = ราคาที่ volume หนาสุด, LVN = โซนบาง (ราคาวิ่งผ่านเร็ว) | ตัวกรอง/บริบท thesis (เช่น เป้า trail อ้าง HVN ถัดไป) |

### 2.2 Data: **ครอบครัวนี้ไม่ต้องหา data ใหม่** — M15/D1 + โค้ด smartmoney มีครบ
⚠️ ข้อจำกัดติดตัว: volume บน MT5 = **tick count ไม่ใช่ปริมาณซื้อขายจริง** — Volume Profile บนทองจึงเป็น proxy หยาบ (ของแท้คือ COMEX futures volume = ช้า/ต้องจ่าย — ไม่เอา ตามหลักงบฟรี §12) → จดเป็น caveat ใน card ช่อง 5 ทุกครั้งที่ตัวเลข VP โผล่ในรายงาน

### 2.3 บทบาท: **เรขาคณิต + ตัวกรอง binary** — ⛔ ห้ามเป็นสัญญาณเดี่ยวตลอดกาล (Wave 5 จ่ายค่าเรียนแล้ว: แพ้ buy&hold +208%)

นิยามให้คม (กันคนหลังสับสน): "position-context" ของครอบครัวนี้ = กำหนด **ที่วาง SL/trail** (เรขาคณิตของไม้ → กระทบระยะ SL → กระทบ lots โดยกลไก $1/SL_distance) — **ไม่ใช่**การ scale ขนาด risk; risk ต่อไม้ = $1 คงที่เสมอ ไม่มีครอบครัวไหนแตะได้

### 2.4 วัดยังไง

- **Ablation** (task-2 Boss-6 ข้อ 2): combo ดีสุดของ A และ D ± structure filter → เทียบ ΔR ชัด ๆ
- **เกณฑ์ promote filter (เขียนก่อนรัน):** ผ่านเมื่อ (ก) expectancy_R เพิ่ม ≥ **+0.03R** หรือ (ข) maxDD_R ลดลง ≥ **20%** โดย expectancy แย่ลงไม่เกิน 0.01R — และ (ค) n_trades หลังกรองยัง ≥ **100** (กรองจนเหลือน้อย = ความจริงทางสถิติหายไปพร้อม sample)
- IC เชิงครอบครัว (Coverage Matrix): Spearman ระหว่าง state (markup=+1, markdown=−1, อื่น=0) กับ forward return จนปิด session — รายงานตรง ๆ แม้ได้ ~0

### 2.5 จุดที่ตำราแตกบนทอง

1. **ตลาด all-time-high ไม่มีโครงสร้างเหนือหัว** — ทอง 2024–26 ทำ ATH ซ้ำ ๆ = ไม่มี supply zone/HVN ด้านบนให้อ้าง → filter โครงสร้างจะ "เงียบ" ในช่วงที่ตลาดวิ่งแรงสุดพอดี — ablation ต้อง slice ดูช่วง price discovery แยก (diagnostic เท่านั้น)
2. **Wyckoff phase เป็น state ตามหลัง (lagging)** — เก่งเรื่อง "ห้ามสวน" แต่อย่าหวังให้ชี้จุดกลับตัว — ใครเอาไปใช้ทาย reversal คือใช้ผิดตำรา
3. tick volume ≠ volume จริง (§2.2) — VP บนทองน่าเชื่อน้อยกว่าบนหุ้น/futures โดยโครงสร้าง

*(มั่นใจ 80% — โค้ดมีอยู่แล้ว วิธีวัดชัด; ความเสี่ยงหลักคือ filter ตัด sample มากเกินจนติดธง low-n)*

---

## 3. กระบวนท่า ๓ — อารมณ์ของตลาด (market sentiment) — veto จากฝูงชน

### 3.1 สัญญาณระดับสูตร

| ท่า | นิยาม (formula-level) | หมายเหตุ |
|---|---|---|
| **COT percentile** | `pctile = percentile_rank(net_position, rolling 156 สัปดาห์)` โดย net_position = ฐานะสุทธิ large speculators / managed money ตามนิยามใน `smartmoney/rules/cot.py` เดิม (**freeze — ห้ามเปลี่ยนนิยามกลางทาง**) · โซน extreme: **pctile ≥ 90 = crowded long · ≤ 10 = crowded short** — เกณฑ์ 90/10 เลือกจากวรรณกรรมล่วงหน้า **ไม่ scan หาค่าสวย** | data มีแล้ว `backtest/data/cot_gold.csv` |
| **DXY direction** | dollar index (FRED `DTWEXBGS`) เทียบ EMA20 ของตัวเอง → บอกลม risk-on/off ที่กดทองตรงสุด | บริบท thesis (ไม่ veto) |
| **Real-yield direction** | ทับกับครอบครัว 5 — **วัดที่ครอบครัว 5 ที่เดียว ไม่นับซ้ำ** (กัน double-count หลักฐานเดียวกันสองช่อง) | – |

### 3.2 Data

| ชุด | แหล่ง | ค่าใช้จ่าย | ความถี่ | กับดักที่ต้องเขียนเป็นโค้ด |
|---|---|---|---|---|
| COT | CFTC (cftc.gov — Legacy/Disaggregated futures-only, gold) — มี `cot_gold.csv` แล้ว | ฟรี | รายสัปดาห์ | **ประกาศศุกร์ 15:30 ET ด้วย data ณ วันอังคาร** → backtest ต้อง lag ด้วย "วันประกาศ" ไม่ใช่วันข้อมูล — **lookahead trap อันดับหนึ่งของครอบครัวนี้** · ไฟล์ต้องมีคอลัมน์ release_date · สัปดาห์หายช่วง government shutdown (2013, 2018–19) ต้อง handle เป็น missing ไม่ใช่ interpolate |
| DXY | FRED `DTWEXBGS` (Nominal Broad U.S. Dollar Index) — CSV: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS` | ฟรี | รายวัน | release lag ~1 วันทำการ — ใช้ค่า as-of ที่มีจริง ณ เวลาตัดสิน |

### 3.3 บทบาท: **veto/บริบท เฉพาะโซน extreme**

- สำหรับ A/D (day trade): **veto ทิศ** — pctile ≥ 90 → ห้ามเปิด long ใหม่ · ≤ 10 → ห้ามเปิด short ใหม่ (เข้าใจให้ถูก: veto ไม้ **ใหม่** สวนฝูงชนที่แน่นสุด ไม่ใช่สัญญาณให้เข้าอีกฝั่ง)
- สำหรับ B/E (swing): บริบทใน thesis (`evidence_6` ช่อง 3)
- ⛔ **ไม่เป็นสัญญาณเดี่ยว** (Wave 5) และ **ไม่ทำ COT mean-reversion standalone** — extreme เกิด ~10% ของสัปดาห์ต่อฝั่ง → ~26 event/5 ปี = sample ตายตั้งแต่เกิด (card ช่อง 6 ไม่มีวันหลุดธง low-n)

### 3.4 วัดยังไง

- **IC**: Spearman corr ระหว่าง COT percentile (ณ วันประกาศ) กับ forward return 1 สัปดาห์ **non-overlapping** — horizon เดียว fix ล่วงหน้า; horizon อื่น (2/4 สัปดาห์) = exploratory ติดป้าย ใช้ promote ไม่ได้ (overlapping windows ทำ p-value โกหก)
- n ≈ 260 สัปดาห์ (5 ปี) → SE ≈ 0.062 → **เกณฑ์: |IC| ≥ 0.10 บน full sample และเครื่องหมายคงเส้นคงวาในโซน extreme** (แยกรายงาน IC เฉพาะสัปดาห์ extreme ด้วย — วรรณกรรมชี้ COT ใช้ได้เฉพาะ extreme เราวัดเองก่อนเชื่อ)
- **Ablation**: A/D combo ดีสุด ± COT-extreme veto (อยู่ใน 6 runs ของ task-2 แล้ว) — เกณฑ์ promote เดียวกับ §2.4
- วัดแล้ว ~0 → **รายงาน 0 ตรง ๆ ใน Coverage Matrix** (หลัก boss6: ทำตามคำแนะนำ ≠ ทุกข้อต้องกลายเป็น edge — กัน checkbox theater)

### 3.5 จุดที่ตำราแตกบนทอง

1. **extreme ค้างได้เป็นปีใน secular bull** — 2024–25 managed money long หนักตลอดขาขึ้นยาว: crowded ≠ กลับตัว → ใช้เป็น veto ไม้ใหม่พอ ห้ามใช้เป็นสัญญาณ reversal
2. **ผู้ซื้อตัวจริงของรอบนี้ไม่อยู่ใน COT** — ธนาคารกลางซื้อ OTC/official sector ไม่ผ่าน futures → COT เห็นภาพไม่ครบโดยโครงสร้าง (จุดบอดถาวร จดใน thesis)
3. lag 3 วัน + สัปดาห์หาย (§3.2) — โค้ดต้อง handle ก่อน ไม่ใช่ค่อยเจอตอนรัน

*(มั่นใจ 75% — วรรณกรรม COT ผลปนกันจริง เราจึงยึด "วัดเองก่อนเชื่อ" ตาม boss6)*

---

## 4. กระบวนท่า ๔ — ข่าวที่เกี่ยวข้อง (news) — โล่ ไม่ใช่ดาบ

### 4.1 สัญญาณระดับสูตร

- **ปฏิทินข่าวแดง** `backtest/data/red_news.csv` (สร้างใน F2): อย่างน้อย 3 event —
  - **NFP** — ศุกร์แรกของเดือน 08:30 ET (แหล่ง: BLS release schedule, bls.gov — ฟรี มีย้อนหลังและล่วงหน้า)
  - **CPI** — ~กลางเดือน 08:30 ET (แหล่ง: BLS เช่นกัน)
  - **FOMC** — 8 ครั้ง/ปี แถลง 14:00 ET + press conference 14:30 ET (แหล่ง: federalreserve.gov meeting calendar)
  - รูปแบบไฟล์: `date_utc, event, time_et, time_utc` — แปลง ET→UTC ต้องเคารพ DST ย้อนหลังรายวัน (ห้าม offset คงที่)
  - ครอบคลุม: ย้อนหลังเต็มช่วง data M15 + ล่วงหน้า 3 เดือน (สำหรับ F4/F5 ใช้ต่อ)
- **กฎ**: วันข่าวแดง = ไม่เข้าไม้ใหม่ + ไม่ถือคร่อม — F2 ใช้ **skip ทั้งวัน** (ตัดสินใจครั้งเดียวก่อน session, เรียบง่าย, ไม่มีพารามิเตอร์หน้าต่างให้จูน)

### 4.2 บทบาท: **veto (ป้องกัน) — default ON โดย doctrine**

เหตุผลไม่ใช่ "ข่าวทำนายไม่ได้" แต่คือ **spread ถ่าง 5–10 เท่าตอนข่าวออก = ภาษีฆ่าพอร์ตเล็ก โดยข้อเท็จจริง** — filter นี้เป็นตัวเดียวที่**ไม่ต้อง earn ที่ยืน**ด้วย ablation (ต่างจาก filter อื่นใน §7.2 กฎข้อ 3) เพราะ rationale เป็นเรื่องต้นทุนล้วน ไม่ใช่เรื่อง edge

### 4.3 วัดยังไง

- **Ablation กลับด้าน** (−news ใน 6 runs ของ task-2): ถอด filter เพื่อ "ตีราคาการหลบ" (ΔR ของการมี filter) — ผลเป็นข้อมูลรายงานให้บอส/owner เห็น **ไม่ใช่เงื่อนไขถอด filter**
- **gate log**: ทุกไม้ที่โดน block ด้วยเหตุข่าวต้องมี record ตรวจย้อนได้รายไม้ (boss6 ข้อ 4 — พิสูจน์ว่ากฎถูกบังคับใช้จริง ไม่ใช่กฎกระดาษ)
- **งานวัดเชิงรุก (measurement-only — ไม่ใช่กลยุทธ์):** event study post-news drift —
  - นิยาม: abnormal return = return M15 หลัง event เทียบ baseline ของช่วงเวลาเดียวกันวันไม่มีข่าว · สะสมเป็น CAR (cumulative abnormal return) ที่ +1h และ +4h หลัง NFP/CPI/FOMC แยกตาม sign ของแท่งแรกหลังข่าว
  - จุดประสงค์: ถ้ามี drift เชิงระบบใหญ่พอชนะ spread ข่าว (คิดที่ 5–10× ปกติ = ~$1.5–3.0/oz) → ค่อยเสนอเป็นผู้สมัคร**ใหม่ในอนาคต** ผ่านพิธีเต็ม §9 + ตั้ง trial budget ใหม่
  - ความคาดหวัง honest: **ไม่น่ารอด** — ต้นทุนถ่างตรงวินาทีที่สัญญาณเกิดพอดี · งานนี้ไม่กิน trial budget (ไม่มีการเลือกกลยุทธ์จากมัน)

### 4.4 จุดที่ตำราแตกบนทอง

1. **ช็อกไม่ลงปฏิทิน** — geopolitics/สงคราม/แบงก์ล้ม หลบด้วยปฏิทินไม่ได้ → นั่นคือหน้าที่ของ SL + daily breaker (ครอบครัว 6) ไม่ใช่ของครอบครัวนี้ — แบ่งหน้าที่ให้ชัดจะได้ไม่หลอกตัวเองว่า "กันข่าวแล้ว = ปลอดภัย"
2. **spread ณ นาทีข่าวในอดีตไม่มี data จริง** → backtest ตีมูลค่า "การหลบ" ได้ไม่แม่น — จดเป็น caveat ตรง ๆ ใน card ห้ามเสกเลขถมช่องว่าง
3. surprise magnitude (ตัวเลขจริง vs คาด) สำคัญกว่า event เกิด/ไม่เกิด — เรา**จงใจไม่โมเดล** surprise เพราะเข้าเขต news NLP ที่แบนไว้ (§0.2) จนกว่าจะมีหลักฐานใหม่ระดับเปลี่ยนใจ

*(มั่นใจ 88% — จุดยืน "โล่ ไม่ใช่ดาบ" ตรง canonical และตรงคณิตต้นทุน §0.3)*

---

## 5. กระบวนท่า ๕ — อิทธิพลของปัจจัยพื้นฐาน (fundamentals) — แผนที่สนามรบ

### 5.1 สัญญาณระดับสูตร

| ท่า | นิยาม (formula-level) | ความถี่ |
|---|---|---|
| **Real-yield regime** | FRED `DFII10` (10-Year TIPS constant maturity) · สัญญาณทิศ: `Δ20 = DFII10[t] − DFII10[t−20bd]` — ลง = ลมหนุนทองตามทฤษฎี (ต้นทุนค่าเสียโอกาสของสินทรัพย์ไม่มี yield ลด) · **คู่บังคับ: rolling correlation 60 วันทำการ ระหว่าง daily gold return ↔ ΔDFII10 — วัดสด** · `corr ≥ −0.2` (ผกผันหาย) = regime ตำราแตก → ห้ามใช้สัญญาณทิศจนกว่า corr กลับ | รายวัน |
| **Dollar trend** | `DTWEXBGS` เทียบ EMA50 ของตัวเอง: ต่ำกว่า = dollar อ่อน = ลมหนุนทอง | รายวัน |
| **Central bank net purchases** | World Gold Council รายไตรมาส (gold demand trends — ฟรี) — ผู้ซื้อเชิงโครงสร้างของรอบ 2022–24 (~1,000 ตัน/ปี) | รายไตรมาส (ช้า — **ห้ามใช้จับจังหวะ** เป็นบริบทเล่าเรื่องใน thesis เท่านั้น) |
| **ETF flows (ทางเลือก — วัดก่อนใช้)** | GLD tonnage รายวัน (SPDR เผยแพร่ฟรีบนเว็บกองทุน) — proxy อุปสงค์ฝั่งลงทุนตะวันตก · สัญญาณ: Δ5 วันของ tonnage | รายวัน · เข้าระบบได้ต่อเมื่อ IC ผ่านเกณฑ์ §5.4 เท่านั้น |

### 5.2 Data: FRED CSV (`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10` และ `?id=DTWEXBGS`) + WGC + SPDR — **ฟรีทั้งหมด รายวัน/รายไตรมาส** · boss6 ระบุ: "ชิ้นเดียวที่ต้องสร้างใหม่ — ไฟล์เดียว data ฟรี ไม่มี dependency ใหม่ — คิวหลัง F2 core"

### 5.3 บทบาท: **บริบท thesis (weekly macro snapshot เข้า `evidence_6` ช่อง 5) + regime gate ของท่า E (§8)** — ⛔ ไม่ใช่ trigger เข้าไม้ (ความถี่ macro ≠ ความถี่ day trade) · จนกว่าโมดูลมา ช่องนี้ใน thesis = `na_reason` ระบุตรง ๆ (กติกา boss6)

### 5.4 วัดยังไง

- **Rolling correlation 60d** รายงานสดใน weekly snapshot — นี่คือเครื่องวัด "ตำรายังใช้ได้ไหม" ไม่ใช่ตัวทำนาย (boss6 กำหนดหลักการแล้ว — ตำรานี้กำหนดตัวเลข: window 60bd, threshold −0.2)
- **IC**: Spearman ระหว่าง Δ real-yield รายสัปดาห์ กับ forward return ทอง 1 สัปดาห์ non-overlapping · n ≈ 260 → **เกณฑ์: |IC| ≥ 0.10** — GLD flows ใช้เกณฑ์เดียวกัน
- **Ablation บน B**: ท่า E1/E2 (§8) = B ± macro permission filter → ΔR — เกณฑ์ promote เดียวกับ §2.4

### 5.5 จุดที่ตำราแตกบนทอง — **ครอบครัวนี้คือตัวอย่างคลาสสิกที่สุดของ "ตำราแตก"**

1. **2022–24: real-yield พุ่งจากติดลบสู่ 2%+ ทองไม่ลง แถมทำ ATH** — ธนาคารกลางซื้อท่วม (~1,000 ตัน/ปี) + de-dollarization หลัง sanctions → โมเดล static ที่ fit ก่อน 2022 ตายเรียบทั้งกระดาน → กฎเหล็กของครอบครัวนี้: **ทุกการใช้เชิงทิศต้องผ่าน rolling corr สดก่อนเสมอ** — textbook เป็นสมมติฐาน ไม่ใช่ข้อเท็จจริง
2. ข้อมูล CB รายไตรมาส + ประกาศช้าหลายสัปดาห์ → เป็นบริบท ไม่มีวันเป็นสัญญาณ
3. DXY กับทองบางช่วงถูกขับด้วยช็อกเดียวกัน (เช่น flight-to-safety ทั้งคู่ขึ้น) — correlation ไม่เสถียรสองทิศ อย่าตีความเชิงกลไกตายตัว

*(มั่นใจ 80% ในการออกแบบ — ความมั่นใจว่า "จะเจอ IC ใช้ได้" ต่ำกว่านั้นมาก ~40% เพราะ regime เพิ่งแตกและอาจยังไม่กลับ)*

---

## 6. กระบวนท่า ๖ — ปัจจัยจิตวิทยา (psychology) — เกราะที่กลายเป็นดาบ

### 6.1 ฝั่งตัวเอง — ✅ สร้างเสร็จแล้ว (ครอบครัวเดียวที่จบ 100% วันนี้)

| กลไก (บังคับด้วยโค้ด ไม่ใช่กำลังใจ) | กันอะไร |
|---|---|
| thesis ก่อนเข้าทุกไม้ + ห้ามเลื่อน SL ถอยหนี | hope / denial |
| แพ้ 2 ไม้ = จบวัน (daily circuit-breaker −$2) | revenge trading / tilt |
| เสี่ยงคงที่ $1/ไม้ ห้ามเพิ่มหลังแพ้ | สัญชาตญาณ martingale |
| audit card 7 ช่อง | overconfidence / หลอกตัวเอง |
| postmortem ทุกไม้ → trader-memory | ลืมแผลเดิมแล้วทำซ้ำ |
| ชั้นวินัย 5 skills: regime → breaker → sizer → memory → gate | ทั้งหมด 617 tests + negative tests 4 เคส (ประตูมีฟันจริง) |

### 6.2 มุมบุกของครอบครัวนี้ (ทำไมอยู่ในตำรา "วิทยายุทธ" ไม่ใช่แค่โล่)

1. **"discipline alpha"** — งานวิจัยฝั่ง retail ชี้ตรงกัน (Barber & Odean; BIS; งาน day-trader บราซิล/ไต้หวัน): ผลตอบแทนรายย่อยหายกับ overtrading/tilt/martingale มากกว่าหายเพราะสัญญาณห่วย → การ**ปฏิเสธไม้ EV ลบอย่างเป็นระบบ** (วันข่าว, หลังแพ้ 2 ไม้, ขนาดเกิน) = edge ที่แน่นอนที่สุดที่ retail ถือได้ — และเราถือมันอยู่แล้วแบบพิสูจน์ได้
2. **Survival = เงื่อนไขจำเป็นของ Breadth** — Grinold ต้องการจำนวนตัดสินใจเยอะ → พอร์ตต้องรอดนานพอจะเก็บ n · เกราะคือสิ่งที่ทำให้เก็บ n ได้ (drawdown 50% ต้อง +100% กลับเท่าทุน — คณิตไม่ปรานีใคร)
3. **ราคาของเกราะวัดได้** — F2 รันสองชั้น raw vs disciplined (Quantopian ข้อ 3): ส่วนต่าง (a)−(b) = เบี้ยประกันที่จ่ายให้เกราะ · **verdict ยึด disciplined เสมอ** เพราะเราเทรดสวมเกราะเสมอ — raw รอดแต่ disciplined ตาย = ทางนั้นตายจริง ไม่มีข้อยกเว้น

### 6.3 ฝั่งฝูงชน: COT extremes = จิตวิทยาฝูงชนแบบวัดได้ → วัดที่ครอบครัว 3 ที่เดียว (ไม่นับซ้ำ)

### 6.4 วัดยังไง: พิสูจน์แล้ว (617 tests + gate log GO/NO_GO ทุกการตัดสิน + postmortem records) · เพิ่มจาก F2: ตาราง (a)−(b) ต่อกลยุทธ์ · จาก F4: นับการแหกกฎแยกจากผลกำไร (เป้า 0 — เดือนที่กำไรแต่แหกกฎ 5 ครั้ง = สอบตก เพราะกำไรจากการแหกกฎคือยาพิษที่สอนนิสัยฆ่าพอร์ตจริง — task-4)

### 6.5 จุดที่ตำราแตก: **เกราะหนาเกินก็ฆ่า alpha ได้** (ทุก constraint ทำพอร์ตเบี่ยงจากสัญญาณดิบ — Quantopian เตือน) → ถ้า (a)−(b) โตผิดปกติในกลยุทธ์ไหน รายงานเป็นประเด็นถึง owner พร้อมตัวเลข ไม่ใช่แอบถอดเกราะเอง

*(มั่นใจ 95% — ครอบครัวเดียวที่หลักฐานจบอยู่ในมือแล้ว)*

---

## 7. ชั้นรวมท่า (Combination Layer) — รวม 6 ครอบครัวเป็นการตัดสินใจเดียว โดยไม่หลอกตัวเอง

### 7.1 เทียบ 3 สถาปัตยกรรม (ตัดสินด้วยเหตุผล ไม่ใช่รสนิยม)

| สถาปัตยกรรม | วิธีทำงาน | พารามิเตอร์ที่ต้อง fit | ต้นทุน trials/DSR | เหมาะเมื่อ | คำตัดสิน |
|---|---|---|---|---|---|
| **Confluence scoring** (ถ่วงน้ำหนักรวมคะแนน → threshold) | `score = Σ wᵢ·factorᵢ` เข้าเมื่อ score เกินเส้น | **น้ำหนักทุกตัว + threshold** — บน asset เดียว sample ไม่กี่ร้อยไม้ = เครื่องผลิต overfit; น้ำหนักคือหัวใจทั้งหมดและ fit อย่างซื่อสัตย์ไม่ได้ที่ n เท่านี้ (บทเรียนเดียวกับ scoring engine 300 ตัวแปรของบอส — ห้องสมุด `least-resistance` §2.2: "น้ำหนักพวกนี้คือหัวใจทั้งหมด และต้องถูก fit → overfit risk กลับมา") | สูงมาก — ทุก config น้ำหนัก = trial ที่ต้องลงบัญชี | มี breadth ข้ามหลาย asset (cross-sectional) ให้ค่าเฉลี่ยช่วย | ❌ **ปฏิเสธ ณ ตอนนี้** — ทบทวนได้เมื่อ universe ขยายหลาย asset (BACKLOG) |
| **Regime-gated switching** (สลับกลยุทธ์ตาม regime) | classifier แบ่งตลาด → ใช้กลยุทธ์คนละตัวต่อ regime | ตัว classifier + กลยุทธ์ต่อ regime | คูณ trials × จำนวน regime · sample ต่อ regime หดจนธง low-n ทุกช่อง | data ยาวมาก + regime นิยามได้แข็งจากภายนอก (ไม่ fit จากผล) | ❌ ยังไม่ทำ — เก็บเป็นทางอนาคต ถ้า walk-forward slice โชว์ split ชัดเจนซ้ำ ๆ หลายปีติด |
| **Veto/permission stack** (ตัวกรอง binary ซ้อนชั้น) | trigger เดียว + veto ใช่/ไม่ใช่ เรียงชั้น | **เกือบศูนย์** — threshold ทุกตัวเลือกจากวรรณกรรม/มาตรฐานล่วงหน้า (COT 90/10 · phase contra · ข่าวแดง · Δ20d) ไม่ scan หาค่าสวย | ต่ำ — filter ละ 1 ablation ที่ pre-register แล้วใน task-2 | sample เล็ก asset เดียว — **คือสถานการณ์เราเป๊ะ** | ✅ **เลือกทางนี้** |

เหตุผลปิดท้าย: veto stack แมปตรงกับสถาปัตยกรรมที่มีอยู่ (discipline-gate = GO/NO_GO binary อยู่แล้ว) — "เสียบของเดิม ไม่สร้างประตูใหม่" (หลัก boss6 ข้อ 3) · และมันคือ Grinold ในทางปฏิบัติ: trigger ให้ Breadth, filter ที่ผ่านการวัดเพิ่ม IC

### 7.2 กระบวนท่ารวม (decision stack ต่อไม้ — บนลงล่าง เจอ NO ชั้นไหนหยุดชั้นนั้น + ลง gate log)

```text
ชั้น 0 เกราะ (ครอบครัว 6): breaker ยัง armed? วันนี้ยังไม่แพ้ครบ 2 ไม้? thesis เขียนแล้ว
        (พร้อม evidence_6 ครบ 6 คีย์ + invalidation)? → ไม่ผ่าน = ไม่มีไม้
ชั้น 1 veto ข่าว (ครอบครัว 4): วันนี้ข่าวแดง? → ใช่ = ปิดจอ  [default ON เสมอ — doctrine ต้นทุน §4.2]
ชั้น 2 veto โครงสร้าง (ครอบครัว 2): Wyckoff state สวนทิศไม้? (long ใน markdown / short ใน markup)
        → veto  [เปิดใช้เฉพาะเมื่อ ablation ผ่านเกณฑ์ §2.4]
ชั้น 3 veto อารมณ์ (ครอบครัว 3): COT pctile ≥90 ห้าม long ใหม่ · ≤10 ห้าม short ใหม่
        → veto  [เปิดใช้เฉพาะเมื่อ IC §3.4 + ablation ผ่าน]
ชั้น 4 gate macro (ครอบครัว 5): เฉพาะท่า swing/E — regime ไม่อนุญาตทิศนี้ (เช่น Δ20d DFII10 ขึ้น
        + rolling corr ยังผกผัน → ห้าม long ใหม่) → veto  [wave 2 — หลังโมดูล fundamentals]
ชั้น 5 trigger (ครอบครัว 1): สัญญาณ mechanical ของกลยุทธ์ (ORB / straddle / swing pullback)
        → ได้ ทิศ + จุดเข้า
ชั้น 6 เรขาคณิต (ครอบครัว 2): SL = ขอบ range ตรงข้าม (A/D) หรือใต้ swing ล่าสุด (B)
        · trail ตาม swing M15 → ได้ ระยะ SL
ชั้น 7 ขนาด: lots = $1 / SL_distance ปัดลง volume_step — คงที่ตลอดกาล ครอบครัวอื่นห้ามแตะตัวเลขนี้
```

**กฎเหล็กของชั้นรวมท่า:**

1. **trigger มีได้ครอบครัวเดียว (ครอบครัว 1)** — ครอบครัวอื่นเป็น binary veto/gate/เรขาคณิตเท่านั้น (บทเรียน Wave 5: เอาบริบทมาเป็นปุ่มซื้อ = แพ้ buy&hold)
2. **ห้าม modulate ขนาดไม้ด้วยความมั่นใจ** — "มั่นใจขึ้น = ไม้ใหญ่ขึ้น" คือ confluence scoring แอบเข้าหลังบ้าน + ชนกฎเหล็ก $1/ไม้ · ครอบครัว 2 เปลี่ยน "ระยะ SL" ได้ (เรขาคณิต — lots เปลี่ยนตามกลไก) แต่ **risk ต่อไม้คงที่ $1 เสมอ**
3. **filter ต้อง earn ที่ยืน** — default OFF ทุกตัว (ยกเว้นข่าว = ON โดย doctrine ต้นทุน) เปิดใช้ต่อเมื่อผ่านเกณฑ์ promote ที่เขียนล่วงหน้าใน §2.4/§3.4/§5.4 — ไม่มี filter ไหนเข้าระบบเพราะ "เผื่อไว้" หรือ "ดูครบดี"
4. **เพดาน veto active พร้อมกัน ≤ 3 ตัว** (ไม่รวมข่าว/เกราะ) — ทุก veto ตัด sample; ซ้อนเยอะ = n หด = ความจริงทางสถิติหาย · ถ้าผ่านเกณฑ์เกิน 3 ตัว เลือกตาม ΔR สูงสุด และรายงานตัวที่ไม่ได้ใช้ใน Coverage Matrix
5. **ทุกชั้นลง gate log** — ไม้ที่โดน veto ต้องบอกได้ว่าโดนชั้นไหนเพราะอะไร (มาตรฐานเดียวกับ discipline-gate เดิม — ตรวจย้อนรายไม้)

### 7.3 บัญชี trial ซื่อสัตย์ (กลไกกันหลอกตัวเอง — ยิ่งลองเยอะ เกณฑ์ DSR ยิ่งโหด = ตั้งใจ)

ทุก run ที่ "มีสิทธิ์ถูกเลือก" ต้อง append `backtest/trials_log.jsonl` **ก่อนดูผล** · DSR ของทุกกลยุทธ์นับ **n_trials รวมทั้งไฟล์** ไม่ใช่นับแยกต่อกลยุทธ์ (กติกา task-2 ข้อ 3):

| ก้อน trial | เงื่อนไขรัน (เขียนก่อนเห็นผลทั้งหมด) | จำนวน |
|---|---|---|
| A core grid (range {15,30} × bias {EMA20,EMA50}) | แน่นอน (task-2) | 4 |
| D core grid (buffer {0,0.20} × attempts {1,2}) | แน่นอน (task-2) | 4 |
| B swing (พารามิเตอร์เดียว ไม่ scan) | แน่นอน (task-2) | 1 |
| Ablation A/D ดีสุด (±structure, ±COT, −news) | แน่นอน (task-2 Boss-6) — แต่รันเฉพาะ filter ที่รอด IC pre-check (ตัวที่ IC ตายไม่ต้องเปลืองบัญชี) | ≤6 |
| A+/D+ full-stack (filters ที่ผ่าน promote รวมกัน) | เฉพาะเมื่อ ≥2 filters ผ่านเกณฑ์ promote | ≤2 |
| E1/E2 macro-gated swing (§8) | เฉพาะเมื่อ B raw expectancy > 0 (เงื่อนไขเขียนตอนนี้ ก่อนเห็นผล — B ตายสนิทแล้ว filter ไม่ชุบชีวิต ไม่เผา trial ฟรี) | ≤2 |
| **เพดานรวมทั้งแผน** | | **≤19** |

- **benchmark (C buy&hold, naive trend proxy) log ด้วย flag `benchmark:true`** — ไม่นับใน n_trials เพราะไม่มีการ "เลือก" ระหว่างมัน (ไม่มี selection bias) แต่ log เพื่อ provenance
- **raw vs disciplined ไม่นับ trial แยก** — เป็น dual-report ของ run เดียวกัน ไม่ใช่การเลือก
- **IC pre-check ไม่นับ trial** (ไม่มี PnL ให้เลือก) แต่กิน researcher degrees of freedom → กันด้วย **fix horizon หลักต่อครอบครัวล่วงหน้า**: habit = จนปิด session · structure = จนปิด session · sentiment = 1 สัปดาห์ · fundamentals = 1 สัปดาห์ — horizon อื่นติดป้าย exploratory ใช้ promote ไม่ได้
- **พิธีแก้บัญชี (amendment):** อยากรันเกินเพดาน → แก้ตารางนี้ + เหตุผล **ก่อนรัน** + สรุปให้ owner เห็นในรายงานถัดไป — แก้ย้อนหลัง = โกง ระบบต้องปฏิเสธ (n_trials ใน card ต้องตรงกับไฟล์ log จริงเสมอ — task-1 ช่อง 2 ตรวจอยู่แล้ว)

*(มั่นใจ 85% — veto stack คือ conclusion ที่แข็งแรงสุดของตำรานี้; ความเสี่ยงคือมันดู "จืด" — แต่จืดที่พิสูจน์ได้ ชนะหวือหวาที่หลอกตัวเอง)*

---

## 8. ทำเนียบกลยุทธ์ (Strategy Roster)

### 8.1 รบตอนนี้ (F2 — กฎเต็มอยู่ §1.1 และ task-2)

| id | ท่า | กฎย่อ | ครอบครัวที่ใช้ |
|---|---|---|---|
| **A** `orb_ny15_v1` | ORB NY + bias D1 | §1.1 ท่า A | 1 trigger + 2 เรขาคณิต + 4 veto |
| **B** `swing_ma200_v1` | swing trend-follow D1: long เมื่อ close > MA200(D1) และ pullback แตะ EMA20 แล้วกลับตัว (close > high เมื่อวาน) · SL ใต้ swing low ล่าสุด (~$20–40) · trail chandelier ATR(14)×2 · close < MA200 → ปิดทันที · ถือข้ามคืน → หัก swap จริงทุกคืน (+วันคิด 3 เท่าตาม F0) · คาด ~40–80 ไม้/5 ปี → ติดธง low-n แน่นอน ยอมรับและเขียนตรง ๆ ใน card | 1 trigger + 2 เรขาคณิต |
| **C** | buy & hold: ซื้อแท่งแรกของ window ถือถึงแท่งสุดท้าย ไม่มี SL · คิด swap ถ้าเทียบบน CFD (จดสมมติฐานใน card) | benchmark 1 |
| **D** `orb_straddle_v1` | Asian-range OCO ไม่เดาทิศ — §1.1 ท่า D · รายงาน coverage คู่เสมอ: `n_days_traded/n_days_total + days_skipped แยกตาม filter` (skip เยอะผิดปกติ = ผล cherry-picked โดยไม่ตั้งใจ ต้องเขียนลง card) | 1 trigger + 2 เรขาคณิต + 4 veto |
| – | **naive trend proxy**: long-only เมื่อ close D1 > MA200 else flat — zero-cost logic, ไม่มีจังหวะเข้าออกละเอียด | benchmark 2 — จับ "cheap beta": ถ้า A/D corr สูงกับ proxy + ไม่ชนะ proxy หลังต้นทุน = momentum รีแพ็กเกจ ไม่ใช่ edge → ไปถือ proxy ถูกกว่า |

### 8.2 เกิดจากผลวัด (F2 ปลายทาง — conditional ตามบัญชี §7.3)

| id | ท่า | นิยาม | เกิดเมื่อ |
|---|---|---|---|
| **A+/D+** | combo ดีสุดของ A/D + ชุด filter ที่ผ่าน promote | stack ตาม §7.2 เปิดชั้น 2/3 ที่ผ่านเกณฑ์ — นี่คือรูปธรรมของ IR = IC × √Breadth: Breadth เท่าเดิม เพิ่ม IC ด้วยครอบครัวไม่ correlate | ≥2 filters ผ่านเกณฑ์ ablation |
| **E1** `swing_macro_ry_v1` | B + permission: เปิด long ใหม่เฉพาะเมื่อ `Δ20d(DFII10) < 0` และ rolling corr 60d ยังผกผัน (< −0.2) | ครอบครัว 5 เข้าระบบครั้งแรกแบบวัดได้ — ข้อมูลไม่ใช่ราคาตัวแรกของทำเนียบ | wave 2 (หลังโมดูล fundamentals) + B raw expectancy > 0 |
| **E2** `swing_macro_dxy_v1` | B + permission: เปิด long ใหม่เฉพาะเมื่อ `DTWEXBGS < EMA50(ตัวเอง)` | ทางเลือกที่ 2 ของ gate เดียวกัน — E1+E2 = trial budget ทั้งก้อนของครอบครัว 5 (2 trials) ห้ามงอกเพิ่มโดยไม่ผ่านพิธี amendment | เงื่อนไขเดียวกับ E1 |

### 8.3 งานวัดล้วน (measurement-only — ไม่มีสิทธิ์กลายเป็นกลยุทธ์จนกว่าจะผ่านวัด + ตั้ง trial ใหม่อย่างเป็นทางการ)

- Event study post-news drift (§4.3) — คาดว่าไม่รอดต้นทุนข่าว แต่วัดให้จบข้อสงสัย
- IC ของ GLD flows (§5.1) — |IC| ≥ 0.10 ค่อยเสนอเข้า E-family รุ่นถัดไป
- Boss-6 Coverage Matrix (boss6/task-2): 6 แถว × [เราใช้อะไร / อยู่ไหนในระบบ / IC / ablation ΔR / verdict] — render จาก JSON ห้ามพิมพ์เลขมือ — **หน้าโชว์บอสอย่างเป็นทางการ**

### 8.4 แบนถาวร (เขียนชื่อกันคนหลังหยิบกลับมา — เหตุผลใน §0.2/§0.3 + ไฟล์ canonical)

grid/martingale/hedge ค้าง · ML ทำนายราคา · news NLP/sentiment scraper · indicator stacking · scalping M1 (คณิต §0.3: ต้นทุน >40% ของ R) · COT mean-reversion standalone (sample ตาย §3.3) · order-flow/footprint fantasy บน MT5 retail (ไม่มี L2/volume จริง — ห้องสมุด least-resistance §2.3) · Kelly เต็มสูตร · LLM ปั้นคะแนน · เพิ่ม % เสี่ยงตามความมั่นใจ

---

## 9. พิธีพิสูจน์ (Edge-Proving Protocol) — ทางเดินบังคับของทุกกลยุทธ์ ไม่มีทางลัด

```text
ขั้น 1  DATA
       ได้ data + sha256 + ที่มา → card ช่อง 5 · M15 สองแหล่ง cross-check (§1.2)
       Done: ไฟล์อยู่จริง ตรวจ path ได้ (card ช่อง 5 ตรวจ existence — ไฟล์หาย = NO_GO)

ขั้น 2  IC PRE-CHECK (Quantopian ข้อ 1 — แยก "สัญญาณทำนายได้ไหม" ออกจาก "พอร์ตรอดต้นทุนไหม")
       Spearman corr สัญญาณ→forward return · single-asset time-series proxy (จด card ช่อง 5)
       · horizon fix ล่วงหน้าต่อครอบครัว (§7.3) · เกณฑ์ผ่านต่อครอบครัว: §1.4 / §2.4 / §3.4 / §5.4
       ผ่าน → มีสิทธิ์เผา trial backtest · ไม่ผ่าน → จอดที่ "context-only" รายงาน IC ตรง ๆ ใน Coverage Matrix
       (ประตูนี้คือตัวประหยัดบัญชี trial — ของห่วยตายก่อนเข้าสนาม ไม่เปลือง DSR ของทุกคน)

ขั้น 3  BACKTEST หักต้นทุนจริง
       spread จาก config/exness_cent.yml หักตอนเข้า · slippage: +1 point/ข้าง (A/B) · $0.05/ข้าง (D
       — stop order ตอนราคาวิ่ง ทั้ง entry และ SL) · swap เฉพาะถือข้ามคืน ตามค่าจริง F0 (+วันคิด 3 เท่า)
       · intrabar แบบแพ้เสมอ (§1.1) · append trials_log ก่อนดูผล
       ⚠️ placeholder cost ($0.30) ใช้ dev ได้ แต่ card ช่อง 3 = false จนกว่าสลับค่าจริง — ห้ามสรุปผลใด ๆ

ขั้น 4  WALK-FORWARD (walkforward.py ที่มีอยู่)
       rolling window: train 24 เดือน / test 6 เดือน / step 6 เดือน → ~6 folds บน 5 ปี
       ⚠️ พารามิเตอร์ไม่ re-fit ต่อ fold (grid ถูก pre-register แล้ว §7.3) — WF ที่นี่วัด "เสถียรข้ามเวลา"
       ผ่าน: oos_is_expectancy_ratio ≥ 0.5 (card ช่อง 2)
       แถม: slice รายปี + vol tercile = diagnostic เท่านั้น — ห้ามใช้ slice เลือกกลยุทธ์ (slicing จนเจอ
       ช่วงสวย = data snooping รูปแบบใหม่)

ขั้น 5  DSR + MONTE CARLO (deflated_sharpe.py + montecarlo.py ที่มีอยู่)
       DSR แก้ Sharpe เฟ้อจาก multiple testing / non-normal returns (Bailey & López de Prado)
       — input: n_trials = ทั้งไฟล์ trials_log, skew/kurtosis ของ returns, ความยาว track
       ผ่าน: DSR ≥ 0.95 · MC ให้ช่วง confidence ของ maxDD และ losing streak → ตั้ง kill criteria §10

ขั้น 6  BENCHMARK คู่ (Quantopian ข้อ 2)
       (1) ชนะ buy&hold risk-adjusted (card ช่อง 1: beats_benchmark_risk_adjusted = true)
       (2) เทียบ naive trend proxy: รายงาน corr ของ daily return — corr สูง + ไม่ชนะ proxy ชัด
           หลังต้นทุน = cheap beta รีแพ็ก → ตาย ไปถือ proxy ถูกกว่า (ไม่คุ้มความยุ่งของ ORB)

ขั้น 7  RAW vs DISCIPLINED (Quantopian ข้อ 3)
       (a) raw = สัญญาณล้วน ไม่มี breaker/cent-rounding · (b) disciplined = เกราะเต็ม
       (daily breaker −$2 · $1 sizing ปัด cent-lot · news filter) · รายงานส่วนต่าง (a)−(b) = ราคาเกราะ
       verdict ยึด (b) เสมอ — raw รอดแต่ disciplined แพ้ buy&hold = ทางนั้นตายจริง

ขั้น 8  AUDIT CARD (task-1 — ประตูเดียวของความจริง)
       build_card → validate_card → verdict ตาม hard rules (เป็นโค้ด ไม่ใช่ดุลยพินิจ):
       | ช่อง | เงื่อนไขผ่าน |
       | 1 benchmark    | beats_benchmark_risk_adjusted == true |
       | 2 overfitting  | dsr ≥ 0.95 และ n_trials ตรง trials_log จริง และ oos_is_ratio ≥ 0.5 |
       | 3 costs        | spread & slippage = true เสมอ · swap = true ถ้าถือข้ามคืน |
       | 4 maxDD        | มีค่าครบ (disclosure — ไม่มีเกณฑ์ตก) |
       | 5 provenance   | ทุกไฟล์มี hash + ที่มา + มีอยู่จริง |
       | 6 sample       | n ≥ 100 ไม่ติดธง · ต่ำกว่า = ติดธง (ไม่ fail แต่ verdict ต้องระบุ) |
       | 7 invalidation | rule ไม่ว่าง + parse ได้ (ตัวเลขเทียบ + เงื่อนไข halt ชัด) |
       GO เมื่อ 1,2,3,5,7 ผ่านครบ · ขาดฟิลด์/ไฟล์ = NO_GO ทันที
       GO → มีสิทธิ์เข้า F4 · NO_GO → จบ หรือกลับไปขั้นที่ fail พร้อมบันทึกว่าแก้อะไร (การแก้ = trial ใหม่)
```

หลัง F2: **F4 demo 1 เดือน ≥30 ไม้** — เกณฑ์ผ่านเข้า F5 (task-4, ตายตัว): ไม้ ≥30 · rolling expectancy ≥ 50% ของ backtest · การแหกกฎ = 0 ใน 2 สัปดาห์สุดท้าย · slippage+spread จริงไม่แย่กว่าสมมติฐานเกิน 50% (เกิน = กลับ F2 แก้ต้นทุนแล้ววัดใหม่) → **F5 เงินจริงเมื่อ F0–F4 ครบ + owner เคาะแยกเท่านั้น** · จากนั้นเทียบ 3 ชั้น backtest ↔ demo ↔ real ตลอดชีพกลยุทธ์

---

## 10. Kill Criteria — ใบมรณบัตรที่เขียนก่อนเกิด (บังคับทุกกลยุทธ์)

หลักคิด: alpha ตายได้ 3 แบบ — **(ก) ไม่เคยมีจริง** (overfit หลุดรอดมาถึง live) **(ข) จางเพราะคนแห่ใช้** (alpha decay — McLean & Pontiff) **(ค) โลกเปลี่ยน** (regime/ต้นทุน/โครงสร้างตลาด) → เกณฑ์ต้องดักครบ 3 แบบ และ**อ่านค่าจาก Monte Carlo ของตัวเอง** ไม่ใช่เลขกลมจากอารมณ์

### 10.1 เทมเพลต (ฝังใน card ช่อง 7 + thesis invalidation — กรอกครบก่อนไม้ demo แรก)

```yaml
kill_criteria:
  strategy_id: <id>
  pre_registered_at: <วันที่ — ต้องมาก่อนไม้ demo แรกเสมอ>
  hard_kill:   # เจอข้อเดียว = HALT ทันที ไม่มีอุทธรณ์ ไม่มี "ขออีกไม้เดียว"
    - rolling_30_trade_expectancy < 0.5 * backtest_expectancy       # ช่อง 7 มาตรฐาน (task-1) — ดัก (ก)+(ข)
    - live_drawdown_R > montecarlo_p95_maxDD_R                      # พฤติกรรมหลุดจากโมเดลตัวเอง — ดัก (ก)
    - losing_streak > montecarlo_p99_streak                         # เหตุการณ์ <1% ตามโมเดล = โมเดลผิด — ดัก (ก)
    - median_spread_2wk > 2 * backtest_spread_assumption            # โลกเปลี่ยนฝั่งต้นทุน — ดัก (ค)
  structural_kill:   # เงื่อนไขเฉพาะท่า — ตัวอย่าง §10.2
    - <กรอกต่อกลยุทธ์>
  soft_review:  # ไม่ตายทันที แต่ขึ้นโต๊ะรีวิว + ต้องปรากฏในรายงานถัดไปถึง owner
    - no_new_equity_high_days > 90            # day trade ทอดยาวผิดปกติ
    - live_IC_rolling_sign != backtest_IC_sign # สัญญาณกลับเครื่องหมาย = edge อาจจางก่อนที่เงินจะบอก
  review_cadence: weekly
  resurrection_rule: >
    กลยุทธ์ที่ตายกลับมาได้ทางเดียว: นับเป็นกลยุทธ์ใหม่ เดินพิธี §9 ใหม่หมดตั้งแต่ขั้น 1
    + ลงบัญชี trial ใหม่ — ไม่มี "ปรับนิดเดียวแล้วเทรดต่อ"
```

### 10.2 ตัวอย่าง structural_kill ต่อท่า (กรอกจริงตอนกลยุทธ์ GO)

| กลยุทธ์ | structural_kill เฉพาะตัว | ดักอะไร |
|---|---|---|
| A (ORB) | 30 วันเทรดติดกันมี breakout day <30% ของวันทั้งหมด | นิสัย "เปิดแล้วเลือกทาง" หายจากตลาด — เงื่อนไขการมีอยู่ของท่าหาย |
| D (Straddle) | days_skipped จาก range filter >60% ต่อเนื่อง 30 วัน | Asian session เปลี่ยนนิสัย (แกว่งแรงขึ้น/spread ถ่างขึ้น) — สนามของท่านี้ปิด |
| B/E (Swing) | close < MA200 = ปิดไม้ (อยู่ในกฎแล้ว) · E เพิ่ม: rolling corr 60d gold↔ΔDFII10 พลิกเครื่องหมาย >2 เดือนติด | ตำรา macro แตกอีกรอบ — gate ที่ใช้อยู่ไร้ความหมาย ต้องปิดก่อนมันพาเข้าไม้ผิด |

### 10.3 decay watch (ทุกกลยุทธ์ที่ live — ไม่มีวันหมดอายุ)

ทุกไตรมาส: เทียบ rolling expectancy กับ backtest — **คาดการหดตัวตามธรรมชาติ** (~−26% OOS, ~−58% post-publication ตาม McLean & Pontiff — ท่าที่เราใช้ล้วนอยู่ในตำราสาธารณะ) · หดเกิน 50% = hard_kill ข้อ 1 ทำงานเองพอดี · แนวโน้มหดต่อเนื่อง 2 ไตรมาสแม้ยังไม่ถึงเส้น = ยกเป็นประเด็นในรายงาน owner

---

## 11. แผนลงมือ (Execution Plan) — เรียงตาม dependency จริง เสียบเฟส F0–F5 เดิม ไม่สร้างเฟสใหม่

### 11.1 ภาพรวม 3 สายขนาน (ตอนนี้ — ไม่ชนไฟล์กัน)

```text
สาย 1 [owner]    F0: เปิดบัญชี Exness Standard Cent + ฝาก 3,000฿ + แคป Symbol Specification
                 → กรอก config/exness_cent.yml ครบทุก field (task-0)     ← คอขวดของทุกเลขต้นทุนจริง
สาย 2 [Dex/Rey]  F1: audit card + evidence_6 เข้า discipline-gate (task-1) ← กำลังทำอยู่ (2026-07-15)
                 — ห้ามใครแตะไฟล์ smartmoney/ .claude/skills/ thesis ซ้อนจนกว่างานนี้ปิด
สาย 3 [worker]   W-DATA: เตรียมวัตถุดิบที่ไม่ติด F0/F1 (§11.2)
```

### 11.2 W-DATA — เริ่มได้ทันที (ไม่มี dependency · ไม่แตะโค้ด engine — แค่ data + สคริปต์ fetch ใหม่)

| # | งาน | รายละเอียด | Done เมื่อ |
|---|---|---|---|
| D1 | XAUUSD M15 | ดึง Dukascopy tick/M1 ทอง 2021→ปัจจุบัน → resample M15 UTC → `backtest/data/xauusd_m15.csv` | ไฟล์ + sha256 + ที่มา + ช่วงเวลา จดครบ (มาตรฐาน card ช่อง 5) |
| D2 | ปฏิทินข่าว | สร้าง `red_news.csv` (NFP/CPI/FOMC ย้อนหลังเต็มช่วง data + ล่วงหน้า 3 เดือน จาก BLS/Fed) + ลิสต์ CME half-days | spot-check 10 event สุ่มกับแหล่งทางการตรง |
| D3 | Macro series | ดึง FRED `DFII10` + `DTWEXBGS` (CSV รายวัน) → `backtest/data/` | ไฟล์ + hash + ที่มา |
| D4 | ตรวจ COT | `cot_gold.csv`: ครบช่วง? มีคอลัมน์ release_date สำหรับ lag ถูกวิธี? สัปดาห์หาย (shutdown) handle เป็น missing? | รายการ gap + แผนแก้ (ถ้ามี) จดไว้ |

### 11.3 F2 คลื่น 1 — IC PRE-CHECK (หลัง W-DATA · **ไม่ต้องรอ F0** เพราะ IC ไม่ใช้ต้นทุน)

| # | งาน | เกณฑ์ตัดสิน |
|---|---|---|
| I1 | IC ครอบครัว 1: ทิศ breakout A/D → forward return จนปิด session | ≥0.05 + sign 4/6 folds (§1.4) |
| I2 | IC ครอบครัว 3: COT pctile (ณ วันประกาศ) → forward 1 สัปดาห์ + แยกโซน extreme | \|IC\| ≥ 0.10 (§3.4) |
| I3 | IC ครอบครัว 5: Δ real-yield รายสัปดาห์ → forward 1 สัปดาห์ + rolling corr 60d | \|IC\| ≥ 0.10 (§5.4) |
| I4 | (measurement-only) event study post-news CAR +1h/+4h | รายงานตรง ๆ ไม่มีเกณฑ์ promote (§4.3) |

Done: ตาราง IC ต่อครอบครัว + fold-consistency → filter ตัวไหน "มีสิทธิ์" เข้า ablation · ครอบครัวที่ IC≈0 → รายงาน 0 เข้า Coverage Matrix
⚠️ **early warning ที่มีค่าที่สุดของแผน:** ถ้า I1 (habit — ท่าบุกหลัก) IC ตายตั้งแต่ตรงนี้ → รายงาน owner ทันทีก่อนเผาแรง backtest — โอกาสสูงที่ F2 จะจบที่ "ไม่เทรด" และรู้เร็ว = ประหยัดเวลาทุกคน

### 11.4 F2 คลื่น 2 — BACKTEST CORE (**รอ F0** = ต้นทุนจริง · **รอ F1** = card ใช้ได้)

| # | งาน |
|---|---|
| B1 | รัน A(4) + B(1) + D(4) + benchmarks (C, trend proxy) — dual-mode raw/disciplined — trials_log ครบก่อนดูผล |
| B2 | Ablation ≤6 runs — เฉพาะ filter ที่รอดคลื่น 1 |
| B3 | A+/D+ full-stack ถ้าเข้าเงื่อนไข §7.3 |
| B4 | audit card ทุกตัว (A/B/D + C-benchmark) + IC + benchmark คู่ + (a)−(b) + Boss-6 Coverage Matrix + `reports/fable_backtest.html` (spec รายละเอียด: task-2 §Done เมื่อ) |

Done: verdict GO/NO_GO ต่อกลยุทธ์ + คำแนะนำทางการ ("เทรดท่าไหน" หรือ "ไม่เทรด — เงินอยู่เฉย ๆ/ซื้อถือ") + สรุป 3 บรรทัดเข้า STATUS.md + checkbox ใน overview.md

### 11.5 F2.5 คลื่น 3 — FUNDAMENTALS MODULE + ท่า E (หลัง F2 core — คิวตาม boss6 §5)

| # | งาน |
|---|---|
| E0 | โมดูล weekly macro snapshot (DFII10/DXY/WGC → เข้า thesis เป็นบริบท + ปลด `na_reason` ของ evidence_6 ช่อง 5) |
| E1–E2 | รันท่า E ตามเงื่อนไข §7.3 (B raw > 0) → card + Coverage Matrix รอบอัปเดต |

Done: evidence_6 ครบ 6 ช่องไม่มี na · Coverage Matrix เวอร์ชันสมบูรณ์พร้อมโชว์บอส

### 11.6 เฟสถัดไป (spec-of-record ของแต่ละเฟส — ตำรานี้ไม่ทับ)

- **F3** [รอ F0] — sizer หน่วย cent + เพดาน notional 20× equity + ปลดชนวน EXPERIMENT (`AITRADE_STRATEGY` default `none`) → task-3
- **F4** [รอ F1+F2+F3 ✅ ครบ] — demo 1 เดือนเฉพาะกลยุทธ์ verdict GO (F2 ไม่มีผู้ชนะ = ไม่มี F4 — จบแผนที่ "ไม่เทรด" อย่างมีศักดิ์ศรี) · kill criteria §10 เริ่มมีผลจริงที่นี่ → task-4
- **F5** [รอ F0–F4 ✅ ครบ + owner เคาะแยก] — เงินจริง $100 เหมือน F4 เป๊ะทุกอย่าง สิ่งเดียวที่เปลี่ยนคือบัญชี → task-5

### 11.7 ตาราง dependency หนึ่งจอ (อะไรปลดล็อกอะไร)

| งาน | รออะไร | ปลดล็อกอะไร |
|---|---|---|
| W-DATA (D1–D4) | – (เริ่มวันนี้ได้) | IC pre-check ทั้งหมด + backtest คลื่น 2 |
| IC pre-check (I1–I4) | W-DATA | ตัดสิน filter มีสิทธิ์ ablation · early warning ถ้า habit ตาย |
| **F0 (owner — ~20 นาทีหน้าเทอร์มินัล)** | owner ลงมือ | **ต้นทุนจริงทุกตัว → card ช่อง 3 = true · F2 คลื่น 2 · F3 · MT5 M15 export (cross-check) · spread term ใน range filter ของ D** |
| F1 (Dex — in progress) | – | audit card + evidence_6 ที่ F2 คลื่น 2 ต้องใช้ |
| F2 คลื่น 2 (B1–B4) | F0 + F1 + IC | verdict → F4 หรือ "ไม่เทรด" |
| F2.5 (E0–E2) | F2 core | ปิด na ครอบครัว 5 + ทำเนียบ E |
| F3 | F0 | F4 |
| F4 → F5 | ตามลำดับ overview.md | – |

**สิ่งที่ห้ามทำก่อน F0 จบ (ย้ำเพราะคนพลาดตรงนี้บ่อยสุด):** สรุปผล backtest ใด ๆ ด้วยต้นทุน placeholder ($0.30 ใช้ dev ได้ แต่ card ช่อง 3 = false เสมอ) · กรอก spread term ใน range filter ของ D · ประกาศผู้ชนะ

---

## 12. คำถามเปิดถึง owner (ตัดสินใจก่อน F4 — ไม่บล็อกงานก่อนหน้า)

> ✅ **owner เคาะแล้ว 2026-07-15:**
> 1. **EA ปิดไม้ตามเวลาอัตโนมัติ** (owner ไม่ต้องตื่นปิดตี 3–4) — งานใหม่ วางแผนแยก สโคป ≈ lock-profit EA (Wave 9) · เรื่องตลาดกลางคืนนิ่ง = ระบบคัดเองอยู่แล้ว (ORB เข้าเฉพาะตอนทะลุกรอบ · D มี range filter ข้ามวันกรอบแคบ)
> 2. **data ฟรี 100%** — ยืนยัน ไม่มีงบซื้อ (COMEX volume ฯลฯ) · ทบทวนทีหลังถ้าต้องการ
> 3. **Rex/Rey แก้บัญชี trial เองได้** — log เหตุผลก่อนรัน + สรุปให้ owner เห็น ไม่ต้องเคาะทุกครั้ง
> 4. **F0** — ⚠️ **Standard Cent = real-only ไม่มี demo** (ยืนยัน Exness 2026-07-15 — demo มีแค่ Standard/Pro/Raw/Zero) → owner ต้องสร้าง **บัญชี Cent จริง** เพื่อดู Symbol Spec (สร้างได้โดยยังไม่ต้องฝาก · ฝาก 3,000฿ ตอนพร้อมเทรด) · **ผลกระทบ F4:** แผนเดิม "demo 1 เดือนบน Cent" ทำไม่ได้ → ต้องเลือก (ก) ทดสอบ logic บน Standard demo (สเปคต่าง = ไม่ representative เต็มร้อย) หรือ (ข) รัน Cent จริงทุนจิ๋ว (~$10–20) — เคาะก่อนถึง F4
> 5. **wave 2 (fundamentals + E1/E2): เตรียมเลย** — โมดูล E0 (weekly macro snapshot) ขึ้นคิวได้ (ปลด na ของ evidence_6 ช่อง 5)
>
> _(บล็อกด้านล่างคือคำถามต้นฉบับ เก็บไว้เพื่อ provenance)_

1. **เวลาชีวิตกับท่า A (ORB NY):** หน้าต่างเข้า 20:30/21:30 ไทย (โอเค) แต่บังคับปิดไม้ 16:45 ET = **ตี 3:45–4:45 ไทย** — F4 owner ยิงมือ ใครปิดไม้ตอนนั้น? ทางเลือก: (ก) เทรดเฉพาะท่า D ที่ปิด 20:00 UTC = ตี 3 ไทย (ก็ยังดึก — ปัญหาเดียวกัน) (ข) EA ปิดตามเวลา (สโคปพอ ๆ กับ lock-profit EA ของ Wave 9 ที่ทำสำเร็จแล้ว — แต่เป็นงานใหม่ ต้องเคาะ+วางแผนแยก) (ค) นับเฉพาะไม้ที่ +1R แล้ว SL อยู่ทุนว่า "ปล่อยข้ามคืนได้" — **ไม่แนะนำ (ค)** เพราะเปลี่ยนกลยุทธ์ไปจากที่ backtest → ตัวเลขที่พิสูจน์มาใช้ไม่ได้ · **ตำราแนะ (ข)**
2. **งบ data:** ตำราทั้งเล่มใช้ data ฟรี 100% — ยืนยันว่าไม่มีงบซื้อ data (เช่น COMEX volume จริง)? มีเมื่อไหร่ค่อยทบทวน Volume Profile จาก tick-proxy เป็น volume แท้
3. **อำนาจแก้บัญชี trial (§7.3):** เสนอ: Rex/Rey แก้ตารางได้เองพร้อมบันทึกเหตุผล**ก่อนรัน** + สรุปให้ owner เห็นในรายงานถัดไป (ไม่ต้องรอเคาะทุกครั้ง) — โอเคไหม?
4. **F0 คือคอขวดเดียวของทั้งแผน** — ทุกเลขต้นทุนจริงรอบัญชี Cent + แคป Symbol Specification (ขั้นตอนละเอียดใน task-0 — ~20 นาทีหน้าเทอร์มินัล)
5. **wave 2 (F2.5 fundamentals + E1/E2):** เคาะหลักการตอนนี้เลย หรือรอดูผล F2 core ก่อน? — ตำราแนะ **เคาะหลักการเลย** เพราะเงื่อนไข "B raw > 0" ป้องกันการเผา trial ฟรีอยู่แล้ว และโมดูล E0 ต้องมีอยู่ดี (ปลด na ของ evidence_6 ช่อง 5 ที่บอสจะเห็นใน Coverage Matrix)

---

## ภาคผนวก ก — นิยาม metric ที่ใช้ทั้งเล่ม (กันตีความต่างคน)

| metric | นิยาม |
|---|---|
| R | หน่วยความเสี่ยงต่อไม้ = $1 (ระยะถึง SL ตอนเข้า) — กำไร/ขาดทุนรายไม้รายงานเป็น multiple ของ R |
| expectancy_R | ค่าเฉลี่ย R ต่อไม้ = win_rate × avg_win_R − (1−win_rate) × avg_loss_R |
| profit factor | gross profit ÷ gross loss |
| IC (proxy) | Spearman rank-corr ระหว่างสัญญาณกับ forward return บนหน้าต่างที่ fix ล่วงหน้า — single-asset time-series ไม่ใช่ cross-sectional แท้ |
| DSR | Deflated Sharpe Ratio — P(Sharpe จริง > 0) หลังหักผลของ multiple testing + non-normality · input: n_trials ทั้ง trials_log |
| oos_is_expectancy_ratio | expectancy ช่วง out-of-sample ÷ ช่วง in-sample จาก walk-forward |
| maxDD | drawdown ลึกสุด (รายงานทั้ง R และ %) + ช่วง confidence จาก Monte Carlo |
| coverage (D) | n_days_traded ÷ n_days_total + days_skipped แยกตาม filter |
| (a)−(b) | ผลต่าง raw − disciplined = ราคาที่จ่ายให้เกราะวินัย |

## ภาคผนวก ข — แหล่งอ้างอิงหลัก (ตรวจสอบได้)

- Zarattini & Aziz 2023 — ORB บนหุ้นสหรัฐ: SSRN 4416622 (บนทอง = สมมติฐานที่กำลังทดสอบ)
- McLean & Pontiff 2016 — Does Academic Research Destroy Stock Return Predictability? (~−26% OOS / ~−58% post-publication)
- Bailey & López de Prado — Deflated Sharpe Ratio: davidhbailey.com/dhbpapers/deflated-sharpe.pdf
- Sullivan, Timmermann & White — Data-Snooping, Technical Trading Rule Performance
- Grinold 1989 — The Fundamental Law of Active Management (IR = IC × √Breadth)
- Barber & Odean — Trading Is Hazardous to Your Wealth (overtrading ฆ่าผลตอบแทน retail)
- BIS Bulletin 69 — Crypto shocks and retail losses (base rate รายย่อย)
- World Gold Council — Gold Demand Trends รายไตรมาส (central bank ~1,000 ตัน/ปี 2022–24)
- Delaney Mackenzie (Quantopian) — Idea to Algorithm workflow (IC pre-check / cheap-beta / constraint cost)
- ห้องสมุดทีม (ค้น Mona): `crypto-trading-edge-research` · `mt5-quant-trading-for-aitrade` · `aitrade-design-theory-least-resistance`
- ไฟล์ canonical ใน repo: `boss6.md` · `task-0..5.md` · `overview.md` · `STATUS.md`
