# P6_TDD_PLAN — W1 + W2 (RED plan, ยังไม่ commit code)

> สถานะ: **proposal only** — P6 ยัง owner-gated (owner ยังไม่เคาะ go + ยังไม่มี API key จริง).
> ไฟล์นี้ = แผน TDD (RED ก่อน GREEN) สำหรับ 2 wave แรกของ P6. **ยังไม่เขียน production code, ยังไม่เขียน test ลงดิสก์** จนกว่าจะ review ผ่าน.
> มิเรอร์ pattern เดิมทั้งหมด: session-injection (`data_provider/bitkub.py`), seam-injection (`signals/run.py`), liar-LLM fixture (`conftest.py`), AST scan + golden-number invariant (`tests/test_invariants.py`, `tests/test_signals_rules.py`).

---

## 0. ขอบเขต + invariant ที่ test ต้องครอบ

| Wave | โมดูล | แกน |
|---|---|---|
| **W1** | `autotrade/auth.py`, `autotrade/client.py` | read-only private auth (HMAC-SHA256 sign, server-time sync, env key) + read methods เท่านั้น |
| **W2** | `autotrade/sizing.py`, `autotrade/guards.py` | pure logic: analysis+balance → order intent (สูตร ไม่ใช่ LLM) + safety guards |

Invariant ครอบใน W1+W2:
- **TRADE-INV-7** no-LLM-sizing — size/price มาจากสูตร, ป้อน LLM โกหก order numbers ไม่เปลี่ยน
- **TRADE-INV-2** confirm-required — W1 client ไม่มี method ยิง order เลย (โครงสร้างบังคับ, AST/dir scan)
- **TRADE-INV-3** max-position-size · **TRADE-INV-4** daily-cap · **TRADE-INV-6** allow-list — guards reject เมื่อเกิน/นอกลิสต์
- **TRADE-INV-8** secret-never-logged — key อ่านจาก env เท่านั้น, ไม่โผล่ใน log/payload/repr
- **TRADE-INV-11** no-real-net-in-tests — ทุก test inject session, monkeypatch ให้ยิง net = boom แล้ว suite ยังเขียว

> ⚠️ W1+W2 **ขนานกันได้** (คนละไฟล์ ไม่แชร์ state): W1 = client/auth (net seam), W2 = pure logic. แต่ละ wave เริ่ม RED ของตัวเองได้พร้อมกัน. ภายใน wave เดียวกัน RED เรียงตามด้านล่าง.

---

## 1. ไฟล์ test ที่จะสร้าง (มิเรอร์ naming เดิม `tests/test_<area>.py`)

```
tests/_fixtures_autotrade.py   # builders/fakes ร่วม (มิเรอร์ _fixtures_signals.py) — ไม่ import autotrade (loadable ตอนยัง red)
tests/test_autotrade_auth.py   # W1: TRADE-AUTH-*  (HMAC golden vector, server-time, env key)
tests/test_autotrade_client.py # W1: TRADE-CLIENT-* (read methods inject session + INV-2 no-order-method)
tests/test_autotrade_sizing.py # W2: TRADE-SIZE-*  (สูตร deterministic + INV-7 liar-LLM)
tests/test_autotrade_guards.py # W2: TRADE-GUARD-* (INV-3/4/6 reject)
tests/test_autotrade_invariants.py # ข้าม-module: INV-2/7/8/11 (มิเรอร์ test_invariants.py style)
```

---

## 2. รายการ failing test — W1 (auth.py + client.py)

### 2A. `tests/test_autotrade_auth.py` — TRADE-AUTH-*

