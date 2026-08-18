# แผน Fable — คุณTop ลงสนามเอง (Exness Standard Cent · XAUUSD · $100)

> ตั้งชื่อโดยคุณTop 2026-07-12 (ร่างโดย Rex บนโมเดล Fable) · **canonical ของแผนนี้ = ไฟล์นี้ + task-N.md ข้าง ๆ**
> ผู้อ่านเป้าหมาย: Sonnet/worker ที่รับไม้ต่อ **โดยไม่มี context บทสนทนาเดิม** — ทุก task มี背景ครบในตัว
> สถานะโปรเจคแม่: `../../STATUS.md` (อ่านก่อนเสมอ) · กติกาทีม: `AI_Project/Team_rule.md`

## ทำไมแผนนี้เกิด (context ที่ Sonnet ต้องรู้)

1. **บอสรับ lane VPS/MT5 ไปแล้ว** (Wave 10) — ตอนนี้เป็นตาคุณTop เล่นเอง เงินตัวเอง
2. **เลขจริงจาก owner (2026-07-12): พอร์ต $100 (3,000฿) · เสี่ยง 1%/ไม้ = $1/ไม้** — เลิกใช้ `--account-size 10000` ที่สมมติไว้
3. **Exness เท่านั้น** (owner เคาะ) → คณิตบังคับทางเดียว:
   - หุ้น CFD: ขั้นต่ำ 0.01 lot = 1 หุ้น → หุ้น $50, SL 6% = เสี่ยง $3 = 3%/ไม้ **เกินกฎ 3 เท่า** + triple swap วันศุกร์ ❌
   - ทองบัญชี Standard: 0.01 lot = 1 oz → SL ห่างได้แค่ $1 แต่ทองแกว่งวันละ $20–40 ❌
   - **ทองบัญชี Standard Cent: 0.01 cent-lot ≈ 0.01 oz → เสี่ยงคุมได้ต่ำกว่า $1 ✅ ทางเดียวที่รอด**
   - ผลพวง: **`stocks/` (lane หุ้น) พักไว้** จนทุนโตหรือได้โบรกเศษหุ้น — โค้ดไม่ทิ้ง ไม่แตะ
4. **เรายังไม่มี edge ที่พิสูจน์แล้วบนทอง** — Wave 5 ตัดสิน: smartmoney engine = เบาะแสอ่อน (DSR ≤0.92, แพ้ buy&hold +208%) → เงินจริงห้ามลงจนกว่าจะมีทางที่ผ่าน audit card
5. Owner สนใจ day trade → ให้ **ตัวเลขตัดสิน ไม่ใช่ความเห็น**: backtest ORB เทียบ swing เทียบ buy&hold หักต้นทุนจริง (task-2)

## เข็มทิศ (ปรัชญาที่ทุก task ต้องยึด)

- **เงินจริง $100 มีหน้าที่พิสูจน์ "ท่อ + วินัย" ไม่ใช่พิสูจน์ edge** — sample จากเงินจริงเล็กเกินไป; edge พิสูจน์ด้วย backtest + demo (ฟรี)
- **audit card 7 ช่อง = ประตูเดียวของความจริง** (task-1) — ขาดช่องเดียว = NO_GO; กฎนี้มาจาก owner โดยตรง: *"checklist เป็นงานของ Rex ไม่ใช่การบ้านของ owner"* — รายงานทุกฉบับต้องตอบครบเองโดย owner ไม่ต้องถาม
- **ทุกกลยุทธ์ต้องมีวันตายเขียนไว้ล่วงหน้า** (kill criteria) — edge จางได้เพราะคนแห่ใช้ (alpha decay, McLean & Pontiff 2016: กำไรหด ~58% หลังตีพิมพ์)
- **แพ้ buy & hold = ทางนั้นตาย ไม่เถียง ไม่ปลอบใจ**
- **Boss-6 (2026-07-15):** คำแนะนำบอส = 6 ครอบครัวหลักฐาน (นิสัยราคา/โครงสร้าง/อารมณ์/ข่าว/พื้นฐาน/จิตวิทยา) → ทุก thesis พก `evidence_6` (F1) + F2 วัด IC/ablation ต่อครอบครัว → [boss6.md](boss6.md) = คำตอบ canonical "เราใช้อะไร" โชว์บอสได้

## เฟสทั้งหมด

