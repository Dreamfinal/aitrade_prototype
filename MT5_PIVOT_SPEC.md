# MT5 Multi-Market Pivot — Implementation Spec

> สเปกลงมือสำหรับ pivot AITrade ไป forex/ทอง/ดัชนีผ่าน MetaTrader 5 (MT5)
> canonical design → `Design.md` (ไฟล์นี้ = working spec ให้ Rey แตกงาน Dex) · research → `agent/Rex/rex-library/crypto-quant/mt5-quant-trading-for-aitrade.md`
> เคาะโดยคุณTop ผ่าน Rex 2026-06-26 · สังเคราะห์จาก 3 subagent (adapter / env-layer / quant-harness)

---

## 0. การตัดสินใจที่ล็อกแล้ว (คุณTop เคาะ)

| # | เรื่อง | เลือก |
|---|---|---|
| 1 | **โบรกเกอร์** | **Exness** (MT5 + Python API `exness-pymt5`, demo ฟรี) — เริ่ม demo+เงินเล็ก, ลูกค้าไทยอยู่ใต้ Exness offshore (ก.ล.ต.ไทยไม่คุม) → เทสถอนรอบเล็กก่อน scale |
| 2 | **สถาปัตยกรรม** | **A: MT5 = ท่อ data+order, AITrade (Python+Ollama+dashboard) คุมต่อ** → reuse สูงสุด, แต่ terminal ต้องเปิดค้าง (ไม่ 24/7) |
| 3 | **วิธีทำ quant** | ทำถูกวิธี 4 ขั้น: Ollama เสนอ hypothesis → MT5 Optimizer จูน → MT5 forward-test (OOS) → Ollama วิจารณ์ (กันกับดัก overfitting) |
| 4 | **market env layer** | เติม 6 ปัจจัย (regime/session/cost/ATR/news/correlation) |
| 5 | **rebalance** | **ตามความเสี่ยง** (volatility targeting / risk parity) ต่อยอด ATR sizing |
| 6 | **quant components** | 🟢 Monte Carlo, Walk-forward, Vol targeting, Deflated Sharpe · 🟡 Pairs trading (optional ทีหลัง) · 🔴 เลี่ยง Kelly เต็ม/ML feature-hunt |
| 7-9 | **principle** | แมท=เกราะกันเจ๊ง ไม่เสก edge (7) · Simons "รวมสัญญาณอ่อนหลายตัว อย่าหา holy-grail เดี่ยว" (8) · MIT OCW 18.S096 = ref เรียนฟรี (9) |

**ข้อจำกัดเทคนิคที่ยอมรับ:** Python `MetaTrader5` = **Windows-only** + terminal เปิดค้าง → รันบนเครื่อง Windows (Rex native-exec อยู่แล้ว). กฎเหล็กเดิมคงครบ (ฟรีก่อน, data spine สดก่อน feature, ไม่ auto-buy จน owner เคาะ, port 8100)

---

## 1. Layer A — MT5 data+order adapter

**หลักการ:** `analysis/` เดิมรับแค่ **DataFrame `open/high/low/close/volume` + DatetimeIndex** (ไม่รู้ว่า data มาจากไหน) → ถ้า MT5 adapter คืนรูปเดียวกับ `bitkub.py` → indicators/TA Advisor เดิมใช้ต่อ **0 บรรทัด**

### ไฟล์ที่เพิ่ม
```
data_provider/
  base.py          <- เดิม + เพิ่ม MarketProvider Protocol (~10 บรรทัด, ไม่ลบของเดิม)
  bitkub.py        <- เดิม → wrap เป็น BitkubProvider class (signature ตรง Protocol)
  mt5_provider.py  <- ★ ใหม่: connect / fetch_ohlcv / get_symbol_info / get_account / get_positions
  registry.py      <- ★ ใหม่ (เล็ก): market -> provider map (market selector route)
autotrade/         # ยัง paused เท่ากับ W4 crypto
  base_executor.py <- ★ ใหม่: OrderExecutor ABC
  mt5_executor.py  <- ★ ใหม่: place_market_order / place_pending_order (order_send + SL/TP)
config/
  .env.example     <- + MT5_TERMINAL_PATH / MT5_LOGIN / MT5_PASSWORD / MT5_SERVER / MT5_TIMEZONE_OFFSET
  symbols.yml      <- ★ ใหม่: per-market watchlist + symbol-name alias (XAUUSD/GOLD)
```

