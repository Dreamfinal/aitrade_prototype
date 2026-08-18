# P6 W1+W2 — Adversarial Verify (Veda)

**Mission:** `m-20260624-rey-veda-p6w1w2` · **เป้า:** พิสูจน์ autotrade spine (W1 auth+client, W2 sizing+guards) แข็งจริง ไม่ใช่ test เขียวลวง
**วันที่:** 2026-06-24 · **โหมด:** read-only review (ไม่แก้โค้ด ไม่ commit ไม่ยิง net จริง)

## 🏁 VERDICT: **PASS-with-nits** — เดินหน้า W3 ได้

W1+W2 แข็งตามสัญญา: ไม่มี order path, sizing ไม่มี LLM seam, secret ไม่รั่ว, net-boom load-bearing จริง, guards reject ถูกด่าน + aggregate ครบ. **ไม่มี blocker** สำหรับ W3.
แต่มี **1 MAJOR** ที่เป็น hardening item ต้องเก็บ**ก่อน W4** (ไม่บล็อก W3) + nit อีกชุด.

### ผลรัน suite (รันเอง)
```
python -m pytest tests/ -q   → 336 passed in 72.71s · 0 skip · 0 regression
autotrade 5 ไฟล์ (33 test)   → 33 passed in 0.14s   (เร็ว = pure, ไม่แตะ net จริง)
```
ตรงกับที่ Dex รายงาน (303 baseline + 33 ใหม่). ยืนยัน 33 ใหม่ + 0 regression ✅

---

## 🔴 MAJOR — 1 ข้อ (W4-gate, ไม่บล็อก W3)

### M1. INV-2 test เป็น **name-based** ไม่ใช่ "by structure" จริง — generic `_post` + เมธอดชื่อหลบ = ทะลุ scan ได้
- **ที่:** `tests/test_autotrade_client.py:67-80` + `tests/test_autotrade_invariants.py:26-30` · เทียบ `autotrade/client.py:30` (`_post` generic)
- **อะไร:** scan ห้าม order path ตรวจแค่ **ชื่อเมธอด** ที่มี substring `("place","cancel","buy","sell","create_order")` + AST def names ในเซ็ต `{place_order,cancel_order,buy,sell,create_order}`. แต่ `_post(path, body)` เป็น helper generic รับ path อะไรก็ได้
- **ช่องโหว่:** เมธอดใหม่ที่ชื่อ**ไม่ตรง** substring เช่น `def execute(self): return self._post("/api/v3/market/place-bid", {...})` — `"execute"` ไม่เข้า substring/forbidden set → **ผ่าน scan ทั้งสองตัว** ทั้งที่ POST ไป order endpoint จริง. คำว่า `order`, `trade`, `submit`, `bid`, `ask`, `limit`, `market` ก็หลบได้หมด
- **ทำไมสำคัญ:** docstring เคลม *"no code path can reach a live order — by structure"* และ TDD plan §8:304 เขียน *"INV-2 บังคับด้วยโครงสร้าง"* — แต่ test ที่บังคับจริงเป็น name-substring guard ที่อ่อนกว่าคำเคลม. **โค้ดวันนี้ปลอดภัย** (ไม่มี order method เลย) → ไม่ใช่ defect ของพฤติกรรม W1/W2 และ W3 ก็ไม่เพิ่ม order method → **ไม่บล็อก W3**. แต่ owner lock INV-2 ไว้เป็น safety net ที่ต้องกันประตูตอน W3/W4 — net นี้รั่วต่อ method ที่ตั้งชื่อหลบ
- **เสนอแก้ (ก่อน W4 wire order capability — ทำตอน W3 ได้ยิ่งดี เพราะถูก):** เพิ่ม scan ระดับ **endpoint-path literal** ในซอร์สทุกโมดูล `autotrade/` แทนการดูแค่ชื่อเมธอด — เช่น assert ไม่มี substring `place-bid` / `place-ask` / `cancel-order` / `/v3/market/place` โผล่ในซอร์ส (path คือพื้นผิวอันตรายจริง ดักทะลุ generic `_post` ได้). หรือยืนยันว่า PATH constant ใน `client.py` มีได้เฉพาะ 3 read path

---

## 🟡 NIT — เก็บได้ ไม่กระทบ verdict

