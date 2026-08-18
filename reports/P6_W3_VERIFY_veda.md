# P6 W3 — Adversarial Verify (Veda)

> mission: `m-20260624-rey-veda-p6w3` · ต่อจาก `P6_W1W2_VERIFY_veda.md`
> scope: read-only review (ไม่แก้โค้ด/ไม่ commit). ไม่ยิง net จริง/ไม่ใช้ key จริง.

## VERDICT: ✅ PASS-with-nits — เดินหน้า W4 ได้

W3 (config two-tier + fail-closed + min-stop/kill-switch/daily-count guard + M1 scan) **แข็งจริง ไม่ใช่เขียวลวง** — fail-closed เป็น load-bearing (boom ที่ import จริง), inequality ถูกทิศ (loosen โดนจับ/tighten ผ่าน), min-stop floor ใช้ default จริง, rollover เทียบ `.date()` ไม่ใช่ naive ts, M1 ดักภัยที่สมจริง (method ตั้งชื่อหลบ + f-string + prefix-literal concat) ได้. **ไม่มี write/persist/order path แอบใน W3** — defer writer ไป W4 ทิ้ง W3 ไว้ coherent. ไม่มี finding ระดับ blocker.

มี **major** 2 ข้อที่ขอให้ Rey พับเข้า **W4-entry checklist** (gate กำหนด M1 = structural backstop ก่อน live) + nit อีก 4 ข้อ. ทั้งหมดเป็นการ "เสริมเกราะก่อนแตะเงินจริง" ไม่ใช่ของพังตอนนี้.

**Suite ที่รันเอง (จาก `Project/AITrade/`):** `python -m pytest tests/ -q` → **368 passed, 0 skipped, 73.4s, 0 regression** ✅ (ตรงรายงาน Dex: 336 baseline + 32 ใหม่).

---

## หลักฐานต่อข้อโจมตี (10 จุดของ Rey)

| # | จุด | ผล | หมายเหตุ |
|---|---|---|---|
| 1 | M1 scan load-bearing | ⚠️ ดักจริงแต่มีรู | ดักภัยสมจริง; รู string-split → **F1 (major)** |
| 2 | fail-closed ตอน import | ✅ | raise `ValueError` จริง, ทิศถูก, `==ceiling` ผ่าน (ตั้งใจ) |
| 3 | two-tier เข้มได้อย่างเดียว | ✅ | tighten ผ่าน + loosen reject (สองด้าน ไม่ด้านเดียว) |
| 4 | min-stop fail-safe default | ✅ | omit → floor 0.005, distance<floor → None, boundary== ผ่าน |
| 5 | kill-switch reader fail-safe | ⚠️ | env knob เชื่อถือได้; file-read bias ผิดทาง → **F3 (nit)** |
| 6 | daily-count ≤3 + optional key | ✅/⚠️ | boundary ถูก (==3 block, ==2 ผ่าน); malformed → TypeError → **F4 (nit)** |
| 7 | state rollover (Bangkok UTC+7) | ✅ | `.date()` compare, stale→reset/same-day→keep/missing→fresh ครบ |
| 8 | purity + INV-11 net-boom | ⚠️ | net-boom active จริง; แต่ `sizing` import config → **F2 (major)** |
| 9 | defer writer → coherent? | ✅ | ไม่มี write/+1/persist ใน source (grep ยืนยัน); guard เห็น 0 เพราะ W3 ไม่มี order จริง = by-design |
| 10 | vacuous config test? | ✅ | assert literal จาก gate (ไม่ใช่ tautology), N1 cross-module pin, N3/N5 ครบ |

---

## Findings

### F1 — M1 scan: path ที่ split prefix `/api/v3/` หลุดทั้ง 2 scan **[major — พับเข้า W4-entry]**
`tests/test_autotrade_invariants.py:74,82` — M1 มี 2 ด่าน: (ก) substring-scan source text หา `place-bid/place-ask/cancel-order/create-order//v3/market/place`, (ข) AST literal-scan ใน `client.py` บังคับทุก literal ที่มี `/api/v3/` ⊆ {3 read paths}.