### connection (mt5_provider.py)
```python
import MetaTrader5 as mt5
class MT5ConnectionError(RuntimeError): ...

def connect(path=None, login=None, password=None, server=None, timeout=60000):
    ok = mt5.initialize(path=path, login=login, password=password, server=server, timeout=timeout)
    if not ok: raise MT5ConnectionError(f"initialize failed: {mt5.last_error()}")
    if mt5.terminal_info() is None or not mt5.terminal_info().connected:
        raise MT5ConnectionError("terminal not connected to broker")
    return True

def ensure_connected():   # guard หน้าทุก method — terminal อาจหลุดระหว่างรัน
    if mt5.terminal_info() is None: connect(...from env...)
```
- **โหมดแนะนำ:** ให้ `path` อย่างเดียว → ใช้ account ที่ owner login ค้างใน terminal (Python ไม่ถือ password = ปลอดภัยกว่า)
- ⚠️ MT5 module = **1 connection/process** → FastAPI ต้อง single-worker สำหรับ route ที่แตะ MT5 (หรือ serialize ผ่าน lock)

### fetch OHLCV (หัวใจ reuse)
```python
_TF = {"1":mt5.TIMEFRAME_M1,"5":mt5.TIMEFRAME_M5,"15":mt5.TIMEFRAME_M15,
       "60":mt5.TIMEFRAME_H1,"240":mt5.TIMEFRAME_H4,"1D":mt5.TIMEFRAME_D1}

def fetch_ohlcv(symbol, resolution="1D", count=300):
    ensure_connected()
    sym = resolve_symbol(symbol)               # XAUUSD/GOLD alias
    if not mt5.symbol_select(sym, True): return None
    rates = mt5.copy_rates_from_pos(sym, _TF.get(resolution, mt5.TIMEFRAME_D1), 0, count)
    if rates is None or len(rates)==0: return None
    df = pd.DataFrame(rates)
    df.index = pd.to_datetime(df["time"], unit="s", utc=True)
    df.index = df.index.tz_convert(MT5_BROKER_TZ).tz_localize(None)   # ★ normalize tz
    df = df.rename(columns={"tick_volume":"volume"})                 # ★ forex ใช้ tick_volume เป็น proxy
    return df[["open","high","low","close","volume"]].astype(float).sort_index()
```
- ต้องการช่วงวันที่เป๊ะ (walk-forward) → ใช้ `copy_rates_range(sym, tf, date_from, date_to)`

### symbol_info / account / positions
- `get_symbol_info` → ดึง `spread`, `swap_long/short`, `trade_contract_size`, `trade_tick_value`, `volume_min/step` (จำเป็นต่อ cost model + sizing)
- `get_account` → `balance/equity/margin/margin_free/profit/leverage/currency`
- `get_positions` → list ของ open positions (portfolio panel — MT5-only feature, ไม่ backport crypto)

### order path (autotrade/mt5_executor.py — paused)
- `place_market_order(symbol, side, volume, sl, tp, deviation)` ผ่าน `order_send({action:TRADE_ACTION_DEAL, ...})`
- **ต้อง `order_check()` ก่อน `order_send()` เสมอ** + อ่าน `symbol_info.filling_mode` เลือก type_filling ที่ broker รองรับ (FOK/IOC/RETURN ต่างเจ้า)
- รับ entry/target/SL จาก `ta_advisor` (มีอยู่แล้ว) → ต่อปุ่ม "อัตโนมือ" human-in-the-loop · **ห้าม full-auto จน owner เคาะ**

### MarketProvider Protocol + registry
```python
# base.py เพิ่ม (ไม่ลบของเดิม)
class MarketProvider(Protocol):
    market: str
    def fetch_ohlcv(self, symbol, resolution="1D", count=300) -> Optional[pd.DataFrame]: ...
    def get_symbol_info(self, symbol) -> Optional[dict]: ...
# registry.py
_PROVIDERS = {"crypto":BitkubProvider(), "forex":MT5Provider(),
              "metals":MT5Provider(), "indices":MT5Provider()}
def get_provider(market): return _PROVIDERS[market]
```

### แก้โค้ดเดิม (แค่ 5 จุด)
1. `base.py` — เพิ่ม `MarketProvider` Protocol
2. `bitkub.py` — wrap functions เป็น `BitkubProvider`; **unify `fetch_ohlcv` signature เป็น `count`** (Bitkub แปลง count→days ภายใน)
3. `analyze.py` + `server.py` — เปลี่ยน import `bitkub.fetch_ohlcv` ตรง → `get_provider(market).fetch_ohlcv(...)`
4. `server.py` — startup `connect()` + shutdown hook; endpoint `/account` `/positions` (MT5-only)
5. `config/symbols.yml` + `.env`

