# task-9.1 — Track R infra fixes (จากรีวิว Rex 2026-07-23, owner เคาะแล้ว)

> เจ้าของ: **Dex** (dispatch โดย Rey) · ต่อยอด task-9 — infra เดิมใช้ได้ แต่มีช่องโหว่บิดผลการทดลอง
> อ่าน task-9.md ก่อน (why ของ track + boundaries เดิมใช้ทั้งหมด)

## ทำไมงานนี้เกิด

รีวิวโค้ด `body/paper_manual.py` พบว่า exit detection เป็นแบบ point-in-time (เทียบ SL/TP กับ tick
ปัจจุบันตอนรัน `status` เท่านั้น) แต่ Rex เช็คตลาด ~1 ครั้ง/วัน → ราคาแตะ SL ระหว่างวันแล้วเด้งกลับ
= ระบบมองไม่เห็น ไม้แพ้ถูกซ่อนอย่างเป็นระบบ (เอียงเข้าข้าง Rex) → daily-stop/DD 15%/รายงาน
"ถ้าเงินจริงได้-เสียกี่บาท" เชื่อไม่ได้ทั้งหมด. Owner เคาะ 2026-07-23: ยอมให้เลข Track R ดูแย่ลง
เพื่อความถูกต้องของการทดลอง (ตรงปรัชญา D-24: ระบบจับ edge ปลอมคือของมีค่าจริง)

## งาน (เรียงตามลำดับ — ข้อ 0 บล็อกทุกอย่าง ทำก่อน)

### 0. 🔴 `paper_manual` ไม่เคยต่อ MT5 — CLI ใช้งานจริงไม่ได้เลย (พบ 2026-07-23)

`paper_manual.main()` สร้าง `PaperBroker(MT5Broker())` ตรง ๆ แต่ **`MT5Broker` ไม่เรียก
`mt5.initialize()`** — ต่างจาก Track A ที่ได้ `provider` (MT5Provider) ซึ่งเรียก `ensure_connected()`
ให้ทุกครั้ง. ผลคือ `plan`/`submit`/`status` คืน "no live tick" **แม้ MT5 เปิดและ login อยู่**

A/B test ยืนยันแล้ว (Rex, MT5 ต่อ Exness-MT5Real20 อยู่):

```
python -m body.paper_manual plan            -> {"error": "no live tick"}
ensure_connected(); cmd_plan(same broker)   -> {"bid": 4116.652, "ask": 4116.892, spread 0.24}
```

**แก้:** เรียก `data_provider.mt5_provider.ensure_connected()` ใน `main()` ก่อนสร้าง broker
(ไม่ใช่ใน `MT5Broker` — จะดึง MetaTrader5 เข้า import path ของเทสต์ที่ตั้งใจ inject mt5 ปลอม)
+ ถ้า connect ล้ม ให้ error ชัดว่า "MT5 terminal ไม่ได้เปิด/login" ไม่ใช่ "no live tick" ที่ชวนเข้าใจผิด
ว่าเป็นปัญหา symbol · เทสต์: `main()` เรียก ensure_connected (mock) ก่อนแตะ broker

## งานที่เหลือ (ข้อ 1 ใหญ่สุด ที่เหลือเล็ก)

### 1. Bar-replay exit ใน `check_status` (แก้ finding #1 + #3)

- ดึงแท่ง **M1** จาก provider เดิม (path เดียวกับ `paper_runner._new_bars`) ตั้งแต่ `open_time`
  ของแต่ละ position (หรือ last-check ที่เก็บใน state) จนถึงปัจจุบัน
- ตรวจ breach จาก **high/low ของแท่ง** ไม่ใช่ tick ปัจจุบัน:
  - long: `low <= sl` = stop_hit · `high >= tp` = target_hit
  - short: `high >= sl` = stop_hit · `low <= tp` = target_hit
  - **โดนทั้งคู่ในแท่งเดียว = นับ SL ก่อน** (conservative, มาตรฐานเดียวกับ backtest engine)
- **ปิดที่ระดับ SL/TP** (ไม่ใช่ราคาปัจจุบัน) + **`ts` = เวลาแท่งที่ breach** (ไม่ใช่ now_iso) —
  daily-stop ต้องนับลงวันที่แพ้จริง