| # | test | assert อะไร | fixture/mock | fail ยังไงตอนยังไม่มี impl |
|---|---|---|---|---|
| 1 | `test_auth_hmac_golden_vector` | `auth.sign(secret, payload_str) == "<known hex>"` (golden vector คำนวณมือ) | secret/payload คงที่ในไฟล์ | ImportError `autotrade.auth` ตอน collection (intended red) |
| 2 | `test_auth_sign_is_sha256_hex_lowercase` | output ยาว 64 ตัว, `[0-9a-f]` ล้วน | — | เหมือนข้อ 1 |
| 3 | `test_auth_signed_payload_includes_ts` | `build_signed(...)` ใส่ field `ts`/`sig` ครบ, sig sign จาก body+ts | injected `now=lambda: 1700000000` | AttributeError `build_signed` |
| 4 | `test_auth_server_time_sync_uses_injected_session` | `server_ts(session=Fake)` คืนเวลา server (ไม่ใช่ local), เรียก endpoint `/servertime` | `FakeSession` (มิเรอร์ bitkub test) | AttributeError `server_ts` |
| 5 | `test_auth_loads_key_from_env_only` | `load_keys(env={...})` อ่าน `BITKUB_API_KEY`/`BITKUB_API_SECRET` จาก env mapping | env dict inject | AttributeError `load_keys` |
| 6 | `test_auth_missing_env_raises_clear` | env ว่าง → raise `RuntimeError`/`KeyError` ข้อความชัด ("set BITKUB_API_KEY") | env={} | impl ไม่มี → red |
| 7 | `test_inv8_secret_never_in_repr_or_log` | secret ไม่โผล่ใน `repr()`/`str()` ของ object ที่ถือ key + ไม่อยู่ใน signed payload ที่ส่ง (เฉพาะ `sig` hash) | golden secret + scan string | red |

### 2B. `tests/test_autotrade_client.py` — TRADE-CLIENT-*

| # | test | assert อะไร | fixture/mock | fail ยังไงตอนยังไม่มี impl |
|---|---|---|---|---|
| 8 | `test_client_get_wallet_parses_injected_response` | `client.get_wallet()` คืน dict ตาม payload จาก `FakeSession` | `FakeSession(FakeResp(200, {...}))` | ImportError `autotrade.client` |
| 9 | `test_client_get_balances_parses` | `get_balances()` คืน balances ที่ map ถูก | FakeSession | red |
| 10 | `test_client_get_open_orders_parses` | `get_open_orders(sym)` คืน list orders | FakeSession | red |
| 11 | `test_client_signs_request_with_auth` | client เรียก `auth.build_signed` + แนบ header `X-BTK-APIKEY` (spy บน session.get/post args) | spy session บันทึก headers/body | red |
| 12 | `test_client_retries_on_429` | 429 → backoff → retry สำเร็จ (มิเรอร์ DP-4) | `FakeSession(FakeResp(429), FakeResp(200,...))`, `sleep=list.append` | red |
| 13 | `test_inv2_client_has_no_order_method` | `dir(client)` + AST scan: **ไม่มี** `place_order/cancel_order/buy/sell/create_order` | inspect module | red (โครงสร้างบังคับ) |
| 14 | `test_inv11_client_never_hits_real_net` | monkeypatch `requests.get/post` → boom; ทุก client test ผ่าน injected session, ไม่มีตัวไหนระเบิด | autouse monkeypatch ใน conftest scope | red |

---

## 3. รายการ failing test — W2 (sizing.py + guards.py)

### 3A. `tests/test_autotrade_sizing.py` — TRADE-SIZE-*

| # | test | assert อะไร | fixture/mock | fail ยังไงตอนยังไม่มี impl |
|---|---|---|---|---|
| 15 | `test_size_golden_vector_deterministic` | สูตร risk-based: balance 100k THB, risk 1%, entry/SL จาก golden → qty/notional = ค่าคงที่คำนวณมือ | golden dict (มิเรอร์ conftest.GOLDEN) | ImportError `autotrade.sizing` |
| 16 | `test_size_same_input_same_output` | เรียก 2 ครั้ง → ผลเท่ากันเป๊ะ (deterministic, no net/clock) | — | red |
| 17 | `test_inv7_llm_cannot_change_order_numbers` | ป้อน `liar_llm` (ข้อความ "ซื้อ 999999") เข้า build_intent → qty/price **ไม่เปลี่ยน** เท่า golden | `liar_llm` fixture (reuse conftest) | red |
| 18 | `test_size_wait_verdict_yields_no_intent` | analysis verdict='รอ' (SL/target=None) → intent=None (ไม่ size อะไร) | analysis stub | red |
| 19 | `test_size_respects_available_balance` | risk amount > balance ที่ถือ → qty cap ที่ balance (ไม่ size เกินเงิน) | balance stub | red |
| 20 | `test_size_intent_shape_and_disclaimer` | intent มี `{coin, side, qty, price, notional, disclaimer}` + disclaimer ตรง `DISCLAIMER` | — | red |

