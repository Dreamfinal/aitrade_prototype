# Spec — Stocks Lane (US equities) เข้า AITrade

> **2026-07-11** · owner เคาะ · สืบเนื่องจาก repo [`tradermonty/claude-trading-skills`](https://github.com/tradermonty/claude-trading-skills)

## เป้าหมาย

ขยาย AITrade จาก **ทองอย่างเดียว (XAUUSD)** → **ทอง + หุ้นสหรัฐ** โดยไม่แตะ smartmoney engine เดิม

## ที่มา / การตัดสินใจ

Owner ต้องการ "ยัด repo `claude-trading-skills` เข้า AITrade" แกะ repo จริงแล้วพบว่า:

- **60+ skills · 589 python scripts** — ~75-80% ไม่เกี่ยว (ภาษีปันผล, options, meta-skills)
- **screener ของเขา (vcp/canslim) ผูก FMP API key แน่น** — `Prerequisites: FMP API key`
- **แต่ชั้นวินัย 5 ตัว = offline ล้วน** — *"without any external API"*, *"intentionally offline"*

**เคาะ = cherry-pick (option A)**: เอาชั้นวินัย + เขียน screener เองด้วย yfinance ฟรี
เหตุผล: สูตรที่ owner ต้องการง่ายกว่า CANSLIM เต็ม และ yfinance ให้ข้อมูลครบกว่า (EPS 49 ไตรมาส vs FMP 250 req/วัน)

## หลักฐานที่ probe แล้ว (2026-07-11)

| สิ่งที่วัด | ผล |
|---|---|
| `yf.Ticker('NVDA').get_earnings_dates()` | **49 ไตรมาส** Reported EPS — ฟรี ไม่มี key |
| `quarterly_income_stmt` | ❌ แค่ 5 ไตรมาส — **ไม่พอ** (YoY 3 ไตรมาสต้องใช้ 7) |
| MT5 broker coverage | ⏳ **ยังวัดไม่ได้** — terminal ยังไม่ได้ login (`-6 Authorization failed`) |

## สโคป

### สัญญาณ (lane หุ้น)

| เงื่อนไข | สูตร |
|---|---|
| ราคาเหนือ MA200 | `close > close.rolling(200).mean()` |
| volume พุ่ง | `volume > volume.rolling(50).mean() * 1.5` |
| กำไรโต | EPS growth **> 25% ติดกัน 3 ไตรมาส** |

**ตัดสินผ่าน/ไม่ผ่านด้วย YoY** (มาตรฐาน CANSLIM ตัว C) · **แสดง QoQ เป็นคอลัมน์คู่** ไว้ดูโมเมนตัม (owner สั่ง)

Universe = **S&P 500 (Wikipedia) + Mag 7**

### ชั้นวินัย (ใช้ร่วม ทอง + หุ้น)

ก๊อป 5 skills จาก repo — ทั้งหมด offline ไม่ใช้ API:
`position-sizer` · `drawdown-circuit-breaker` · `pre-trade-discipline-gate` · `trader-memory-core` · `signal-postmortem`

## โครงสร้าง

```
Project/AITrade/
├── smartmoney/          ← ทอง (เดิม — ไม่แตะ)
├── body/                ← execution (เดิม — ไม่แตะ)
├── stocks/              ← 🆕 lane หุ้น (แพ็กเกจอิสระ ถอดทิ้งได้)
│   ├── universe.py      #  S&P500 + Mag7
│   ├── scanner.py       #  MA200 + vol surge + EPS streak
│   └── __main__.py      #  python -m stocks
└── .claude/skills/      ← 🆕 5 skill วินัย
```

`stocks/` **ไม่ import** `smartmoney/` หรือ `body/` — ถอดทิ้งได้โดยไม่กระทบทอง

## Data flow

```
1. universe          → 503 + Mag7 tickers            (Wikipedia, ฟรี)
2. yf.download batch → MA200 + vol surge (pandas)    → ~50-100 ตัว
3. get_earnings_dates ตัวที่รอด → EPS streak YoY|QoQ → ~5-15 ตัว
4. รายงาน → Rex อ่าน+ตัดสิน → discipline gate → position-sizer → owner เคาะยิง
```

เข้ากับสถาปัตยกรรมเดิม: **engine = evidence · Rex = decision layer · Rex-in-the-loop**

## Error handling

- yfinance rate limit → download เป็น chunk + retry
- ticker ที่ไม่มี EPS / ข้อมูลสั้นกว่า 200 วัน → skip (log ชื่อไว้ ไม่เงียบ)
- Wikipedia เปลี่ยนโครงตาราง → fail loud (อย่า fallback เงียบ)

## Test

`assert` **NVDA ผ่าน YoY streak** — รู้คำตอบจริงแล้ว: +131% / +82% / +60%
คำนวณผิดเมื่อไหร่ test แดงทันที

## จงใจไม่ทำ (ponytail)

- ❌ cache/DB — รัน 2-3 นาที ยังทนได้ · เพิ่มเมื่อช้าจริง
- ❌ backtest — คนละงาน
- ❌ auto-execute — Rex-in-the-loop เหมือนทอง
- ❌ FMP / FINVIZ key

## ค้าง / ความเสี่ยง

1. **MT5 broker coverage ยังไม่รู้** — ถ้าโบรกมีหุ้นให้เทรด < 50 ตัว ต้องคุยเรื่องช่องทางเทรดใหม่ (Alpaca/IBKR)
2. **CFD swap fee** — โบรก forex คิด swap รายวัน กลยุทธ์นี้ถือ 4-12 สัปดาห์ → ต้นทุนถือครองต้องคำนวณเข้าไปใน position-sizer
3. `get_earnings_dates()` เป็น scrape (ไม่ใช่ API ทางการ) — ถ้า Yahoo เปลี่ยนหน้า อาจพัง → มี test คุมอยู่
