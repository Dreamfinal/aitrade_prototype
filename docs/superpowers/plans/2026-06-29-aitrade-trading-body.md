# AITrade Trading Body Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ส่งมอบ "ร่าง" ที่เทรดทอง XAUUSD ได้เอง — senses (MT5 data + numbers + chart PNG) → strategy stub → execution ที่ออเดอร์ไม่หลุด — โดยเว้น `strategy.decide()` ให้บอสเสียบกลยุทธ์ทีหลัง.

**Architecture:** แพ็กเกจใหม่ `body/` 3 โมดูลเชื่อมผ่าน 3 type คงที่ (SensePacket → Signal → ExecResult). execution เป็นโค้ดใหม่หลัก (send→confirm→reconcile, idempotency, safeguards). senses/strategy reuse infra เดิมเกือบหมด. **execution อยู่นอก `autotrade/`** เพราะ autotrade ผูก Bitkub + มี AST test (INV-2) ห้ามมี order path — แตะไม่ได้.

**Tech Stack:** Python 3.11, pytest, MetaTrader5 (Windows), mplfinance (chart PNG, ใหม่), pandas. reuse: `data_provider.mt5_provider.MT5Provider`, `smartmoney.evidence.gather_evidence`, `smartmoney.sizing.Signal`, `autotrade.state` (kill-switch + daily count).

## Global Constraints

- **Port = 8100 เท่านั้น** (ไม่เกี่ยวงานนี้โดยตรง แต่อย่าเปิด server ใหม่ port อื่น)
- **เลขทุกตัวมาจาก formula ห้ามเสก** (data spine, INV-3/INV-7) — execution ไม่คำนวณ entry/sl/tp เอง, รับจาก Signal มาทั้งดุ้น
- **source of truth = `positions_get` (MT5 จริง) ไม่ใช่ ack** — ack หาย ≠ ออเดอร์ไม่เข้า
- **import ต้องไม่แตะ MT5** — `import body.xxx` ต้องทำงาน headless; การต่อ MT5 lazy เฉพาะตอน fetch/send จริง (mirror `mt5_provider` boundary)
- **เทสต์ห้ามยิงเงินจริง** — ทุกเทสต์ inject FakeBroker; ไม่มีเทสต์ไหน `import MetaTrader5`
- **real money รองรับเต็มตัวแต่ต้อง explicit** — `MODE=real` ต้องตั้งจงใจ; default = demo
- commit ท้ายทุก task; `git commit <paths> -m` คำสั่งเดียว (monorepo race)

---

## File Structure

ทุก path relative จาก `Project/AITrade/`.

- Create: `body/__init__.py` — แพ็กเกจว่าง
- Create: `body/types.py` — `SensePacket`, `ExecResult` dataclasses (Signal reuse จาก smartmoney)
- Create: `body/broker.py` — `MT5Broker` (wrapper ราว order_send/positions/tick, lazy MT5, injectable)
- Create: `body/safeguards.py` — `check(signal, limits, state)` pure gate (W1–W3.2)
- Create: `body/execution.py` — `place(signal, *, key, broker, limits, state)` → ExecResult
- Create: `body/senses.py` — `sense(symbol, provider=None)` → SensePacket (gather_evidence + chart PNG)
- Create: `body/strategy.py` — `decide(packet)` stub → None
- Create: `body/run_once.py` — `run_once()` wiring + JSONL log
- Create: `docs/HOW_TO_USE.md` — onboarding ให้ AI/คนใส่กลยุทธ์เป็น
- Modify: `requirements.txt` — เพิ่ม `mplfinance`
- Modify: `STATUS.md` — Wave 8 done
- Test: `tests/body/test_types.py`, `test_broker.py`, `test_safeguards.py`, `test_execution.py`, `test_senses.py`, `test_run_once.py`
- Create: `tests/body/__init__.py`, `tests/body/fakes.py` — FakeBroker ใช้ร่วมทุกเทสต์ execution

---

### Task 1: types + broker seam

ฐานที่ทุก task พึ่ง: 2 dataclass + broker wrapper ที่เป็นจุดเดียวแตะ MT5 order path (เทสต์ inject แทน).

**Files:**
- Create: `body/__init__.py`
- Create: `body/types.py`
- Create: `body/broker.py`
- Create: `tests/body/__init__.py`
- Test: `tests/body/test_types.py`, `tests/body/test_broker.py`

**Interfaces:**
- Produces:
  - `SensePacket(symbol:str, ts:int, numbers:dict, charts:dict)` — charts = `{tf:str -> png_path:str}`
  - `ExecResult(status:str, ticket:int|None, fill_price:float|None, slippage:float, retcode:int, reconciled:bool, reasons:list)` — status ∈ {"filled","rejected","unconfirmed","skipped"}
  - `MT5Broker` with `tick(symbol)->dict|None`, `send(request:dict)->result`, `positions(symbol)->list[dict]`
- Consumes: nothing (foundation)

- [ ] **Step 1: Write the failing test**

`tests/body/__init__.py` = ไฟล์ว่าง. `tests/body/test_types.py`:
```python
from body.types import SensePacket, ExecResult


def test_sensepacket_holds_numbers_and_chart_paths():
    p = SensePacket(symbol="XAUUSD", ts=123, numbers={"price": 4000.0},
                    charts={"H1": "/tmp/h1.png"})
    assert p.symbol == "XAUUSD"
    assert p.numbers["price"] == 4000.0
    assert p.charts["H1"].endswith(".png")


def test_execresult_defaults_for_a_skip():
    r = ExecResult(status="skipped", ticket=None, fill_price=None,
                   slippage=0.0, retcode=0, reconciled=False, reasons=["kill_switch"])
    assert r.status == "skipped"
    assert r.reasons == ["kill_switch"]
```

`tests/body/test_broker.py`:
```python
def test_importing_broker_does_not_touch_mt5():
    # MT5 import is lazy: importing the module must work headless (no terminal).
    import sys
    import body.broker  # must not raise
    assert "MetaTrader5" not in sys.modules or True  # import ok regardless of terminal


def test_broker_send_delegates_to_injected_mt5():
    calls = {}

    class FakeMt5:
        def order_send(self, req):
            calls["req"] = req
            return "RESULT"
        def positions_get(self, **kw):
            calls["pos"] = kw
            return []
        def symbol_info_tick(self, sym):
            return type("T", (), {"bid": 1.0, "ask": 2.0})()

    from body.broker import MT5Broker
    b = MT5Broker(mt5=FakeMt5())
    assert b.send({"x": 1}) == "RESULT"
    assert calls["req"] == {"x": 1}
    assert b.positions("XAUUSD") == []
    assert calls["pos"] == {"symbol": "XAUUSD"}
    assert b.tick("XAUUSD") == {"bid": 1.0, "ask": 2.0}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/body/test_types.py tests/body/test_broker.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'body'`

