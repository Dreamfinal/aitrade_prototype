# task-11 — Real-money safety net (จากรีวิว Rex+owner 2026-07-24, ก่อน F4)

> เจ้าของ: **Dex** (dispatch โดย Rey) · Veda QA ปิดท้าย (read-only)
> ที่มา: owner ถาม "EA แก้ปัญหาเน็ตหลุดตอนถือไม้ได้ไหม" → Rex ไล่ order path จริงทั้งเส้น
> ผลรีวิว: SL ฝั่ง server **มีอยู่แล้ว** (`broker.market_request` ส่ง sl/tp ไปกับ order + `execution._reconcile`
> เช็คจาก `positions_get`) แต่พบ 3 ช่อง + งานเก็บข้อมูล 1 ชิ้น. อ้าง [D-36].

## 1. 🔴 `reconciled=False` ต้องมี action ไม่ใช่แค่ log (F4 gate — เงินจริงห้ามเปิดจนข้อนี้เสร็จ)

ปัจจุบัน: ไม้เข้าแต่ SL/TP ไม่ติด → `ExecResult.reconciled=False` → `run_once.py:89` เขียน log แล้ว**จบ**
= ไม้เปลือยเดินต่อเงียบ ๆ (เพดานขาดทุนหาย) จนกว่าคนเปิด log ดู

**แก้ใน `body/execution.py::place()`** — หลัง confirm loop ถ้า filled แต่ sl/tp ไม่ติด:
1. ลองติด SL/TP ซ้ำผ่าน `broker.modify_sl` (TRADE_ACTION_SLTP มีอยู่แล้ว broker.py:72) — retry ≤3 backoff
2. ยังเปลือย → **ปิดไม้ทันที** (ต้องเพิ่ม method ปิด position ใน MT5Broker — DEAL ฝั่งตรงข้าม ระบุ position ticket)
   + เขียน flag file แบบเดียวกับ pipe-break (`_raise_pipe_break_flag` pattern) + ERROR log
3. `ExecResult` สะท้อนผลจริง (เช่น status ใหม่ `"protected"` = ปิดทิ้งเพราะติด SL ไม่ได้ — อย่า reuse "rejected")

เทสต์: mock broker ที่ (a) SLTP สำเร็จรอบ 2 (b) SLTP ล้มหมด → ต้องเห็นคำสั่งปิด + flag file
หมายเหตุ: `execution.py` **ไม่ถูก import โดย paper_runner** (Track A scheduler ไม่แตะ) — แก้ได้ปลอดภัย แต่คง discipline เทสต์เขียว+เซฟรวดเดียว

## 2. 🟠 `_clamp_stops` ขยาย SL เงียบ ๆ = เสี่ยงเกิน 1% โดยไม่มีใครรู้

`broker.py:7-31` ขยาย SL ออกเมื่อชิดเกิน min-distance (คอมเมนต์เดิมจดไว้เอง "revisit ก่อนเงินจริง")
**แก้:** `_clamp_stops` คืนข้อมูลว่า clamp เกิดไหม + กี่ point → `place()` ใส่ลง ExecResult/log 1 field
(`sl_clamped_points`) — พอเห็นใน log/ledger ก็จบ ไม่ต้องทำ report แยก (ponytail)

## 3. 🟡 Monte Carlo units เพี้ยนใน fable backtest report

`reports/fable_backtest.json` → `mc_p95_dd_pct: 660.1` / `876.5` — เป็น % ไม่ได้ (เกิน 100)
สืบว่า MC คิดหน่วยอะไรจริง (ดูโค้ดใน `backtest/fable/` ส่วน stats/report — **ห้ามแตะ `engine.py`**, task-10 ใช้ร่วม)
→ แก้ label/หน่วยให้ตรงความจริง → regenerate report → **ยืนยัน metrics อื่นทุกตัว identical เดิม**
(เลข kill-criteria D-27 มาจาก maxdd_pct/streak ซึ่งไม่ใช่ MC — ต้องไม่ขยับแม้ทศนิยมเดียว)
ถ้าพบว่าต้องแก้ engine.py → **หยุด แจ้ง Rey**

## 4. 🟢 Spread sampler — เก็บสเปรดทั้งวันให้วิทยายุทธ 2 (task-10 S3 ต้องใช้ cost model นอกหน้าต่าง NY)

D-18 วัดสเปรดเฉพาะ 13:30-14:00Z; วิทยายุทธ 2 อาจเข้าไม้เวลาอื่น → เริ่มเก็บตั้งแต่วันนี้ (ข้อมูลมี lead time)
**ไฟล์ใหม่** `body/spread_sampler.py`: `ensure_connected()` → อ่าน tick XAUUSDc → append
`{ts, bid, ask, spread_usd}` ลง `reports/paper/spread_samples.csv` (1 แถว/ครั้งที่ถูกเรียก)
**ต่อท่อ:** เพิ่ม 1 บรรทัดใน `run_paper_trade.ps1` เรียกต่อจาก paper_runner (ทุก 15 นาที = ~96 จุด/วัน ฟรี)
**ห้ามแตะ `body/paper_runner.py`** — sampler เป็นไฟล์ใหม่ standalone, MT5 ไม่ต่อ = เขียน error ลง csv แถวเดียวแล้วจบ (อย่า crash ท่อ)

## Veda QA (หลังข้อ 1 + task-9.1 ข้อ 5 ลงครบ)

read-only: full suite + adversarial review 2 จุด — (a) bar-replay semantics task-9.1 ข้อ 1/2
(SL-first, ts=เวลาแท่ง, fallback M5) (b) naked-position flow ข้อ 1 (มีทางไหนที่ไม้เปลือยรอดไปได้อีกไหม)

## Boundaries

- แก้ได้: `body/execution.py`, `body/broker.py` (additive), `backtest/fable/` ยกเว้น `engine.py`, ไฟล์ใหม่ตามระบุ, tests
- ห้าม: `body/paper_{engine,strategy,broker,risk,runner}.py` (carve-out item-5 เป็นของ task-9.1 คนละใบ) ·
  `backtest/fable/engine.py` · `.claude/skills/` (D-04) · ยิง order จริง (D-03 — เทสต์ mock เท่านั้น)
- `PYTHONUTF8=1` ทุก subprocess · เทสต์เดิม 729 ต้องผ่านครบ
