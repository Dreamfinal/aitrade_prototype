# Phase 1 · Track A — forward-test = pipeline proof บนทอง (ไม่ใช่ edge proof)

> เจ้าของ: Dex (ลงมือ) · Rex (สมองอ่าน/ตัดสิน, เคาะ kill criteria ก่อนเริ่ม) · เกิดจาก D-22 (owner มอบอำนาจ Rex 2026-07-20)
> ที่มา mission: `mailbox/done/aitrade/m-20260719-173724-943*` (Rex เขียนใหม่ 07-20) — อ่านซองต้นฉบับก่อนเริ่ม มีเหตุผลคณิตเต็ม
> **สำคัญ:** งานนี้ = สร้างท่อ paper-trade ที่ปลอดภัย ไม่ใช่หาเงิน — pass condition คือ "เครื่องทำงานถูก" ไม่ใช่ "กำไร"

## ทำไมเป้าหมายไม่ใช่ "พิสูจน์ edge" (อ่านก่อนเริ่ม กันเข้าใจผิด)

D-22: sharpe/ไม้ ของ D = 0.0808 → ต้องการ n ≈ (2/0.0808)² ≈ 610 ไม้ เพื่อแยก edge จาก 0 ที่ t≈2 · D ยิง ~177 ไม้/ปี → ต้องการ **~3.5 ปี** forward-test · 4–6 สัปดาห์ให้ n≈15-25 ไม้เท่านั้น (detect ได้แค่ edge ที่แรงกว่า backtest หลายเท่า ซึ่งไม่มีเหตุผลจะคาดหวัง) → **อย่าตีความ "4-6 สัปดาห์กำไร/ขาดทุน" ว่าเป็นคำตอบเรื่อง edge** เด็ดขาด รายงานต้องพูดตรงนี้ให้ชัด

## ขอบเขตงาน

1. **Venue = paper trade off the live MT5 feed** (Rex ตัดสินแล้ว, ไม่ใช่ Standard-demo) — เหตุผล: Cent ไม่มี demo + Standard-demo contract 100 oz/lot ต่างจาก Cent 1 oz/lot คนละสเปค พิสูจน์ sizing ไม่ได้ ใช้สเปรดยืนยันแล้ว D-18 ($0.24/oz คงที่, p99 $0.26, max 1-tick $0.48) จำลอง fill ที่ 100% Cent spec
   - ถ้าเชื่อว่า Standard-demo ดีกว่าจริง ๆ → เขียนเหตุผลกลับไปหา Rex ก่อนสลับ อย่าสลับเอง