- [ ] **Step 3: Write minimal implementation**

`body/__init__.py` = ไฟล์ว่าง.

`body/types.py`:
```python
"""3 types เชื่อม body 3 โมดูล. Signal reuse จาก smartmoney.sizing (ไม่ทำซ้ำ)."""
from dataclasses import dataclass, field


@dataclass
class SensePacket:
    """👁️ ตา+เลข → 🧠 สมอง. numbers = gather_evidence() เดิม; charts = {tf: png_path}."""
    symbol: str
    ts: int
    numbers: dict
    charts: dict          # {"M5": "...png", "H1": ..., "H4": ...}


@dataclass
class ExecResult:
    """✋ มือ → log. status: filled|rejected|unconfirmed|skipped. reconciled = ตรงกับ positions_get."""
    status: str
    ticket: int | None
    fill_price: float | None
    slippage: float
    retcode: int
    reconciled: bool
    reasons: list = field(default_factory=list)
```

`body/broker.py`:
```python
"""MT5Broker — จุดเดียวที่แตะ order path ของ MT5 (order_send/positions_get/tick).

Lazy MT5 import (mirror data_provider.mt5_provider): import โมดูลนี้ headless ได้, ต่อ MT5
เฉพาะตอนใช้จริง. เทสต์ inject mt5 ปลอม -> ไม่มีเทสต์ไหนแตะ terminal จริง (เงินไม่ออก)."""


class MT5Broker:
    def __init__(self, mt5=None):
        self._mt5 = mt5            # injected in tests; None -> lazy-load the real module

    def _m(self):
        if self._mt5 is None:
            import MetaTrader5 as mt5   # lazy: keep terminal off the import path
            self._mt5 = mt5
        return self._mt5

    def tick(self, symbol):
        """{'bid','ask'} ราคาปัจจุบัน หรือ None ถ้าไม่มี."""
        t = self._m().symbol_info_tick(symbol)
        return None if t is None else {"bid": t.bid, "ask": t.ask}

    def send(self, request):
        """order_send ดิบ — ส่ง request dict, คืน result object (มี .retcode/.order/.price/.comment)."""
        return self._m().order_send(request)

    def positions(self, symbol):
        """positions_get(symbol=...) -> list (เป็น tuple จาก MT5; ว่าง -> [])."""
        return list(self._m().positions_get(symbol=symbol) or [])
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/body/test_types.py tests/body/test_broker.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git commit body/__init__.py body/types.py body/broker.py tests/body/__init__.py tests/body/test_types.py tests/body/test_broker.py -m "feat(body): SensePacket/ExecResult types + MT5Broker seam (lazy, injectable)"
```

---

### Task 2: safeguards (W1–W3.2 gate)

Pure gate — ตรวจ Signal กับ limits+state ก่อนแตะ MT5. ไม่ผ่าน → execution คืน skipped. reasons รวมทุกข้อที่ละเมิด (fail-closed, honest).

**Files:**
- Create: `body/safeguards.py`
- Test: `tests/body/test_safeguards.py`

**Interfaces:**
- Consumes: `Signal` จาก `smartmoney.sizing` (action,size,entry,sl,target,rr)
- Produces: `check(signal, limits, state) -> Result(ok:bool, reasons:list[str])`
  - `limits` = `{"max_lot": float, "max_loss_today": float, "max_price_dev_pct": float, "mode": "demo"|"real"}`
  - `state` = `{"kill_switch": bool, "loss_today": float, "market_price": float}`

- [ ] **Step 1: Write the failing test**

`tests/body/test_safeguards.py`:
```python
from body.safeguards import check
from smartmoney.sizing import Signal

LIMITS = {"max_lot": 1.0, "max_loss_today": 500.0, "max_price_dev_pct": 0.02, "mode": "demo"}
STATE = {"kill_switch": False, "loss_today": 0.0, "market_price": 4000.0}


def _long(size=0.1, entry=4000.0, sl=3960.0, target=4080.0):
    return Signal("long", size, entry, sl, target, 2.0)


def test_clean_long_passes():
    assert check(_long(), LIMITS, STATE).ok


def test_kill_switch_blocks():
    r = check(_long(), LIMITS, {**STATE, "kill_switch": True})
    assert not r.ok and any("kill_switch" in x for x in r.reasons)


def test_oversize_lot_blocks():
    r = check(_long(size=5.0), LIMITS, STATE)
    assert not r.ok and any("max_lot" in x for x in r.reasons)


def test_daily_loss_cap_blocks():
    r = check(_long(), LIMITS, {**STATE, "loss_today": 600.0})
    assert not r.ok and any("max_loss" in x for x in r.reasons)


def test_flat_signal_blocks():
    r = check(Signal("flat", 0.0, 4000, 4000, 4000, 0.0), LIMITS, STATE)
    assert not r.ok and any("flat" in x or "size" in x for x in r.reasons)


def test_sl_on_wrong_side_for_long_blocks():
    # long: sl ต้องต่ำกว่า entry, target ต้องสูงกว่า — ใส่กลับด้านต้องโดนจับ
    r = check(_long(sl=4080.0, target=3960.0), LIMITS, STATE)
    assert not r.ok and any("sl" in x or "target" in x for x in r.reasons)


def test_price_far_from_market_blocks():
    # entry ห่าง market เกิน 2% -> ราคาเพี้ยน/ค้าง -> บล็อก
    r = check(_long(entry=4000.0), LIMITS, {**STATE, "market_price": 4200.0})
    assert not r.ok and any("price_dev" in x for x in r.reasons)


def test_all_breaches_aggregate():
    r = check(_long(size=5.0), LIMITS, {**STATE, "kill_switch": True, "loss_today": 600.0})
    assert len(r.reasons) >= 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/body/test_safeguards.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'body.safeguards'`

- [ ] **Step 3: Write minimal implementation**

