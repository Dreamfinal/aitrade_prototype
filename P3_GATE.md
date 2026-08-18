# P3_GATE.md — Deep-dive + TA Advisor เต็มรูป: สัญญากลาง (frozen by Rex, 2026-06-22)

> Gate ของ Design.md §6 Phase 3: **"3-agent CoT (Data→Concept→Thesis) กิน news cache + TA → thesis ไทย"** + **"TA Advisor เต็มรูป: situation classifier 6 สภาพ + technique ranker + candlestick/chart pattern"**
> ไฟล์นี้ = สัญญาที่ Dex implement และ Veda เขียน test ยึดร่วมกัน. **canonical design ยังเป็น Design.md** — ไฟล์นี้แค่ freeze รายละเอียด P3 ให้ลงมือได้.
> เคาะโดยคุณ Top (2026-06-22): **sequential ไม่ใช้ AutoGen · ทำ 2 ก้อนขนาน · output = การ์ดขยายได้บน dashboard.**

---

## 0. 3 การตัดสินใจหลัก (owner-locked — ห้าม drift)

1. **deep-dive = sequential 3 single-call (reuse `analysis/llm.py`) — ไม่ใช้ AutoGen/FinRobot, ไม่เพิ่ม dep.** เหตุผล: gate Design §185 + ความเสี่ยง #6 (local model มักพัง multi-agent loop), บทเรียน P1 (single-call เลี่ยงปัญหานี้).
2. **ก้อน A (deep-dive) + ก้อน B (TA-full) ทำขนาน** — คนละโมดูล. A ใช้ **mock TA contract** ก่อน แล้ว wire จริงตอนปิด.
3. **output = การ์ดขยายได้** บน dashboard: ปุ่ม "วิเคราะห์เชิงลึก" → กาง 3 section (Data/Concept/Thesis) ไทย + trace กลับ news+TA + disclaimer. cache → render LLM-free (รักษา SV-1).

---

## 1. ก้อน B — TA Advisor เต็มรูป (pure compute, ไม่มี LLM = data spine)

> หลักทีม: **data spine สดก่อน feature**. ทุกอย่างใน B = deterministic, golden fixture, cross-check 2 engine. ตัวเลขจากสูตร LLM แต่งไม่ได้.

### 1.1 indicators เพิ่ม (ทั้ง 2 engine — คง A/B cross-check)
- **Stochastic (%K/%D)** + **OBV** ใส่ทั้ง `analysis/indicators.py` (plain pandas, primary) และ `analysis/indicators_ta.py` (pandas-ta-classic, oracle).
- lock ด้วย cross-check (มิเรอร์ CC-1..8 §13): 2 engine ลู่เข้าหากันใน tolerance เดิม.

### 1.2 candlestick patterns — **reuse pandas-ta-classic (dep มีอยู่แล้ว, ponytail)**
- Engulfing / Hammer / Doji / Star. pandas-ta-classic มี candlestick pattern 62 แบบในตัว → **เรียกใช้ ไม่ hand-roll** (Mona `[[ta-technical-analysis]]` ยืนยัน).
- output: flag ต่อแท่งล่าสุด `{pattern: bool}` + ชื่อไทย.

### 1.3 chart patterns — เขียนเอง (pure function)
- Support/Resistance (swing high/low), breakout (close ทะลุ S/R), double top/bottom.
- ไม่ over-engineer: heuristic ตรงไปตรงมา + golden fixture. `# ponytail:` ระบุเพดาน heuristic + upgrade path.

### 1.4 situation classifier — 6 สภาพ
จาก indicator ปัจจุบัน จำแนกเป็น 1 ใน 6 (เสนอ — Rey/Dex ปรับชื่อได้ ขอให้ครบ 6 + ตัดสินจาก rule ชัด เทสได้):
1. **trending-up** (ADX≥25 + +DI>−DI) · 2. **trending-down** (ADX≥25 + −DI>+DI) · 3. **ranging** (ADX<20) · 4. **breakout** (close ทะลุ S/R + volume/ATR ขยาย) · 5. **overbought** (RSI>70 / Stoch>80) · 6. **oversold** (RSI<30 / Stoch<20).
- pure: input = indicator dict → output = `{situation: str, why: str}`. golden fixture ต่อสภาพ.

### 1.5 technique ranker — ตาราง situation→technique (1-5-x)
- **author ใหม่ใน P3** (library ไม่มีตารางสำเร็จ — เป็นแหล่งเรียนเฉย ๆ).
- โครง: dict `{situation: [(technique, rank, indicators_used)]}` rank 1=เหมาะสุด. เก็บใน `analysis/ta_advisor.py` (P3 ส่วน classifier+ranker ตาม Design §228).
- output ขยาย analyze result เดิม: `ta_full = {situation, why, techniques:[{name, rank, note}], patterns:{candlestick, chart}}`.
- ⚠️ ความเสี่ยง #2/#3: ทุก technique = "แนะนำ + แถบความเชื่อมั่น" ห้ามการันตี · อย่าจูน threshold จนเป๊ะอดีต.

---

## 2. ก้อน A — deep-dive CoT (sequential, reuse llm.py)

### 2.1 โมดูล `deepdive/` (Design §236) — 3 single-call ต่อกัน
```
deepdive/
  chain.py     # orchestrator: data() → concept() → thesis() ต่อกัน, แต่ละขั้น JSON validate+retry
  prompts.py   # 3 prompt template (ไทย) — ตัวเลข/ข้อเท็จจริงส่งเข้า ห้ามให้ LLM แต่ง
```
1. **`data(coin, *, news, ta_full, indicators, llm, model)`** → สรุปข้อเท็จจริง (ข่าวกี่ชิ้น, sentiment, TA situation, ตัวเลข key) เป็น JSON. **ตัวเลขส่งเข้า prompt ไม่ให้ LLM คำนวณ/แต่ง.**
2. **`concept(data_out, *, llm, model)`** → จับ driver/narrative หลัก (ข่าว+TA+sentiment ชนกันยังไง) JSON.
3. **`thesis(concept_out, *, llm, model)`** → thesis ไทย: `{stance: bull|bear|neutral, reasoning: str, confidence: str, disclaimer: str}`. scrub คำการันตี (reuse `llm._scrub`).

