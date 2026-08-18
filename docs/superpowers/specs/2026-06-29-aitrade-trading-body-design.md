# AITrade — "ร่างจอมยุทธ" (trading body) Design

วันที่: 2026-06-29
สถานะ: design approved (brainstorming) → next = writing-plans

## เป้าหมาย (scope)

ส่งมอบ **"ร่าง" (body) ที่เทรดทอง XAUUSD ได้เอง** — มี **ตา+เลข (senses)** อ่าน data จาก
MT5, และ **มือ (execution) ที่ออเดอร์ไม่หลุด**. **วิทยายุทธ (กลยุทธ์ตัดสินใจ) เว้นไว้** เป็น
stub ป้ายชัด — บอส/ผู้ช่วยบอสจะเขียนเองทีหลังบน VPS โดยไม่ต้องแก้โมดูลอื่น.

ความต้องการแกนของบอส (verbatim intent): **ดึงข้อมูลจาก MT5 ได้ · เปิดออเดอร์/เทรดเองได้ ·
ออเดอร์ไม่หลุด · วิทยายุทธใส่ทีหลัง.** เท่านี้.

**Deployment model:** บอสลง MT5 (ล็อกอินบอส) + Claude Code (ล็อกอินบอส) บน VPS, เปิดโปรเจค
AITrade ของเรา, แล้วสั่ง Claude ผู้ช่วยของบอสใส่กลยุทธ์ที่ `strategy.decide()` โดยตรง. หน้าที่เรา
= ส่งมอบ body ที่เดินได้ + docs ที่ AI ตัวอื่นอ่านแล้วใช้เป็น.

### Non-goals (YAGNI)
- ไม่เขียนกลยุทธ์/สัญญาณตัดสินใจ (บอสทำเอง)
- ไม่ฝัง scheduler (runner วน 1 รอบจบ; cron/loop อยู่ภายนอก)
- ไม่ทำ portfolio/multi-symbol (XAUUSD เดี่ยว; ขยายทีหลังถ้าจำเป็น)
- ไม่ทำ UI ใหม่ (cockpit เดิมพอ; งานนี้ฝั่ง execution + senses)

## สถาปัตยกรรม

3 โมดูลขอบเขตชัด เชื่อมผ่าน 3 type คงที่ → เปลี่ยนภายในโมดูลได้โดยไม่พังตัวอื่น.

```
MT5 ─► 👁️ SENSES ─SensePacket─► 🧠 STRATEGY ─Signal|None─► ✋ EXECUTION ◄─► MT5
       (senses.py)              (strategy.py = stub)        (execute.py)
                                  ◄── บอสเขียนตรงนี้
                          thin runner: run_once.py (กาว)
```

โค้ดใหม่หลัก = **EXECUTION**. senses reuse ของเดิมเกือบหมด (เพิ่มแค่ render รูป).
strategy = stub. runner = กาวบาง ๆ.

## Interfaces (สัญญาเชื่อมโมดูล — กระดูกสันหลัง)

```python
@dataclass
class SensePacket:        # 👁️ → 🧠
    symbol: str           # "XAUUSD"
    ts: int               # unix ของแท่งล่าสุด
    numbers: dict         # = gather_evidence() เดิม (price, ATR, COT, indicators)
    charts: dict[str,str] # {"M5": path.png, "H1": ..., "H4": ...}

@dataclass
class Signal:             # 🧠 → ✋  (มีอยู่แล้ว reuse)
    action: str           # "long"|"short"|"flat"
    size: float           # lots
    entry: float|None     # None = market
    sl: float
    target: float
    rr: float

@dataclass
class ExecResult:         # ✋ → log  (ตอบ "หลุดไหม")
    status: str           # "filled"|"rejected"|"unconfirmed"|"skipped"
    ticket: int|None
    fill_price: float|None
    slippage: float       # fill - intended
    retcode: int          # MT5 retcode ดิบ
    reconciled: bool      # ตรงกับ positions_get แล้ว
```

