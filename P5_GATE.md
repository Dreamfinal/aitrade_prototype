# P5_GATE.md — Signals + Push + Schedule: สัญญากลาง (frozen by Rex, 2026-06-23)

> Gate ของ Design.md §6 Phase 4 ("Signals + Push + Schedule" — STATUS เรียก P5): **"entry/target/SL = actionable signal + sentiment/TA shift → trigger · push + cron ประจำวัน"**
> ไฟล์นี้ = สัญญาที่ Dex implement และ Veda เขียน test ยึดร่วมกัน. **canonical design ยังเป็น Design.md** — ไฟล์นี้แค่ freeze รายละเอียด P5 ให้ลงมือได้.
> เคาะโดยคุณ Top (2026-06-23): **push = เด้งบนเครื่องที่รันอยู่ เอาง่าย ๆ ก่อน · trigger ตั้งค่าได้ว่าจะยิงอะไร หรือ all · scope เต็ม (signal + push + cron).**

---

## 0. 3 การตัดสินใจหลัก (owner-locked — ห้าม drift)

1. **trigger ตั้งค่าได้รายชนิด หรือ "all"** — config flag เปิด/ปิดต่อ trigger; default = all on. ไม่ hard-code ชนิดที่ยิง.
2. **push = desktop notify บนเครื่องที่รัน เอาง่ายก่อน — ไม่เพิ่ม dep ใหม่** (ใช้ PowerShell toast แบบที่ทีม shell อยู่แล้ว ไม่ใช่ plyer/win10toast). Telegram/Discord = ไว้ทีหลังถ้า owner ขอ.
3. **scope เต็ม:** signal logic + push + cron daily — แต่ TDD แกนจริงอยู่ที่ signal logic (pure). push/cron = บาง integration smoke test เดียว.

---

## 1. ก้อน A — signal-trigger logic (pure, LLM-free = data spine = แกน TDD)

> หลักทีม: **data spine สดก่อน feature**. ทั้งหมด = deterministic, golden fixture. **LLM แต่งไม่ได้** — signal อ่านตัวเลขจาก cache analysis ที่มีอยู่ (entry/target/SL/sentiment/situation/confidence) มาเทียบเฉย ๆ. รักษา SV-1 (render/eval LLM-free).

### 1.1 โมดูล `signals/` (ใหม่)
```
signals/
  rules.py     # evaluate(coin, current, prev, config) -> list[Signal]  (pure)
  state.py     # อ่าน/เขียน last-evaluated state ต่อเหรียญ (reuse output/cache.py)
```

### 1.2 pure function — หัวใจที่ต้อง TDD
- `evaluate(coin, current, prev, config) -> list[Signal]` — pure, ไม่มี I/O, ไม่มี LLM, ไม่มี net.
  - `current` = analysis state ปัจจุบันของเหรียญ (จาก cache: price, entry/target/SL, sentiment label, ta situation, confidence)
  - `prev` = state รอบก่อน (จาก `state.py`) — ใช้จับ "shift". `prev=None` (รอบแรก) → ยิงเฉพาะ level-based ไม่ยิง shift-based.
  - `config` = `{triggers: {price_level, sentiment_flip, ta_situation_change, confidence_threshold} (bool), confidence_min: float}` หรือ `triggers="all"`.
- `Signal = {coin, type, message_th, numbers (trace กลับ data — INV-3), confidence, disclaimer}`.

### 1.3 4 trigger types (แต่ละอันเปิด/ปิดได้)
1. **price_level** — ราคาปัจจุบันแตะ/ทะลุ entry หรือ target หรือ SL ที่ analysis คำนวณไว้ → ยิง (level-based, ไม่ต้องมี prev).
2. **sentiment_flip** — sentiment label เปลี่ยนทิศ vs prev (เช่น bull→bear) → ยิง (shift-based).
3. **ta_situation_change** — situation classifier (6 สภาพ จาก P3) เปลี่ยน vs prev → ยิง (shift-based).
4. **confidence_threshold** — confidence ข้าม `confidence_min` (ขึ้นเหนือ หรือ ตกใต้) vs prev → ยิง.
- เปิดหลายชนิด = ยิงได้หลาย Signal ต่อเหรียญต่อรอบ. ปิดหมด = ไม่ยิง.

