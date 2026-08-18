# Boss-6 — "เราใช้อะไร" ต่อคำแนะนำ 6 ข้อของบอส

> ที่มา: คุณTop ถามบอสว่ามี edge อะไรเจ๋ง ๆ (2026-07-15) — บอสตอบ: *"นิสัยของราคา โครงสร้างของราคา อารมณ์ของตลาด ข่าวที่เกี่ยวข้อง อิทธิพลของปัจจัยพื้นฐาน ปัจจัยจิตวิทยา ลองไปศึกษาดูครับ"*
> **ไฟล์นี้ = คำตอบ canonical ว่าแต่ละข้อ "เราใช้อะไร" + พิสูจน์ยังไงว่าทำจริง — เปิดโชว์บอสได้ทั้งไฟล์**
> ทฤษฎีรองรับ: Grinold — **IR = IC × √Breadth**: edge โตจากหลายครอบครัวหลักฐานที่ไม่ correlate กัน (ห้องสมุด: crypto-trading-edge-research) — 6 ข้อของบอส = 6 ครอบครัวพอดี

## หลัก 3 ข้อของเอกสารนี้

1. **ทุกแนวคิดต้องแปลงเป็นสิ่งที่วัดได้** — "ลองไปศึกษาดู" ของเรา = ศึกษา → implement → วัด → รายงานตามจริง
2. **ทำตามคำแนะนำ ≠ ทุกข้อต้องกลายเป็น edge** — ช่องไหนวัดแล้ว IC ≈ 0 ก็รายงาน 0 ตรง ๆ (กัน checkbox theater)
3. **เสียบของเดิม ไม่สร้างประตูใหม่** — thesis / audit card / discipline-gate / F2 backtest คือโครงที่มีอยู่แล้ว

---

## 1. นิสัยของราคา = เราใช้

- **ORB — Opening Range Breakout** (F2 กลยุทธ์ A): นิสัยทองช่วง NY เปิด — กรอบ 15/30 นาทีแรกหลัง 09:30 ET ทะลุฝั่งไหนตามฝั่งนั้น · อ้างอิง Zarattini & Aziz 2023 (SSRN 4416622 — evidence บนหุ้นสหรัฐ; บนทอง = สมมติฐานที่กำลังทดสอบ)
- **Asian-range Straddle** (F2 กลยุทธ์ D): นิสัย "เอเชียเงียบ → London/NY เลือกทาง" — กรอบ 00:00–05:59 UTC วาง OCO ดักสองฝั่ง ไม่เดาทิศ
- **Trend filter รายวัน** (A/B): EMA20/50 D1 — นิสัยแนวโน้ม: เทรดตามน้ำเท่านั้น
- **Session timezone จริง**: นิยาม session ด้วย `America/New_York` (DST แกว่งเอง) — นิสัยราคาผูกกับ session ไม่ใช่นาฬิกาของไฟล์ข้อมูล
- 📐 **พิสูจน์:** IC pre-check (ทิศ breakout ทำนาย forward return จริงไหม) + backtest ≥3–5 ปีหักต้นทุนจริง + DSR ≥ 0.95 → audit card

## 2. โครงสร้างของราคา = เราใช้

- **Swing structure**: SL ใต้/เหนือ swing ล่าสุด · trail ตาม swing M15 — โครงสร้างกำหนดจุดออก ไม่ใช่อารมณ์ (ทุกกลยุทธ์)
- **กรอบราคา (range) เป็นโครงสร้างอ้างอิง**: SL ของ A/D = ขอบกรอบฝั่งตรงข้ามเสมอ
- **Wyckoff phases + Volume Profile (POC/HVN/LVN)**: โค้ด `smartmoney/` (Wave 0–5) — **บทบาทใหม่ = ตัวกรอง** ไม่เทรดสวนโครงสร้าง (รอบแรกใช้เป็นสัญญาณเดี่ยว → วัดแล้วแพ้ buy&hold — บอกบอสตรง ๆ ไม่ซ่อน)
- 📐 **พิสูจน์:** ablation ใน F2 — combo ดีสุดของ A/D เทียบมี/ไม่มี structure filter → ΔR ชัด ๆ

## 3. อารมณ์ของตลาด = เราใช้

