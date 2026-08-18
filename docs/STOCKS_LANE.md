# คู่มือ — Stocks Lane + ชั้นวินัย (discipline layer)

> **สายเดินจริง verified 2026-07-11:** regime → circuit-breaker → position-sizer → trader-memory → discipline-gate → **GO**

## ⚠️ กับดัก Windows 3 ข้อ (เอกสารต้นทางไม่ได้เขียนไว้)

skill ทั้ง 5 มาจาก [`tradermonty/claude-trading-skills`](https://github.com/tradermonty/claude-trading-skills) ซึ่งเขียนบน macOS/Linux — บนเครื่องเราต้อง:

| ปัญหา | อาการ | แก้ |
|---|---|---|
| **encoding** | `'charmap' codec can't decode byte 0x81` เมื่อไฟล์มีภาษาไทย | **ตั้ง `PYTHONUTF8=1` เสมอ** — skill เปิดไฟล์โดยไม่ระบุ encoding ~25 จุด แก้ทีละจุดไม่คุ้ม |
| **`python3`** | `command not found` | ใช้ `python` |
| **launcher** | `ModuleNotFoundError: No module named 'yaml'` | **อย่าใช้ `trader_memory_cli.py`** — มันเด้งไป `uv run` ที่เป็น env คนละตัว → เรียก `thesis_store.py` / `thesis_ingest.py` / `thesis_review.py` ตรง ๆ |

path ในเอกสารต้นทางเขียน `skills/...` แต่ของเราอยู่ `.claude/skills/...`

## สายงานเต็ม

```
python -m stocks              # 1. หาหุ้น    → output/stocks_scan_YYYY-MM-DD.csv
python -m stocks.regime       # 2. ดูตลาด    → reports/exposure_decision_latest.json
        ↓
check_circuit_breaker.py      # 3. เบรกเกอร์  → reports/circuit_breaker_decision_*.json
position_sizer.py             # 4. ซื้อกี่หุ้น → reports/position_sizer_*.json
thesis_ingest.py              # 5. บันทึกไม้  → state/theses/th_*.yaml
check_pre_trade_discipline.py # 6. ด่านวินัย  → GO / NO_GO
        ↓
                                 owner เคาะ → ยิงออเดอร์เอง
```

### คำสั่งจริง (คัดลอกไปใช้ได้เลย)

```bash
cd Project/AITrade
export PYTHONUTF8=1                     # ← ห้ามลืม

# 1-2. หาหุ้น + ดูภาวะตลาด
python -m stocks
python -m stocks.regime

# 3. เบรกเกอร์ — วันนี้เทรดได้ไหม (แก้ ACCOUNT ให้ตรงพอร์ตจริง)
python .claude/skills/drawdown-circuit-breaker/scripts/check_circuit_breaker.py \
  --state-dir state/theses --account-size 10000 --output-dir reports/
cp $(ls -t reports/circuit_breaker_decision_*.json | head -1) reports/circuit_breaker_decision_latest.json

# 4. ซื้อกี่หุ้น
python .claude/skills/position-sizer/scripts/position_sizer.py \
  --account-size 10000 --entry 70.34 --stop 64.71 --risk-pct 1.0 \
  --max-position-pct 20 --output-dir reports/

# 5. บันทึกเป็น thesis (ไฟล์ input: ticker/thesis_statement/thesis_type/entry_price/stop_price)
python .claude/skills/trader-memory-core/scripts/thesis_ingest.py \
  --source manual --input state/cfg_idea.json --state-dir state/theses
python .claude/skills/trader-memory-core/scripts/thesis_store.py \
  --state-dir state/theses transition <id> ENTRY_READY --reason "..."
python .claude/skills/trader-memory-core/scripts/thesis_store.py \
  --state-dir state/theses attach-position <id> --report reports/position_sizer_*.json

# 6. ด่านสุดท้าย
python .claude/skills/pre-trade-discipline-gate/scripts/check_pre_trade_discipline.py \
  --answers-file state/manual-entry-checklist.json --state-dir state/theses \
  --market-regime-decision reports/exposure_decision_latest.json \
  --circuit-breaker-decision reports/circuit_breaker_decision_latest.json \
  --output-dir reports/ --journal-dir state/journal/pre-trade-discipline
```

## `stocks/regime.py` — ทำไมต้องเขียนเอง

`pre-trade-discipline-gate` **ไม่มีวันตอบ GO** ถ้าไม่มีไฟล์ `exposure_decision` ป้อนเข้าไป
([check_pre_trade_discipline.py:285](../.claude/skills/pre-trade-discipline-gate/scripts/check_pre_trade_discipline.py#L285) — ไม่มีไฟล์ = `REVIEW_REQUIRED`)

ไฟล์นั้นมาจาก skill `exposure-coach` ของ repo ต้นทาง ซึ่งเราไม่ได้เอามา → เขียนเองแทน เพราะต้องการแค่ 2 ตัวเลขที่ yfinance ให้ฟรี:

| SPY เหนือ MA200 | breadth (% หุ้น S&P เหนือ MA200 ตัวเอง) | ผล |
|---|---|---|
| ✅ | ≥ 40% | 🟢 `NEW_ENTRY_ALLOWED` |
| ✅ | < 40% | 🟡 `REDUCE_ONLY` — ดัชนีขึ้นแต่หุ้นส่วนใหญ่ร่วง = ขาขึ้นเปราะ |
| ❌ | — | 🔴 `CASH_PRIORITY` |

## ประตูวินัยบล็อกอะไรบ้าง (ทดสอบจริงแล้ว ทั้ง 4 เคส → NO_GO)

1. เสี่ยงจริง > เสี่ยงที่วางแผน (`actual_risk_dollars > planned_risk_dollars`)
2. ไม่ได้ตั้ง stop ล่วงหน้า
3. เบรกเกอร์สั่ง COOLDOWN / HALTED
4. ตลาดสั่ง CASH_PRIORITY / REDUCE_ONLY

บวก: entry ไม่อยู่ในแผน · size ไม่ยืนยัน · มีไม้ขาดทุนใน revenge window

## ค่าตั้งต้นของเบรกเกอร์ (ปรับได้หมดผ่าน CLI)

| กฎ | default | ผล |
|---|---|---|
| ขาดทุนวันเดียว | 2% ของพอร์ต | HALTED ถึงวันทำการถัดไป |
| แพ้ติดกัน | 2 ไม้ | COOLDOWN 24 ชม. |
| ขาดทุนรายสัปดาห์ | 5% | HALTED ถึงจันทร์ |
| ขาดทุนรายเดือน | 8% | HALTED ถึงวันที่ 1 |

ใช้ **realized P&L เท่านั้น** (ไม่นับกำไร/ขาดทุนบนกระดาษ) · state ว่าง = TRADING_ALLOWED

## 🔴 ค้าง — ต้องให้ owner เคาะ

- **`--account-size` ที่ใช้อยู่ = $10,000 เป็นเลขสมมติของ Rex** ยังไม่ใช่พอร์ตจริง → ทุกตัวเลขความเสี่ยง/จำนวนหุ้นในรายงานตอนนี้เป็นตัวอย่าง
- **MT5 broker coverage** — ยังไม่รู้ว่าโบรกมีหุ้นสหรัฐให้เทรดกี่ตัว (terminal ไม่ได้ login)
- **ทองยังไม่ต่อเข้าชั้นวินัย** — `regime.py` ตอนนี้ดูแต่ตลาดหุ้น; ทองต้องให้ `smartmoney/` เจน exposure_decision ของตัวเอง
