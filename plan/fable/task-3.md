# F3 — Sizer หน่วย cent + เพดาน leverage + ปลดชนวน EXPERIMENT

> เจ้าของ: Rex/worker · ขึ้นกับ F0 (contract spec จริง)
> ทำไมเฟสนี้แยกออกมา: 3 จุดนี้คือจุดที่ "พอร์ตหายทั้งใบในไม้เดียว" ได้จริง แม้กลยุทธ์ถูกทุกอย่าง

## งานที่ 1 — sizer เข้าใจบัญชี cent

**ปัญหา:** บัญชี Standard Cent รายงานยอดเป็น**เซนต์** ($100 = 10,000¢) — โค้ดเดิมทั้ง `body/` (ต่อ MT5 บัญชี Standard ของบอส) และ skill `position-sizer` (คิดเป็นหุ้น/USD) ไม่รู้จักหน่วยนี้ → ถ้าส่งยอดดิบเข้า สูตรจะคิดว่ามีเงิน $10,000 → **ไม้ใหญ่เกินจริง 100 เท่า**

**สเปค:**

```python
# แนวทาง: ชั้นแปลงหน่วยเดียว ตรง boundary ที่อ่าน account info จาก MT5
# (body/broker.py หรือจุดที่ดึง balance/equity) — แปลงเป็น USD ก่อนส่งเข้าส่วนอื่นทั้งหมด
# ภายในระบบคิดเป็น USD เสมอ; แปลงกลับเป็นหน่วยโบรกเฉพาะตอนส่งออเดอร์
balance_usd = balance_raw / 100 if account.currency_unit == "cent" else balance_raw

# สูตร sizing ทอง (แทนที่สูตรหุ้นของ position-sizer สำหรับ lane นี้):
risk_usd   = balance_usd * risk_pct            # 100 × 1% = $1
sl_usd     = abs(entry - sl)                    # USD ต่อ oz
lots       = risk_usd / (sl_usd * contract_size_oz_per_lot_effective)
lots       = clamp(round_to(volume_step), volume_min, volume_max)
# ค่า contract_size_effective มาจาก config/exness_cent.yml เท่านั้น — ห้าม hardcode
```

- ถ้า `lots` หลัง clamp ทำให้ risk จริงเกิน `risk_usd × 1.25` → **ปฏิเสธไม้** (SL แคบเกินกว่า volume_min จะรองรับ) — แจ้งเหตุผลชัด
- config ใหม่: `risk_pct = 0.01` ผูกกับบัญชี ไม่ใช่ CLI flag ลอย ๆ (เลิกใช้ `--account-size` สมมติ)

## งานที่ 2 — เพดาน leverage ของเราเอง

**ปัญหา:** Exness ให้ 1:Unlimited กับพอร์ตเล็ก = ไม่มีเบรกฝั่งโบรก

**สเปค:** ก่อนส่งออเดอร์ คำนวณ `notional_usd = lots × contract_size × price` — ถ้า `notional_usd / equity_usd > 20` → **บล็อกไม้** (margin cap 20× — สำหรับไม้ปกติของแผนนี้ notional ~$1,700/oz × 0.01–0.03 oz จะไม่ใกล้เพดานเลย; เพดานนี้คือ tripwire จับบั๊ก sizing มากกว่ากติกาเทรด) — ฝังใน `body/safeguards.py` (โมดูล safeguard มีอยู่แล้ว — เพิ่ม check ไม่สร้างไฟล์ใหม่)

## งานที่ 3 — ปลดชนวน `body/strategy.py: decide()`

**ปัญหา (คำเตือนจาก STATUS):** `decide()` มี EXPERIMENT long-only ค้างอยู่ — **ไม่ใช่ของว่าง มันยิงออเดอร์จริงทันทีที่ Task Scheduler วนหลัง MT5 login** บัญชีของบอสตั้งใจให้เป็นแบบนั้น แต่บัญชี Cent ของ owner **ห้ามมีอะไรยิงอัตโนมัติจนกว่า F2 จะประกาศผู้ชนะ**

**สเปค:**
- เพิ่ม guard: strategy อ่าน `AITRADE_STRATEGY` env/config — ค่า default = `none` (ไม่ยิงอะไรเลย, log เหตุผล) · ค่า `experiment_long` = พฤติกรรมเดิม (lane บอส) · ค่าใหม่ (เช่น `orb_v1`) = เพิ่มเมื่อ F2 ประกาศผล
- **default ต้องปลอดภัย**: ไม่ตั้ง env = ไม่เทรด — ทิศเดียวกับ mode_guard ที่มีอยู่ (Wave 9)
- อย่าลบ EXPERIMENT — lane บอสยังใช้ (แค่ต้องเลือกอย่างตั้งใจผ่าน config)

## Tests

- balance 10000 หน่วย cent → sizer เห็น $100 → ไม้เสี่ยง $1 (ไม่ใช่ $100)
- entry 3340.00, SL 3336.00 ($4), contract ตาม F0 → lots ถูกต้องตามสูตร + เคารพ volume_step
- SL แคบจน volume_min ทำ risk เกิน 125% ของเป้า → ปฏิเสธ
- notional เกิน 20× equity → บล็อก
- `AITRADE_STRATEGY` ไม่ตั้ง → `decide()` คืน no-op ทุก input · ตั้ง `experiment_long` → พฤติกรรมเดิมเป๊ะ (regression กับ suite เดิม 617+ ตัวต้องเขียว)

## Done เมื่อ

- [ ] tests ข้างบนผ่าน + full suite เดิมไม่แดง
- [ ] รัน `python -m body.run_once` กับบัญชี Cent demo (ก่อนมีเงินจริง) — log แสดงหน่วยแปลงถูก + ไม่มีออเดอร์หลุดตอน strategy=none
- [ ] จดสรุป 3 บรรทัด + checkbox ใน overview.md