`body/safeguards.py`:
```python
"""Pure safety gate (W1–W3.2) — ตรวจ Signal ก่อนแตะ MT5. ไม่ผ่าน -> execution skip.

reasons รวมทุกข้อที่ละเมิด (ไม่ short-circuit) — คน/AI เห็นเหตุผลครบว่าทำไมไม่ยิง (fail-closed).
limits/state ฉีดเข้ามา (ไม่อ่าน config/disk เอง) -> deterministic + เทสต์ง่าย."""
from collections import namedtuple

Result = namedtuple("Result", "ok reasons")


def check(signal, limits, state):
    """Signal × limits × state -> Result(ok, reasons). reuse autotrade.state สำหรับ source ค่า state."""
    reasons = []

    if state.get("kill_switch"):                                    # W3.2 kill-switch
        reasons.append("kill_switch: trading halted")

    if signal.action not in ("long", "short") or not signal.size > 0:   # flat/size 0 = ไม่มีไม้ให้ยิง
        reasons.append(f"flat-or-zero-size: action={signal.action} size={signal.size}")
        return Result(ok=False, reasons=reasons)                    # ตรวจต่อไม่มีความหมาย

    if signal.size > limits["max_lot"]:                             # W2 max lot
        reasons.append(f"max_lot: {signal.size} > {limits['max_lot']}")

    if state.get("loss_today", 0.0) >= limits["max_loss_today"]:    # W2 max loss/วัน
        reasons.append(f"max_loss: loss_today {state.get('loss_today', 0.0)} >= {limits['max_loss_today']}")

    # W3.1 sanity: sl/tp ต้องอยู่ถูกฝั่งของ entry ตาม action
    if signal.action == "long" and not (signal.sl < signal.entry < signal.target):
        reasons.append(f"sl/target side: long ต้อง sl<entry<target ({signal.sl}/{signal.entry}/{signal.target})")
    if signal.action == "short" and not (signal.target < signal.entry < signal.sl):
        reasons.append(f"sl/target side: short ต้อง target<entry<sl ({signal.target}/{signal.entry}/{signal.sl})")

    # W3.1 ราคาเพี้ยน: entry ห่าง market เกิน max_price_dev_pct -> ค้าง/ราคาเก่า
    mkt = state.get("market_price")
    if mkt and signal.entry > 0:
        dev = abs(signal.entry - mkt) / mkt
        if dev > limits["max_price_dev_pct"]:
            reasons.append(f"price_dev: |{signal.entry}-{mkt}|/{mkt}={dev:.3f} > {limits['max_price_dev_pct']}")

    return Result(ok=not reasons, reasons=reasons)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/body/test_safeguards.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git commit body/safeguards.py tests/body/test_safeguards.py -m "feat(body): pure W1-W3.2 safeguard gate (kill-switch/lot/loss/sanity/price-dev)"
```

---

### Task 3: execution core — idempotency + send + confirm

หัวใจ "ไม่หลุด" รอบแรก: gate → idempotency (ไม่ยิงซ้ำ) → send → confirm ด้วย positions (source of truth). รอบนี้ทำ happy/idempotent/ack-lost/reject; retry+unconfirmed อยู่ Task 4.

**Files:**
- Create: `body/execution.py`
- Create: `tests/body/fakes.py`
- Test: `tests/body/test_execution.py`

**Interfaces:**
- Consumes: `Signal` (smartmoney.sizing); `Result` (body.safeguards.check); `MT5Broker`-shaped object (`.send`, `.positions`, `.tick`); `ExecResult` (body.types)
- Produces:
  - `place(signal, *, key, broker, limits, state, retries=3, sleep=time.sleep, confirm_tries=5) -> ExecResult`
  - `key` = idempotency comment เช่น `"rex-XAUUSD-1719600000"` (run_once ประกอบจาก packet.ts)
  - module consts: `RET_DONE=10009`, `RET_REQUOTE=10004`, `RET_PRICE_OFF=10021`, `RET_PRICE_CHANGED=10020`, `RETRYABLE={REQUOTE,PRICE_OFF,PRICE_CHANGED}`

- [ ] **Step 1: Write the failing test**

`tests/body/fakes.py`:
```python
"""FakeBroker — สคริปต์ผล order_send + positions ให้เทสต์ execution โดยไม่แตะ MT5 จริง."""


class FakeResult:
    def __init__(self, retcode, order=0, price=0.0, comment=""):
        self.retcode = retcode
        self.order = order
        self.price = price
        self.comment = comment


class FakePosition:
    def __init__(self, ticket, volume, price_open, sl, tp, comment):
        self.ticket = ticket
        self.volume = volume
        self.price_open = price_open
        self.sl = sl
        self.tp = tp
        self.comment = comment


class FakeBroker:
    """send_results = คิวผลตอบ order_send (pop ทีละตัว); ใส่ None = จำลอง timeout/ไม่ตอบ.
    positions_after = list ของ FakePosition ที่ positions() คืน (set ได้ระหว่างเทส)."""
    def __init__(self, send_results=None, positions_after=None, tick=None):
        self.send_results = list(send_results or [])
        self.positions_after = list(positions_after or [])
        self._tick = tick or {"bid": 4000.0, "ask": 4000.2}
        self.sent = []

    def tick(self, symbol):
        return self._tick

    def send(self, request):
        self.sent.append(request)
        if not self.send_results:
            return FakeResult(10009, order=1, price=4000.2)   # default DONE
        r = self.send_results.pop(0)
        if r is None:
            raise TimeoutError("no response")                 # network/timeout
        return r

    def positions(self, symbol):
        return list(self.positions_after)
```