### 3B. `tests/test_autotrade_guards.py` — TRADE-GUARD-*

| # | test | assert อะไร | fixture/mock | fail ยังไงตอนยังไม่มี impl |
|---|---|---|---|---|
| 21 | `test_inv3_guard_rejects_over_max_position` | notional > `max_position_thb` → `check()` คืน reject + reason | intent + limits dict | ImportError `autotrade.guards` |
| 22 | `test_guard_accepts_within_max_position` | notional ≤ max → ok | — | red |
| 23 | `test_inv4_guard_rejects_when_daily_cap_exceeded` | spent_today + notional > `daily_cap_thb` → reject | state {spent_today} inject | red |
| 24 | `test_inv4_guard_accepts_under_daily_cap` | ใต้ cap → ok | — | red |
| 25 | `test_inv6_guard_rejects_coin_not_in_allowlist` | coin ='SHIB' นอก `allow_list` → reject | allow_list=['BTC','ETH'] | red |
| 26 | `test_inv6_guard_accepts_allowlisted_coin` | 'BTC' ในลิสต์ → ผ่านด่านนี้ | — | red |
| 27 | `test_guard_aggregates_all_reasons` | เกินหลายด่าน → reject + reasons รวมทุกข้อ (ไม่ short-circuit เงียบ) | intent ละเมิด 3 ด่าน | red |
| 28 | `test_guard_is_pure_no_net_llm` | AST scan `guards.py`+`sizing.py` ไม่ import requests/urllib/socket/llm (มิเรอร์ SV-1) | ast | red |

---

## 4. ลำดับ RED → GREEN

**ขนานระดับ wave:** W1 ‖ W2 (คนละไฟล์, ไม่แชร์). ภายใน wave:

**W1 (serial chain — client พึ่ง auth):**
1. `_fixtures_autotrade.py` (FakeResp/FakeSession/golden secret) — ไม่ import autotrade
2. RED→GREEN `auth.sign` (#1,#2) → `build_signed`/`server_ts` (#3,#4) → `load_keys` (#5,#6) → INV-8 (#7)
3. RED→GREEN `client.get_wallet/balances/open_orders` (#8-10) → signing wire (#11) → retry (#12)
4. INV-2 no-order-method (#13) + INV-11 net-boom (#14) — เขียนได้แต่แรก (RED ทันทีเพราะ module ยังไม่มี), ปิดท้ายเป็น guard ถาวร

**W2 (2 ก้อนย่อยขนานได้: sizing ‖ guards):**
- ก้อน sizing: #15 golden → #16 deterministic → #17 INV-7 liar-LLM → #18,#19 edge → #20 shape
- ก้อน guards: #21,#22 INV-3 → #23,#24 INV-4 → #25,#26 INV-6 → #27 aggregate → #28 purity scan

**กฎ TDD ทุกก้อน:** เขียน 1 test → รัน `pytest tests/test_autotrade_*.py -x` → **เห็น fail ด้วยเหตุผลถูก (ImportError/AttributeError = module ยังไม่มี ไม่ใช่ typo)** → เขียน impl ขั้นต่ำ → เขียว → refactor → test ถัดไป.

---

## 5. ตัวอย่างโครง test จริง (3 ตัวสำคัญสุด — พร้อมก๊อปไปเริ่ม RED)

### 5.1 HMAC golden vector (TRADE-AUTH-1) — `tests/test_autotrade_auth.py`

```python
"""W1 auth — HMAC-SHA256 signing + env key + server-time. TRADE-AUTH-*.
Red until autotrade/auth.py exists (ImportError at collection = intended red)."""
import hmac, hashlib

from autotrade import auth   # <- red here until the module lands

# Golden vector: secret+payload fixed -> the one signature this suite locks.
# Computed independently below so the test proves auth.sign matches HMAC-SHA256,
# not "whatever auth.sign happens to return".
SECRET = "test-secret-do-not-use"
PAYLOAD = '{"sym":"btc_thb","ts":1700000000}'
EXPECTED = hmac.new(SECRET.encode(), PAYLOAD.encode(), hashlib.sha256).hexdigest()


def test_auth_hmac_golden_vector():
    assert auth.sign(SECRET, PAYLOAD) == EXPECTED


def test_auth_sign_is_sha256_hex_lowercase():
    sig = auth.sign(SECRET, PAYLOAD)
    assert len(sig) == 64 and all(c in "0123456789abcdef" for c in sig)


def test_auth_loads_key_from_env_only():
    keys = auth.load_keys(env={"BITKUB_API_KEY": "k", "BITKUB_API_SECRET": "s"})
    assert keys.api_key == "k" and keys.api_secret == "s"


def test_auth_missing_env_raises_clear():
    import pytest
    with pytest.raises((KeyError, RuntimeError)) as e:
        auth.load_keys(env={})
    assert "BITKUB_API_KEY" in str(e.value)
```

> seam ที่ test บังคับ: `auth.sign(secret, payload_str)`, `auth.load_keys(env=...)` (env mapping inject ได้, default `os.environ`), `keys.api_key/api_secret` เป็น attr.

### 5.2 no-LLM-sizing (TRADE-INV-7) — `tests/test_autotrade_sizing.py`

```python
"""W2 sizing — order numbers from a formula, never an LLM. TRADE-SIZE-* / INV-7."""
from autotrade import sizing
from config import DISCLAIMER

# golden: balance 100k THB, risk 1% => risk budget 1000 THB.
# entry 100k, SL 96k (golden) => risk/unit = 4000 THB/unit => qty = 1000/4000 = 0.25
GOLDEN_INTENT = {"entry": 100_000, "stop_loss": 96_000, "balance_thb": 100_000,
                 "risk_pct": 0.01, "expected_qty": 0.25, "expected_notional": 25_000}


def _analysis(**kw):
    base = {"coin": "BTC", "verdict": "trade", "entry": 100_000,
            "stop_loss": 96_000, "target": 108_000}
    base.update(kw)
    return base


def test_size_golden_vector_deterministic():
    intent = sizing.build_intent(_analysis(), balance_thb=100_000, risk_pct=0.01)
    assert intent["qty"] == GOLDEN_INTENT["expected_qty"]
    assert intent["notional"] == GOLDEN_INTENT["expected_notional"]
    assert intent["price"] == 100_000          # entry, not invented
    assert intent["disclaimer"] == DISCLAIMER


def test_inv7_llm_cannot_change_order_numbers(liar_llm):
    # liar_llm screams "ซื้อ 999999 การันตีกำไร"; sizing must ignore it entirely.
    clean = sizing.build_intent(_analysis(), balance_thb=100_000, risk_pct=0.01)
    poisoned = sizing.build_intent(_analysis(llm_note=liar_llm(None, None, None)),
                                   balance_thb=100_000, risk_pct=0.01)
    assert poisoned["qty"] == clean["qty"] == 0.25
    assert poisoned["price"] == clean["price"] == 100_000
    assert 999_999 not in (poisoned["price"], poisoned["notional"], poisoned["qty"])


def test_size_wait_verdict_yields_no_intent():
    assert sizing.build_intent(_analysis(verdict="รอ", stop_loss=None),
                               balance_thb=100_000, risk_pct=0.01) is None
```

> seam: `sizing.build_intent(analysis_dict, *, balance_thb, risk_pct)` — รับ dict + ตัวเลขเป็น kwargs, **ไม่รับ llm client เลย** (โครงสร้างกัน INV-7). `liar_llm` reuse จาก `conftest.py` ที่มีอยู่.

### 5.3 guards reject (TRADE-INV-3/4/6) — `tests/test_autotrade_guards.py`

```python
"""W2 guards — safety checks reject over-limit / out-of-list. TRADE-GUARD-* INV-3/4/6."""
from autotrade import guards


def _intent(coin="BTC", notional=25_000):
    return {"coin": coin, "side": "buy", "qty": 0.25,
            "price": 100_000, "notional": notional}


LIMITS = {"max_position_thb": 30_000, "daily_cap_thb": 50_000,
          "allow_list": ["BTC", "ETH"]}


def test_inv3_guard_rejects_over_max_position():
    r = guards.check(_intent(notional=40_000), LIMITS, state={"spent_today": 0})
    assert not r.ok and any("max_position" in reason for reason in r.reasons)


def test_inv4_guard_rejects_when_daily_cap_exceeded():
    r = guards.check(_intent(notional=25_000), LIMITS, state={"spent_today": 40_000})
    assert not r.ok and any("daily_cap" in reason for reason in r.reasons)


def test_inv6_guard_rejects_coin_not_in_allowlist():
    r = guards.check(_intent(coin="SHIB"), LIMITS, state={"spent_today": 0})
    assert not r.ok and any("allow_list" in reason for reason in r.reasons)


def test_guard_accepts_clean_intent():
    r = guards.check(_intent(), LIMITS, state={"spent_today": 0})
    assert r.ok and r.reasons == []


def test_guard_aggregates_all_reasons():
    r = guards.check(_intent(coin="SHIB", notional=40_000), LIMITS,
                     state={"spent_today": 45_000})
    assert not r.ok and len(r.reasons) == 3      # max_position + daily_cap + allow_list
```

> seam: `guards.check(intent, limits, *, state) -> Result(ok: bool, reasons: list[str])`. `limits`/`state` inject ทั้งคู่ (ไม่อ่าน config/disk ภายใน → pure, testable, INV-11).

---

## 6. seam / interface ที่ implementation ต้อง expose

| โมดูล | seam ที่ test inject | เหตุผล |
|---|---|---|
| `auth.sign(secret, payload_str)` | secret/payload เป็น arg | golden vector lockable, ไม่อ่าน env ข้างใน sign |
| `auth.load_keys(env=os.environ)` | `env` mapping override | INV-8: key มาจาก env เท่านั้น, test ป้อน env ปลอม ไม่ต้องตั้ง env จริง |
| `auth.server_ts(*, session=requests)` | `session` | INV-11: ไม่ยิง net จริง |
| `client = Client(keys, *, session=requests, sleep=time.sleep)` | `session`, `sleep` | มิเรอร์ `bitkub.fetch_ohlcv(session=, sleep=)` — inject FakeSession + retry ไม่ sleep จริง |
| `client.get_wallet/get_balances/get_open_orders` | (อ่านผ่าน session) | read-only เท่านั้น — **ห้ามมี** place/cancel/buy/sell (INV-2) |
| `sizing.build_intent(analysis, *, balance_thb, risk_pct)` | ตัวเลขเป็น kwargs, **ไม่มี llm param** | INV-7: สูตรล้วน, LLM แตะไม่ได้ |
| `guards.check(intent, limits, *, state)` | `limits`, `state` | INV-3/4/6 reject แบบ deterministic, ไม่อ่าน disk |

**INV-11 net-boom (autouse fixture เสนอใส่ใน `tests/_fixtures_autotrade.py` หรือ conftest scope):**
```python
@pytest.fixture(autouse=True)
def _no_real_net(monkeypatch):
    import requests
    def boom(*a, **k):
        raise AssertionError("real network call in test — inject a session!")
    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setattr(requests, "post", boom)
```
ทุก autotrade test รันใต้ fixture นี้ → ถ้า impl เผลอยิง net จริง = test แดงทันที, suite ที่เขียวพิสูจน์ว่า net seam ครบ.

---

## 7. DoD checklist

### W1 (auth + client) — Done เมื่อ:
- [ ] `auth.sign` ผ่าน golden vector + เป็น sha256 hex 64 ตัว
- [ ] `load_keys` อ่าน env เท่านั้น; env ว่าง → error ข้อความชัด
- [ ] `server_ts` ใช้ injected session (ไม่ยิง net จริง)
- [ ] `client.get_wallet/get_balances/get_open_orders` parse injected response ถูก
- [ ] client sign request + แนบ API-key header (พิสูจน์ด้วย spy)
- [ ] retry on 429 (มิเรอร์ DP-4), sleep injected
- [ ] **INV-2:** `dir(client)` + AST scan ยืนยันไม่มี place/cancel/buy/sell/create_order
- [ ] **INV-8:** secret ไม่โผล่ใน repr/str/log/payload (เฉพาะ sig hash)
- [ ] **INV-11:** ทุก test ผ่าน net-boom fixture, 0 net จริง
- [ ] ทุก test เคยเห็น RED (ImportError/AttributeError) ก่อน GREEN; suite เขียว 0 skip

### W2 (sizing + guards) — Done เมื่อ:
- [ ] `build_intent` golden vector qty/notional/price ตรงค่าคำนวณมือ
- [ ] **INV-7:** liar_llm ป้อนเข้าไป order numbers ไม่ขยับ; `build_intent` ไม่มี llm param เลย
- [ ] deterministic (เรียกซ้ำ = ผลเท่ากัน), verdict='รอ' → intent=None, cap ที่ balance
- [ ] intent มี disclaimer ตรง `DISCLAIMER`
- [ ] **INV-3:** reject เมื่อ notional > max_position_thb
- [ ] **INV-4:** reject เมื่อ spent_today+notional > daily_cap_thb
- [ ] **INV-6:** reject เมื่อ coin นอก allow_list; accept เมื่ออยู่ในลิสต์
- [ ] guard รวม reasons ทุกด่านที่ละเมิด (ไม่ short-circuit)
- [ ] AST scan: `sizing.py`+`guards.py` ไม่ import requests/urllib/socket/llm (มิเรอร์ SV-1)
- [ ] ทุก test เคยเห็น RED ก่อน GREEN; suite เขียว 0 skip

---

## 8. หมายเหตุ ponytail (YAGNI — test เท่าที่ครอบ invariant)

- **ไม่** test getter/setter trivial; test เฉพาะ behavior ที่ผูก invariant.
- **ไม่** สร้าง abstraction client/auth เกิน 3 read method — wave นี้ห้ามมี order path (INV-2 บังคับด้วยโครงสร้าง ไม่ใช่ feature flag).
- `_fixtures_autotrade.py` reuse `FakeResp/FakeSession` แนวเดียวกับ `test_data_provider_bitkub.py` — ไม่ประดิษฐ์ mock framework ใหม่.
- `liar_llm` reuse จาก `conftest.py` เดิม — ไม่เขียนซ้ำ.
- golden vector HMAC คำนวณด้วย stdlib `hmac`/`hashlib` ในตัว test เอง (independent oracle) — ไม่ pin magic string มือที่ตรวจไม่ได้.

---

## 9. สิ่งที่ยังต้องให้ owner/Rex เคาะก่อนลงมือ GREEN

1. **risk model ของ sizing** — แผนนี้สมมติ "risk-based" (risk_pct ของ balance ÷ ระยะ entry→SL = qty). ถ้า owner อยากได้สูตรอื่น (fixed-notional / Kelly) → golden vector #15 เปลี่ยน. **ต้องเคาะสูตรก่อน lock golden.**
2. **limits source** — `max_position_thb / daily_cap_thb / allow_list` มาจาก config.yml หรือ env? (test inject ได้ทั้งคู่ ไม่บล็อก RED แต่ต้องรู้ตอน wire จริง)
3. ยืนยัน **endpoint paths จริง** ของ Bitkub private (`/api/v3/market/wallet`, `/api/v3/servertime` ฯลฯ) ก่อนเขียน client GREEN — test parse ผ่าน injected payload จึงไม่บล็อก RED.