**probe (ยืนยันแล้ว):**
- `self._post("/api/v3/market/" + "place"+"bid", …)` → ด่าน (ข) **จับได้** (literal `/api/v3/market/` หลุด allowlist) ✅
- `self._post(f"/api/v3/market/{verb}", …)` → ด่าน (ข) **จับได้** (prefix Constant ใน f-string โดน `ast.walk`) ✅
- `PREFIX = "/"+"api"+"/v"+"3/market/"; self._post(PREFIX+"pl"+"ace"+"-b"+"id", …)` → **หลุดทั้งสองด่าน** (ไม่มี literal ใดมี `/api/v3/`, ไม่มี substring ตรง) ❌

**ประเมิน:** ภัยตามเจตนา gate (เมธอด **ตั้งชื่อหลบ** behind generic `_post` ด้วย path ปกติ) = ดักได้จริง. ที่หลุดคือคน **จงใจ split prefix** เพื่อเลี่ยง scan โดยเฉพาะ (adversarial-insider) — เกิน threat model ที่ scan ประกาศ. ใน W3 ยัง **ไม่ใช่รูจริง** เพราะไม่มี execution path + `_post` มีผู้เรียกแค่ 3 read method.
**ข้อเสนอ (ไม่ลงมือ):** ก่อน W4 go เพิ่มด่านที่ตัด string-trick ทิ้งทั้งคลาส — assert "เซ็ตเมธอดที่เรียก `_post` = {get_wallet, get_balances, get_open_orders} เป๊ะ" (AST: หา `self._post` call sites) หรือ assert จำนวน public method ของ `Client`. แบบนี้ปิดได้ทุก path ไม่ว่าประกอบ string ยังไง — แข็งกว่าไล่ literal/substring.

### F2 — `sizing.py` import `config`; purity test ไม่ ban `config` **[major — เสริม test]**
`autotrade/sizing.py:10` `from config import DISCLAIMER`. คำถาม Rey #8 ระบุชัด "sizing ต้อง **ไม่ import** config" — ปัจจุบัน import จริง (สำหรับ DISCLAIMER ซึ่งเป็น string คงที่ ไม่ใช่ limit). **limit ทุกตัวยัง inject เข้ามาจริง** (param `risk_pct`/`min_stop_pct`/...) — invariant ความปลอดภัยหลัก (LLM/limit ไม่ถูกอ่านเอง) **ยังถือ**.
**แต่** `test_inv11_pure_modules_have_no_net_imports` + `test_guard_is_pure_no_net_llm` ban แค่ `requests/urllib/socket/llm` — **ไม่ ban `config`**. ผล: ถ้าวันหน้ามีคนเปลี่ยน sizing ไปอ่าน `from config import MIN_STOP_PCT` ตรง ๆ (แทน inject) → **test ปัจจุบันจับไม่ได้**. คือเกราะ "limits injected" ที่ Rey ขอให้ยืนยัน **ยังไม่ถูกกั้นด้วย test**.
**ข้อเสนอ:** (ก) ย้าย/inject `DISCLAIMER` ให้ sizing ไม่ต้องแตะ config แล้วเพิ่ม `config` เข้า banned-set; หรือ (ข) ถ้ายอมรับ DISCLAIMER coupling — เพิ่ม assert เฉพาะ: ห้าม import "ชื่อ limit" (`RISK_PCT/MIN_STOP_PCT/MAX_*/DAILY_*/ALLOW_LIST`) จาก config ใน sizing/guards. ปิด regression ทาง gate-intent.