- **COT report (CFTC รายสัปดาห์)**: positioning จริงของ large speculators / commercials → คิดเป็น percentile — โซนสุดขั้ว = อารมณ์ตลาดเอียงสุด (โค้ด `smartmoney/` มีแล้ว)
- **DXY + US real yield direction**: มาตรวัด risk-on/off ที่กดดันทองตรงที่สุด
- 📐 **พิสูจน์:** IC ของ COT percentile ต่อ forward return (weekly horizon) + ablation filter · วรรณกรรมชี้ COT ใช้ได้เฉพาะโซน extreme — เราวัดเองก่อนเชื่อ

## 4. ข่าวที่เกี่ยวข้อง = เราใช้

- **ปฏิทินข่าวแดง**: NFP / CPI / FOMC → `backtest/data/red_news.csv` (สร้างใน F2)
- **กฎตายตัว**: ไม่เข้าไม้ใหม่ + ไม่ถือคร่อมข่าวแดง — spread ถ่าง 5–10 เท่าตอนข่าวออก = ต้นทุนฆ่าพอร์ตเล็ก
- **จุดยืน**: ใช้ข่าวเชิง **ป้องกัน (หลบ)** ไม่ใช่ทายทิศ — spread ถ่างคือข้อเท็จจริง ส่วนทายทิศจากข่าวยังไม่มี edge ที่พิสูจน์ได้ ไม่แตะจนกว่าจะมีหลักฐาน
- 📐 **พิสูจน์:** ablation มี/ไม่มี news filter (ΔR ของการหลบ) + gate log บันทึกทุกไม้ที่โดน block ด้วยเหตุข่าว — ตรวจย้อนได้รายไม้

## 5. อิทธิพลของปัจจัยพื้นฐาน = เราใช้

- **Real yield 10Y (TIPS — FRED: DFII10)**: ตัวขับหลักเชิงทฤษฎีของทอง (ผกผัน) — ⚠️ ความสัมพันธ์แตกช่วง 2022–24 (ธนาคารกลางซื้อท่วม) → ใช้แบบ **rolling correlation วัดสด** ห้ามเชื่อ textbook ตายตัว
- **Dollar index trend** (FRED): ทอง quote เป็น USD
- **Central bank net purchases** (World Gold Council รายไตรมาส): ผู้ซื้อเชิงโครงสร้างรายใหญ่ของรอบนี้
- รูปแบบ: **weekly macro snapshot** เข้า thesis เป็นบริบท (ไม่ใช่ trigger เข้าไม้)
- สถานะ: 🔴 ชิ้นเดียวที่ต้องสร้างใหม่ — คิวหลัง F2 core (ไฟล์เดียว, data ฟรี, ไม่มี dependency ใหม่)
- 📐 **พิสูจน์:** rolling correlation + IC ใน Coverage Matrix — จนกว่าโมดูลมา ช่องนี้ใน thesis = `na_reason` ระบุตรง ๆ

## 6. ปัจจัยจิตวิทยา = เราใช้

ฝั่ง**ตัวเราเอง** (น้ำหนักสุด — งานวิจัยตรงกัน: คนเจ๊งเพราะคุม risk ไม่เป็น ไม่ใช่หาจุดเข้าไม่เก่ง):

| กลไก | กันอะไร |
|---|---|
| thesis ก่อนเข้าทุกไม้ + ห้ามเลื่อน SL ถอยหนี | hope / denial |
| แพ้ 2 ไม้ = จบวัน (daily circuit-breaker) | revenge trading / tilt |
| เสี่ยงคงที่ $1/ไม้ ห้ามเพิ่มหลังแพ้ | สัญชาตญาณ martingale |
| audit card 7 ช่อง (benchmark/DSR/ต้นทุน/provenance) | overconfidence / หลอกตัวเอง |
| postmortem ทุกไม้ → trader-memory | ลืมแผลเดิมแล้วทำซ้ำ |
| ชั้นวินัย 5 skills: regime → breaker → sizer → memory → gate | ทั้งหมดบังคับด้วยโค้ด ไม่ใช่กำลังใจ |

ฝั่ง**ฝูงชน**: COT extremes (ข้อ 3) = จิตวิทยาฝูงชนแบบวัดได้

- 📐 **พิสูจน์:** ✅ **ข้อเดียวที่เสร็จ 100% แล้ววันนี้** — 617 tests ผ่าน + negative tests 4 เคส (ประตูมีฟันจริง) + gate log GO/NO_GO ทุกการตัดสิน + postmortem records