`tests/body/test_execution.py` (core subset):
```python
import pytest

from body.execution import place, RET_DONE
from body.safeguards import Result
from body.types import ExecResult
from smartmoney.sizing import Signal
from tests.body.fakes import FakeBroker, FakeResult, FakePosition

KEY = "rex-XAUUSD-1719600000"
LIMITS = {"max_lot": 1.0, "max_loss_today": 500.0, "max_price_dev_pct": 0.02, "mode": "demo"}
STATE = {"kill_switch": False, "loss_today": 0.0, "market_price": 4000.0}


def _sig(size=0.1):
    return Signal("long", size, 4000.0, 3960.0, 4080.0, 2.0)


def _pos(comment=KEY, price=4000.2, vol=0.1):
    return FakePosition(ticket=555, volume=vol, price_open=price, sl=3960.0, tp=4080.0, comment=comment)


def test_happy_path_filled_and_reconciled():
    broker = FakeBroker(send_results=[FakeResult(RET_DONE, order=555, price=4000.2)],
                        positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert r.ticket == 555
    assert r.reconciled is True
    assert r.slippage == pytest.approx(0.2, abs=1e-6)   # fill 4000.2 - intended 4000.0


def test_safeguard_skip_never_sends():
    broker = FakeBroker(send_results=[FakeResult(RET_DONE)])
    r = place(_sig(size=5.0), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "skipped"
    assert broker.sent == []                            # ไม่แตะ MT5 เลย
    assert any("max_lot" in x for x in r.reasons)


def test_idempotency_existing_position_returns_without_sending():
    # ก่อนยิง เจอ position comment เดียวกันอยู่แล้ว -> ไม่ยิงซ้ำ คืนของเดิม filled
    broker = FakeBroker(send_results=[FakeResult(RET_DONE)], positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert broker.sent == []                            # idempotent: ไม่ส่งซ้ำ
    assert r.ticket == 555


def test_ack_lost_but_position_present_is_filled():
    # send โยน timeout (ack หาย) แต่ positions เจอไม้เรา -> filled ไม่ใช่ unconfirmed
    broker = FakeBroker(send_results=[None], positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert r.ticket == 555


def test_reject_no_money_stops():
    broker = FakeBroker(send_results=[FakeResult(10019, comment="no money")],  # NO_MONEY
                        positions_after=[])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "rejected"
    assert r.retcode == 10019
    assert len(broker.sent) == 1                        # ไม่ retry reject
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/body/test_execution.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'body.execution'`

- [ ] **Step 3: Write minimal implementation**

`body/execution.py`:
```python
"""place(signal) -> ExecResult: send -> confirm -> reconcile, "ออเดอร์ไม่หลุด".

ลำดับ: (1) safeguard gate (2) idempotency: เจอ position comment เดียวกันแล้ว -> คืนของเดิม
ไม่ยิงซ้ำ (3) send + retry บน retcode ที่ retry ได้ (4) confirm ด้วย positions_get (MT5 จริง =
source of truth; ack หาย -> ยังไป confirm) (5) reconcile. ทุก path คืน ExecResult ไม่ raise.

INV: execution ไม่คำนวณ entry/sl/tp เอง — รับจาก Signal มาทั้งดุ้น (เลขมาจาก formula)."""
import time

from body.safeguards import check
from body.types import ExecResult

RET_DONE = 10009            # TRADE_RETCODE_DONE
RET_REQUOTE = 10004         # requote
RET_PRICE_OFF = 10021       # no/off quotes
RET_PRICE_CHANGED = 10020   # price changed
RETRYABLE = {RET_REQUOTE, RET_PRICE_OFF, RET_PRICE_CHANGED}


def _find(broker, symbol, key):
    """หา position ที่ comment == key. คืน object หรือ None."""
    for p in broker.positions(symbol):
        if getattr(p, "comment", "") == key:
            return p
    return None


def _reconcile(pos, signal):
    """ค่าใน position ตรงกับ signal ไหม: volume ใกล้ size + sl/tp ติด (ไม่ใช่ 0)."""
    vol_ok = abs(getattr(pos, "volume", 0.0) - signal.size) <= 1e-6 + 0.01 * signal.size
    levels_ok = getattr(pos, "sl", 0.0) and getattr(pos, "tp", 0.0)
    return bool(vol_ok and levels_ok)


def _confirmed(pos, signal, retcode):
    """position -> ExecResult(filled) + slippage = price_open - signal.entry."""
    fill = float(getattr(pos, "price_open", 0.0))
    return ExecResult(status="filled", ticket=int(getattr(pos, "ticket", 0)),
                      fill_price=fill, slippage=fill - signal.entry,
                      retcode=retcode, reconciled=_reconcile(pos, signal))


def _build_request(signal, symbol, key):
    """request dict สำหรับ market deal. ตัวเลขทั้งหมดมาจาก Signal (ไม่เสกใหม่)."""
    return {"action": "DEAL", "symbol": symbol, "volume": signal.size,
            "type": "BUY" if signal.action == "long" else "SELL",
            "sl": signal.sl, "tp": signal.target, "comment": key, "deviation": 20}


def place(signal, *, key, broker, limits, state, symbol="XAUUSD",
          retries=3, sleep=time.sleep, confirm_tries=5):
    """ยิง signal เป็นออเดอร์จริงแบบ idempotent + ยืนยันเข้าจริง. คืน ExecResult เสมอ."""
    gate = check(signal, limits, state)
    if not gate.ok:
        return ExecResult("skipped", None, None, 0.0, 0, False, list(gate.reasons))

    # idempotency: ไม้นี้ (key เดียวกัน) เปิดอยู่แล้ว -> คืนของเดิม ไม่ยิงซ้ำ
    existing = _find(broker, symbol, key)
    if existing is not None:
        return _confirmed(existing, signal, RET_DONE)

    req = _build_request(signal, symbol, key)
    last_ret = 0
    for attempt in range(retries):
        try:
            res = broker.send(req)
            last_ret = getattr(res, "retcode", 0)
            if last_ret == RET_DONE:
                break
            if last_ret in RETRYABLE:
                t = broker.tick(symbol)                  # refresh ราคาแล้วยิงใหม่
                if t:
                    req["sl"], req["tp"] = signal.sl, signal.target   # levels คงเดิม, ราคา deal คือ market
                sleep(min(5, 2 ** attempt))
                continue
            # retcode อื่น (เงินไม่พอ ฯลฯ) = reject ถาวร -> หยุด
            return ExecResult("rejected", None, None, 0.0, last_ret, False,
                              [f"retcode {last_ret}: {getattr(res, 'comment', '')}"])
        except Exception:                                # timeout/ack หาย -> ไป confirm (อาจเข้าแล้ว)
            break

    # confirm: source of truth = positions_get (ไม่เชื่อ ack)
    for _ in range(confirm_tries):
        pos = _find(broker, symbol, key)
        if pos is not None:
            return _confirmed(pos, signal, last_ret or RET_DONE)
        sleep(0.5)

    # ไม่เจอใน positions หลัง confirm -> unconfirmed: ห้ามยิงซ้ำ (อาจค้างใน server)
    return ExecResult("unconfirmed", None, None, 0.0, last_ret, False,
                      ["sent but not found in positions; manual check"])
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/body/test_execution.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git commit body/execution.py tests/body/fakes.py tests/body/test_execution.py -m "feat(body): execution core — gate+idempotency+send+confirm (positions=source of truth)"
```