### N1. `VERDICT_TRADE` literal ซ้ำ (coupling smell ที่ Rey ชี้) — ตรงวันนี้ แต่ drift เงียบได้
- **ที่:** `autotrade/sizing.py:12` `VERDICT_TRADE = "trade"` (comment "mirrors analysis.ta_advisor.VERDICT_TRADE")
- **ตรวจแล้ว:** `analysis/ta_advisor.py:21` `VERDICT_TRADE = "trade"` — **string ตรงกันวันนี้** ✅ (ไม่ใช่ bug ปัจจุบัน)
- **ความเสี่ยง:** ถ้า ta_advisor เปลี่ยนค่า verdict ทีหลัง → `sizing.build_intent` คืน `None` ทุก trade verdict เงียบ ๆ. **ทิศของ fail = fail-SAFE** (ไม่มีออเดอร์ผิดถูกยิง แค่หยุดเทรด) สอดคล้อง gate "fail-closed" — จึงเป็น nit ไม่ใช่ major
- **เสนอแก้:** `from analysis.ta_advisor import VERDICT_TRADE` (purity scan ยังผ่าน — ชื่อ import คือ `analysis` ไม่โดน ban) **หรือ** ถ้าจงใจ decouple ก็เพิ่ม test 1 บรรทัด pin: `assert sizing.VERDICT_TRADE == ta_advisor.VERDICT_TRADE` กัน drift เงียบ

### N2. P6_GATE.md:51 ขัดกับ DoD จริง — min-stop/kill ติดป้าย [W2] แต่ defer ไป W3
- **ที่:** `P6_GATE.md:51` `guards.py # pure: max-size/daily-cap/allowlist/min-stop/kill check [W2]`
- **เทียบ:** DoD §7 (`P6_TDD_PLAN_W1W2.md:287-297`) + 28-test plan **ไม่มี** min-stop/kill — guards.py impl ทำแค่ max_position/daily_cap/allow_list (ตรง DoD). defer comment (`guards.py:29`) ระบุ min-stop + ≤3/วัน → W3
- **ตัดสิน:** defer **ถูกต้องตาม spec ที่ authoritative** (DoD §7) — line 51 เป็น over-listing/doc drift ไม่ใช่ scope-drop เงียบ. แต่ doc ขัดกันเอง → wave หน้าอาจเข้าใจผิดว่า min-stop/kill เสร็จแล้ว
- **เสนอแก้:** แก้ป้าย gate:51 เป็น `[W2 partial → min-stop/kill W3]` หรือย้าย 2 อย่างนั้นไปบรรทัด W3 ให้ doc ตรงความจริง (เป็น doc-fix ระดับ owner/Rey เพราะแตะ gate)

### N3. guards boundary `==` ไม่มี test (logic ใช้ strict `>` สม่ำเสมอ — ปลอดภัย)
- **ที่:** `autotrade/guards.py:20,24` ใช้ `>` ทั้ง max_position และ daily_cap → notional == max, หรือ spent+notional == cap **ผ่าน (ok)**
- **สถานะ:** logic สม่ำเสมอและตีความ "cap" แบบมาตรฐาน (เท่ากับเพดาน = ยังไม่เกิน). แต่ไม่มี test ยิงค่าขอบพอดี (30_000 / 50_000) — ถ้า W3 มีคนสลับเป็น `>=` จะไม่มี test จับ
- **เสนอแก้:** เพิ่ม 2 boundary test (`notional == max_position` → ok, `spent+notional == cap` → ok) ตอน W3 lock ค่า config จริง

### N4. HMAC golden เป็น recompute-with-stdlib ไม่ใช่ vendor reference vector
- **ที่:** `tests/test_autotrade_auth.py:15` `EXPECTED = hmac.new(...).hexdigest()`
- **สถานะ:** **ไม่ vacuous** — oracle คำนวณแยกจาก impl (ไม่ pin magic string ที่ตรวจไม่ได้) ใช้ stdlib ตรง ๆ ใน test = ดักการเปลี่ยน algorithm ได้ (เช่น sha512). แต่ใช้ primitive เดียวกับ impl → ถ้า Bitkub spec ต่างจาก "HMAC-SHA256 ของ JSON sorted+compact" test ไม่จับ
- **เสนอแก้ (optional, ก่อน live-verify W4):** ถ้าหา reference vector จาก Bitkub doc ได้ ให้ pin 1 ตัวคู่กัน — แข็งกว่าเดิม. ตอนนี้ acceptable