| เฟส | ชื่อ | เจ้าของ | ขึ้นกับ | ไฟล์ |
|---|---|---|---|---|
| F0 | เปิดสนาม + เก็บสเปคจริงจากเทอร์มินัล | **owner** (+Rex บันทึก) | – | [task-0.md](task-0.md) |
| F1 | Audit card 7 ช่อง เข้า discipline-gate | Rex/worker | – (ขนาน F0 ได้) | [task-1.md](task-1.md) |
| ~~F2~~ | ~~Backtest 4 ทาง~~ → **ปิดแล้ว 07-18: A/B/D/E ทุกตัว NO_GO ในกรอบเก่า (beat buy&hold) → reframe เป็น Phase 1 ด้านล่าง (D-21)** | — | — | [task-2.md](task-2.md) (ประวัติ) |
| ~~F3~~ | ~~Sizer + ปลดชนวน EXPERIMENT~~ → **ดูดเข้า Phase 1 Track A แล้ว (task-6.md)** | — | — | [task-3.md](task-3.md) (ประวัติ) |
| F4 | Demo 1 เดือน บนบัญชี Cent | owner ยิง + Rex ตรวจ log | Phase 1 ✅ | [task-4.md](task-4.md) |
| F5 | เงินจริง $100 | owner เคาะ | F0+F1+Phase 1–2 ✅ **ครบ ไม่มีข้อยกเว้น** | [task-5.md](task-5.md) |

## Phase 1 — reframe หลัง F2 ปิด (D-21, owner 2026-07-19) — **2 ราง ขนานกัน**

> เป้าใหม่ = ระบบ day-trade อัตโนมัติ + เรียนรู้ + ไม่ขาดทุน (ไม่ใช่ชนะ buy&hold) · buy&hold เหลือสถานะ reference เท่านั้น
> gate ใหม่: กำไรบวกหลังต้นทุน + DD คุม + day-trade จริง + edge ยืนยัน (ไม่ใช่ forward-test เดี่ยว — ดู D-22 ว่าทำไม)
> D (straddle) = candidate รอด (net +48%/3.65yr, mechanical, walk-forward ไม่ overfit) แต่ DSR จริง = 0.0174 (ไม่ใช่ 0.53 ที่เคยจดผิด — D-22) → หลักฐานอ่อนกว่าที่คิด ต้องพิสูจน์เพิ่มก่อนเชื่อ

| Track | เป้าหมาย | Time-box | เจ้าของ | ไฟล์ |
|---|---|---|---|---|
| **A** | พิสูจน์**เครื่อง**บนทอง (paper off live feed) — ไม่ใช่พิสูจน์ edge (คณิตไม่พอ, D-22) · โค้ดเสร็จ+QA ผ่าน → **run จริง = [task-8.md](task-8.md)** (kill-criteria เคาะแล้ว D-27) | 4–6 สัปดาห์ | Dex ลงมือ / Rex เคาะ kill criteria ✅ | [task-6.md](task-6.md) → [task-8.md](task-8.md) |
| **B** | พิสูจน์**edge**ด้วย breadth (D บน 13 ตราสาร FX+ทอง) — **จบแล้ว: NO_GO (D-26)** overfit ระดับ asset | ไม่ผูกเวลา (ข้อมูลมีอยู่แล้ว) | Dex ลงมือ ขั้น 3–4 ✅ | [task-7.md](task-7.md) |
| **R** | ทดสอบวิทยานิพนธ์ D-01 ครั้งแรก: **Rex-in-the-loop paper** (สมอง Rex ตัดสินเอง ผ่าน discipline gate เดียวกัน, namespace แยก) — วัดด้วยคุณภาพกระบวนการ ไม่ใช่ P&L | เดียวกับ Track A (รีวิวพร้อมกัน) | Dex ทำ infra เล็ก / Rex ตัดสินเอง | [task-9.md](task-9.md) |

- คนละไฟล์ ไม่ชนกัน (Track A = `body/*`, Track B = `backtest/fable/*`) — sequence กันชนตามลำดับ dispatch ไม่ใช่ dependency
- ทั้งคู่ converge ~6 สัปดาห์ → รายงาน Rex+owner ก่อนเปิด Phase 2

## Phase 2 — 🛑 ปิดแล้ว (D-28, 2026-07-22)

Track B ตอบแล้ว: **1/6 cluster กำไร (ทองอย่างเดียว) = overfit ระดับ asset ไม่ใช่ edge เชิงโครงสร้าง (D-26)** → เงื่อนไขเปิด Phase 2 ("breadth ยืนยันหลายกลุ่ม") ไม่เข้า → **multi-instrument ไม่เปิด** (ตรง D-24: ห้ามขยายพื้นที่หา edge เมื่อข้อมูลบอกว่าไม่มี) · crypto ยังตัดตาม D-23 · revisit เฉพาะเมื่อมีหลักฐาน edge ใหม่ที่ผ่าน breadth จริง

## Phase 3 — real-money gate