### 1.4 state diff (reuse cache.py — ponytail)
- `state.py` เก็บ `last_seen` ต่อเหรียญใน `config.SIGNAL_STATE = CACHE_DIR / "signal_state.json"` (ไม่สร้างกลไก cache ใหม่ ตาม P2/P3).
- read soft-fail (missing/corrupt → prev=None ไม่ throw) — มิเรอร์ `sentiment.read_cached`.
- เขียน state หลัง evaluate (current → last_seen) ใน job ฝั่ง orchestration เท่านั้น ไม่ใช่ใน pure rules.

---

## 2. ก้อน B — push notifier (บาง integration, smoke test เดียว)

- `signals/notify.py` → `push(signal)` ยิง desktop toast บนเครื่องที่รัน. **ไม่เพิ่ม dep** — shell PowerShell toast (มิเรอร์ทีม tts.ps1) หรือ balloon; Dex เลือกกลไกที่ไม่ต้อง pip install.
- degrade honest: toast ล้ม (ไม่มี GUI/headless) → log ไม่ raise (ขาด notify ไม่ล้มทั้ง run — มิเรอร์ scrape fragility #7).
- test: monkeypatch ตัวเรียก shell → assert ถูกเรียกด้วย message ที่มี coin+type+disclaimer (ไม่ยิง toast จริงใน test).

---

## 3. ก้อน C — schedule (cron daily, ไม่ใช่ unit code)

- daily pipeline: `/ingest` → `/analyze-all` → `/deepdive` → **evaluate signals → push** (ต่อท้าย ordering เดิมใน STATUS).
- orchestration endpoint/`run_daily()` ร้อย step ตามลำดับ + เขียน signal_state. **smoke test** = wiring (เรียก step ครบลำดับ, signal feed เข้า push) ด้วย stub — ไม่ยิง net/LLM จริง.
- cron = **Windows Task Scheduler** (win32) `schtasks` register script รัน `run_daily` วันละครั้ง — OS จัดการ ไม่ unit-test. เวลา default + on/off = owner เคาะตอน register (ไม่บล็อก TDD).

---

## 4. Testing — TDD (ยึดมาตรฐาน suite เดิม, 0 skip)

| ก้อน | prefix เสนอ | ครอบ |
|---|---|---|
| A rules | SIG-* | 4 trigger ยิง/ไม่ยิงถูกเงื่อนไข · config เปิด/ปิดรายชนิด + "all" · prev=None ไม่ยิง shift · ยิงหลาย type ต่อรอบ · numbers trace กลับ data · disclaimer ทุก Signal |
| A state | SIG-ST-* | read soft-fail (missing/corrupt→None) · round-trip write→read |
| B notify | SIG-PUSH-* | monkeypatch shell · message มี coin+type+disclaimer · toast ล้ม→degrade ไม่ raise |
| C schedule | SIG-RUN-* | run_daily เรียก step ครบลำดับ · signal→push wiring · LLM-free (stub) |

- **ไม่เพิ่ม dep ใหม่** (reuse cache.py + urllib/PowerShell). dep ใหม่ = escalate owner.
- ทุก Signal มี disclaimer "ไม่ใช่คำแนะนำการลงทุน" + แถบความเชื่อมั่น (ความเสี่ยง #2/#8). ห้ามการันตี.
- signal eval **LLM-free** — SV-1 ขยาย: AST scan ครอบ `signals/rules.py`+`state.py` (ห้าม import requests/urllib/llm).

---

## 5. ownership / handoff

Design.md + P5_GATE.md = input → **Rey แตกงาน** (A แกน TDD ก่อน · B+C บาง ต่อท้าย) → Dex implement red-green + Veda test → Rex/owner verify (push เด้งจริง + cron register) → ปิด P5.