2. **Port** D's straddle logic (`../../backtest/fable/strategy_d.py`) → thin paper-trade runner ที่กิน live XAUUSDc feed **หรือ** เข้า `body/` — เลือกทางที่สะอาดที่สุด ระบุ spec gap ถ้ามี
3. **ปลดชนวน EXPERIMENT ก่อนอะไรทั้งนั้น:** `body/strategy.py: decide()` มี long-only EXPERIMENT ที่ยิงจริง — ต้อง disarm ก่อนรันอะไรในไฟล์นี้เลย (ไม่ใช่แค่ก่อน paper runner เสร็จ — ก่อน "อะไรก็ตาม" รันในโมดูลนี้)
4. **แก้ `body/senses.py`** hardcode `XAUUSDm` → `XAUUSDc` (Cent, 1 oz/lot) ที่ที่เกี่ยวข้อง
5. **ต่อชั้นวินัย** (circuit-breaker / position-sizer / trader-memory / audit-card) เข้ากับ paper runner — ⚠️ **D-04: ห้ามแก้ไฟล์ใต้ `.claude/skills/` แบบ headless เด็ดขาด** สิ่งที่ทำได้คือ**เรียก** script/CLI ที่มีอยู่แล้วใน `.claude/skills/*/scripts/` จากโค้ดฝั่ง `body/`/paper-runner (import หรือ subprocess) — ถ้าพบว่าต้องแก้ตัว skill เอง (ไม่ใช่แค่เรียกใช้) → **หยุด แจ้ง Rey/Rex** ไม่ทำต่อแบบ headless (ตัวอย่างงานที่เคยเรียกสำเร็จอยู่แล้ว: `reports/circuit_breaker_decision_*.json`, `reports/position_sizer_*.json`)
6. **เพดานเสี่ยงรวม = 3%/วัน ของพอร์ต ไม่ใช่ 5%** (Rex เคาะ 07-20) — ต่อไม้ยังคง 1% (กฎ #7) แต่ basket ยิง ~4.8 ไม้/วัน ซึ่งดูเหมือน 5%/วันถ้านับตรง ๆ — ความจริงคือคู่ในกลุ่ม cluster เดียวกัน correlate 0.69–0.82 (วันดอลลาร์แข็ง = แพ้พร้อมกัน ไม่ใช่ 5 เดิมพันอิสระ) → **จำกัด position เปิดพร้อมกันไม่เกิน ~3 ตัว เลือกข้าม cluster** (ไม่ใช่ 3 ตัวในกลุ่มเดียวกัน) — ยอมเทรดน้อยลงเพื่อไม่ให้มีวันเจ็บหนักผิดปกติ (นี่คือสิ่งที่ owner ขอ "ไม่ขาดทุน") reversible: ถ้า Track B ชี้ว่าตราสารที่เลือกอิสระกว่าที่กลัว Rex ปรับขึ้นได้ทีหลัง
7. **Log ทุก live signal + ผลลัพธ์** (entry, exit, สเปรดโมเดล vs สังเกตจริง, slippage, เหตุผล) — สร้าง track record + feed learning loop
8. **เขียน kill criteria ก่อนเริ่มรันจริง** (กฎ #8 ยังบังคับ) — เสนอเลขที่จุดเริ่มนี้ให้ Rex เคาะ (ไม่ใช่ตัดสินเอง):
   - สเปรดสังเกตจริงเบี่ยงจากโมเดล $0.24 เกิน p99 ($0.26) ต่อเนื่อง → หยุด, cost model ผิด
   - drawdown เกิน backtest maxDD (22.9%) → หยุด ทบทวน
   - losing streak เกิน backtest max (9 ไม้) → flag + ทบทวน
   - ท่อพัง (fill หลุด, symbol ผิด, sizing ผิด, ชั้นวินัยไม่ทำงาน) 3 ครั้ง → หยุด แก้เครื่องก่อน
   - **kill trigger ไม่ใช่ความล้มเหลว — คือระบบทำงานถูก** เขียนแบบนี้ในรายงานด้วย

## Pass condition (ย้ำ — สำคัญที่สุดของ track นี้)

Track A ผ่านเมื่อ: **สัญญาณยิงถูก, sizing ถูก, ชั้นวินัยคุมล็อตแตกได้จริง, ต้นทุนสังเกตตรงโมเดล** — **ไม่ใช่** "ได้กำไรไหม" ห้ามเอากำไร/ขาดทุนของ 4-6 สัปดาห์มาเป็นเกณฑ์ผ่าน/ตก

## Time-box

4–6 สัปดาห์ — เขียนแผนเวลาไว้ในรายงานเริ่มต้น (เริ่มวันไหน, checkpoint ไหนบ้าง, จบวันไหน)

## กันชนกับ Track B

Track A แตะเฉพาะ `body/*` + paper-runner ใหม่ (ไม่ว่าจะอยู่ใน `body/` หรือไฟล์ใหม่แยก) — **ห้ามแตะ** `backtest/fable/*` ที่ Track B กำลังใช้รัน 13 ตราสาร

## เงินจริง — ย้ำกันลืม

**NO REAL MONEY.** paper/demo เท่านั้น เงินจริงต้อง owner เคาะแยกทุกครั้ง (D-03) — Track A ไม่แตะ 3,500฿ ที่มีอยู่ ไม่ว่ากรณีใด

## แหล่งข้อมูล

- ซองต้นฉบับ mission เต็ม (มีเหตุผลคณิตทุกจุด) · DECISION_LOG.md: D-04 (skills guard), D-09 (Cent real-only), D-18 (สเปรด), D-21/22 (reframe+เลขจริง), D-24 (ทุน)
- `body/strategy.py`, `body/senses.py`, `body/safeguards.py`, `body/broker.py`, `body/run_once.py`
- `backtest/fable/strategy_d.py` (ท่า D อ้างอิง)
- `config/exness_cent.yml` (สเปคบัญชี Cent จาก F0)

## เกณฑ์เสร็จ (definition of done)

- EXPERIMENT disarm ยืนยันได้ (โค้ด/เทส), `XAUUSDc` ถูกต้องใน senses.py
- ชั้นวินัยต่อเข้า paper runner โดยไม่แก้ไฟล์ใต้ `.claude/skills/`
- เพดาน 3%/วัน + จำกัด concurrent ~3 ตำแหน่งข้าม cluster เข้ารหัสในโค้ด (ไม่ใช่แค่เอกสาร)
- kill criteria เขียนเป็นเอกสาร + เสนอเลขให้ Rex ก่อนเริ่มรันจริง (ยังไม่เริ่มรันจนกว่า Rex ตอบรับเลข)
- `PYTHONUTF8=1` ทุกรัน, ทุกเลขอ้างแหล่งได้
- ส่งซองผลกลับ `to: Rey` (project: aitrade): สถานะโค้ด + kill-criteria draft สำหรับ Rex + timeline
