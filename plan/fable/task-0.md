# F0 — เปิดสนาม + เก็บสเปคจริงจากเทอร์มินัล

> เจ้าของ: **owner (คุณTop)** ทำมือ · Rex/worker รับเลขมาบันทึก
> ทำไมต้องมีเฟสนี้: ทุกการคำนวณใน F2/F3 ขึ้นกับเลข 8 ตัวที่**มีแต่ในเทอร์มินัล MT5 หลัง login เท่านั้น** (โบรกไม่ประกาศครบบนเว็บ) — ห้ามเดา ห้ามใช้ค่ากลางตลาดแทน

## ขั้นตอน owner

1. เปิดบัญชี Exness **Standard Cent** (ไม่ใช่ Standard ปกติ — ตรวจชื่อประเภทบัญชีก่อนกดยืนยัน)
2. ฝาก 3,000฿ (~$100) — ยอดในเทอร์มินัลจะแสดงเป็น **เซนต์** (~10,000¢) ไม่ใช่ดอลลาร์ อย่าตกใจ
3. เปิด MT5 → Market Watch → คลิกขวา symbol ทอง → **Specification** → แคปหน้าจอทั้งหน้า ส่งให้ Rex
4. แคป **แถบ Market Watch ที่เห็นชื่อ symbol ทองชัด ๆ** (ต้องรู้ชื่อเป๊ะ: `XAUUSD` / `XAUUSDc` / อื่น ๆ)
5. ดู bar time ในกราฟเทียบเวลาไทย ณ ขณะนั้น แล้วบอก Rex (เช่น "กราฟโชว์ 14:00 ตอนไทย 19:00") — ใช้หา server timezone

## เลขที่ต้องได้ครบ (Rex/worker บันทึกลง `config/exness_cent.yml` — สร้างใหม่)

```yaml
# config/exness_cent.yml — สเปคจริงจากเทอร์มินัล Exness Standard Cent (F0)
# ทุกค่า required — null = F0 ยังไม่จบ ห้ามเริ่ม F2/F3 ส่วนที่ต้องใช้ค่านั้น
account:
  currency_unit: cent          # ยืนยันจากยอดเงินหลังฝาก
  balance_initial_cent: null   # เช่น 10000
symbol:
  name: null                   # ชื่อเป๊ะจาก Market Watch เช่น XAUUSDc
  digits: null                 # Wave 9 เจอ digits=3 บน Standard — Cent ต้องยืนยันใหม่
  contract_size_oz_per_lot: null   # คาดว่า 100 oz/lot หน่วยเซนต์ (= 1 oz มูลค่าจริง) — ยืนยัน!
  volume_min: null             # คาด 0.01
  volume_max: null
  volume_step: null
costs:
  spread_typical_points: null  # จดช่วงเวลา NY session (20:30–24:00 ไทย) ไม่ใช่ช่วง Asia
  spread_typical_usd_per_oz: null
  swap_long: null              # หน่วยตามที่เทอร์มินัลโชว์ + จดว่า points หรือ %
  swap_short: null
  swap_3day: null              # วันไหนคิด 3 เท่า (ปกติพุธหรือศุกร์ — จดจากเทอร์มินัล)
  commission: null             # Standard Cent ปกติ 0 — ยืนยัน
server:
  utc_offset_hours: null       # จากขั้นตอน owner ข้อ 5
  quote_session: null          # เวลาเปิด-ปิดทองตามเทอร์มินัล (tab Sessions ในหน้า Spec)
leverage:
  account_leverage: null       # ที่ตั้งไว้ตอนเปิดบัญชี — แนะนำตั้ง 1:100 พอ อย่าใช้ Unlimited
```

## ทำไมแต่ละเลขสำคัญ (ให้ worker เข้าใจ ไม่ใช่กรอกส่ง ๆ)

| เลข | ใช้ที่ไหน | ถ้าผิดเกิดอะไร |
|---|---|---|
| `contract_size` + `volume_min` | สูตร sizing F3: `lots = risk_usd / (sl_usd_per_oz × oz_per_lot)` | ไม้ใหญ่ผิด 100 เท่า (หน่วย cent) — พอร์ตหายในไม้เดียว |
| `spread_usd_per_oz` | ต้นทุนทุกไม้ใน backtest F2 | backtest สวยเกินจริง → เชื่อผลผิด → เสียเงินจริง |
| `swap_*` | ต้นทุน swing (ถือข้ามคืน) F2 | ทาง swing ดูดีเกินจริง |
| `digits` | สเกล points ใน `body/` + EA lock-profit | คำสั่ง SL/TP คลาดสเกล 10 เท่า (บทเรียน Wave 9) |
| `utc_offset` | นิยามหน้าต่าง ORB ใน F2 — แท่ง "15 นาทีแรกของ NY" อยู่ตรงไหนในไฟล์ข้อมูล | วัดกล่อง ORB ผิดแท่ง = กลยุทธ์คนละตัว |
| `symbol.name` | `body/senses.py` ตอนนี้ hardcode `XAUUSDm` (บัญชี Standard ของบอส) | ต่อท่อผิดบัญชี/ผิด symbol → ออเดอร์ไม่ออกหรือออกผิดตัว |

## Done เมื่อ

- [ ] `config/exness_cent.yml` ครบทุกฟิลด์ ไม่มี null
- [ ] แนบภาพแคปต้นทางไว้ `docs/f0-spec-screenshots/` (เป็นหลักฐาน provenance — audit card ช่อง 5 จะชี้มาที่นี่)
- [ ] จดความต่างจากสมมติฐานเดิมทั้งหมดลงท้ายไฟล์ yml เป็น comment (เช่น ถ้า contract size ไม่ใช่ที่คาด)