owner เคาะแยกเสมอ (D-03) ตามวิชั่นทุน D-24: **prove-then-fund** — Track B (ฟรี) → paper (ฟรี) → 3,500฿ ที่มีอยู่แล้ว (รู้ตัวว่าได้ ~260฿/เดือน ซื้อ fill/slippage จริง) → ทุนก้อนใหญ่ค่อยคุยหลังมีหลักฐาน ~6 เดือน ไม่ใช่ตอนนี้

## กฎเหล็กของแผน (ทับซ้อนกับ STATUS §กฎเหล็ก — ยกมาเฉพาะที่คมขึ้น)

1. เสี่ยง **$1/ไม้ คงที่** — ห้ามเพิ่มเพราะ "กำไรน้อย"; อยากได้เยอะ = เพิ่มทุน ไม่ใช่เพิ่ม % (พอร์ตเล็กตายด้วยวิธีนี้ทุกใบ)
2. แพ้ 2 ไม้ในวันเดียว → **จบวัน** (daily circuit-breaker — เฟส demo/real)
3. **ไม่ถือไม้คร่อมข่าวแดง** (NFP/CPI/FOMC) — spread ถ่าง 5–10 เท่าตอนข่าวออก
4. ทุกไม้มี **thesis ก่อนเข้า** — เข้าแล้วห้ามเลื่อน SL ถอยหนี
5. เงินจริง = `AITRADE_MODE=real` + owner เคาะแยกทุกครั้ง (กฎเหล็ก STATUS ข้อ 5 เดิม)
6. **Exness ให้ leverage 1:Unlimited สำหรับพอร์ตเล็ก = กับดัก** — เราคุมเพดานเองใน sizer (task-3) ไม่พึ่งโบรก

## กับดักข้ามเฟส (จาก STATUS — worker ทุกคนต้องรู้)

- `PYTHONUTF8=1` ก่อนรัน skill เสมอ — ไฟล์ไทยพังถ้าลืม
- **อย่าใช้ `trader_memory_cli.py`** (เด้ง `uv run` env ผิด) → เรียก `thesis_store.py`/`thesis_ingest.py` ตรง ๆ
- Exness digits=3 บนทอง → ค่า points ต้องคูณสเกล (บทเรียน Wave 9: lock-profit ต้องตั้ง ~2000/300 pts)
- ชื่อ symbol ต่างตามประเภทบัญชี (`XAUUSDm` = Standard ที่ body ใช้อยู่; บัญชี Cent มักมี suffix อื่น เช่น `XAUUSDc`) — **ยืนยันจากเทอร์มินัลจริงใน F0 ห้ามเดา**
- `body/strategy.py: decide()` มี EXPERIMENT long-only **ยิงจริงทันทีที่ scheduler วน** — ต้องปลดชนวนก่อนใช้บัญชี owner (task-3)

## สถานะเฟส

- [x] F0 (2026-07-16 — สเปคจริงใน `config/exness_cent.yml`, เหลือ spread NY) · [x] F1 (2026-07-16 — audit card เข้า gate + thesis evidence_6/invalidation ที่ ingest; demo card→gate→GO/NO_GO ผ่าน) · [x] ~~F2~~ ปิด NO_GO 07-18 → reframe · [x] ~~F3~~ ดูดเข้า Track A
- **Phase 1 (2026-07-21):** Track B ขั้น 1–2 เสร็จ (Rex) · [x] **Track B ขั้น 3–4 เสร็จ (Dex 07-21) — NO_GO: มีแค่ 1/6 cluster กำไร (ทองอย่างเดียว, +USDJPY เดี่ยวในกลุ่ม JPY ที่เหลือ 4/5 ขาดทุน) = overfit ระดับ asset ไม่ใช่ edge เชิงโครงสร้าง** → `reports/fx_basket_trackb.md` (D-26) · [x] **Track A โค้ด+draft kill-criteria เสร็จ (Dex 07-21) — EXPERIMENT disarm ยืนยันด้วยเทส, `XAUUSDc` แก้แล้ว, `body/paper_*.py` (engine/strategy/broker/risk/runner) + `body/kill_criteria.py` ต่อชั้นวินัย (circuit-breaker/position-sizer/trader-memory เรียกผ่านสคริปต์จริง — audit-card/pre-trade-gate ตั้งใจไม่ผูก, ดูเหตุผลใน `body/paper_risk.py`), เพดาน 3%/วัน + concurrent≤3 ข้าม cluster เข้ารหัสแล้ว, เทส 107 ผ่าน — ยังไม่รันจริงกับ live feed รอ Rex เคาะเลข kill-criteria** → รายละเอียด `reports/track_a_kill_criteria_draft.md` · [ ] F4 · [ ] F5
- อัปเดต checkbox ที่นี่ + สรุปผลลง `../../STATUS.md` เมื่อจบแต่ละเฟส (STATUS = snapshot, รายละเอียดอยู่ใน task file)
