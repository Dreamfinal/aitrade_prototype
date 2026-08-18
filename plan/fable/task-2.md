# F2 — Backtest 4 ทาง: ORB day trade vs Swing vs Buy & Hold vs ORB-Straddle

> เจ้าของ: Rex/worker · ขึ้นกับ F0 (spread/swap จริง) + F1 (audit card)
> คำถามที่เฟสนี้ตอบ: **"เงิน 3,000฿ ของ owner ควรเทรดท่าไหน — หรือไม่ควรเทรดเลย"** ตอบด้วยตัวเลข ไม่ใช่ความเห็น
> ผลลัพธ์ที่ยอมรับได้: กลยุทธ์ใดชนะ / ทุกตัวแพ้ buy&hold (→ ไม่เทรด ซื้อถือ) / ข้อมูลไม่พอสรุป — **ทุกแบบคือความสำเร็จของเฟส** ถ้า audit card ซื่อสัตย์

## ของที่มีอยู่แล้ว — reuse ห้ามเขียนใหม่

| ของ | ที่อยู่ | ใช้ทำอะไร |
|---|---|---|
| DSR | `backtest/deflated_sharpe.py` (+ `tests/test_deflated_sharpe.py`) | ช่อง 2 ของ card |
| Monte Carlo | `backtest/montecarlo.py` | ช่วง confidence ของ maxDD |
| Walk-forward | `backtest/walkforward.py` | out-of-sample ช่อง 2 |
| engine รันกลยุทธ์ | `backtest/engine.py` + `backtest/run.py` | โครงรัน — ต่อ strategy ใหม่เข้าแพทเทิร์นเดิม |
| ข้อมูลทองเดิม | `backtest/data/xauusd_d1.csv` | ใช้ได้กับ swing/buy&hold (D1) |

## ข้อมูลใหม่ที่ต้องหา: XAUUSD M15 ย้อนหลัง ≥3 ปี (เป้า 5 ปี)

- **ทางหลัก (หลัง F0):** export จาก MT5 เทอร์มินัล Exness ตรง ๆ (View → Symbols → Bars หรือสคริปต์ MQL5) — ดีสุดเพราะตรงกับ feed โบรกที่จะเทรดจริง
- **ทางสำรอง (เริ่มก่อน F0 เสร็จ):** Dukascopy free tick/M1 → resample M15 (timezone ระวัง: Dukascopy = UTC)
- เก็บเป็น `backtest/data/xauusd_m15.csv` (UTC index) + จด sha256 + ที่มา → เข้า card ช่อง 5
- **Timezone คือจุดตายอันดับหนึ่งของ ORB backtest:** นิยาม session ด้วย `America/New_York` (แกว่งตาม DST เอง) แล้วแปลงเป็น UTC ของข้อมูล **ห้าม hardcode offset คงที่** — NY เปิด 09:30 ET = 20:30 ไทยหน้าร้อน / 21:30 หน้าหนาว

## กลยุทธ์ A — ORB day trade (ผู้สมัครหลักของ owner)

อ้างอิง: Zarattini & Aziz 2023 (SSRN 4416622) — มี evidence บนหุ้นสหรัฐ, **บนทองคือสมมติฐานที่กำลังทดสอบ**

```
เงื่อนไขรายวัน (ตัดสินก่อนตลาดเปิด):
  bias  = LONG  ถ้า close D1 เมื่อวาน > EMA20(D1)   # trend filter หยาบ v1
        = SHORT ถ้า close D1 เมื่อวาน < EMA20(D1)
  news_ok = วันนี้ไม่มี NFP/CPI/FOMC (ปฏิทิน: backtest/data/red_news.csv — สร้างเองจากปฏิทินย้อนหลัง อย่างน้อย 3 event นี้)
กติกาไม้ (ทุกอย่าง mechanical):
  1. opening_range = high/low ของ 15 นาทีแรกนับจาก NY equities open (09:30 ET)
  2. เข้าเมื่อ M15 close ทะลุขอบ range ฝั่งเดียวกับ bias (ทะลุสวน bias = ไม่เข้า)
  3. SL = ขอบ range ฝั่งตรงข้าม · size = $1 / SL_distance
  4. +1R → ปิดครึ่ง เลื่อน SL มา entry · ที่เหลือ trail ใต้/เหนือ swing M15 ล่าสุด
  5. 16:45 ET → ปิดทุกไม้ (ไม่ถือข้ามคืน — ไม่มี swap)
  6. เข้าได้วันละ 1 ไม้ (สัญญาณแรกเท่านั้น)
พารามิเตอร์ที่อนุญาตให้ scan: ขนาด range {15m, 30m} × bias {EMA20 D1, EMA50 D1} = 4 combos
⚠️ ทุก combo ที่รันต้อง append ลง backtest/trials_log.jsonl — DSR ใช้เลขนี้ ห้ามนับเฉพาะตัวที่ชนะ
```