> ⚠️ Dex ต้องอ่าน `analyze.py`/`server.py` ตัวจริงยืนยันจุด import ก่อนลงมือ (subagent ประเมินจาก Design)

### ความเสี่ยง (เรียงตาม impact)
1. 🔴 **Terminal ปิด = pipeline ตายเงียบ** → `ensure_connected()` + fail-loud "MT5 offline" บน dashboard
2. 🔴 **Timezone broker ≠ UTC** (มัก UTC+2/+3 + DST) → แกนเวลาเพี้ยน → `MT5_TIMEZONE_OFFSET` ใน .env + verify ตอน setup
3. 🟡 **Symbol naming ต่าง broker** (XAUUSD/GOLD, US30/DJ30) → `symbols.yml` alias + fallback `mt5.symbols_get()` pattern match
4. 🟡 **type_filling ไม่ตรง broker → order reject** → อ่าน filling_mode + order_check ก่อน

---

## 2. Layer B — Market environment (6 ปัจจัย, gate/modifier ห่อ pipeline เดิม)

ไม่แตะ classifier 6 สภาพ — เป็น veto/modifier layer. **ลำดับ guard ก่อนปล่อย verdict `trade` (fail-fast):**

| ลำดับ | Guard | สูตร/threshold เริ่มต้น (ต้อง walk-forward จูนต่อ) | ผลถ้าไม่ผ่าน |
|---|---|---|---|
| 1 | **Regime** | long เฉพาะ `price>MA200`, short เฉพาะ `<MA200`; trend=ADX≥25, range=ADX<20, volatile=ATR/price>1.5% | สวน MA200 → `รอ`/ครึ่งไซส์ |
| 2 | **News blackout** | ห้ามเปิดไม้ ±15 นาที รอบ high-impact (NFP/CPI/FOMC); −60..−15 นาที = ลดไซส์ 50% | → `รอ` |
| 3 | **Session/spread** | เต็มไซส์เฉพาะ London–NY overlap 13:00–17:00 UTC; spread สด > median×2 = ห้ามเปิด; ทอง blackout 21:55–23:05 UTC (rollover) | → `รอ`/ครึ่งไซส์ |
| 4 | **Correlation** | rolling 20-bar `|corr|>0.7` กับไม้ที่ถืออยู่ = exposure ก้อนเดียว; prior: ทอง↔USD −0.85 | บล็อก/ลดไซส์ |
| 5 | **ATR sizing** | risk 1%/ไม้, ลดเหลือ 0.5% ตอน ATR>2×median (vol targeting) | คำนวณ lots |
| 6 | **Cost-aware RR** | net RR คิด spread+commission+**swap**+slippage | net RR<2 → `รอ` |

**ไซส์สุดท้าย** = `base_lots × session_mod × news_mod × corr_mod`

### Cost model (สำคัญสุด — research เตือน "swap กินกำไรทุกคืน")
```
net_risk   = (entry−SL)×lots + entry_cost + exit_cost + slip_buffer + swap_cost
net_reward = (target−entry)×lots − entry_cost − exit_cost − slip_buffer − swap_cost
target solved so: net_reward = R × net_risk      # สูตรเดิม ขยาย cost struct จาก FEE_PCT เดิม
```
- **Triple Swap Wednesday:** ถือข้ามคืนพุธ → swap **×3** (T+2 กิน เสาร์+อาทิตย์) → นับ +2 nights พิเศษ
- ทุกค่าอ่านสดจาก `MetaTrader5.symbol_info()` — ฟรี ไม่ต้อง API premium

### แหล่งข้อมูลฟรี
- **News calendar:** ForexFactory weekly JSON `https://nfs.faireconomy.media/ff_calendar_thisweek.json` — ⚠️ rate limit 2 ครั้ง/5 นาที → **cache รายสัปดาห์** (ตรง cache pattern เดิม); fallback Finnhub/TradingEconomics free
- regime/correlation/ATR = คำนวณเองจาก OHLCV ที่ MT5 ดึง · session = UTC clock · spread/swap = symbol_info

---

## 3. Layer C — Quant validation + risk harness

> harness = **เกราะกันเจ๊ง (overfit detector) + ตัวขยาย edge (sizing)** หุ้มรอบ signal เดิม — ไม่แตะตรรกะ signal