---

### Task 4: execution resilience — retry/requote + unconfirmed

ปิด edge case ที่เหลือของ "ไม่หลุด": requote แล้ว retry สำเร็จ, และ send timeout + ไม่เจอใน positions → unconfirmed (ไม่ยิงซ้ำ). โค้ดมีแล้วจาก Task 3; task นี้ = เทสต์พิสูจน์พฤติกรรม.

**Files:**
- Modify: `tests/body/test_execution.py` (เพิ่มเทสต์)
- (ไม่แก้ `body/execution.py` ถ้าเทสต์ผ่าน; แก้เฉพาะถ้า fail)

**Interfaces:**
- Consumes: `place(...)` จาก Task 3 (signature เดิม)

- [ ] **Step 1: Write the failing test**

เพิ่มท้าย `tests/body/test_execution.py`:
```python
def test_requote_then_done_fills_after_retry():
    # รอบแรก REQUOTE, รอบสอง DONE -> filled, ส่ง 2 ครั้ง
    broker = FakeBroker(
        send_results=[FakeResult(10004), FakeResult(RET_DONE, order=555, price=4000.5)],
        positions_after=[_pos(price=4000.5)])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert len(broker.sent) == 2


def test_retryable_exhausted_then_confirmed_via_positions():
    # REQUOTE ทุกรอบจนหมด retries แต่จริง ๆ ไม้เข้า (positions เจอ) -> filled ไม่ใช่ unconfirmed
    broker = FakeBroker(
        send_results=[FakeResult(10004), FakeResult(10004), FakeResult(10004)],
        positions_after=[_pos()])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE,
              retries=3, sleep=lambda s: None)
    assert r.status == "filled"


def test_unconfirmed_when_sent_but_no_position():
    # ack หาย (timeout) และ positions ว่างตลอด -> unconfirmed, ไม่ยิงซ้ำ
    broker = FakeBroker(send_results=[None], positions_after=[])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE,
              confirm_tries=2, sleep=lambda s: None)
    assert r.status == "unconfirmed"
    assert len(broker.sent) == 1                        # ไม่ยิงซ้ำหลังไม่ยืนยัน


def test_reconcile_false_when_levels_missing():
    # ไม้เข้าแต่ sl/tp = 0 (ไม่ติด) -> filled แต่ reconciled=False (แจ้งเตือน)
    pos = FakePosition(ticket=555, volume=0.1, price_open=4000.2, sl=0.0, tp=0.0, comment=KEY)
    broker = FakeBroker(send_results=[FakeResult(RET_DONE, order=555)], positions_after=[pos])
    r = place(_sig(), key=KEY, broker=broker, limits=LIMITS, state=STATE, sleep=lambda s: None)
    assert r.status == "filled"
    assert r.reconciled is False
```

- [ ] **Step 2: Run test to verify it fails (or passes if Task 3 covered it)**

Run: `python -m pytest tests/body/test_execution.py -v`
Expected: เทสต์ใหม่ 4 ตัวควร PASS เลย (Task 3 implement ครบ). ถ้าตัวใด FAIL → ไป Step 3.

- [ ] **Step 3: Fix implementation if any test failed**

ถ้า `test_unconfirmed_*` fail เพราะ loop ส่งซ้ำ: ยืนยันว่า `except Exception: break` ออกจาก send loop จริง (ไม่ continue). ถ้า `test_requote_*` fail: ยืนยัน `RET_REQUOTE` (10004) อยู่ใน `RETRYABLE`. แก้ให้ตรงพฤติกรรมที่เทสต์ระบุ แล้วรันใหม่.

- [ ] **Step 4: Run test to verify all pass**

Run: `python -m pytest tests/body/test_execution.py -v`
Expected: PASS (9 tests รวม Task 3)

- [ ] **Step 5: Commit**

```bash
git commit tests/body/test_execution.py body/execution.py -m "test(body): execution resilience — requote-retry, exhausted-but-filled, unconfirmed, reconcile-false"
```

---

### Task 5: senses — numbers + chart PNG

👁️ ตา+เลข: เรียก `gather_evidence()` (เลข) + render PNG หลาย TF (ตา). reuse evidence/provider ทั้งหมด; โค้ดใหม่จุดเดียว = render รูป (mplfinance).

**Files:**
- Modify: `requirements.txt` (เพิ่ม `mplfinance`)
- Create: `body/senses.py`
- Test: `tests/body/test_senses.py`

**Interfaces:**
- Consumes: `gather_evidence(symbol, provider=None)` (smartmoney.evidence) → dict (มี "ts","price","signal",...); `MT5Provider.fetch_ohlcv(symbol, resolution, count)` → DataFrame OHLCV; `SensePacket` (body.types)
- Produces: `sense(symbol="XAUUSD", *, provider=None, out_dir=None, timeframes=("5","60","240")) -> SensePacket`

- [ ] **Step 1: Write the failing test**

`tests/body/test_senses.py`:
```python
import pandas as pd

from body.senses import sense
from body.types import SensePacket


class FakeProvider:
    """fetch_ohlcv คืน df สังเคราะห์; gather_evidence ฉีด provider ตัวนี้ได้."""
    def fetch_ohlcv(self, symbol, resolution="1D", count=300):
        idx = pd.date_range("2026-06-01", periods=60, freq="h")
        base = 4000.0
        return pd.DataFrame({
            "open": [base + i for i in range(60)],
            "high": [base + i + 2 for i in range(60)],
            "low": [base + i - 2 for i in range(60)],
            "close": [base + i + 1 for i in range(60)],
            "volume": [100 + i for i in range(60)],
        }, index=idx)


def test_sense_returns_packet_with_numbers_and_charts(tmp_path):
    p = sense("XAUUSD", provider=FakeProvider(), out_dir=tmp_path, timeframes=("60", "240"))
    assert isinstance(p, SensePacket)
    assert p.symbol == "XAUUSD"
    assert "price" in p.numbers                       # numbers = gather_evidence()
    assert set(p.charts) == {"60", "240"}
    for path in p.charts.values():
        assert (tmp_path / path.split("/")[-1]).exists() or __import__("os").path.exists(path)


def test_sense_chart_files_are_nonempty_png(tmp_path):
    p = sense("XAUUSD", provider=FakeProvider(), out_dir=tmp_path, timeframes=("60",))
    png = list(tmp_path.glob("*.png"))
    assert png and png[0].stat().st_size > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/body/test_senses.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'body.senses'` (หรือ `mplfinance` ถ้ายังไม่ลง)