## กลยุทธ์ B — Swing trend-follow (คู่เทียบ)

```
ข้อมูล D1 · long เมื่อ close > MA200(D1) และเกิด pullback แตะ EMA20 แล้วกลับตัวขึ้น (close > high เมื่อวาน)
SL = ต่ำกว่า swing low ล่าสุด (โดยธรรมชาติ ~ $20–40) · trail = ATR(14) × 2 (chandelier)
ออกเพิ่ม: close < MA200 → ปิดทันที · ถือข้ามคืน → หัก swap จริงจาก F0 ทุกคืน (+วันคิด 3 เท่า)
sample คาดหวัง ~40–80 ไม้/5ปี → ช่อง 6 จะติดธง low sample — ยอมรับและเขียนตรง ๆ ใน card
```

## กลยุทธ์ C — Buy & Hold (benchmark ช่อง 1 ของ A, B และ D)

ซื้อ ณ แท่งแรกของ window ถือถึงแท่งสุดท้าย ไม่มี SL — คิด swap ด้วยถ้าเทียบบน CFD (จดสมมติฐานให้ชัดใน card)

## กลยุทธ์ D — ORB-Straddle: OCO ดักสองฝั่ง (เพิ่ม 2026-07-13)

**ที่มา (คนรับไม้ต้องรู้ ไม่งั้นจะงงว่าทำไมมีตัวนี้):** owner เอา EA "Hedging Grid" แจกฟรีมาถาม → Rex วิเคราะห์: grid บนทองตายเพราะ (1) กองไม้ทบ ขาดทุนโต O(n²) (2) ถือไม้ลบไม่ตัด (3) hedge สองฝั่งค้าง = จ่าย spread/swap สองต่อ → ถอด 3 อย่างนั้นทิ้ง เหลือแก่นที่ทดสอบได้: **pending ดักสองฝั่งให้ตลาดเลือกทิศ + SL จริง + ปล่อยกำไรไหล** = straddle breakout ญาติของ A

**คำถามที่ D ทดสอบ (ต่างจาก A):** A = "เดาทิศด้วย bias filter แล้วตามน้ำรอดไหม" · D = **"ไม่เดาทิศเลยรอดไหม"** → D จึง**ไม่มี bias filter โดยเจตนา** — ⛔ ห้ามเติม bias/indicator ให้ D "ดีขึ้น" เพราะจะกลายเป็น A ซ้ำและทำลายคำถามของการทดลอง

```
D ใช้ UTC ล้วนทั้งกลยุทธ์ (จงใจ — Asian session ไม่มี DST ไม่ต้องยุ่ง America/New_York):
  range = high/low ของแท่ง M15 ช่วง 00:00–05:59 UTC (Asian session)
  06:00 UTC ตรวจ filter รายวัน (ตกข้อเดียว = ไม่เทรด นับลง days_skipped แยกตามสาเหตุ):
    - news_ok เหมือน A (NFP/CPI/FOMC)
    - range ≥ max($3, 10×spread)   # กรอบแคบ = SL ชิด = spread กินสัดส่วนใหญ่เกิน
    - range ≤ $15                   # กรอบกว้าง = เทรนด์ไปแล้ว + size เล็กกว่า min lot
  ผ่าน → วางคู่ pending:
    Buy Stop  @ range_high + buffer · SL = range_low  − buffer
    Sell Stop @ range_low  − buffer · SL = range_high + buffer
    (SL = ขอบกรอบฝั่งตรงข้ามเสมอ → SL_distance = range + 2×buffer เท่ากันสองฝั่ง)
  size = $1 / SL_distance → ปัดลง step 0.01 cent-lot; ปัดแล้วได้ 0 → ข้ามวัน (ห้ามปัดขึ้น = ทะลุกฎ $1)
  ไม้ใด fill → ยกเลิกอีกฝั่งทันที (OCO) — ห้ามถือสองฝั่งพร้อมกันทุกกรณี
  จัดการไม้ = ลอก A ข้อ 4 ทุกอย่าง (+1R ปิดครึ่ง เลื่อน SL มา entry · trail swing M15)
    — จงใจให้เหมือน A เพื่อให้ผลต่างมาจาก "วิธีเข้า" ล้วน ๆ
  14:00 UTC: pending ที่ไม่ fill → ยกเลิก (ไม่เปิดความเสี่ยงใหม่ช่วงบ่าย NY)
  20:00 UTC: บังคับปิดทุกไม้ — ก่อน rollover 21:00 UTC = ไม่มี swap และไม่ต้องคิด DST
พารามิเตอร์ scan (4 combos — append trials_log เหมือน A):
  buffer {$0, $0.20} × attempts/วัน {1, 2}
  attempts=2: โดน SL ไม้แรก → วางคู่ pending ใหม่อีก 1 รอบ (จับ fakeout แล้วกลับตัว)
  แพ้ 2 ไม้ = จบวัน → เพดานเสียต่อวัน −$2 ตรง daily breaker ของแผน Fable พอดี
```

