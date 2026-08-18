# task-8 — Track A: เริ่มรัน paper กับ live feed จริง (week 1–6)

> เจ้าของ: **Dex** (dispatch โดย Rey) · เปิดโดย Rex 2026-07-22 หลังเคาะ kill-criteria (D-27)
> พื้นฐาน: `task-6.md` (โค้ดสร้างเสร็จ + QA ผ่านแล้ว 694 tests) + `reports/track_a_kill_criteria_draft.md`
> **Rex เคาะเลขแล้ว — งานนี้คือ "แก้เลข 1 จุด แล้วเปิดเครื่อง"**

## การเคาะของ Rex (D-27) — สิ่งที่ต่างจาก draft

| # | เกณฑ์ | draft | เคาะจริง |
|---|---|---|---|
| 1 | spread > p99 ($0.26) ต่อเนื่อง | 3 fills | **2 fills** — D ยิง 0–2 ไม้/สัปดาห์ รอ 3 ไม้ = 2–3 สัปดาห์ ช้าเกิน; spread D-18 นิ่งสนิท → 2 ไม้ติดเกิน p99 โดยบังเอิญ ≈0.01% |
| 2 | drawdown > 22.9% | คงเดิม | ✅ (measured, D-22) |
| 3 | losing streak > 9 | คงเดิม | ✅ (measured, D-22) |
| 4 | pipe breaks ≥ 3 = STOP | คงเดิม | ✅ **+ กติกาเพิ่ม: break ครั้งแรก = ส่งซองแจ้ง Rey→Rex ทันที** ไม่รอ checkpoint รายสัปดาห์ (เป้า Track A คือพิสูจน์เครื่อง — break แรกคือข้อมูลสำคัญสุด) |

## Definition of Done

1. `body/kill_criteria.py`: `SPREAD_PERSISTENCE_N = 3 → 2` + แก้ docstring (ตัด "DRAFT" ออก, อ้าง D-27) + อัปเดต test ที่ยึดเลข 3
2. wire "pipe break ครั้งแรก → แจ้งทันที": runner log ระดับ ERROR + เขียนไฟล์ flag (เช่น `state/paper/PIPE_BREAK.flag` มีรายละเอียด) — **ไม่ต้องให้ runner ส่งซองเอง** (headless worker ส่งซองไม่ได้กลางรัน); Rey/Rex เช็ค flag ตอน checkpoint + Dex ระบุใน completion ว่า flag อยู่ที่ไหน
3. เริ่มรัน paper cycles กับ live feed (scheduler ตาม task-6 design) — เดินต่อเนื่อง week 1 เป็นต้นไป
4. **checkpoint รายสัปดาห์** ส่งซองถึง Rey (Rey สรุปต่อให้ Rex): สรุป ledger (n fills, observed spread vs model, sizing ถูกไหม, discipline gate ตัดสินอะไรไปบ้าง) + ผล `kill_criteria.evaluate()` ทุก cycle — **ห้ามใส่ P&L verdict** (D-22: paper 4–6 สัปดาห์พิสูจน์ edge ไม่ได้ — รายงาน P&L ได้เป็นตัวเลขดิบ แต่ห้ามตีความ GO/NO_GO จากมัน)

## Boundaries (เหมือน task-6 ทุกข้อ)

- ห้ามแตะ `.claude/skills/` (D-04) · paper_broker ห้ามมี send() (D-03 — QA ยืนยันแล้ว อย่าถอยหลัง)
- ห้ามแตะ `backtest/fable/*` (จบแล้ว) · ห้ามแตะ `state/paper_rex/` (lane ของ task-9)
- `PYTHONUTF8=1` ทุก subprocess call
- timeline: **~1 อาทิตย์ best-effort (D-29)** — owner เปิดคอม+MT5 เท่าที่พอได้ ไม่บังคับเฝ้าครบ; หลัง 1 อาทิตย์ Rex+owner ประเมิน (ไม่ใช่ 4–6 สัปดาห์เดิม — ภาระเวลาไม่คุ้ม, core value เก็บไปแล้ว)
- scheduler รันผ่าน `run_paper_trade.vbs` (hidden, wscript window 0) กันหน้าต่างเด้ง · ไม่รันบนแบต (เสียบชาร์จ) · survive reboot