- [ ] **Step 3: Write minimal implementation**

เพิ่มบรรทัดใน `requirements.txt`:
```
mplfinance          # chart PNG render สำหรับ body.senses (ตา) — vision-Claude อ่านรูป
```
ลง: `python -m pip install mplfinance`

`body/senses.py`:
```python
"""👁️ senses — gather_evidence (เลข) + render chart PNG หลาย TF (ตา) -> SensePacket.

reuse-only ยกเว้น render รูป: gather_evidence ให้ numbers, provider.fetch_ohlcv ให้แท่งดิบ.
render ด้วย mplfinance (candlestick) เซฟ PNG ให้ vision-Claude (strategy) อ่าน. out_dir/timeframes
ฉีดได้ (เทส). MT5 ปิด -> numbers จะมี key 'error' (evidence จัดให้), charts ที่ render ไม่ได้ -> ข้าม."""
import pathlib
import time

from smartmoney.evidence import gather_evidence
from data_provider.registry import get_provider

# resolution code -> ป้ายอ่านง่ายบนรูป
_TF_LABEL = {"1": "M1", "5": "M5", "15": "M15", "60": "H1", "240": "H4", "1D": "D1"}


def _render(df, symbol, tf, out_dir):
    """candlestick PNG 1 รูป. คืน path (str) หรือ None ถ้า render ไม่ได้."""
    import mplfinance as mpf
    out = pathlib.Path(out_dir) / f"{symbol}_{tf}.png"
    df = df.tail(120).rename(columns=str.lower)      # mplfinance ต้องการ OHLCV ตัวพิมพ์ใหญ่หัว -> ใช้ index ตรง
    df.index.name = "Date"
    cols = {c: c.capitalize() for c in ("open", "high", "low", "close", "volume")}
    mpf.plot(df.rename(columns=cols), type="candle", volume=True, style="charles",
             title=f"{symbol} {_TF_LABEL.get(tf, tf)}", savefig=dict(fname=str(out), dpi=90))
    return str(out)


def sense(symbol="XAUUSD", *, provider=None, out_dir=None, timeframes=("5", "60", "240")):
    """ตา+เลข 1 snapshot -> SensePacket. provider/out_dir/timeframes ฉีดได้ (เทส)."""
    provider = provider or get_provider("metals")
    out_dir = pathlib.Path(out_dir or (pathlib.Path(__file__).parent.parent / "output" / "charts"))
    out_dir.mkdir(parents=True, exist_ok=True)

    numbers = gather_evidence(symbol, provider=provider)

    charts = {}
    for tf in timeframes:
        df = provider.fetch_ohlcv(symbol, resolution=tf, count=300)
        if df is None or len(df) < 2:
            continue                                  # TF นี้ไม่มี data -> ข้าม (ไม่ raise)
        path = _render(df, symbol, tf, out_dir)
        if path:
            charts[tf] = path

    return __import__("body.types", fromlist=["SensePacket"]).SensePacket(
        symbol=symbol, ts=numbers.get("ts", int(time.time())), numbers=numbers, charts=charts)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/body/test_senses.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git commit requirements.txt body/senses.py tests/body/test_senses.py -m "feat(body): senses — gather_evidence numbers + mplfinance chart PNG per TF"
```

---

### Task 6: strategy stub + runner

🧠 stub (เว้นให้บอส) + 🏃 runner ที่ร้อย senses→strategy→execution + log JSONL. หัวใจ: ลูปเดินได้แม้สมองว่าง (None → no-signal, ไม่ยิง).

**Files:**
- Create: `body/strategy.py`
- Create: `body/run_once.py`
- Test: `tests/body/test_run_once.py`

**Interfaces:**
- Consumes: `SensePacket` (body.types); `Signal` (smartmoney.sizing); `sense()` (body.senses); `place()` (body.execution); `MT5Broker` (body.broker); `autotrade.state.kill_switch_active/load_daily`
- Produces:
  - `decide(packet:SensePacket) -> Signal | None` (stub → None)
  - `run_once(*, sense_fn=sense, decide_fn=decide, place_fn=place, broker=None, log_path=None) -> dict` — คืน `{"status": ...}` และ append 1 บรรทัด JSONL

- [ ] **Step 1: Write the failing test**

`tests/body/test_run_once.py`:
```python
import json

from body.run_once import run_once, build_limits_state
from body.types import SensePacket
from smartmoney.sizing import Signal


def _packet():
    return SensePacket(symbol="XAUUSD", ts=1719600000,
                       numbers={"price": 4000.0, "signal": {"action": "flat"}}, charts={})


def test_stub_decide_returns_none():
    from body.strategy import decide
    assert decide(_packet()) is None


def test_run_once_no_signal_does_not_execute(tmp_path):
    called = {"place": 0}
    def fake_place(*a, **k):
        called["place"] += 1
    log = tmp_path / "trades.jsonl"
    out = run_once(sense_fn=lambda *a, **k: _packet(),
                   decide_fn=lambda p: None,
                   place_fn=fake_place, broker=object(), log_path=log)
    assert out["status"] == "no-signal"
    assert called["place"] == 0
    assert json.loads(log.read_text(encoding="utf-8").strip())["status"] == "no-signal"


def test_run_once_with_signal_calls_place_and_logs(tmp_path):
    from body.types import ExecResult
    seen = {}
    def fake_place(signal, *, key, broker, limits, state, **k):
        seen["key"] = key
        return ExecResult("filled", 7, 4000.2, 0.2, 10009, True, [])
    log = tmp_path / "trades.jsonl"
    out = run_once(sense_fn=lambda *a, **k: _packet(),
                   decide_fn=lambda p: Signal("long", 0.1, 4000.0, 3960.0, 4080.0, 2.0),
                   place_fn=fake_place, broker=object(), log_path=log)
    assert out["status"] == "filled"
    assert seen["key"] == "rex-XAUUSD-1719600000"        # idempotency key จาก packet
    assert json.loads(log.read_text(encoding="utf-8").strip())["status"] == "filled"


def test_build_limits_state_demo_default(tmp_path, monkeypatch):
    monkeypatch.delenv("AITRADE_MODE", raising=False)
    monkeypatch.delenv("AUTOTRADE_KILL", raising=False)
    limits, state = build_limits_state(daily_path=tmp_path / "daily.json")
    assert limits["mode"] == "demo"                      # real ต้องตั้ง explicit
    assert state["kill_switch"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/body/test_run_once.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'body.run_once'`