**กติกาความกำกวม intrabar (บังคับ — M15 ไม่บอกลำดับเหตุการณ์ในแท่ง ให้ตัดสินแบบแพ้เสมอ):**

- แท่งเดียว high ทะลุ Buy Stop **และ** low ทะลุ Sell Stop → นับ **−1R หนึ่งไม้** กิน 1 attempt (เข้าฝั่งหนึ่งแล้วโดน SL ทันที เพราะ SL คือขอบอีกฝั่ง)
- แท่งแตะทั้งระดับ +1R และ SL → ถือว่า **โดน SL ก่อน**
- แท่ง entry ที่ extreme อีกด้านแตะ SL ด้วย → โดน SL
- ถ้าไม่เขียน 3 ข้อนี้ engine จะ fill แบบมองโลกในแง่ดีและผลจะสวยเกินจริง — นี่คือบั๊กคลาสสิกอันดับหนึ่งของ backtest แนว breakout

**ต้นทุนเฉพาะ D (ทับข้อ slippage กลางของไฟล์นี้):** D เข้าด้วย **stop order ตอนราคาวิ่ง** → slippage แรงกว่า limit มาก · "1 point" บน digits=3 = $0.001/oz = แทบศูนย์ ไม่อนุรักษนิยมจริง → **D ใช้ slippage $0.05/ข้าง** (ทั้ง entry และ SL — SL ก็เป็น stop order เหมือนกัน)

**คาดหวัง sample:** เทรดได้เกือบทุกวัน × 5 ปี → D จะมี n_trades ใหญ่สุดในสี่ตัว (ช่อง 6 สบายสุด) แต่**ต้องรายงาน coverage คู่กัน**: `n_days_traded / n_days_total + days_skipped แยกตาม filter` — ถ้า filter ข้ามวันเยอะผิดปกติ แปลว่าผลที่เหลือ cherry-picked โดยไม่ตั้งใจ ต้องเขียนลง card ตรง ๆ

## ต้นทุน (บังคับทุกไม้ ทุกกลยุทธ์)

- spread จาก `config/exness_cent.yml` หักตอนเข้า (ราคา fill = ราคาสัญญาณ ± spread)
- slippage อนุรักษนิยม: +1 point ต่อข้าง (นอกช่วงข่าว — ช่วงข่าวเราไม่เทรดอยู่แล้ว)
- swap: เฉพาะไม้ที่ถือข้ามคืน ตามค่าจริง F0
- **ยังไม่มีค่าจริงจาก F0 → ใช้ placeholder spread $0.30/oz ได้เพื่อ dev แต่ card ช่อง 3 ต้องเป็น false จนกว่าจะสลับเป็นค่าจริง** (กันหลอกตัวเอง)

## Metrics ที่ต้องพ่นต่อกลยุทธ์ (เข้า audit card อัตโนมัติ — F1)

`n_trades · win_rate · avg_win_R · avg_loss_R · expectancy_R · profit_factor · maxDD (R และ %) · longest losing streak · DSR (พร้อม n_trials) · walk-forward IS/OOS expectancy ratio · total return % เทียบ buy&hold` · เฉพาะ D เพิ่ม `coverage (n_days_traded/n_days_total + days_skipped ต่อ filter)`

## เกณฑ์ตัดสิน (ตายตัว เขียนก่อนเห็นผล — กัน moving goalposts)