- ⚠️ spike แรก: verify ว่า M1 history ของ Exness ย้อนได้ยาวพอครอบ gap ระหว่างเช็ค (>24h);
  ถ้า M1 ไม่พอ fallback M5 แล้ว log ไว้ใน result
- spread ตอน exit: ราคา level คือ trigger; exit จริง long ออกที่ bid → ใช้ level ตรง ๆ พอ
  (spread เข้าไปอยู่ใน entry ฝั่ง ask แล้ว — คงพฤติกรรม R-math เดิมของโมดูล)

### 2. คำสั่ง `close` (แก้ finding #2)

- `python -m body.paper_manual close --thesis-id <id> --reason thesis_invalidated|manual`
- ออกที่ tick ปัจจุบัน (bid สำหรับ long / ask สำหรับ short) — reuse บล็อก exit ใน
  `check_status` (แยก helper อย่า copy)
- ลง ledger + ปิด thesis ด้วย exit_reason ตามที่ส่งมา · ไม่มี position id นั้น = error ชัด ๆ
- **ก่อน close ต้อง bar-replay ข้อ 1 ก่อน** — ถ้าราคาชน SL ไปแล้วเมื่อวาน ไม้นั้นต้องปิดเป็น
  stop_hit ณ เวลานั้น ไม่ใช่ manual close วันนี้

### 3. `model_spread_usd` ใส่ค่า model จริง (แก้ finding #5)

- `paper_manual.py:204` เดิมใส่ `model_spread_usd=observed` = field เสียความหมาย
  (model==observed เสมอ) → เปลี่ยนเป็นค่า model D-18 — ใช้ constant `SPREAD_MODEL_USD`
  ที่มีอยู่แล้วใน `body/kill_criteria.py` (import อย่า hardcode ซ้ำ)

### 4. `status` เพิ่ม 2 field (แก้ finding #4 + #6)

- `postmortem_overdue`: thesis ที่ปิดเกิน 24 ชม. แต่ journal file (path จาก
  `state.open_positions[].thesis_file` / thesis store) **mtime เก่ากว่าเวลาปิด** → list
  (thesis_id, exit_date, journal path) — เทียบ mtime พอ **ห้าม parse เนื้อหา** (ponytail)
- `feed_errors`: symbol ที่ `tick()` คืน None ระหว่างเช็ค → list ชื่อ symbol แทนการข้ามเงียบ

### 5. 🟠 exit ที่ "partial แล้ว trail ออก" ถูกบันทึกเป็น `reason: "sl"` — อ่านแล้วนึกว่าขาดทุน (พบ 2026-07-23 จากไม้จริง)

ไม้จริงใบแรกของ Track A (07-23 SHORT @4111.806) ปิด **+0.97R (+$1.13)** แต่ ledger เขียนว่า:

```json
{"event":"exit","exit_price":4084.051,"realized_R":0.97168,"reason":"sl"}
```

เรื่องจริงคือ ราคาถึง TP → ปิดครึ่งไม้ที่ +1R (partial) → SL ขยับเป็น breakeven → trail ตาม swing →
ครึ่งหลังโดน **trailing stop** เก็บ. `_manage()` ใน `backtest/fable/engine.py` ใช้ `"sl"` เป็นชื่อเดียว
ทั้ง stop จริงและ trailing stop หลัง breakeven — และ **`body/paper_engine.py` ไม่ปล่อย event ตอน partial เลย**
(realized_R ของขาแรกไปโผล่รวมในก้อน exit เดียว) → ledger ไม่มีร่องรอยว่าเคยแตะ TP

ผลเสีย: อ่าน ledger/log ตรง ๆ แล้วสรุปผิดว่าไม้แพ้ — และรายงาน "ถ้าเป็นเงินจริงได้เสียเท่าไร"
ตอนจบอาทิตย์แยก stop จริง vs trail ไม่ออก (กระทบ kill-criteria D-27 ข้อ streak ด้วย: streak
ต้องนับไม้แพ้จริง ไม่ใช่ไม้กำไรที่ชื่อ reason ว่า sl)

**แก้ (เอาแบบเล็กสุดที่ปิดปัญหา — ห้ามแตะ `_manage`/backtest engine ซึ่ง task-10 ใช้ร่วม):**