### C-A. Workflow 4 ขั้น
```
[Ollama เสนอ hypothesis]→[MT5 Optimizer จูน]→[MT5 forward-test OOS]→[Ollama วิจารณ์]
   A1 (≤3 param+เหตุผล)    A2 (genetic/brute)    A3 (Python ดึงผล)    A4 (อ่าน aggregate)
```
- **A1 `analysis/hypothesis.py`:** Ollama ตอบ JSON `{name, economic_rationale, params:[≤3 ตัว+band], entry_rule, exit_rule}`. **เกต:** param>3 หรือไม่มี economic_rationale → reject ก่อนจูน. map เข้า `ta_advisor.classify()` state เดิม
- **A2:** MT5 native Strategy Tester Optimization (genetic ตัด combinatorial explosion; swap/commission/spread จริงในตัว). hypothesis→MQL5 EA (input = 3 param)
- **A3 `backtest/mt5_bridge.py`:** MT5 forward-optimization (in-sample จูน + forward รันอัตโนมัติ). `MetaTrader5` module **ไม่มี API อ่าน .opt ตรง** → export XML parse **หรือ** EA เขียน CSV (trade-list รูปเดียวกับ `engine.simulate()`). ทางเลือก: framework `StrategyTester5` (GitHub MegaJoctan). **กฎ degradation:** `forward.sharpe < 0.5×is.sharpe` → flag overfit
- **A4 `analysis/critique.py`:** Ollama อ่าน **aggregate stats เท่านั้น** (`{is_sharpe, oos_sharpe, deflated_sharpe, mc_p95_dd, wf_consistency}`) → วิจารณ์ไทย robust/overfit. **ไม่ใช่ gate อัตโนมัติ** (gate จริง = DSR), แค่อธิบายให้ owner

### C-B. Quant components (ทำงานบน trade-list ของ `engine.simulate()` — reuse engine เดิม)
- **`backtest/montecarlo.py`** — shuffle ลำดับเทรด + slippage noise → distribution ของ max-drawdown → `p95_dd` = "drawdown ที่ควรเตรียมใจ" ป้อนเข้า sizing
- **`backtest/walkforward.py`** — rolling train/test split, จูน in-sample เทส OOS, `wf_efficiency = oos_sharpe/is_sharpe` (<0.5 = overfit). param_grid ต้องเล็ก (≤3)
- **`backtest/deflated_sharpe.py`** — **gate หลัก: DSR ≥ 0.95**. ลงโทษ Sharpe ตามจำนวน trial N + skew/kurtosis → **ยิ่ง AI ลองหลาย combo ยิ่งต้อง Sharpe สูงขึ้นถึงผ่าน** (ตรงโจทย์กันบอสไล่ combo). **ต้อง log `n_trials` ทุกครั้งที่จูน**. ⚠️ แนะนำใช้ implementation อ้างอิง (`mlfinlab`/foliolab) แทนเขียนสูตรเปล่า กัน bug สถิติ
- 🟡 **`analysis/pairs.py`** (optional ทีหลัง) — cointegration market-neutral (MT5 short ได้). new strategy class — ต้องผ่าน A1–B3 ของตัวเองก่อน อย่าทำตอนนี้

### C-C. Risk / money management (`analysis/risk.py`)
- **Volatility targeting** — แทน `DEFAULT_STAKE=1000` คงที่ → `position_size(equity, atr, price, target_vol_pct=0.10)`: `scale = target_vol/realized_vol`. multi-instrument → risk parity (แต่ละตัวคุม risk เท่ากัน)
- **Half-Kelly** — เพดานบน: `0.5 × (b·win_rate−(1−win_rate))/b`. **win_rate/payoff ต้องมาจาก OOS/walk-forward** ไม่ใช่ in-sample. `size = min(vol_target_size, kelly_cap)`
- **จุดแตะ engine เดียว:** `stake` คงที่ → `position_size()` (optional param, default คงพฤติกรรมเดิม — ไม่ break 449 tests)

### C-D. Design principle (กำกับทุกการตัดสินใจข้างบน)
- **Simons/ensemble:** เพิ่มมูลค่าด้วย **เพิ่มแหล่ง edge อิสระ** (asset class ใหม่ผ่าน MT5) ไม่ใช่เพิ่ม param ในกลยุทธ์เดิม
- **แมท=เกราะ:** ลำดับบังคับ = หา edge มีเหตุผล (A1) → พิสูจน์ไม่ใช่โชค (B) → **ค่อย** sizing (C). รายงานชู DSR/p95-drawdown เป็นพระเอก ไม่ใช่ total return สวย

---

