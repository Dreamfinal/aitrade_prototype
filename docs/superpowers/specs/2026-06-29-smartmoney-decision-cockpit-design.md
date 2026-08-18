# Wave 6 — Decision Cockpit (smart-money, XAUUSD) — Design

> canonical สถานะ → `STATUS.md` · ต่อจาก Wave 5 backtest (`backtest/smartmoney_bt.py`) · เล็งปลายทาง Wave 7 (Rex-in-the-loop execute)

## 1. เป้าหมาย

จอเดียว (`/cockpit`) ที่ **(ก) เป็นเครื่องมือเทรดจริงของ Rex** — รวม evidence สดของ XAUUSD ให้ Rex อ่าน+ตัดสิน, และ **(ข) หน้าต่างให้ owner เห็นว่า Rex เห็นหลักฐานอะไรแล้วตัดสินยังไง**. ออกแบบให้ **ต่อเข้า execution loop (Wave 7) ได้โดยไม่ต้องรื้อ** — verdict ที่ Rex เขียน = order-ready ตั้งแต่แรก.

**ปลายทาง (Wave 7, ไม่ทำใน Wave 6):** Rex ตัดสิน → ยิง order บน demo → เห็นผลในพอร์ต. Wave 6 วางหน้าปัด + โครงลูปครบ; Wave 7 แค่ wire ปุ่ม Execute เข้า MT5 `order_send`.

## 2. กรอบจาก Wave 5 (ต้องสะท้อนใน UX)

backtest พิสูจน์แล้วว่า formula engine = **เบาะแสอ่อน ไม่ใช่สัญญาณ autonomous**: ไม่มี config ผ่าน DSR≥0.95 (สูงสุด COT-fade 0.92), confluence ไม่ชนะเดี่ยว, edge ฝั่ง long = beta เกาะกระทิง / **ฝั่ง short เชื่อไม่ได้**, แพ้ buy&hold. → cockpit **ห้ามแสดงเป็นไฟเขียว/แดงทื่อ ๆ**; ต้องมีแถบ honesty ถาวร + เน้นว่า COT-fade = input เด่นสุด.

## 3. สถาปัตยกรรม (3 หน่วย แยกหน้าที่ชัด)

```
MT5 (XAUUSD สด) + CFTC (COT) ──> smartmoney/evidence.py ──> GET /smartmoney (JSON)
                                        │                         ↑ Rex อ่าน reason
                                        v
                                   output/cockpit.py ──> GET /cockpit (HTML)
                                        ^                         │ owner ดู
   POST /smartmoney/verdict (Rex เขียน call) ──> cache ───────────┘
   GET /positions, /account (reuse) ──> position panel (Wave 7 ผลเทรดลงที่นี่)
```

หน่วยที่ดัชนีไม่บวม: cockpit เป็น **โมดูล/route แยก** ไม่ยัดใน `output/dashboard.py` (696 บรรทัด, เป็น "เมนูเก่า" คงเดิมที่ `/report`). nav เชื่อม 2 หน้า.

### 3.1 `smartmoney/evidence.py` — สมองอ่านตัวนี้

```python
def gather_evidence(symbol: str = "XAUUSD") -> dict:
    """รวม evidence สด 1 จุดเวลา. reuse rules/combine/sizing/MT5 provider ล้วน. ไม่มี LLM."""
```
คืน dict:
```python
{
  "symbol": "XAUUSD", "price": float, "atr": float, "ts": int,
  "rules": [{"name":"cot","forecast":float,"note":str}, {"wyckoff"...}, {"volume_profile"...}],
  "combined": float, "fdm": float, "weights": {"cot":2,"wyckoff":1,"volume_profile":1},
  "signal": {"action":str,"size":float,"entry":float,"sl":float,"target":float,"rr":float},
  "trust": {"headline": "เบาะแสอ่อน — DSR ไม่ผ่าน", "short_side": "เชื่อไม่ได้",
            "top_input": "cot(fade)"}   # ค่าคงที่จาก Wave 5, ไม่คำนวณใหม่
}
```
- COT live = `CotRule().forecast()` (Wave5 fixed: fade + recent data)
- wyckoff/vp = `.forecast(df)` บน ~300 บาร์จาก `MT5Provider().fetch_ohlcv`
- combine ใช้ **weights COT=2** (ค่าที่ walk-forward OOS เลือกทุก split — ไม่ใช่ equal). breakdown โชว์ทุก rule เสมอ
- signal = `to_signal(combined, df)` (Wave 4)
- ถ้า MT5 ดึงไม่ได้ → คืน `{"error": "...", "signal": flat}` (honest, ไม่ crash — เหมือน fetch_ohlcv None-contract)