- `body/paper_engine.py::_exit_event()` เพิ่ม field **`"partialed": pos.partialed`** (มี attribute อยู่แล้ว)
- `body/paper_runner.py` บรรทัดที่ `broker.record(... "exit" ...)` ส่ง `partialed=ev["partialed"]` ลง ledger ต่อ
- **ห้าม rename `reason`** — `paper_runner.py:326` และ `close_thesis(engine_exit_reason=...)` กินค่านี้อยู่
  → `reason:"sl" + partialed:true + realized_R:+0.97` = อ่านออกทันทีโดยไม่แตะ logic ใคร
- *(ponytail: อัปเกรดเป็นแถว `partial` แยกใน ledger ถ้าวันหลังต้องการบัญชีราย leg — ยังไม่ต้องตอนนี้)*

## เทสต์ที่ต้องมี (เพิ่มใน `tests/body/test_paper_manual.py`)

1. **touch-and-bounce**: bar history มีแท่ง low ทะลุ SL แล้วราคากลับมากลางกรอบ → `status`
   ต้องปิดเป็น stop_hit ที่ระดับ SL, ts = เวลาแท่งนั้น (นี่คือกลับด้านสมมติฐานของเทสต์
   `test_status_leaves_position_open_when_neither_level_hit` เดิม — เทสต์เดิมต้องอัปเดตให้
   feed bar history ที่ไม่ breach จริง ๆ)
2. แท่งเดียวโดนทั้ง SL+TP → นับ stop_hit
3. daily-stop นับลงวันของแท่งที่ breach ไม่ใช่วันที่รัน status
4. `close --reason thesis_invalidated` ลง ledger + thesis ถูกปิดด้วย reason นั้น
5. close ทับไม้ที่ bar-replay เจอว่า stop ไปแล้ว → ได้ stop_hit ไม่ใช่ manual
6. `postmortem_overdue` โผล่เมื่อ journal mtime < exit date เกิน 24 ชม.
7. `feed_errors` โผล่เมื่อ tick คืน None
8. **(ข้อ 5, ลงที่ `tests/body/test_paper_engine.py`)** ไม้ที่แตะ TP แล้วโดน trail ออก → exit event
   มี `partialed: True` และ `realized_R > 0` · ไม้ที่โดน stop ตรง ๆ ไม่เคยแตะ TP → `partialed: False`
   และ `realized_R < 0` (เทสต์นี้กันการสรุปผิดว่า `reason=="sl"` แปลว่าแพ้)

รันทั้ง suite เดิมต้องผ่านครบ (617+) — `PYTHONUTF8=1` เสมอ

## Boundaries (เหมือน task-9 ทุกข้อ + เน้น)

- **ห้ามแตะ `body/paper_{engine,strategy,broker,risk,runner}.py` เชิงพฤติกรรม** — Track A
  รันอยู่ทุก 15 นาที (scheduler) · เพิ่ม parameter/entry-point ได้ ห้ามแก้ logic เดิม
  - 🔓 **ยกเว้นเดียว = ข้อ 5** (Rex อนุมัติ 07-24): แตะได้ **2 จุดเท่านั้น** คือ `_exit_event()` ใน
    `paper_engine.py` (เพิ่ม 1 key) + บรรทัด `broker.record(..."exit"...)` ใน `paper_runner.py`
    (ส่งต่อ 1 kwarg) — **เป็น logging ล้วน ไม่แตะเงื่อนไขเข้า/ออก/ขนาดไม้** · ถ้าพบว่าต้องแก้เกินนี้
    = **หยุด แจ้ง Rey** อย่าทำต่อ (Track A มีไม้จริงเดินอยู่)
  - 🔴 **ห้ามแตะ `backtest/fable/engine.py`** เด็ดขาด — task-10 ใช้ไฟล์เดียวกันขนานอยู่
- งานทั้งหมดอยู่ `body/paper_manual.py` + `tests/body/test_paper_manual.py` (+ import
  constant จาก `kill_criteria.py` — ไม่แก้ไฟล์นั้น) + carve-out ข้อ 5 ข้างบน
  (+ `tests/body/test_paper_engine.py`)
- ห้ามแตะ `.claude/skills/` (D-04) · ไม่มีทางยิง order จริง (D-03)
- `state/paper_rex/` มีของจริงอยู่แล้ว (journal 07-22) — อย่าลบ/เขียนทับ
