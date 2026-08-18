# P6_GATE.md — Auto-trade (opt-in, human-in-the-loop): สัญญากลาง (frozen by Rex, 2026-06-24)

> Gate ของ Design.md ส่วน 6 "Auto-trade" (STATUS เรียก P6): **"signal → order intent ที่ลงตัวเลขครบ → คนกดยืนยัน → ยิง Bitkub spot คู่ THB"**
> ไฟล์นี้ = สัญญาที่ Dex implement และ Veda เขียน test ยึดร่วมกัน. **canonical design ยังเป็น Design.md** — ไฟล์นี้ freeze รายละเอียด P6 ให้ลงมือได้.
> RED plan ละเอียด (28 test, W1+W2) → `P6_TDD_PLAN_W1W2.md`.
> เคาะโดยคุณ Top (2026-06-24) หลังปรึกษา Rex + Sara (cross-model): **GO W1+W2 · risk-based sizing · limits ใน config.py · live (W4) ห้าม GO จน stop-loss/kill-switch/confirm-expiry ถูกล็อกเป็น invariant.**

---

## 0. การตัดสินใจหลัก (owner-locked — ห้าม drift)

1. **human-in-the-loop ทุกออเดอร์** — ไม่มี code path ใดยิง live order โดยไม่ผ่าน confirm จากมนุษย์. ห้าม full-auto แม้แต่ "auto หลัง signal" (TRADE-INV-2).
2. **dry-run by default** — live เปิดด้วย flag ชัดเจน (`AUTOTRADE_LIVE=1`) เท่านั้น (TRADE-INV-1).
3. **sizing = risk-based, LLM แต่งไม่ได้** — size มาจากสูตร/balance ไม่ใช่ LLM (TRADE-INV-7).
4. **secret อยู่ env เท่านั้น** — ไม่ commit, ไม่ log, Rex/agent ไม่ถือ key. owner สร้าง key เอง (read ✅ / trade ❌ จน W4 / **withdraw ❌ ตลอด**).
5. **scope = Bitkub spot คู่ THB, limit order ที่ entry** เท่านั้น. ไม่มี margin/futures/short/multi-exchange. SL/target = signal alert (P5 ทำแล้ว) ให้คนกดขายเอง — P6 ยิงแค่ **entry** (ลด scope + risk).

---

## 1. ตัวเลข guard (owner-locked — test-phase ceiling, ขยับหลัง W5)

| guard | ค่า | หมายเหตุ |
|---|---|---|
| risk ต่อไม้ | default **0.5%**, hard ceiling **1.0%** | ของ balance THB |
| max position / order | **฿500** | test เล็กก่อน |
| daily cap | **฿1,500 และ ≤ 3 ไม้/วัน** | นับจาก order ที่ execute จริง + persistent state + reset เที่ยงคืน Asia/Bangkok |
| allowlist | **BTC, ETH** | ⊆ WATCHLIST; เปิดอีก 6 เหรียญทีหลัง |
| min stop distance | **0.5% ของ entry** | กัน stop แคบจน size พุ่ง |
| confirm expiry | **60 วิ หรือ ราคาขยับ > 0.5%** | order ต้อง requote |

- ทั้งหมดเป็น **typed constants ใน `config.py`** + validation + **fail-closed ตั้งแต่ startup**.
- แยก 2 ชั้น: **hard ceiling** (แก้จากโค้ดเท่านั้น) vs **runtime setting** (ปรับได้แค่ "เข้มกว่า" ceiling).
- ทุก size cap ซ้ำด้วย available balance + max position + daily cap, เผื่อ fee/slippage, ปัดลงตาม tick/lot size.

---

## 2. ภาษา honest (owner-locked)

- stop-loss ที่ยังไม่ได้วางบน exchange จริง → **ห้ามเรียก "ขาดทุนสูงสุด"** ให้เรียก **"estimated loss at stop"** (ราคาอาจ gap ทะลุ). มิเรอร์ INV-2.

---

## 3. แตกงาน W1 + W2 (green แล้ว — ลุยได้)

โครงโมดูลใหม่ `autotrade/` (มิเรอร์ `signals/` + `data_provider/bitkub.py`):
```
autotrade/
  auth.py    # HMAC-SHA256 sign + servertime + load_keys(env)        [W1]
  client.py  # Bitkub private READ: wallet/balances/open-orders       [W1]  (ห้ามมี place/cancel)
  sizing.py  # pure: analysis+balance -> order intent (deterministic) [W2]
  guards.py  # pure: max-size/daily-cap/allowlist check               [W2]  (min-stop/kill = W3)
```

> หมายเหตุ (แก้ N2, Veda): W2 ส่งแค่ max-size/daily-cap/allowlist (28-test). **min-stop distance + kill-switch = W3** (ไม่อยู่ใน W2 DoD).

- **W1 (read-only auth)** — Dex impl + Veda verify RED. risk การเงิน=0 แต่ยังมี credential/network risk → key สิทธิ์ต่ำสุด + ปิด withdraw + verify endpoint/signature กับ doc Bitkub ปัจจุบัน **ก่อน live-verify GREEN**. live-verify ต้องใช้ key จริง (owner-auth, รอ key).
- **W2 (sizing+guards pure)** — ขนานกับ W1 ได้ (คนละไฟล์ ไม่พึ่ง net). TDD แกนจริงอยู่ที่นี่.
- ยึด **28 test ใน P6_TDD_PLAN_W1W2.md** — RED ต้องเห็นด้วยเหตุผลถูก (ImportError/AttributeError ไม่ใช่ typo) ก่อน GREEN.

---

## 4. ⚠️ Deferred — owner-gate แยกก่อน W4 (live trade)

- **revise SV-6/INV-4** — invariant เดิม "ไม่มี route แตะ trading" ต้องแก้นิยามเป็น "ไม่มี route ยิง order โดยไม่ผ่าน confirm + dry-run-default". ห้ามแก้เงียบ — owner เคาะใน gate update ตอนเข้า W4.
- **M1 (Veda) — INV-2 ต้องเป็น structural ไม่ใช่ name-based** — เพิ่ม scan ห้าม endpoint-path literal (`place-bid`/`place-ask`/`cancel-order`) ในซอร์ส `autotrade/` กันเมธอดตั้งชื่อหลบยิง order. ทำตอน **W3** (ถูก+เร็ว), **บังคับเขียวก่อน W4**.
- **W4 ห้าม GO** จน semantics ของ stop-loss, kill-switch, confirm-expiry ถูกล็อกเป็น invariant (TRADE-INV-1..11) + dry-run (W3) พิสูจน์ครบ + owner สร้าง trade-scope key.
- confirm-step UX + kill-switch placement (design direction จาก Sara) → freeze ตอน W4 gate.