## 4. ลำดับงานที่เสนอ (ให้ Rey แตก Dex)

| งาน | ทำอะไร | gate ก่อนเริ่ม |
|---|---|---|
| **T1 Spike** ✅ **DONE (Rex verify 2026-06-26)** | ดูผล verified ด้านล่าง | — |
| **T2 Provider + registry** | `MarketProvider` Protocol + wrap bitkub + `mt5_provider` + `registry` → market selector route ได้ (Dex อ่าน analyze.py/server.py ยืนยัน import) | T1 ผ่าน |
| **T3 Account/portfolio** | `get_symbol_info/account/positions` + endpoint `/account` `/positions` + portfolio panel MT5 | T2 |
| **T4 Market env layer** | 6 guard (Layer B) เสียบ pipeline + cost-aware RR + news calendar cache | T2 |
| **T5 Quant harness** | Layer C: hypothesis→MT5 bridge→walkforward/montecarlo/DSR + risk.py (vol-target/half-Kelly) | T2 + backtest เดิม |
| **T6 (paused) order path** | `mt5_executor` ทำโครง+test กับ demo, ไม่ wire ปุ่มจริงจน owner เคาะ (= W4 crypto) | owner GO + เคาะ legal/broker |

**กฎกันพลาดเบอร์ 1 (ทั้งทีมย้ำตรงกัน):** ทุก threshold (200MA, ADX25, 1%, ±15นาที, 0.7, target_vol 10%) = **starting point มีเหตุผล ไม่ใช่จูนแล้ว** → ต้องผ่าน walk-forward/OOS ก่อนเชื่อ มิฉะนั้นเข้ากับดัก overfitting

### ✅ T1 spike — ผล verified (Rex รันจริง 2026-06-26, demo Exness-MT5Trial14)

Python `MetaTrader5 5.0.5735` ต่อ terminal `C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe` แบบ **path-only** (ไม่ใส่ password ในโค้ด — owner login ค้างใน terminal) → ดึง `XAUUSDm H1 ×100` ได้ DataFrame `open/high/low/close/tick_volume` = **รูปเดียวกับ bitkub เป๊ะ** → data-reuse thesis พิสูจน์แล้ว. ข้อเท็จจริงที่ Dex ต้องใช้ (ลด guesswork T2–T5):

- **MetaTrader5 ติดตั้งแล้ว** ใน global python 3.11 (AITrade ไม่มี venv) — เพิ่ม `MetaTrader5` ใน requirements.txt
- **Terminal path:** `C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe` · **data folder:** `...MetaQuotes\Terminal\53785E099C927DB68A545C249CDBCE06`
- **🔑 Symbol naming = suffix `m`** (Exness Standard): ทอง = **`XAUUSDm`** ไม่ใช่ `XAUUSD`/`GOLD`; EURUSDm/BTCUSDm/USDJPYm/ETHUSDm. ทอง variants: XAUUSDm/XAUEURm/XAUGBPm/XAUAUDm/BTCXAUm → `symbols.yml` alias + `resolve_symbol()` **จำเป็นจริง** (ยืนยัน risk #3)
- **🔑 Timezone server = UTC+0** (bar ล่าสุดตรง UTC now) — **risk #2 ต่ำกว่าคาด** (ไม่ใช่ UTC+2/+3) → `MT5_TIMEZONE_OFFSET=0` แต่ยัง config ไว้เผื่อ DST/server อื่น
- **symbol_info ใช้ได้:** `XAUUSDm` spread=240pts, **swap_long=-493.9** (ติดลบ = ถือ long เสียดอกทุกคืนจริง → cost model จำเป็น, ยืนยัน research), contract_size=100, tick_value=0.1, vol_min=0.01
- **โหมด account = Hedge** (มีผลตอน positions/order path T6)

---

## 5. ที่มา (subagent verified)
- MT5 Python API: mql5.com/en/docs/python_metatrader5 (initialize/copy_rates_from_pos/symbol_info/order_send)
- Exness: forexbrokers.com, exness.com/regulation, github exness-pymt5; ⚠️ offshore funnel (investigations.org), SEC Philippines advisory
- Session/swap/triple-Wednesday: babypips, pepperstone, afterprime · ForexFactory JSON (nfs.faireconomy.media) · ทอง–USD −0.85 (fazencapital)
- Deflated Sharpe: Bailey & López de Prado SSRN 2460551 · MT5 optimizer: metatrader5.com/en/automated-trading/strategy-tester · Vol targeting: quantpedia · Half-Kelly