---

## กลไกพิสูจน์ 2 ชั้น

**ชั้น 1 — พิสูจน์กระบวนการ (ทำตามจริง):** ทุก thesis ต้องพกบล็อก `evidence_6` ครบ 6 คีย์ — pipeline เติมเองอัตโนมัติ (ไม่มีการบ้านกรอกมือ) — ขาด = ingest ไม่ผ่าน / gate NO_GO (เสียบประตูเดิม งาน F1)

รูปทรง (ตัวอย่าง — ชื่อ metric จริงให้ F1 เคาะตามข้อมูลที่มี ณ ตอน implement):

```json
"evidence_6": {
  "1_price_habit":  {"metric": "orb_breakout_dir_vs_bias", "value": "long", "source": "backtest/engine.py@run_id", "asof": "2026-07-15T21:00+07:00"},
  "2_structure":    {"metric": "wyckoff_phase", "value": "markup", "source": "smartmoney/wyckoff.py", "asof": "…"},
  "3_sentiment":    {"metric": "cot_pctile_3y", "value": 82, "source": "smartmoney/cot.py | CFTC", "asof": "…"},
  "4_news":         {"metric": "red_news_window", "value": false, "source": "backtest/data/red_news.csv", "asof": "…"},
  "5_fundamentals": {"na_reason": "โมดูล fundamentals ยังไม่สร้าง — คิวหลัง F2 core"},
  "6_psychology":   {"metric": "breaker_state+risk_per_trade", "value": "armed|$1", "source": "circuit_breaker_decision + sizer config", "asof": "…"}
}
```

กติกา: 6 คีย์ครบเสมอ · แต่ละคีย์ = `{metric, value, source, asof}` หรือ `{na_reason}` · ช่องที่ระบบคำนวณได้แล้ว **ห้าม na** — ความเข้มไต่ขึ้นเมื่อโมดูลออนไลน์ (news หลัง `red_news.csv` ใน F2 · fundamentals หลังโมดูลมา)

**ชั้น 2 — พิสูจน์คุณค่า (มีผลจริงไหม):** F2 วัดต่อครอบครัว — **IC** (Spearman corr กับ forward return, single-asset proxy) + **ablation** (ΔR มี/ไม่มี filter) → รวมเป็น **Boss-6 Coverage Matrix** ใน `reports/fable_backtest.html`: 6 แถว × [เราใช้อะไร / อยู่ไหนในระบบ / IC / ablation ΔR / verdict] — ทุกเลข render จาก JSON ห้ามพิมพ์มือ

## สิ่งที่จงใจไม่ทำ (และทำไม)

- ❌ **News NLP / ML sentiment scraper** — ห้องสมุดชี้: ML ทำนายราคาดิบ = overfit (+73%/ปี gross → −64%/ปี net หลังต้นทุน) · social sentiment เสี่ยง leakage — ข่าวใช้หลบพอ จนกว่าจะมีหลักฐานใหม่
- ❌ **อินดิเคเตอร์เพิ่มเพื่อให้ดู "ครบ"** — TA ดิบไม่มี edge เดี่ยว (Sullivan-Timmermann-White: data-snooping) — ทุก combo ที่เพิ่มทำ DSR โหดขึ้น = ทำร้ายตัวเอง

## สถานะรวม (อัปเดตเมื่องานคืบ)

| ครอบครัว | สถานะ implement | สถานะพิสูจน์ |
|---|---|---|
| 1 นิสัยของราคา | 🟢 อยู่ใน F2 (กลยุทธ์ A/D) | ⏳ รอ F2 รัน |
| 2 โครงสร้างของราคา | 🟡 โค้ดมีแล้ว (บทใหม่ = filter) | ⏳ ablation F2 |
| 3 อารมณ์ของตลาด | 🟡 โค้ด COT มีแล้ว | ⏳ IC F2 |
| 4 ข่าวที่เกี่ยวข้อง | 🟢 กฎ+ปฏิทินอยู่ใน F2 | ⏳ ablation + gate log |
| 5 ปัจจัยพื้นฐาน | 🔴 คิวหลัง F2 core | ⏳ rolling corr |
| 6 ปัจจัยจิตวิทยา | ✅ เสร็จ (617 tests) | ✅ gate log + negative tests |
