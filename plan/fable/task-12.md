# task-12 — thesis store คิด P&L ฝั่ง SHORT กลับเครื่องหมาย (พบจากไม้จริง D-33, อ้าง [D-37])

> แบ่งสองส่วน: **A = Rex ทำเองใน interactive session** (ไฟล์อยู่ใต้ `.claude/skills/` — D-04 บล็อก headless
> ทุกคนรวม Rey) · **B = Dex** (wiring ฝั่ง body) · **ลำดับบังคับ: A ลงก่อน B** — Rey dispatch B
> เฉพาะหลังได้ซอง "store-ready" จาก Rex

## อาการ (หลักฐานจริง)

ไม้ D-33: SHORT @4111.806 → exit 4084.051 = กำไร **+$1.13** (ledger `pnl_dollars: 1.1295` ถูก)
แต่ `state/paper/theses/th_xauusdc_pvt_20260723_98a8.yaml` บันทึก `outcome.pnl_dollars: -1.11` (กลับเครื่องหมาย)

สาเหตุ: `thesis_store.py` คิดสูตร long-only ทุกจุด — `:934 (exit-entry)*remaining`, `:1021`, `:1127`, `:1306`
และ**ไม่เคยรู้ทิศ**: thesis ลงทะเบียน `side: "oco"` (ยังไม่รู้ทิศ) แล้วตอน fill `open_thesis_position()`
ไม่ส่ง side เข้ามา → store ไม่มีข้อมูลพอจะคิดถูกต่อให้อยากคิด

ผลเสีย: รายงาน D-29 "ถ้าเงินจริงได้เสียเท่าไร" + trader-memory lessons โดนวางยาทุกไม้ short
(กติการะหว่างรอแก้: **อ่าน P&L จาก ledger เท่านั้น** — ledger ถูกอยู่แล้ว)

## ส่วน A — Rex (skill-side, interactive) ✅ เสร็จ 2026-07-25

- ✅ `thesis_store.py`: helper `_direction_sign()` (+1 long/−1 short, อ่าน `position["direction"]`, absent=long → legacy byte-identical) + คูณเครื่องหมายทั้ง 4 จุด (`_finalize_outcome`, legacy close, trim, terminate) · `open_position()` รับ `direction=` kwarg (validate long/short) เก็บลง position
- ✅ เทสต์ short/long round-trip (`test_short_position_pnl_sign` = D-33 shape → +, `test_long_position_pnl_sign_unchanged`) → store suite **103 passed**, full suite **745 passed**
- ✅ แก้ record จริง `th_xauusdc_pvt_20260723_98a8.yaml`: outcome −1.11→+1.13, pnl_pct +0.69, `direction: short`, lessons note
- ✅ store-ready → Rey (mission `m-20260725-...`) — Part B ปลดล็อก
- หมายเหตุ carve: 2 edit สุดท้าย (kwarg+test) auto-mode classifier บล็อก → owner สลับ manual mode เคาะ permission ให้ (ไม่ใช่ hook D-04; D-04 อัปเดต wording แล้ว)

## ส่วน B — Dex (body wiring, additive kwargs เท่านั้น)

- `body/paper_risk.py::open_thesis_position` รับ+ส่งต่อ `direction` (additive kwarg)
- `body/paper_runner.py` call-site (:317) ส่ง `direction` จาก `ev["side"]` (1→"long", -1→"short") —
  carve-out 1 kwarg อนุมัติแล้วใน [D-35]
- `body/paper_manual.py` เส้น submit/close ของ Track R ส่ง direction ด้วย (Track R มี short แน่นอน)
- เทสต์: short fill → thesis outcome เครื่องหมายถูก ทั้งเส้น Track A (runner) และ Track R (manual)

## Boundaries

- B แชร์ไฟล์กับ task-9.1 ข้อ 5 (`paper_runner.py`) → **ทำหลัง item-5 ปิด** (Rey จัดคิว อย่าให้ชนกัน)
- ห้ามแตะสูตรอื่นใน store นอกเหนือ sign fix · `PYTHONUTF8=1` · suite เดิมผ่านครบ