1. กลยุทธ์จะ "GO เข้า F4" ได้เมื่อ audit card verdict = GO (เกณฑ์ใน task-1)
2. A, B, D ตกทั้งหมด → **คำแนะนำอย่างเป็นทางการ: ไม่เทรด** เงิน 3,000฿ อยู่เฉย ๆ หรือซื้อถือ — รายงาน owner ตรง ๆ
3. ห้ามเพิ่ม combo เกินที่ประกาศ (A 4 + D 4 = 8) โดยไม่บันทึก trials — scan เพิ่มได้ แต่ **DSR ของทุกกลยุทธ์ต้องนับ n_trials รวมทั้งไฟล์ trials_log ไม่ใช่นับแยกต่อกลยุทธ์** (นี่คือกลไกกันตัวเองโกง — ยิ่งลองเยอะ เกณฑ์ยิ่งโหด)

## เสริมความเข้ม 3 ชั้น (จาก Quantopian quant workflow — Delaney Mackenzie, บันทึก 2026-07-15)

> ที่มา: คลิป "Idea to Algorithm" (Quantopian) — owner ให้ดูเทียบแผน · หลักการตรงกับเราอยู่แล้ว ยกมาเฉพาะ 3 จุดที่ลับให้คมขึ้น · **ทั้งสามเป็น acceptance เพิ่ม ไม่เปลี่ยนกลยุทธ์ A/B/C/D**

**1. IC pre-check — พิสูจน์ "สัญญาณทำนายได้" *ก่อน* เชื่อกำไร backtest**
เขาแยก 2 คำถามที่เรามักปนกัน: *สัญญาณ correlate กับ forward return ไหม* (สถิติ) vs *พอร์ตรอดต้นทุน/สภาพคล่องไหม* (backtest). ต่อกลยุทธ์ A/B/D ให้รายงาน **Spearman rank-corr ระหว่างทิศสัญญาณเข้ากับ forward return ตลอด holding horizon** (เช่น ORB: ทิศ breakout ทำนาย sign/ขนาดของ return ที่เหลือในวันไหม).

- ⚠️ IC/AlphaLens ต้นฉบับเป็น *cross-sectional* (จัดอันดับหุ้นหลายตัว) — เราเทรดทองตัวเดียว **ใช้เป็น single-asset time-series corr แทน** (นี่คือ proxy ไม่ใช่ IC แท้ จดให้ชัดใน card ช่อง 5)
- **ธงแดง:** corr ≈ 0 แต่ backtest กำไรบวก = ผลมาจาก variance/ต้นทุนเอียง ไม่ใช่ edge → verdict ต้องระวังเป็นพิเศษ

**2. Benchmark เทียบ "cheap beta" ไม่ใช่แค่ buy&hold**
เพิ่ม benchmark ที่ 2: **naive trend proxy** (เช่น long-only เมื่อ close D1 > MA200, flat นอกนั้น — zero-cost, ไม่มี logic เข้าออกละเอียด). รายงาน **correlation ของ daily return ระหว่าง A (และ D) กับ proxy นี้**.

- **ธงแดง:** corr สูง + ไม่ชนะ proxy ชัดหลังหักต้นทุน = A แค่ momentum รีแพ็ก = "cheap beta" ไม่ใช่ edge จริง → ไม่คุ้มความยุ่งของ ORB, ไปถือ trend proxy ถูกกว่า

**3. รายงานผลสองชั้น: สัญญาณดิบ vs ครอบชั้นวินัยเต็ม (constraint ฆ่า alpha ได้)**
เขาเตือน: ทุก risk constraint ทำพอร์ตเบี่ยงจากสัญญาณดิบ **อาจกินกำไรทิ้ง**. รันแต่ละกลยุทธ์ **2 mode**:

- (a) **raw** — สัญญาณล้วน ไม่มี daily breaker / cent-lot rounding
- (b) **disciplined** — ครอบเกราะเต็ม (daily breaker −$2 / แพ้ 2 ไม้จบวัน · $1 sizing ปัด cent-lot · news filter)
- รายงาน **ส่วนต่าง (a)−(b) = ราคาที่จ่ายให้เกราะ**. ถ้า raw ดูรอดแต่ disciplined แพ้ buy&hold → **ทางนั้นตายจริง** (เราเทรดด้วยเกราะเสมอ ตัวเลขที่ตัดสิน = (b)) — verdict ยึด (b)

