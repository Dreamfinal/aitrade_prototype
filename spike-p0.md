# spike-p0.md — P0 spike ผลพิสูจน์ท่อข้อมูล (Design.md §9)

> mission: `m-20260622-rey-dex-p0spike` · by Dex · 2026-06-22
> หลักฐานทั้งหมดรันจริงด้วย `spike_p0.py` (Bitkub **public** API, ไม่ใช้ key) — รันซ้ำได้: `python spike_p0.py`

## สรุป 1 บรรทัด
data layer Phase 1: **Bitkub primary = REST `/tradingview/history` ตรง (ccxt ไม่รองรับ bitkub เลย)** · watchlist = ครบ 8 เหรียญ (มีคู่ THB ทุกตัว) · history = พอเหลือเฟือ (251 แท่ง @1D)

---

## ข้อ 1 — ccxt มี bitkub / fetchOHLCV ไหม? ❌ ไม่มี bitkub เลย

```
ccxt 4.5.59
bitkub in ccxt.exchanges : False
hasattr(ccxt,'bitkub')   : False   <- ccxt.bitkub() เรียกไม่ได้ด้วยซ้ำ (AttributeError)
```

**สรุป:** ไม่ใช่แค่ขาด `fetchOHLCV` — ccxt **ไม่รู้จัก Bitkub เลย** → ต้องยิง **Bitkub REST `/tradingview/history` ตรง** สำหรับ data source หลัก (ตรงกับ Design §9 ข้อ 1 ทางเลือกสำรอง)

### พารามิเตอร์ Bitkub REST ที่ verify แล้วใช้ได้จริง
```
GET https://api.bitkub.com/tradingview/history
  ?symbol=BTC_THB        <- รูปแบบ COIN_THB (สำคัญ: กลับด้านจาก market/symbols ที่เป็น THB_COIN)
  &resolution=1D         <- 1 / 5 / 15 / 60 / 240 / 1D
  &from=<unix_sec>
  &to=<unix_sec>
ตอบ: {"s":"ok", "t":[...],"o":[...],"h":[...],"l":[...],"c":[...],"v":[...]}  (TradingView UDF, array ขนาน)
```

⚠️ **กับดักรูปแบบ symbol (ต้องระวังตอน implement):**
- `/api/market/symbols` คืนชื่อแบบ **`THB_BTC`**
- `/tradingview/history` ต้องการ **`BTC_THB`** (กลับด้าน)
→ data_provider ต้อง normalize สองฝั่งนี้

### ผลพลอยได้ (มีผลต่อ data layer): ccxt ยังใช้ทำ fallback ได้
Design §4 ให้ fallback เป็น Binance/CoinGecko ผ่าน CCXT — verify แล้ว `ccxt.binance().has['fetchOHLCV'] == True`
→ **โครง data_provider: Bitkub = REST ตรง (primary) · ccxt = ชั้น fallback (Binance) เท่านั้น** ไม่ต้องฝืนใช้ ccxt กับ Bitkub

---

## ข้อ 2 — เหรียญไหนมีคู่ THB จริง? ✅ ครบทั้ง 8 ตัว

ตรวจกับ `/api/market/symbols` (Bitkub มี 367 คู่ THB ทั้งหมด):

| BTC | ETH | SOL | XRP | ADA | DOGE | BNB | AVAX |
|-----|-----|-----|-----|-----|------|-----|------|
| ✅  | ✅  | ✅  | ✅  | ✅  | ✅   | ✅  | ✅   |

**สรุป:** Design §9 เดาว่า BNB/AVAX อาจไม่มี — **ผิด ทั้งคู่มีคู่ THB จริง** → watchlist Phase 1 ใช้ได้ครบ 8 ตัว ไม่ต้องตัดตัวไหนออก

watchlist ที่ verify แล้ว (config/watchlist.yml):
```
BTC_THB ETH_THB SOL_THB XRP_THB ADA_THB DOGE_THB BNB_THB AVAX_THB
```

---

## ข้อ 3 — แท่งเทียนพอคำนวณ SMA50 + ADX14 ไหม? ✅ พอเหลือ

ดึง BTC_THB @resolution=1D ย้อน 250 วัน:
```
status   : ok
candles  : 251          <- ต้องการ SMA50=50, ADX14~28 (14*2 warm-up) → 251 พอเหลือมาก
last_close_thb : 2,119,576.48
enough_for_sma50_adx14 : True
```

**สรุป:** history พอสำหรับ indicator ทุกตัวใน P1 (SMA50/ADX14/ATR14) ขอแค่ส่ง `from/to` ช่วงกว้างพอ (เช่น ~200+ วันสำหรับ 1D) — ปรับ lookback ตาม resolution ที่ใช้จริง

---

## ของแถมสำหรับ TDD รอบหน้า (ข้อเท็จจริงที่ล็อกแล้ว)
1. **data source หลัก = HTTP REST ตรง** ไม่ใช่ ccxt → mock/test data_provider mock ที่ HTTP layer (stub JSON `/tradingview/history`)
2. **payload เป็น TradingView UDF** (array ขนาน t/o/h/l/c/v ไม่ใช่ list ของ dict) → adapter แปลงเป็น DataFrame คอลัมน์ open/high/low/close/volume + index= timestamp
3. **symbol normalize 2 ทิศ** (`THB_BTC` ↔ `BTC_THB`) — ใส่ใน test case
4. rate-limit Design §4 (100 req/s, cache+backoff 4 ชั้น) ยังไม่ probe ในรอบนี้ (อยู่นอก scope spike — ใช้งานจริงหลักสิบ req/วัน ห่างเพดานมาก)

## ไฟล์ที่สร้างในรอบนี้
- `spike_p0.py` — script probe (รันซ้ำได้, มี self-check assert)
- `spike-p0.md` — ไฟล์นี้

> หมายเหตุ: รอบนี้ `pip install ccxt` ลงเครื่องเพื่อ probe (ผลคือ ccxt **ไม่รองรับ bitkub** แต่จำเป็นต่อ fallback Binance อยู่ดี) — Phase 1 จริงจะ pin ใน requirements ตอน implement
