# Smart-Money Gold Confluence — Implementation Plan (แยก Wave)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.
> **Spec:** `docs/superpowers/specs/2026-06-29-smartmoney-gold-confluence-design.md`

**Goal:** เปลี่ยน decision layer ของ AITrade เป็น "ตามเจ้า" — อ่านรอยเท้า smart money (COT/Wyckoff/Volume Profile) รวมแบบ Carver forecast framework บนทอง XAUUSD ตัวเดียว

**Architecture:** แต่ละ rule → forecast ต่อเนื่อง `[-20,+20]` → combine ด้วย forecast weights (correlation) + FDM → vol-target sizing (reuse harness เดิม). align→เทรด, ขัดกัน→อยู่เฉย

**Tech Stack:** Python 3.11, pandas 3.0, numpy 2.4 (no scipy), pytest. ดึง COT จาก CFTC Socrata API ด้วย `urllib`+`pandas` (ไม่เพิ่ม dep)

## Global Constraints (จาก spec — ทุก task ยึดร่วม)

- **ตลาดเดียว: XAUUSD** เท่านั้นในเฟสนี้ (ห้ามขยาย instrument)
- **forecast ทุก rule ∈ `[-20.0, +20.0]`** (float); +=ตามเจ้าขึ้น, −=ลง, ~0=ไม่ชัด
- **ห้าม LLM แต่งตัวเลข forecast** (INV-3) — LLM พากย์ไทยอธิบายเท่านั้น
- **ฟรีก่อน** (กฎเหล็ก #1) — COT/Wyckoff/VolProfile ฟรีหมด, ไม่เพิ่ม paid dep
- **ไม่เพิ่ม Python dependency ใหม่** ถ้า stdlib/installed ทำได้ (ponytail)
- **ไม่แตะ/ไม่ลบ decision layer เดิม** — ย้ายเป็นแท็บ "เมนูเก่า" (Wave 6)
- **ไม่มี order path / ไม่ auto-trade เงินจริง** (กฎเหล็ก #5)
- **threshold/weights = จุดเริ่มมีเหตุผล ห้ามจูนจน fit อดีต** → ผ่าน walk-forward OOS (Wave 5)
- test: pytest เปล่า ตาม pattern `tests/test_*.py` + fixtures `tests/_fixtures_*.py`

---

## File Structure (ล็อกการ decompose)

```
smartmoney/
  __init__.py
  base.py            # Rule protocol + scale_forecast()/cap_forecast()
  symbol.py          # XAUUSD config + COT market code (Gold 088691)
  rules/
    __init__.py
    cot.py           # CFTC COT -> COT index -> forecast        [Wave 0]
    wyckoff.py       # state machine accumulation/distribution   [Wave 1]
    volume_profile.py# POC/Value Area/VWAP -> forecast           [Wave 2]
  combine.py         # forecast weights + FDM + cap              [Wave 3]
  sizing.py          # forecast -> position (reuse backtest/risk.py) [Wave 4]
tests/
  _fixtures_cot.py   # COT fixture (sample CFTC rows)            [Wave 0]
  test_smartmoney_base.py / _cot / _wyckoff / _volprofile / _combine / _sizing
output/dashboard:    # แท็บ "ตามเจ้า (ทอง)" + breakdown + "เมนูเก่า"  [Wave 6]
```

**Reuse (ไม่เขียนใหม่):** `backtest/risk.py` (vol-target/half-Kelly) · `backtest/deflated_sharpe.py` · `backtest/montecarlo.py` · `backtest/walkforward.py` · `tests/_fixtures_ohlcv.py` · MT5 provider (T2) สำหรับราคา XAUUSD

---

## 🌊 Wave Roadmap (ทำทีละ wave — จบในตัว เทสเขียว ปิด session ก่อนเริ่มถัดไป)

> **วิธีใช้:** Wave 0 ละเอียดพร้อมลงมือด้านล่าง. Wave 1–6 ระบุ interface+DoD+test list ไว้ครบ — **expand เป็น bite-sized steps ตอนจะเริ่ม wave นั้น** (เปิด plan ไฟล์ใหม่ `…-wave<N>.md` หรือต่อท้ายไฟล์นี้) เพื่อกัน context บวม

| Wave | ส่ง | Consumes | Produces | DoD |
|---|---|---|---|---|
| **0** | base + COT rule + symbol | — | `Rule`, `scale/cap_forecast`, `CotRule`, `gold_cot_code()` | COT ทอง→forecast ถูกทิศ+อยู่ในช่วง, เทสเขียว |
| **1** | Wyckoff rule | `base` | `WyckoffRule.forecast(df)->float` | spring→+, upthrust→−, เทสเขียว |
| **2** | Volume Profile/VWAP rule | `base` | `VolumeProfileRule.forecast(df)->float` | เหนือ VWAP+VA→+, ใต้→−, เทสเขียว |
| **3** | Combine engine | rules 0–2 | `combine(forecasts, weights)->CombineResult{combined,breakdown}` | 2 rule corr สูง→หารน้ำหนัก, FDM>1 เมื่ออิสระ, cap ±20 |
| **4** | Sizing + signal | `combine`, `backtest/risk.py` | `to_signal(combined, df)->Signal{size,entry,sl,target,action}` | \|f\|<thr→no-trade, f สูง→size ใหญ่ตาม vol-target |
| **5** | Backtest (กับ owner) | ทั้งหมด + `backtest/*` | รายงาน combined-vs-เดี่ยว + DSR/MC/walk-forward | combined ชนะเดี่ยว (หรือรู้ว่าไม่), weights ผ่าน OOS |
| **6** | Dashboard tab | signal + breakdown | แท็บ "ตามเจ้า" + "เมนูเก่า" + LLM พากย์ | eyes-on Rex, ของเดิมยังเปิดได้ |

**Interfaces (สัญญาเชื่อม wave — แก้ที่นี่ที่เดียวถ้าเปลี่ยน):**
- `Rule`: protocol มี `name: str` + `forecast(df: pd.DataFrame) -> float` (คืนค่า capped `[-20,20]`)
- `scale_forecast(raw: float, scalar: float) -> float` ; `cap_forecast(f: float, cap: float=20.0) -> float`
- `CombineResult`: dataclass `{combined: float, breakdown: dict[str,float], fdm: float}`
- `Signal`: dataclass `{action: str('long'|'short'|'flat'), size: float, entry: float, sl: float, target: float, rr: float}`

**Test list ต่อ wave (เขียนตอน expand):**
- W1: range→0 · spring sequence→บวกแรง · upthrust→ลบแรง · data สั้น→0 ไม่ crash
- W2: ราคาเหนือ VWAP+VA สูงขึ้น→+ · ใต้→− · ในกรอบ value→อ่อน · OHLCV ว่าง→0
- W3: 2 forecast เท่ากัน+corr=1→รวมแล้ว weight รวม≈ของตัวเดียว (ไม่ ×2) · 3 อิสระ→FDM>1 · combined เกิน 20→cap
- W4: combined=0→action='flat' · combined=+18→size>0 long, sl<entry<target, rr≥1 · ใช้ `risk.py` vol-target
- W5: backtest combined vs cot-only vs wyckoff-only vs vp-only ; walk-forward จูน weights บน OOS ; DSR≥0.95 gate

---

## Wave 0 — Scaffold + base + COT rule + symbol (ละเอียด พร้อมลงมือ)

### Task 0.1: Scaffold + `base.py` (forecast scale/cap + Rule protocol)

**Files:**
- Create: `smartmoney/__init__.py` (ว่าง), `smartmoney/rules/__init__.py` (ว่าง)
- Create: `smartmoney/base.py`
- Test: `tests/test_smartmoney_base.py`

**Produces:** `Rule` protocol, `scale_forecast`, `cap_forecast`

- [ ] **Step 1: Write failing test** — `tests/test_smartmoney_base.py`

```python
import pytest
from smartmoney.base import scale_forecast, cap_forecast

def test_cap_clamps_to_plus_minus_20():
    assert cap_forecast(35.0) == 20.0
    assert cap_forecast(-99.0) == -20.0
    assert cap_forecast(7.5) == 7.5

def test_cap_custom_limit():
    assert cap_forecast(5.0, cap=3.0) == 3.0

def test_scale_multiplies_then_caller_caps():
    # raw 3 * scalar 4.1 = 12.3 (ภายในช่วง, ไม่ถูก cap ที่ขั้น scale)
    assert scale_forecast(3.0, 4.1) == pytest.approx(12.3)
```

- [ ] **Step 2: Run → fail**

Run: `cd Project/AITrade && python -m pytest tests/test_smartmoney_base.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'smartmoney'`

- [ ] **Step 3: Implement** — `smartmoney/base.py`

```python
"""Carver-style forecast primitives. forecast เป็น float ใน [-20, 20]."""
from typing import Protocol
import pandas as pd

CAP = 20.0

class Rule(Protocol):
    name: str
    def forecast(self, df: pd.DataFrame) -> float: ...

def scale_forecast(raw: float, scalar: float) -> float:
    """ปรับ raw forecast ด้วย scalar (ตั้งให้ |forecast| เฉลี่ย ~10). ยังไม่ cap."""
    return float(raw) * float(scalar)

def cap_forecast(f: float, cap: float = CAP) -> float:
    """clamp ไป [-cap, cap]."""
    return float(max(-cap, min(cap, f)))
```

สร้างไฟล์ว่าง: `smartmoney/__init__.py`, `smartmoney/rules/__init__.py`

- [ ] **Step 4: Run → pass**

Run: `python -m pytest tests/test_smartmoney_base.py -v`
Expected: PASS 3 ตัว

- [ ] **Step 5: Commit**

```bash
git add smartmoney/__init__.py smartmoney/rules/__init__.py smartmoney/base.py tests/test_smartmoney_base.py
git commit smartmoney/__init__.py smartmoney/rules/__init__.py smartmoney/base.py tests/test_smartmoney_base.py -m "feat(smartmoney): forecast scale/cap primitives + Rule protocol"
```

### Task 0.2: `symbol.py` — XAUUSD → COT market code

**Files:**
- Create: `smartmoney/symbol.py`
- Test: `tests/test_smartmoney_base.py` (เพิ่มในไฟล์เดิม)

**Produces:** `gold_cot_code() -> str`, `MARKET = "XAUUSD"`

- [ ] **Step 1: Write failing test** (ต่อท้าย `tests/test_smartmoney_base.py`)

```python
from smartmoney.symbol import gold_cot_code, MARKET

def test_gold_cot_code():
    assert gold_cot_code() == "088691"   # CFTC Gold (legacy futures-only)
    assert MARKET == "XAUUSD"
```

- [ ] **Step 2: Run → fail**

Run: `python -m pytest tests/test_smartmoney_base.py::test_gold_cot_code -v`
Expected: FAIL `No module named 'smartmoney.symbol'`

- [ ] **Step 3: Implement** — `smartmoney/symbol.py`

```python
"""map instrument -> CFTC COT market code. เฟสนี้ทองตัวเดียว."""
MARKET = "XAUUSD"
# CFTC commodity code: GOLD - COMMODITY EXCHANGE INC. (legacy futures-only)
_GOLD_COT_CODE = "088691"

def gold_cot_code() -> str:
    return _GOLD_COT_CODE
```

- [ ] **Step 4: Run → pass** — `python -m pytest tests/test_smartmoney_base.py -v` → PASS ทั้งหมด

- [ ] **Step 5: Commit**

```bash
git add smartmoney/symbol.py tests/test_smartmoney_base.py
git commit smartmoney/symbol.py tests/test_smartmoney_base.py -m "feat(smartmoney): XAUUSD -> CFTC gold COT code mapping"
```

### Task 0.3: COT index จากตาราง COT (pure, ทดสอบด้วย fixture)

> แยก "คำนวณ COT index" (pure, เทสง่าย) ออกจาก "ดึงข้อมูลเน็ต" (Task 0.4) — network ไม่ปนกับ logic

**Files:**
- Create: `smartmoney/rules/cot.py`
- Create: `tests/_fixtures_cot.py`
- Test: `tests/test_smartmoney_cot.py`

**Produces:** `cot_index(net_series: pd.Series, window: int=156) -> float`

- [ ] **Step 1: Fixture** — `tests/_fixtures_cot.py`

```python
import pandas as pd
def sample_net_positions() -> pd.Series:
    # net = long - short ของ commercial รายสัปดาห์ (เก่า->ใหม่). ค่าใหม่สุด = สูงสุดในกรอบ -> index ~100
    return pd.Series([-50, -20, 0, 30, 60, 100], dtype="float64")
```

- [ ] **Step 2: Write failing test** — `tests/test_smartmoney_cot.py`

```python
import pytest
from smartmoney.rules.cot import cot_index
from tests._fixtures_cot import sample_net_positions

def test_cot_index_at_max_is_100():
    # ค่าล่าสุด (100) = max ในกรอบ -> index = 100
    assert cot_index(sample_net_positions()) == pytest.approx(100.0)

def test_cot_index_at_min_is_0():
    s = sample_net_positions().iloc[::-1].reset_index(drop=True)  # ล่าสุด = -50 = min
    assert cot_index(s) == pytest.approx(0.0)

def test_cot_index_midpoint():
    s = pd.Series([0.0, 100.0, 50.0])  # ล่าสุด 50 อยู่กึ่งกลาง 0..100 -> 50
    import pandas as pd
    assert cot_index(s) == pytest.approx(50.0)
```
(เพิ่ม `import pandas as pd` ด้านบนไฟล์)

- [ ] **Step 3: Run → fail** — `python -m pytest tests/test_smartmoney_cot.py -v` → FAIL (no module)

- [ ] **Step 4: Implement** — `smartmoney/rules/cot.py`

```python
"""COT index: normalize net position ของกลุ่มเทรดเดอร์เทียบ min-max ในกรอบเวลา.
0 = short สุดในกรอบ, 100 = long สุดในกรอบ, 50 = กลาง."""
import pandas as pd

def cot_index(net_series: pd.Series, window: int = 156) -> float:
    s = net_series.dropna().tail(window)
    lo, hi = s.min(), s.max()
    if hi == lo:
        return 50.0
    latest = s.iloc[-1]
    return float((latest - lo) / (hi - lo) * 100.0)
```

- [ ] **Step 5: Run → pass** — PASS 3 ตัว

- [ ] **Step 6: Commit**

```bash
git add smartmoney/rules/cot.py tests/_fixtures_cot.py tests/test_smartmoney_cot.py
git commit smartmoney/rules/cot.py tests/_fixtures_cot.py tests/test_smartmoney_cot.py -m "feat(smartmoney): COT index normalizer (pure, fixture-tested)"
```

### Task 0.4: `CotRule` — COT index → forecast `[-20,20]` + ตัวดึง CFTC (Socrata)

**Files:**
- Modify: `smartmoney/rules/cot.py` (เพิ่ม `CotRule` + `fetch_cot_net`)
- Test: `tests/test_smartmoney_cot.py` (เพิ่ม)

**Consumes:** `cot_index`, `scale_forecast`, `cap_forecast`, `gold_cot_code`
**Produces:** `CotRule(follow="commercial").forecast(df=None) -> float` (อ่าน COT ไม่ใช่ราคา → df optional)

> **ทิศของสัญญาณ (hypothesis):** default `follow="commercial"` = commercial net long สุดขั้ว→bullish (+). **ทิศนี้เป็นสมมติฐาน — Wave 5 backtest ตัดสินว่าตามหรือสวน** (อาจกลับเป็น fade non-commercial). เก็บเป็น config flag, อย่า hardcode ความเชื่อ.

- [ ] **Step 1: Write failing test** (ต่อใน `tests/test_smartmoney_cot.py`)

```python
from smartmoney.rules.cot import CotRule

def test_cotrule_extreme_long_gives_strong_positive():
    rule = CotRule(follow="commercial")
    # index 100 (long สุด) -> forecast บวกแรง ใกล้ +20
    f = rule._forecast_from_index(100.0)
    assert 15.0 <= f <= 20.0

def test_cotrule_extreme_short_gives_strong_negative():
    rule = CotRule(follow="commercial")
    assert -20.0 <= rule._forecast_from_index(0.0) <= -15.0

def test_cotrule_neutral_near_zero():
    rule = CotRule(follow="commercial")
    assert abs(rule._forecast_from_index(50.0)) < 2.0

def test_cotrule_output_always_capped():
    rule = CotRule(follow="commercial")
    assert -20.0 <= rule._forecast_from_index(120.0) <= 20.0
```

- [ ] **Step 2: Run → fail**

- [ ] **Step 3: Implement** (เพิ่มใน `smartmoney/rules/cot.py`)

```python
from dataclasses import dataclass
from urllib.request import urlopen
from urllib.parse import urlencode
import io
from smartmoney.base import scale_forecast, cap_forecast
from smartmoney.symbol import gold_cot_code

# index 0..100 -> center 50 -> raw -1..+1 -> scale ~ (20/1) ให้ขอบแตะ ±20
_INDEX_SCALAR = 20.0

@dataclass
class CotRule:
    name: str = "cot"
    follow: str = "commercial"   # "commercial" | "noncommercial" (Wave5 ตัดสินทิศ)

    def _forecast_from_index(self, index: float) -> float:
        raw = (index - 50.0) / 50.0          # -1..+1
        f = scale_forecast(raw, _INDEX_SCALAR)
        return cap_forecast(f)

    def forecast(self, df=None) -> float:
        net = fetch_cot_net(self.follow)
        return self._forecast_from_index(cot_index(net))

def fetch_cot_net(follow: str = "commercial") -> "pd.Series":
    """ดึง COT ทองจาก CFTC Socrata API (CSV) -> net position series รายสัปดาห์.
    ฟรี ไม่ต้อง key. ponytail: urllib+pandas ไม่เพิ่ม dep."""
    long_col, short_col = ({
        "commercial":    ("comm_positions_long_all",  "comm_positions_short_all"),
        "noncommercial": ("noncomm_positions_long_all","noncomm_positions_short_all"),
    })[follow]
    base = "https://publicreporting.cftc.gov/resource/6dca-aqww.csv"
    q = {"cftc_contract_market_code": gold_cot_code(),
         "$select": f"report_date_as_yyyy_mm_dd,{long_col},{short_col}",
         "$order": "report_date_as_yyyy_mm_dd ASC", "$limit": "400"}
    with urlopen(f"{base}?{urlencode(q)}", timeout=30) as r:
        df = pd.read_csv(io.BytesIO(r.read()))
    return (df[long_col] - df[short_col]).astype("float64")
```

> หมายเหตุ: `_forecast_from_index` (pure) เทสได้โดยไม่ยิงเน็ต. `fetch_cot_net`/`forecast` ยิงจริง — Wave 0 ทดสอบเฉพาะ pure; live fetch verify มือใน Step 5.

- [ ] **Step 4: Run → pass** (4 ตัวใหม่ผ่าน) — `python -m pytest tests/test_smartmoney_cot.py -v`

- [ ] **Step 5: Live verify (Rex eyes-on, ไม่ใช่ test)** — ยิงจริงดูว่า CFTC ตอบ + index สมเหตุผล

```bash
python -c "from smartmoney.rules.cot import CotRule; r=CotRule(); print('gold COT forecast =', round(r.forecast(),2))"
```
Expected: เลขใน `[-20,20]` ไม่ error (ถ้า Socrata เปลี่ยน schema → ปรับ col/endpoint, บันทึกใน spec)

- [ ] **Step 6: Commit**

```bash
git add smartmoney/rules/cot.py tests/test_smartmoney_cot.py
git commit smartmoney/rules/cot.py tests/test_smartmoney_cot.py -m "feat(smartmoney): CotRule forecast + CFTC Socrata fetcher (gold)"
```

**Wave 0 DoD:** `CotRule().forecast()` คืน forecast ทอง `[-20,20]` จากข้อมูล CFTC จริง · pure logic เทสครบเขียว · base+symbol พร้อมให้ Wave 1–2 ใช้

---

## Self-review (เทียบกับ spec)

- **Spec §4.1 COT** → Wave 0 ครบ (index + forecast + fetcher + ทิศเป็น hypothesis รอ Wave 5) ✅
- **Spec §4.2/4.3, §5, §6** → Wave 1/2/3/4 (interface+DoD+test list ระบุครบ, expand ตอนเริ่ม) ✅
- **Spec §7 backtest** → Wave 5 ✅ · **Spec §2 แท็บเมนูเก่า** → Wave 6 ✅
- **No-placeholder:** Wave 0 มี code จริงทุก step. Wave 1–6 = interface/DoD/test ที่เจาะจง (ไม่ใช่ TODO) ตั้งใจ defer bite-sized code เพื่อ context hygiene ตามคำสั่ง owner — ระบุไว้ชัดใน Roadmap
- **Type consistency:** `Rule.forecast(df)->float`, `scale/cap_forecast`, `CombineResult`, `Signal` ตรงกันทั้ง Roadmap + Wave 0