**โบนัสเตือนสติ (Q&A คลิป):** "edge จากราคาล้วนโดน arbitrage หมดแล้ว" — A/B/C/D ของเรา **price-only ทั้งหมด** → นี่คือเหตุผลที่ kill criteria (STATUS กฎเหล็ก #8) ต้องเขียนล่วงหน้าและบังคับใช้จริง

## ผล IC pre-check จริง + caveat ก่อนเข้า F2 (2026-07-16 · Rex ลงมือ, cross-check Sara/Sol)

รันแล้ว (`backtest/ic_precheck.py`, MT5 M15 85k แท่ง 3.65 ปี → `reports/ic_precheck.md`):

- **I1 ORB-NY blanket:** IC **+0.047** (n=434, 279L/155S, folds 4/6+) = **FAIL** (< 0.05, ~1σ) → **ORB เหวี่ยงแหทั้งปีไม่มีเอดจ์**
- **แต่ regime-split:** quiet **+0.138** (n119) · neutral **−0.045** (n171) · volatile **+0.084** (n144) → เอดจ์ breakout กระจุกที่ **วัน quiet** = สมมติฐาน F2 = **"regime-gated ORB"** (เทรด A เฉพาะ regime=quiet)
- I2 COT −0.133 (ขั้วสุด −0.170) = contrarian veto ที่ extremes · I3 real-yield −0.007 = ไม่ใช่ timing signal (เกท swing เท่านั้น)

**⚠️ caveat บังคับก่อนเชื่อเลข I1 (Sara/Sol จับได้ — ต้องเคลียร์ใน F2):**

1. **long/short imbalance:** 279L/155S บนทองขาขึ้น → IC+ อาจสะท้อน "long bias ของตลาดกระทิง" ไม่ใช่ฝีมือ breakout → **ต้องแยกรายงาน IC ของ long กับ short คนละก้อน** ถ้าเอดจ์อยู่ฝั่ง long ล้วน = ไม่ใช่ ORB edge จริง
2. **straddle window ≠ Asian session:** ท่า D ใช้กรอบ 00:00–05:59 UTC แต่ session-vol วัดที่ Asian 22:00–07:00 → คนละหน้าต่าง **ห้ามใช้ session-vol มาสรุปคุณภาพกรอบ D** ให้วัด vol ของหน้าต่าง 00–06 UTC ตรง ๆ
3. **COT overlapping returns:** forward return ซ้อนกัน → effective n ต่ำกว่าที่นับ → **ลด n จริงก่อนตัดสิน significance ของ I2**

> การตัดสินโครงแผน (เช้าสร้างกล่อง → บ่ายจัดการ OCO → คืน ORB เฉพาะวัน quiet) มาจากสองสมองอิสระ Rex-Fable + Sara/Sol ลงเอยตรงกัน = โครงแกร่ง ไม่ใช่ fluke; **ท่า D = paper อย่างเดียวจนกว่าจะเห็น expectancy หลังต้นทุน** (ยังไม่มี evidence เชิงเลข)

## Boss-6 — วัดต่อครอบครัวหลักฐาน (เพิ่ม 2026-07-15 · สเปคเต็ม: `boss6.md`)

> ที่มา: บอสแนะ 6 ครอบครัว edge — F2 คือเวทีพิสูจน์เชิงเลขของครอบครัว 1–4 (ครอบครัว 5 คิวแยกหลัง F2 core · ครอบครัว 6 พิสูจน์แล้ว: 617 tests + gate log)

1. **IC ต่อครอบครัว** (ต่อยอด IC pre-check ข้อ 1 ข้างบน): habit = ทิศ breakout A/D · structure = Wyckoff/VP state · sentiment = COT percentile · news = red-news window flag — Spearman corr กับ forward return บนหน้าต่างเดียวกัน (single-asset proxy — จดใน card ช่อง 5 เหมือนเดิม)
2. **Ablation เฉพาะ combo ที่ดีสุดของ A และ D** (ไม่ full grid — คุม trials): +structure filter · +COT-extreme filter · −news filter (ถอดเพื่อวัดค่าของมัน) = 6 runs → append `trials_log.jsonl` ทุกตัว (DSR โหดขึ้นเอง = ตั้งใจ กันตัวเองโกง)
3. **Boss-6 Coverage Matrix** ใน `reports/fable_backtest.html`: 6 แถว × [เราใช้อะไร / อยู่ไหนในระบบ / IC / ablation ΔR / verdict] — render จาก JSON ห้ามพิมพ์เลขมือ (กติกาเดียวกับ audit card) — **นี่คือหน้า "โชว์บอส" อย่างเป็นทางการ**

## Done เมื่อ

- [ ] `backtest/data/xauusd_m15.csv` + hash + ที่มา ครบ
- [ ] `python -m backtest.run --fable` (หรือ entry ใกล้เคียงตามแพทเทิร์น run.py เดิม) รันจบ พ่น audit card 4 ใบ (A/B/D + C-benchmark)
- [ ] **IC pre-check (Spearman corr สัญญาณ→forward return) รายงานต่อ A/B/D** — เข้า card + metrics
- [ ] **benchmark ที่ 2 (naive trend proxy) + correlation กับ A/D** รายงานคู่ buy&hold
- [ ] **ผลสองชั้น raw vs disciplined ต่อกลยุทธ์ + ส่วนต่าง** — verdict ยึด disciplined
- [ ] **Boss-6: IC ต่อครอบครัว (habit/structure/sentiment/news) + ablation 6 runs** ลง trials_log ครบ
- [ ] **Boss-6 Coverage Matrix ใน `reports/fable_backtest.html`** — render จาก JSON (สเปค: `boss6.md`)
- [ ] รายงาน HTML 1 หน้าใน `reports/fable_backtest.html` — AUDIT CARD ทั้งสี่ตัวเทียบข้างกัน + กราฟ equity curve (owner อ่านเองไม่ต้องถาม — ตามกฎ [action-first-reporting])
- [ ] ผลสรุป 3 บรรทัดเข้า `STATUS.md` + checkbox ใน overview.md

## ลำดับลงมือ (execution plan — owner อ่านแล้วเคาะ 2026-07-16)

> สเปคกลยุทธ์/เกณฑ์ข้างบนไม่เปลี่ยน — ส่วนนี้คือ "เรียงยังไง ใครทำ" · ข้อตัดสินใจแวดล้อม (spread/F4/regime-wiring) → DECISION_LOG D-08..D-10

**ขั้น 0 — เคลียร์ 3 caveat ของ Sara/Sol (Rex เอง — งานตีความสถิติ = สมอง Rex ตาม D-01):**
แยก IC long/short (279L/155S) · วัด vol หน้าต่าง 00–06 UTC ตรง ๆ (ท่า D) · ลด effective n ของ COT (non-overlapping)
→ **checkpoint 1: ถ้า caveat ล้มสมมติฐาน regime-gated ORB → หยุด ปรึกษา owner ก่อนเขียนโค้ด**

**ขั้น 1 — data + ต้นทุน (ขนาน):**
- Rex: spread NY sampling คืนนี้ 20:15–24:00 ไทย (MT5 เครื่อง Rex — headless ทำไม่ได้) → median+p90 เข้า `config/exness_cent.yml` · จด sha256+provenance ของ `xauusd_m15.csv` (card ช่อง 5)
- Dex (ผ่าน Rey): `red_news.csv` NFP/CPI/FOMC ย้อนหลัง 2022-11→ปัจจุบัน (bls.gov 403 → FRED release calendar/archive) · เติม COT `release_date`

**ขั้น 2 — โค้ด (Rey แตก Dex — กันชนไฟล์):**
scaffold กลางคนเดียวทำจบก่อน (strategy interface + trials_log + cost model + **gold regime gauge** reuse นิยาม ic_precheck + intrabar pessimism 3 ข้อ §D) → แล้วขนาน 4 สาย A/B/C/D ไฟล์แยกต่อกลยุทธ์ ไม่แตะ engine · ทุกตัวรัน raw vs disciplined

**ขั้น 3 — รัน + วัด:** Dex รัน (metrics + DSR นับ trials_log รวม ≥14 + walk-forward + MC + Boss-6 IC/ablation) · **Veda ตรวจ negative:** intrabar pessimism ทำงานจริง / ต้นทุนหักทุกไม้ / trials_log ไม่ตกหล่น · **ก่อน verdict: สลับ spread จริงจากขั้น 1 แล้วรันรอบสุดท้าย — ห้ามสรุปด้วย placeholder**

**ขั้น 4 — ตัดสิน + รายงาน (Rex):** card 4 ใบ → discipline-gate → GO/NO_GO · `reports/fable_backtest.html` (card เทียบข้าง + equity curve + Boss-6 Coverage Matrix, render จาก JSON) · → **checkpoint 2: รายงาน verdict ให้ owner ก่อนเขียนสรุปลง STATUS**