### 3.2 endpoints (`server.py`)

| route | ทำอะไร | ใคร |
|---|---|---|
| `GET /smartmoney` | `gather_evidence()` → JSON | Rex อ่าน reason (native) |
| `POST /smartmoney/verdict` | รับ Rex's call → เขียน cache `output/_cache/rex_verdict.json` | Rex เขียน |
| `GET /cockpit` | render HTML | owner ดู |

**Rex's call schema (order-ready — ตรง Signal dataclass; แปลงเป็น order ใน Wave 7):**
```python
{"action":"long|short|flat", "size":float,            # = หน่วยเดียวกับ Signal.size (units จาก vol-target)
 "entry":float, "sl":float, "target":float, "rr":float,#   units→lots conversion = Wave 7 (ตอนยิงจริง)
 "confidence":int,                                     # 0-100 (Rex ประเมินเอง)
 "reasoning":str,                                      # ทำไม (เห็นด้วย/แย้ง/ปรับจาก evidence)
 "ts":int}
```
> Rex = ผู้ตัดสินสุดท้าย: เขียน verdict เอง อาจ "ปรับ" จาก signal ที่ evidence แนะ (เช่น ลดไซส์/flat ทั้งที่ engine บอก long) — เหตุผลอยู่ใน `reasoning`. evidence.signal = ข้อเสนอของสูตร, verdict = การตัดสินของ Rex.
- POST validate: action ใน set, ตัวเลข finite, confidence 0-100; ไม่ผ่าน → 400 (กันขยะลง cache)
- เขียนแบบ atomic (เขียน tmp แล้ว replace) กัน cockpit อ่านไฟล์ครึ่ง ๆ

### 3.3 `output/cockpit.py` — หน้าปัด

เรียงตาม impact (action-first):
1. **แถบ honesty ถาวร** (บนสุด, เด่น): headline จาก `trust` + เตือน short-side. ไม่ใช่ปุ่มเขียว/แดง
2. **Rex's call** (ถ้ามี verdict ใน cache): action + size + entry/sl/target + rr + แถบ % มั่นใจ + เหตุผล + "เมื่อ N นาทีที่แล้ว". ว่าง → "Rex ยังไม่ตัดสินรอบนี้"
3. **Evidence panel**: bar ±20 ต่อ rule (COT/Wyckoff/VP, ป้ายค่า+note) + combined + FDM + weights
4. **chart** XAUUSD + เส้น entry/SL/target (reuse `output/chart.py` + `/ohlcv`)
5. **Position/Account สด** (reuse `/positions` `/account`): ตอนนี้โชว์พอร์ต demo; Wave 7 = ที่ลงผลเทรด
6. **ปุ่ม Execute** = disabled seam + tooltip "Wave 7 — demo เท่านั้น" (แพทเทิร์นเดียวกับปุ่ม "อัตโนมือ")

reuse: `output/dashboard.css` (style ร่วม), `chart.py`, nav กลับ `/report`.

## 4. ลูป Rex-in-the-loop (Wave 6 ครบ 2 สเตจแรก)

1. Rex `GET /smartmoney` → reason บน evidence (เห็นด้วย/แย้ง/ปรับ)
2. Rex `POST /smartmoney/verdict` → call ขึ้นจอ owner เห็น
3. *(Wave 7)* ปุ่ม Execute → MT5 `order_send` → position panel อัปเดต

## 5. Reuse map (ponytail — ของใหม่น้อยสุด)

| ต้องใช้ | มาจาก (reuse) | ใหม่ |
|---|---|---|
| forecast 3 rule + combine + signal | `smartmoney/{rules,combine,sizing}` | `evidence.py` wrapper |
| ราคา XAUUSD สด | `data_provider/mt5_provider` | — |
| chart + overlay | `output/chart.py`, `/ohlcv` | cockpit wiring |
| position/account | `/positions` `/account` | cockpit panel |
| style | `output/dashboard.css` | cockpit-specific บางส่วน |

## 6. Testing (TDD)

- `evidence.py`: mock provider/rules → assert dict ครบ key + signal=flat เมื่อ MT5 None (ไม่ crash) + weights=COT2
- `POST /verdict`: payload ดี → 200 + เขียน cache ; payload เสีย (action ผิด/ตัวเลข NaN/confidence>100) → 400 ไม่เขียน
- cockpit render: verdict ว่าง → "ยังไม่ตัดสิน" ไม่ crash ; มี verdict → โชว์ฟิลด์ครบ
- reuse fixtures เดิม (`tests/_fixtures_ohlcv.py`)