### 2.2 ความทนทาน (gate mitigation)
- ทุกขั้น: parse JSON → ถ้าพัง **retry 1 ครั้ง** (prompt เน้น "ตอบ JSON เท่านั้น") → ยังพัง = **degrade honest**: chain คืน card state `"unavailable"` ("วิเคราะห์เชิงลึกไม่พร้อม") **ไม่ raise/crash**.
- inject `llm=` stub ใน test (ไม่ยิง net จริง — มิเรอร์ SENT pattern).

### 2.3 mock TA contract (เพราะขนานกับ B)
- A เขียนต่อ contract `ta_full` (ดู §1.5) ด้วย fixture/stub → ไม่รอ B. integration wire จริงตอนปิด (§4).

---

## 3. Cache + render — รักษา SV-1 (honesty invariant)

- **LLM อยู่ฝั่ง job เท่านั้น.** deep-dive รันใน job (เพิ่มเข้า `default_ingest()` หลัง scout+sentiment, หรือ job แยก `/deepdive`) → เขียน cache.
- **reuse `output/cache.py`** + helper `config.DEEPDIVE_CACHE = CACHE_DIR / "deepdive.json"` (ไม่สร้าง cache กลไกใหม่ — ponytail, ตาม P2).
- payload: `{ coin: {stance, reasoning_th, confidence, data_section, concept_section, sources:[url], ta_refs, disclaimer, state} }`.
- `/report` อ่าน cached card **LLM-free** — **SV-1 ขยาย:** AST scan ครอบ `deepdive` render path เพิ่ม (render ห้าม import requests/urllib/llm; `report()` ห้ามเรียก `chain`/`data`/`concept`/`thesis`).
- `read_cached_deepdive(coin)` read-only soft-fail (missing/corrupt/stale → state ที่ render ได้ ไม่ throw) — มิเรอร์ `sentiment.read_cached`.

---

## 4. Dashboard — การ์ดขยายได้ + wire-up (⚠️ serial ปิดท้าย)

- แต่ละการ์ด +ปุ่ม/`<details>` "วิเคราะห์เชิงลึก" → กาง 3 section (Data/Concept/Thesis) ไทย + trace กลับ news url + TA situation/techniques ที่ใช้ + disclaimer.
- **vanilla JS/HTML `<details>` (native, ไม่มี dep)** — ponytail: `<details>`/`<summary>` ขยายได้เองไม่ต้อง JS.
- interactivity + cache-render test (แบบ DB-9): assert การ์ดมี toggle, 3 section render จาก cache, ไม่มี LLM call.

### ⚠️ ไฟล์ที่ A+B ชนกัน → wire-up = 1 task serial ปิดท้าย (Dex มิชชันเดียว)
`dashboard.py` · `server.py` · `config.py` ทั้ง A และ B แตะ → **อย่าให้ 2 worker แก้พร้อมกัน** ([[monorepo-git-commit-race]] / [[art-waits-for-stable-layout]]).
- **ลำดับ:** A สร้าง `deepdive/`+test · B สร้าง `analysis` TA+test → **ขนาน** (คนละไฟล์) → จบแล้ว **wire-up เดียว** (config helpers + dashboard sections + server job) = Dex serial.

---

## 5. Gate (Design §185) — go/no-go ตอน live-verify (Rex eyes-on)

- รัน job จริง (Ollama net) → ถ้า sequential CoT + retry **ล้มบ่อย** (JSON พังเกินรับได้ / thesis เพี้ยน) →
  fallback: **ยุบเหลือ 2 ขั้น** (Data+Thesis) หรือ **single-call thesis** ตรง ๆ. ไม่แตะ AutoGen.
- eyes-on = Rex/owner (net+Ollama+จอ) — ไม่ใช่งาน headless worker.

---

## 6. Testing — TDD ทั้งหมด (ยึดมาตรฐาน suite เดิม, 0 skip)

| ก้อน | test ใหม่ (เสนอ prefix) | ครอบ |
|---|---|---|
| B indicators | TA2-* / CC ขยาย | Stochastic/OBV golden + cross-check 2 engine |
| B patterns | PAT-* | candlestick (reuse lib) + chart pattern golden fixture |
| B classifier+ranker | SIT-* | 6 สภาพ rule + ตาราง technique map (lock ตาราง) |
| A deep-dive | DD-* | inject llm stub · JSON validate · retry-on-bad-json · degrade-on-fail · scrub honest · ตัวเลขส่งเข้าไม่ให้แต่ง |
| A render | SV-1 ขยาย / DD-DB-* | AST scan deepdive render LLM-free · cache soft-fail · การ์ดขยาย render จาก cache |

- **ไม่เพิ่ม dep ใหม่** (reuse llm.py/urllib + pandas-ta-classic + cache.py เดิม). dep ใหม่ = escalate owner.
- ทุก output มี disclaimer + แถบความเชื่อมั่น (ความเสี่ยง #2/#8). ห้ามการันตี.

---

## 7. ownership / handoff

Design.md + P3_GATE.md = input → **Rey แตกงาน** (A ขนาน B, wire-up serial) → Dex implement + Veda test → Rex live-verify (gate §5) → ปิด P3.