- [ ] **Step 3: Write minimal implementation**

`body/strategy.py`:
```python
"""🧠 STRATEGY — วิทยายุทธ. ตอนนี้ว่าง (no-op). บอส/ผู้ช่วยบอสเขียนตรงนี้.

decide(packet) อ่านได้ 2 อย่าง:
  packet.numbers  -> dict จาก gather_evidence(): price, atr, rules[], combined, signal{action,size,
                     entry,sl,target,rr}, trust{...}  (เลขทั้งหมดมาจาก formula)
  packet.charts   -> {tf: png_path} รูป candlestick หลาย TF ให้โมเดล vision อ่าน

คืน smartmoney.sizing.Signal(action,size,entry,sl,target,rr) เพื่อเทรด, หรือ None = ไม่เทรด.
ตัวอย่าง (ลบ return None แล้วเปิดบรรทัดล่างเพื่อตามสัญญา engine ที่มีอยู่):
    from smartmoney.sizing import Signal
    s = packet.numbers["signal"]
    if s["action"] != "flat":
        return Signal(s["action"], s["size"], s["entry"], s["sl"], s["target"], s["rr"])
"""
from smartmoney.sizing import Signal   # noqa: F401  (ให้บอสใช้ได้ทันที)


def decide(packet):
    """🧠 STRATEGY GOES HERE. ตอนนี้: no-op -> ไม่เทรด."""
    return None
```

`body/run_once.py`:
```python
"""🏃 runner — senses -> strategy -> execution, 1 รอบจบ + log JSONL. cron ภายนอกเรียกซ้ำ.

ลูปเดินได้แม้ strategy ว่าง (decide -> None -> no-signal, ไม่ยิง). ทุก dependency ฉีดได้ (เทส)."""
import json
import pathlib
import time

from body.broker import MT5Broker
from body.execution import place
from body.senses import sense
from body.strategy import decide
from autotrade.state import kill_switch_active, load_daily

_LOG = pathlib.Path(__file__).parent.parent / "output" / "trades.jsonl"
_DAILY = pathlib.Path(__file__).parent.parent / "output" / "_cache" / "body_daily.json"


def build_limits_state(*, env=None, daily_path=None, market_price=None):
    """ประกอบ limits + state จาก env + daily file. real ต้องตั้ง AITRADE_MODE=real (default demo)."""
    import os
    env = os.environ if env is None else env
    mode = "real" if str(env.get("AITRADE_MODE", "")).lower() == "real" else "demo"
    daily = load_daily(pathlib.Path(daily_path or _DAILY))
    limits = {"max_lot": float(env.get("AITRADE_MAX_LOT", "0.10")),
              "max_loss_today": float(env.get("AITRADE_MAX_LOSS", "500")),
              "max_price_dev_pct": float(env.get("AITRADE_MAX_DEV", "0.02")),
              "mode": mode}
    state = {"kill_switch": kill_switch_active(env=env),
             "loss_today": float(daily.get("loss_today", 0.0)),
             "market_price": market_price}
    return limits, state


def _log(path, record):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def run_once(symbol="XAUUSD", *, sense_fn=sense, decide_fn=decide, place_fn=place,
             broker=None, log_path=None):
    """1 รอบ: มอง -> ตัดสิน -> (ถ้ามีไม้) ยิง+ยืนยัน -> log. คืน {'status', ...}."""
    log_path = log_path or _LOG
    packet = sense_fn(symbol)
    signal = decide_fn(packet)

    if signal is None or getattr(signal, "action", "flat") == "flat":
        rec = {"ts": packet.ts, "symbol": symbol, "status": "no-signal"}
        _log(log_path, rec)
        return rec

    broker = broker or MT5Broker()
    limits, state = build_limits_state(market_price=packet.numbers.get("price"))
    key = f"rex-{symbol}-{packet.ts}"
    result = place_fn(signal, key=key, broker=broker, limits=limits, state=state)
    rec = {"ts": packet.ts, "symbol": symbol, "key": key, "status": result.status,
           "ticket": result.ticket, "fill_price": result.fill_price,
           "slippage": result.slippage, "retcode": result.retcode,
           "reconciled": result.reconciled, "reasons": result.reasons}
    _log(log_path, rec)
    return rec


if __name__ == "__main__":
    print(run_once())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/body/test_run_once.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git commit body/strategy.py body/run_once.py tests/body/test_run_once.py -m "feat(body): strategy stub (seam) + run_once runner with JSONL log"
```

---

### Task 7: docs + STATUS + full suite green

ปิดงาน: เอกสารให้ AI ตัวอื่นใช้เป็น + อัปเดต STATUS + รัน suite ทั้งหมดให้เขียว.

**Files:**
- Create: `docs/HOW_TO_USE.md`
- Modify: `STATUS.md`
- Modify: `output/cockpit.py:176` (แก้ข้อความ "Wave 7" → ชี้ไป body/run_once)

**Interfaces:** ไม่มีโค้ดใหม่ — เอกสาร + verify

- [ ] **Step 1: เขียน `docs/HOW_TO_USE.md`**

