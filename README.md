# AITrade Prototype

AITrade เป็น research prototype สำหรับทดลองระบบวิเคราะห์ตลาดหลายสินทรัพย์ โดยรวม data ingestion, technical analysis, backtesting, risk controls, paper trading และ dashboard/API ไว้ใน repo เดียว โค้ดส่วน MT5 เน้น XAUUSD และออกแบบให้ทดลองบน demo/paper ก่อนเสมอ

> สถานะสำคัญ: นี่ไม่ใช่ระบบ production และไม่ได้รับรองให้ใช้เงินจริง ผล backtest ไม่ใช่คำรับประกันผลลัพธ์ในอนาคต

## ทำอะไรได้บ้าง

- วิเคราะห์ crypto จาก Bitkub/public fallback พร้อม indicator, pattern, sentiment และ signal feed
- อ่านตลาด forex/metals/indices ผ่าน MetaTrader 5 บน Windows
- สร้างหลักฐานเชิงเทคนิคสำหรับ XAUUSD และรวมหลาย rule เป็น forecast
- ทำ backtest, walk-forward, Monte Carlo drawdown และ Deflated Sharpe Ratio
- ทดลอง paper-trading loop พร้อม safeguard, kill switch, daily-loss cap, lot cap และ idempotency/reconciliation
- สแกนหุ้นสหรัฐ, ประเมิน market regime และใช้ discipline gates ก่อนเปิดสถานะ
- เปิด FastAPI dashboard/API สำหรับ report, analysis, portfolio, positions, smart-money evidence และ chart overlay
- ใช้ local Ollama เป็น LLM layer ได้ โดยไม่บังคับ cloud API

## โครงสร้างหลัก

| Path | หน้าที่ |
| --- | --- |
| `analysis/` | indicator, pattern, sentiment, risk และ TA advisor |
| `data_provider/` | adapter สำหรับ Bitkub และ MT5 |
| `backtest/` | engine, walk-forward, Monte Carlo, DSR และ strategy experiments |
| `smartmoney/` | evidence rules, forecast combination, sizing และ audit card |
| `body/` | sense → decide → safeguard → execute/paper execute |
| `stocks/` | US-stock scanner และ market-regime tools |
| `news/`, `signals/` | news ingestion, sentiment cache, signal rules/feed |
| `output/` | dashboard source และ generated output ที่ไม่เป็นความลับ |
| `tests/` | unit/integration tests |
| `Design.md` | แนวคิดและสถาปัตยกรรมเดิมของระบบ |
| `PROJECT_STATUS.md` | จุดที่ระบบอยู่และงานที่ควรทำต่อ |
| `AGENTS.md` | ข้อกำกับสำหรับ coding agent ที่รับช่วง |

## เริ่มต้น

แนะนำ Python 3.11 บน Windows หากต้องใช้ MT5

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item config\.env.example .env
```

แก้ `.env` เฉพาะในเครื่องของตัวเอง ห้าม commit ค่า `MT5_LOGIN`, `MT5_PASSWORD`, server ส่วนตัว, API key หรือ token ใด ๆ

รัน test:

```powershell
$env:PYTHONUTF8='1'
python -m pytest -q
```

เปิด API/dashboard:

```powershell
python -m uvicorn server:app --reload
```

ทดลอง body แบบหนึ่งรอบ:

```powershell
$env:AITRADE_MODE='demo'
python -m body.run_once
```

MT5 Python package ต้องมี MetaTrader 5 terminal อยู่บนเครื่องเดียวกัน การ attach terminal ที่ login ไว้แล้วปลอดภัยกว่าการเก็บรหัสผ่านในไฟล์

## Safety model

- default เป็น `demo`
- `AUTOTRADE_KILL` ใช้หยุดการยิง order
- `AITRADE_MAX_LOT`, `AITRADE_MAX_LOSS` และ `AITRADE_MAX_DEV` เป็น hard limits
- `mode_guard` บล็อกเมื่อ config ระบุ demo แต่ terminal เป็นบัญชีจริง
- order acknowledgement ไม่ถูกเชื่อทันที; execution จะ reconcile กับ position จริง
- ห้ามเปิดเงินจริงเพียงเพราะ test ผ่าน ต้องมี review ของ strategy, costs, execution realism และ risk budget แยกต่างหาก

## ข้อมูลที่ไม่อยู่ใน repo นี้

snapshot นี้ตั้งใจตัด credential, account ID, local user paths, runtime state, trade journals, private account reports, scheduled-task scripts และ git history ของ workspace เดิมออก ข้อมูลตลาดบางชุดที่ผูกกับบัญชีถูกตัดออกด้วยและต้อง regenerate จากบัญชี demo/แหล่งข้อมูลของผู้ศึกษาเอง

อ่าน [PROJECT_STATUS.md](PROJECT_STATUS.md) และ [AGENTS.md](AGENTS.md) ก่อนเริ่มแก้โค้ดค่ะ