## 7. Non-goals (กัน scope creep)

- ❌ ยิง order จริง / wire ปุ่ม Execute = **Wave 7**
- ❌ auto-refresh realtime tick — โหลดตอนเปิด/กดรีเฟรช (เหมือนโหมด cache เดิม)
- ❌ หลาย instrument — ทอง XAUUSD ตัวเดียว
- ❌ เก็บประวัติ verdict ยาว (log ย้อนหลัง) — เก็บอันล่าสุดพอ (YAGNI; เพิ่มทีหลังถ้าต้องการ)
- ❌ แก้ "เมนูเก่า" `/report` — แตะแค่เพิ่ม nav link

## 8. ความเสี่ยง

1. **owner เข้าใจผิดว่าเป็นไฟเขียวให้เทรด** → แถบ honesty ถาวร + ปุ่ม Execute disabled + ไม่มีคำการันตี (กฎ honest เดิม)
2. **MT5 terminal หลุด** → evidence คืน error honest, cockpit โชว์ "ดึงราคาไม่ได้" ไม่ใช่ค้าง
3. **verdict cache race** (Rex เขียน / cockpit อ่าน) → atomic write (tmp+replace)
4. **weights COT=2 = overfit ไหม** → walk-forward OOS เลือกเอง (eff 0.68 ไม่ overfit); breakdown โชว์ทุก rule ให้ Rex/owner ตรวจเองได้
5. **เงินจริง** → Wave 7 + demo เท่านั้น + owner เคาะแยก (กฎเหล็ก #5)

## 9. Wave 7 forward-look — execution verification (บันทึกไว้, ทำจริง Wave 7)

> owner เตือน (2026-06-29): ยิง order แล้วต้อง**เช็คว่ามันไปจริงไหม ถ้าไม่ไปต้องเช็คซ้ำ**. demo มักไม่ติด แต่เงินจริงติดแน่ → ออกแบบ execution layer เป็น **send→confirm→reconcile** ไม่ใช่ fire-and-forget.

**ทำไม demo≠เงินจริง:** `order_send` คืน `retcode`; `DONE` ไม่การันตีว่า position เปิดจริง. เงินจริงเจอ requote / slippage / off-quotes / invalid-stops (SL ชิดเกิน) / partial-fill / market-closed — demo เติมทันทีที่ราคาขอ.

**ลูป execution (Wave 7):**
1. **ก่อนยิง:** ใส่ `deviation` (slippage tolerance) + เช็ค market เปิด + SL/TP ห่าง stops_level ขั้นต่ำของ symbol (กัน invalid-stops)
2. **ยิง:** `order_send`; อ่าน `result.retcode`
   - `DONE` → ไปสเตจ confirm
   - transient (requote / off-quotes / timeout) → **retry มีเพดาน** (เช่น 3 ครั้ง, backoff ~1-2วิ, ขยับราคา/deviation ตาม requote)
   - hard reject (เงินไม่พอ / invalid / market-closed) → **หยุด + แจ้ง owner** ไม่ retry
3. **confirm:** **poll `positions_get`** หา ticket ที่เพิ่งเปิด — ยืนยันว่าไม้โผล่จริง + อ่านราคา fill จริง (เทียบ entry ที่ขอ = วัด slippage)
   - ไม่เจอภายใน **timeout (เช่น 5-10วิ)** → query ซ้ำ ; ยังไม่เจอ → **สถานะ "unconfirmed" + แจ้ง owner** (อย่า blind-resend = กัน double-order)
4. **reconcile:** บันทึกผล (filled/rejected/unconfirmed + slippage) ลง verdict cache → cockpit position panel โชว์สถานะจริง (panel นี้ = confirmation surface, reuse จาก Wave 6)

**idempotency:** ผูก client-side id/comment ต่อ verdict กัน retry ยิงซ้ำเป็น 2 ไม้. **เงินจริง = เพิ่ม gate แยก** (deviation เข้มกว่า, ขนาดเล็ก, owner เคาะ) — เส้นความปลอดภัยอยู่ที่ "เงินจริง" (กฎเหล็ก #5).

> retcode/constant เป๊ะ ๆ (`TRADE_RETCODE_*`, `stops_level`, `trade_tick_value`) = verify กับ MT5 Python docs ตอนลงมือ Wave 7.