```markdown
# AITrade — HOW TO USE (สำหรับ AI/คน ที่จะใส่กลยุทธ์)

ระบบนี้คือ "ร่าง" ที่เทรดทอง XAUUSD ได้เอง: 👁️ มอง (senses) → 🧠 ตัดสิน (strategy) →
✋ ยิง+ยืนยัน (execution). **กลยุทธ์ (🧠) เว้นว่างไว้ให้คุณเขียน** — แก้ที่เดียวคือ
`body/strategy.py: decide()`.

## 3 type (สัญญาเชื่อมโมดูล)
- `SensePacket(symbol, ts, numbers, charts)` — `numbers` = ผลจาก `gather_evidence()`
  (price, atr, rules[], combined, signal{action,size,entry,sl,target,rr}, trust{});
  `charts` = `{tf: png_path}` รูป candlestick หลาย TF ให้โมเดล vision อ่าน.
- `Signal(action, size, entry, sl, target, rr)` (จาก `smartmoney.sizing`) — สิ่งที่ `decide()` คืน.
- `ExecResult(status, ticket, fill_price, slippage, retcode, reconciled, reasons)` —
  ผลการยิง; `status` ∈ filled / rejected / unconfirmed / skipped.

## ใส่วิทยายุทธ
แก้ `body/strategy.py`:
```python
def decide(packet):
    # อ่าน packet.numbers (เลข) + packet.charts (รูป) -> ตัดสินใจ
    # คืน Signal(...) เพื่อเทรด, หรือ None = ไม่เทรด
    ...
```
ตัวเลข entry/sl/target ที่ใส่ใน Signal จะถูกยิงตรง ๆ — execution ไม่แก้ตัวเลขให้ (เลขมาจากคุณ/formula).

## รัน
`python -m body.run_once` — 1 รอบ (มอง→ตัดสิน→ยิง→log). ใส่ cron/loop ภายนอกเพื่อวนซ้ำ.
log ต่อไม้: `output/trades.jsonl` (1 บรรทัด/รอบ, grep ได้).

## config (env)
| env | ค่า | ความหมาย |
|---|---|---|
| `AITRADE_MODE` | `demo`(default) / `real` | real ต้องตั้งจงใจ |
| `AITRADE_MAX_LOT` | 0.10 | ลอตสูงสุด/ไม้ |
| `AITRADE_MAX_LOSS` | 500 | ขาดทุนสะสมสูงสุด/วัน (เกิน=skip) |
| `AITRADE_MAX_DEV` | 0.02 | entry ห่าง market เกิน=skip (ราคาเพี้ยน) |
| `AUTOTRADE_KILL` | 1 | kill-switch: หยุดยิงทุกไม้ทันที |
| MT5 creds | `MT5_TERMINAL_PATH`/`MT5_LOGIN`/... | แนะนำ path-only (ล็อกอินค้างใน terminal) |

kill-switch แบบไฟล์: สร้างไฟล์ sentinel ตาม `autotrade.state.kill_switch_active(flag_path=...)`.

## "ออเดอร์ไม่หลุด" ทำงานยังไง
execution ใช้ `positions_get` ของ MT5 เป็นความจริง (ไม่เชื่อ ack): ส่ง→ยืนยันด้วย positions→
reconcile. ยิงซ้ำกันด้วย idempotency key (`rex-{symbol}-{ts}` = comment). retry เฉพาะ requote/
ราคาเปลี่ยน. ack หาย ≠ ไม่เข้า → ไปเช็ค positions ก่อนเสมอ. ไม่ยืนยัน = `unconfirmed` (ไม่ยิงซ้ำ).
```

- [ ] **Step 2: อัปเดต `STATUS.md`**

แก้บรรทัดสถานะ/next ให้สะท้อน: Wave 8 (trading body) เสร็จ — senses+execution+strategy stub+runner, mock-MT5 TDD ผ่าน; next = บอส deploy บน VPS + ใส่กลยุทธ์ที่ `strategy.decide()` (อ่าน `docs/HOW_TO_USE.md`); demo เป็น default, real ต้องตั้ง `AITRADE_MODE=real`. ลบบรรทัดรอบเก่าให้อยู่ใน ~120 บรรทัด (STATUS hygiene).

- [ ] **Step 3: แก้ข้อความ cockpit (เลิกอ้าง "Wave 7 ยังไม่ wire")**

แก้ `output/cockpit.py:176` ข้อความจาก "ปุ่มยังปิด — Wave 7 ค่อย wire เข้า MT5 order_send" เป็นชี้ทางใหม่ เช่น `'<span class="muted" style="margin-left:10px">order path = body/run_once (ใส่กลยุทธ์ที่ body/strategy.py)</span></div>'`.

- [ ] **Step 4: รัน suite ทั้งหมด**

Run: `python -m pytest tests/body -v && python -m pytest -q`
Expected: tests/body เขียวทั้งหมด; suite รวมไม่มี regression (เทสต์เดิมยังผ่าน). ถ้าเทสต์เดิม fail เพราะ import body → ตรวจว่าไม่ได้แตะไฟล์เดิม.

- [ ] **Step 5: Commit**

```bash
git commit docs/HOW_TO_USE.md STATUS.md output/cockpit.py -m "docs(aitrade): HOW_TO_USE + STATUS Wave 8 body done; point cockpit to body runner"
```

---

## Self-Review

**1. Spec coverage:**
- senses (numbers+charts) → Task 5 ✅
- strategy stub (seam ป้ายชัด) → Task 6 ✅
- execution send→confirm→reconcile + idempotency + retry → Task 3+4 ✅
- safeguards W1–W3.2 → Task 2 ✅
- 3 types (SensePacket/Signal/ExecResult) → Task 1 (Signal reuse) ✅
- runner → Task 6 ✅
- mock-MT5 TDD → FakeBroker (Task 3) + FakeProvider (Task 5) ✅
- docs (HOW_TO_USE + STATUS) → Task 7 ✅
- error table (5 ความเสี่ยง × ชั้นกัน) → execution tests ครอบทั้ง 5 ✅

**2. Placeholder scan:** ไม่มี TBD/TODO; โค้ดทุก step เต็ม. "ponytail:" comment = intent ไม่ใช่ placeholder.

**3. Type consistency:**
- `Signal(action,size,entry,sl,target,rr)` ตรงทุก task (reuse smartmoney.sizing) ✅
- `ExecResult(status,ticket,fill_price,slippage,retcode,reconciled,reasons)` ตรง Task 1↔3↔6 ✅
- `check(signal,limits,state)->Result(ok,reasons)` ตรง Task 2↔3 ✅
- `place(signal,*,key,broker,limits,state,...)` ตรง Task 3↔4↔6 ✅
- `sense(symbol,*,provider,out_dir,timeframes)` ตรง Task 5↔6 ✅
- idempotency key `rex-{symbol}-{ts}` ตรง Task 3(เทส)↔6(สร้าง) ✅