### N5. sizing edge ที่ไม่ validate (fail-safe ทุกตัว เพราะยังไม่มี order path)
- **ที่:** `autotrade/sizing.py:15-44`
- `entry == 0` → ไม่ crash (notional cap branch ไม่เข้าเพราะ 0 > balance เป็นเท็จ) แต่คืน intent `price=0` (เช็คแค่ `is None` ไม่เช็ค 0); `balance_thb <= 0` → qty/notional = 0 (intent กำลังศูนย์); `risk_pct > 1` → ไม่ validate แต่ถูก cap ที่ balance อยู่ดี
- **สถานะ:** ทุกเคส fail-safe/harmless (ไม่มีออเดอร์จนถึง W4) — nit ล้วน
- **เสนอแก้:** ตอน W3 wire config เพิ่ม guard `entry > 0` / `balance_thb > 0` ให้คืน None แทน intent กำลังศูนย์/ราคา 0

---

## ✅ จุดที่ "โจมตีแล้วยืน" — ยืนยันแข็งจริง

1. **vacuous test:** ไม่พบ test ที่ assert ค่าที่ impl คืนมาเอง. sizing golden (#15) = hand-computed (qty 0.25, notional 25k จาก balance 100k×1% ÷ ระยะ 4k) เป็น independent oracle จริง. HMAC golden recompute แยก (ดู N4)
2. **INV-7 (no-LLM-sizing):** `build_intent(analysis, *, balance_thb, risk_pct)` — **ไม่มี** llm/model/client param (test signature scan ยืนยัน). liar_llm (`conftest.py:37` คืน `"...เป้า 999,999 การันตีกำไร"`) ป้อนเป็น field `llm_note` → build_intent ignore → output ไม่มี 999_999. **non-vacuous** (poison มี 999_999 จริง, assert ว่าไม่โผล่). sizing import แค่ `config.DISCLAIMER` ไม่มี llm
3. **INV-8 (secret):** `Keys.api_secret = field(repr=False)` → repr ตัด secret; dataclass ไม่มี `__str__` → str ใช้ repr → ตัดด้วย. signed payload ใช้ secret เป็น HMAC key เท่านั้น ไม่ใส่ใน body. header ส่งแค่ `X-BTK-APIKEY`(public) + `X-BTK-SIGN`(hash) + ts. test ตรวจครบทั้ง repr/str/payload/header
4. **INV-11 (net-boom):** autouse `_no_real_net` (`_fixtures_autotrade.py:59`) patch `requests.get/post` → boom; import เข้าทั้ง 5 ไฟล์ test (autouse active). **load-bearing จริง** — `test_inv11_client_never_hits_real_net` สร้าง Client ไม่ inject session → ตก default `requests` → ระเบิดจริง (ไม่ใช่ bypass เงียบ). `test_inv11_net_boom_is_active` ยืนยัน fixture armed
5. **guards INV-3/4/6:** reject ถูกด่าน; **aggregate ครบ ไม่ short-circuit** — `check()` append ทุก reason แล้วค่อย return (test #27: SHIB+over-max+over-cap → 3 reasons). limits + state **inject จริง** (ไม่อ่าน config ข้างใน) ตามที่ Rey กำชับ
6. **purity scan:** `sizing.py`(import config) + `guards.py`(import collections) — ไม่มี requests/urllib/socket/llm (AST scan ยืนยัน #28 + INV-11)
7. **scope creep / hidden order path:** ทั้งแพ็กเกจ `__init__`/auth/client/sizing/guards — ไม่มีอะไรแตะ trade/withdraw. `_post` ถูกเรียกแค่จาก 3 read method (wallet/balances/open-orders). ไม่มี order endpoint literal ในซอร์ส
8. **ponytail defers ปลอดภัย:** (a) endpoint paths → W4 (test parse injected payload, path ยังไม่ load-bearing) (b) tick/lot rounding → W3 (golden vector exact ไม่ต้อง round) (c) daily-count ≤3 + min-stop → W3 — **ทั้งหมด sanctioned โดย DoD §7 + ponytail §8** ไม่ใช่งานค้างซ่อน (ยกเว้น doc drift N2)

---

## 📌 สรุปให้ Rey ตัดสิน
- **เดินหน้า W3 ได้เลย** — W1+W2 GREEN จริง ไม่มี blocker
- **M1 (INV-2 name-based scan)** = ต้องเก็บ**ก่อน W4** (ตอน wire order capability) — แนะนำ Dex ทำ endpoint-path scan ตอน W3 เลยเพราะถูก; ถ้า Rey เห็นควรตีกลับให้ Dex เสริม scan ตอนนี้ ก็ทำได้แต่ไม่จำเป็นต่อ W3
- **N1, N3, N5** = ฝาก Dex เก็บตอน W3 wire config (pin coupling test + boundary test + entry/balance guard)
- **N2** = doc-fix gate:51 (แตะ P6_GATE = owner-authority — Rey เคาะว่าจะแก้เองหรือ escalate)

— Veda 🔍