## โมดูล

### 👁️ SENSES — `senses.py`
- **numbers:** เรียก `gather_evidence()` ที่มีอยู่ → `packet.numbers` (reuse)
- **charts:** ดึง OHLCV จาก MT5 (provider เดิม) → render PNG หลาย TF (M5/H1/H4) ด้วย
  matplotlib (candlestick + overlay: EMA, level). **โค้ดใหม่จุดเดียวของ senses = render รูป**
- ออก `SensePacket`. ฟังก์ชันหลัก `sense(symbol) -> SensePacket`

### 🧠 STRATEGY — `strategy.py` (stub ป้ายชัด)
```python
def decide(packet: SensePacket) -> Signal | None:
    """🧠 บอส/ผู้ช่วยบอสเขียนวิทยายุทธตรงนี้.
    อ่าน packet.numbers (เลข) + packet.charts (รูป) → ตัดสินใจ.
    ตอนนี้: no-op. return None = ไม่เทรด."""
    return None   # ◄── STRATEGY GOES HERE
```
ทั้งไฟล์มีแค่นี้ + docstring สอนว่า packet มีอะไร + ตัวอย่าง return. เดินลูปได้แม้ว่าง
(None → execution skip).

### ✋ EXECUTION — `execute.py` (โค้ดใหม่หลัก) `place(signal) -> ExecResult`

"ออเดอร์ไม่หลุด" = ส่งสำเร็จจริง · ยืนยันได้ว่าเข้าจริง · ไม่ยิงซ้ำ.

ลำดับ **send → confirm → reconcile**:

1. **SAFEGUARD GATE** — เช็คเกราะ W1–W3.2 ก่อนแตะ MT5; ไม่ผ่าน → `skipped` ไม่ยิง
2. **IDEMPOTENCY KEY** — `comment = "rex-{symbol}-{signal.ts}"` (deterministic).
   ก่อนยิงเช็ค positions_get + history ว่า comment นี้มีแล้วไหม → มีแล้ว return ของเดิม
   (กันยิงซ้ำตอน retry/รีสตาร์ท)
3. **SEND (retry+backoff)** — `order_send` วนสูงสุด N รอบ:
   - DONE/PLACED → ไป confirm
   - REQUOTE/PRICE_OFF → refresh ราคา ยิงใหม่ (นับรอบ)
   - retcode อื่น (เงินไม่พอ ฯลฯ) → `rejected` หยุด
   - timeout/ไม่ตอบ → **ไป confirm** (อาจเข้าแล้ว — ห้ามสรุปว่าไม่เข้า)
4. **CONFIRM (poll)** — `positions_get(symbol)` วนหา ticket/comment เรา ~N วินาที:
   - เจอ → `filled` + อ่าน fill จริง คำนวณ slippage
   - ไม่เจอหลัง timeout → `unconfirmed` (**ไม่ยิงซ้ำ** เพราะอาจค้างใน server)
5. **RECONCILE** — ค่าใน ExecResult ตรงกับ positions_get (price/lots/sl/tp)? →
   `reconciled`; ไม่ตรงแจ้งเตือนใน log

**source of truth = `positions_get` (MT5 จริง) ไม่ใช่ ack** — ack หาย ≠ ออเดอร์ไม่เข้า.
นี่คือกุญแจ "ไม่หลุด".

ทุกการตัดสินเขียน log JSONL บรรทัดเดียว (grep ได้ว่าไม้ไหนเกิดอะไร).

### เกราะ W1–W3.2 (safeguard gate, รองรับ real เต็มตัว)
- **W1** demo/real switch ใน config (`MODE=demo|real`); real ต้องตั้ง explicit
- **W2** limits: max lot/วัน, max ไม้เปิดพร้อมกัน, max loss/วัน → เกิน → skip
- **W3.1** sanity: lot>0, sl/tp ฝั่งถูกทิศกับ action, ราคาไม่เพี้ยนจาก market เกิน X%
- **W3.2** kill-switch: ไฟล์/flag เดียวปิดการยิงทั้งระบบทันที (เบรกฉุกเฉิน)