### F3 — kill-switch file-read bias ไปทาง "ไม่ halt" (ผิดทิศ fail-safe) **[nit — W4]**
`autotrade/state.py:36-43` — `kill_switch_active` เช็ค env ก่อน (เชื่อถือได้) แล้ว fallback `flag_path.exists()`. ถ้า sentinel file ที่ควรมี อ่าน/stat ไม่ได้ (permission/IO) → `Path.exists()` คืน `False` (หรือ raise) → ตีความ "ไม่ถูก kill" → **ปล่อยเทรด** (ทิศอันตราย). หลัก fail-safe: read fail ของ safety-control ควร bias ไป "halted".
**บรรเทา:** มี env knob (`AUTOTRADE_KILL=1`) เช็คก่อนและเชื่อถือได้เสมอ → owner halt ได้แน่นอน. file เป็นแค่ช่องสะดวก. ใน W3 ไม่มี execution → ยังไม่กระทบ.
**ข้อเสนอ (W4):** ถ้า `flag_path` ถูกระบุแต่ stat ผิดพลาด → ตีเป็น active (block) ไม่ใช่ inactive.

### F4 — `guards.check` raise `TypeError` เมื่อ state key malformed **[nit]**
`autotrade/guards.py:32,37` — probe: `trades_today="5"`/`None` หรือ `spent_today="5"`/`None` → **`TypeError`** (ไม่ใช่เงียบปล่อยผ่าน — ทิศถูก: loud ดีกว่า false-safe). แต่ raw exception ไม่ graceful: ถ้า W4 caller ไม่ wrap `try/except → block` อาจกลายเป็น crash ที่ตีความพลาด. `kill_switch` truthy-string เช่น `"false"`/`"no"` → block (over-block = ปลอดภัย); falsy (`0`/`""`/`None`) → ไม่ block (ถูก เพราะ state.py คืน bool จริง).
**ข้อเสนอ (W4):** guard coerce/`int()` state ที่ฉีดเข้า หรือ caller บังคับ "exception ระหว่าง check = block". ใน W3 state มาจาก `load_daily` (คุม type) → ยังไม่เป็นปัญหา.

### F5 — corrupt daily.json ของ "วันนี้" reset headroom เป็น 0 **[nit — W4]**
`autotrade/state.py:23-33` — `load_daily` จับ `(FileNotFoundError, ValueError, OSError)` แล้ว fallback `{spent:0, trades:0}`. ถูกสำหรับ rollover (วันเก่า/ไฟล์หาย). แต่ถ้าไฟล์ **ของวันนี้** corrupt → reset เป็น 0 = ลืม spend/count วันนี้ → พอ W4 มี writer อาจเทรดเกิน daily cap ได้. W3 ไม่มี writer → ไฟล์ไม่เคยถูกเขียน → ยังไม่เกิดจริง.
**ข้อเสนอ (W4):** แยก "วันเก่า/ไม่มีไฟล์" (reset ปลอดภัย) ออกจาก "ไฟล์วันนี้ corrupt" (bias ไป block / re-derive จาก fill log) ก่อนมี writer.

### F6 — stale pyc `autotrade/__pycache__/_m1_probe.cpython-311.pyc` **[nit — cleanup]**
เหลือจาก probe ชั่วคราวของ Dex (พิสูจน์ M1 ดัก evasive method) — ไม่มี `.py` source แล้ว, ไม่อยู่ใน git. ไม่กระทบ test/พฤติกรรม. → ฝาก Newwie sweep.

---

## สรุปให้ Rey
- **เดินหน้า W4 ได้** — W3 coherent, fail-closed/two-tier/min-stop/rollover/M1 ทำงานจริงและถูกทิศ, ไม่มี execution/write path แอบ, 368 green ที่รันเอง.
- **ก่อนเปิด W4 gate** ควรเก็บ **F1 (M1 ปิด string-trick ด้วย call-site assert)** + **F2 (purity test ban config-limit import)** — ทั้งคู่เป็นเกราะ structural ที่ gate ตั้งใจให้แข็งก่อนแตะเงินจริง. F3/F4/F5 เก็บระหว่าง W4 (พึ่ง writer/caller ที่ยังไม่เกิด), F6 ฝาก Newwie.
- Rey ตัดสินว่าจะตีกลับ Dex รอบนี้ หรือพับ F1/F2 เข้า W4-entry checklist — ทั้งสองทางไม่บล็อกการปิด W3.

— Veda
