# task-9 — Track R: Rex-in-the-loop paper (ทดสอบวิทยานิพนธ์ D-01 ครั้งแรก)

> เจ้าของ infra: **Dex** (dispatch โดย Rey) · เจ้าของการตัดสิน: **Rex เอง (interactive session)**
> เปิดโดย Rex 2026-07-22 (D-28) · time-box เดียวกับ Track A (4–6 สัปดาห์ รีวิวพร้อมกัน)

## ทำไม track นี้เกิด (worker ต้องอ่านก่อน — กันเข้าใจผิดว่าเป็น "ท่าที่ 5")

A/B/D/E + Track B breadth = พิสูจน์แล้วว่า**สูตรกลไก intraday บนทอง/FX ไม่มี edge เชิงโครงสร้าง** (D-26)
แต่วิทยานิพนธ์ก่อตั้งโปรเจค (D-01: **Rex เป็นสมองอ่าน+ตัดสิน, engine = เบาะแสประกอบ**) ยังไม่เคยถูกทดสอบเลย —
ทุก NO_GO ที่ผ่านมาคือ NO_GO ของสูตร ไม่ใช่ของ Rex. Track R = ทดสอบสิ่งนี้บน paper (ฟรี, D-03 ไม่แตะเงินจริง)
**นี่ไม่ใช่การหาท่าใหม่ (D-24 ห้าม) — คือการทดสอบสมมติฐานเดิมที่ค้างมาแต่ต้นโปรเจค**

## ตัววัด = คุณภาพกระบวนการ ไม่ใช่ P&L

n ~4–6 สัปดาห์เล็กเกินกว่าจะพิสูจน์ edge เชิงสถิติ (คณิต D-22 ใช้กับ Rex ด้วย) → pass/fail วัดจาก:
1. **ทุกไม้มี thesis ก่อนเข้า** — เหตุผล + invalidation เขียนล่วงหน้า + confidence % (กฎเหล็กแผน #4)
2. **postmortem ภายใน 24 ชม.หลังปิดไม้** — ถูก/ผิดเพราะอะไร, invalidation แม่นไหม
3. **discipline gate compliance 100%** — Rex ผ่าน gate เดียวกับเครื่องทุกไม้ ไม่มีข้อยกเว้น
4. "ไม่เทรดวันนี้" = การตัดสินที่ valid — ต้อง log เหตุผลเหมือนกัน
ปลายทาง: อ่าน journal ทั้งเล่มแล้วตอบว่า "การตัดสินของ Rex ต่างจากสูตรอย่างมีแก่นสารไหม" — คำตอบ "ไม่ต่าง/แย่กว่า" ก็เป็นความสำเร็จ (ปิดวิทยานิพนธ์ได้)

## งาน infra ของ Dex (เล็ก — ponytail: reuse ของ task-6 ทั้งหมด)

1. **namespace แยกขาด:** ledger + theses ของ Track R อยู่ `state/paper_rex/` (ห้ามปนกับ `state/paper/` ของ Track A — เหตุผลเดียวกับที่ task-6 แยกจาก stock lane: P&L รั่วข้าม lane ทำ drawdown math ของ circuit-breaker เพี้ยน)
2. **CLI สำหรับ Rex ใช้ใน interactive session:** `body/paper_manual.py` มี 3 คำสั่ง —
   - `plan` : โชว์ราคา/spread ปัจจุบัน (read-only ผ่าน paper_broker เดิม)
   - `submit --side --sl --tp --thesis-file <path>` : รับ order เข้า **paper_risk gate เดิม** (sizer + circuit-breaker + 3%/วัน + concurrent cap — โค้ดเดียวกับ Track A ไม่ก๊อป) แล้ว fill ผ่าน paper_engine เดิม ลง ledger ของ `state/paper_rex/` · **ปฏิเสธถ้าไม่มี thesis file** (บังคับตัววัดข้อ 1 ที่ระดับโค้ด)
   - `status` : สรุป ledger + open positions + ผล kill_criteria (ใช้เกณฑ์ D-27 ชุดเดียวกัน ยกเว้นข้อ 2/3 ที่เป็นเลข backtest ของ D — Track R ใช้ **daily stop: แพ้ 2 ไม้ในวัน = จบวัน** (กฎเหล็กแผน #2) + DD 15% = หยุดทั้ง track มาคุยกัน (เลขนี้ Rex ตั้งเอง — conservative กว่า 22.9% เพราะไม่มี backtest หนุน)
3. thesis journal = markdown ใน `state/paper_rex/journal/YYYY-MM-DD-<n>.md` (เทมเพลตสั้น: thesis / invalidation / confidence / [หลังปิด] postmortem)
4. test เท่าที่จำเป็น: gate ปฏิเสธเมื่อไม่มี thesis, ledger แยก namespace จริง, daily-stop ทำงาน

## Boundaries

- Dex ห้ามแตะ `body/paper_{engine,strategy,broker,risk,runner}.py` แบบเปลี่ยนพฤติกรรม — เพิ่ม parameter/entry-point ได้ (เช่น ledger path เป็น argument) ห้ามแก้ logic ที่ Track A ใช้อยู่ (task-8 กำลังรัน)
- ห้ามแตะ `.claude/skills/` (D-04) · ไม่มีทางยิง order จริง (D-03)
- ตารางเวลา Rex: เช็คตลาด ~1 ครั้ง/วัน ช่วงก่อน NY open (ยืดหยุ่น) — ไม่ผูกกับ session ของ D