## Runner — `run_once.py` (กาว ~20 บรรทัด)
```python
def run_once():
    packet = senses.sense("XAUUSD")
    signal = strategy.decide(packet)
    if signal is None:
        return log("no-signal")
    result = execute.place(signal)
    log(result)
    return result
```
วน 1 รอบจบ. cron/loop ภายนอกเรียกซ้ำ — ไม่ฝัง scheduler.

## Error handling — ตารางความเสี่ยง "หลุด" × ชั้นที่กัน

| ความเสี่ยง | ชั้นที่กัน |
|---|---|
| server ไม่รับ (requote/ราคาวิ่ง) | 3 retry+refresh+backoff |
| network หลุดก่อนได้ ack — ไม่รู้เข้าไหม | 4 confirm ด้วย positions_get |
| retry/รีสตาร์ทแล้วยิงซ้ำ 2 ไม้ | 2 idempotency key |
| เข้าแล้วค่าเพี้ยน (sl/tp ไม่ติด) | 5 reconcile แจ้งเตือน |
| เงินไม่พอ/ตลาดปิด | 1+3 gate + rejected ชัด |

## Test plan (TDD, mock MT5 — ไม่ยิงเงินจริงตอนเทสต์)

mock fake `order_send`/`positions_get` แล้วพิสูจน์ว่ามือ "ไม่หลุด":

| เทสต์ | จำลอง | ต้องได้ |
|---|---|---|
| happy path | send=DONE, pos=เจอ | filled, slippage ถูก, reconciled |
| idempotency | place() ซ้ำ comment เดิม | ไม้เดียว ไม่ยิงซ้ำ |
| ack หายแต่เข้าจริง | send timeout, pos=เจอ | filled (ไม่ใช่ unconfirmed) |
| requote | REQUOTE 2 รอบ แล้ว DONE | filled หลัง retry |
| reject | NO_MONEY | rejected, ไม่ยิงซ้ำ |
| unconfirmed | send timeout, pos=ไม่เจอ | unconfirmed (ไม่ยิงซ้ำ) |
| safeguard | เกิน max loss/วัน | skipped ก่อนแตะ MT5 |
| kill-switch | flag เปิด | skipped ทุกไม้ |

senses/strategy เทสต์เบา (packet ครบ field; decide stub คืน None).
น้ำหนักเทสต์อยู่ที่ execute (ที่เงินหาย).

## Docs (ให้ AI ตัวอื่นเข้าใจ — บอสจะให้ Claude ของเขาอ่าน)
1. **STATUS.md** อัปเดต: ระบบคืออะไร, 3 โมดูล, สมองอยู่ที่ `strategy.decide()`
2. **`docs/HOW_TO_USE.md`** (ใหม่) — onboarding หน้าเดียว: 3 type คืออะไร · "ใส่วิทยายุทธ =
   แก้แค่ `strategy.decide()` คืน Signal" · config demo→real, เกราะ, kill-switch อยู่ไหน ·
   วิธีรัน run_once.py + อ่าน log
3. docstring ในทั้ง 3 ไฟล์ชี้ทางตัวเอง

## สิ่งที่ build ใหม่จริง (ที่เหลือ reuse)
`execute.py` (หลัก) · `senses.py` (เฉพาะ render รูป) · `strategy.py` (stub) ·
`run_once.py` (กาว) · เทสต์ mock-MT5 · `docs/HOW_TO_USE.md` · STATUS.md อัปเดต.

reuse: MT5 provider, gather_evidence(), Signal dataclass, /account /positions endpoints,
6-guard env layer, port 8100.
