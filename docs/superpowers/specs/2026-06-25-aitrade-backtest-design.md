# AITrade Backtest — Design (2026-06-25)

## Goal
พิสูจน์ว่ากลยุทธ์ปัจจุบันของระบบ "ทำเงินจริงไหม" บนราคาในอดีต — net หลังหักค่าธรรมเนียม.
ตอบคำถามก่อนเปิดเทรดจริง (pre-W4): win rate / กำไร-ขาดทุนสุทธิ / drawdown.

## Scope (เคาะกับ owner 2026-06-25)
- **กลยุทธ์ = กฎปัจจุบันตรง ๆ:** เข้าเมื่อ `compute_levels` ให้ verdict `trade` → ซื้อที่ close แท่งนั้น
  (entry); ออกเมื่อราคาแตะ target (กำไร) หรือ stop-loss (ขาดทุน); ถือทีละ 1 ไม้/เหรียญ.
- **ข้อมูล:** Bitkub OHLCV `tf=240` (4 ชม.) ย้อนหลังเท่าที่ provider ให้, ทุกเหรียญใน `WATCHLIST`.
- **Output:** HTML report standalone (ดับเบิลคลิกเปิด) — สรุปรวม + ตารางต่อเหรียญ + equity curve.

## Key decisions
1. **Replay สัญญาณ:** `indicators.compute(df)` ครั้งเดียวบนประวัติเต็ม แล้วอ่านทีละแถว.
   indicators ทุกตัว backward-looking (ewm/rolling/diff/shift) → ค่าที่แถว i เท่ากับ
   `summarize(df[:i+1])` เป๊ะ → O(n) ไม่ใช่ O(n²), และตรงกับ live path.
2. **Entry = close[i]** (act ที่ปิดแท่ง); **exit เช็คตั้งแต่แท่ง i+1** → ไม่มี lookahead bias.
3. **ชน target+SL ในแท่งเดียว → นับ SL ก่อน** (อนุรักษ์นิยม, ไม่เข้าข้างตัวเอง).
4. **fee 0.25%/ครั้ง** ทั้งเข้า-ออก (ใช้ `ta_advisor.FEE_PCT`); net return = `exit*(1-fee)/(entry*(1+fee)) - 1`.
5. **equity curve = ลงทุนไม้ละเท่ากันคงที่** (fixed stake) → cumulative net P&L เรียงตามเวลา.
   เลี่ยงปัญหา compounding ไม้ทับซ้อนข้ามเหรียญ. วาดด้วย inline SVG polyline (เหมือน sparkline เดิม)
   → report standalone ไม่พึ่ง lightweight-charts/server.

## Components (2 ไฟล์ใหม่ `backtest/`)
- **`backtest/engine.py`** — pure, ไม่แตะเน็ต. `simulate(ind_df, *, k, r, fee, stake) -> {trades, equity, stats}`.
  - trade = {entry_ts, exit_ts, entry, exit, target, sl, outcome(win/loss), net_pnl, rr}.
  - stats = {n_trades, n_wins, win_rate, net_pnl, net_pnl_pct, avg_rr, max_drawdown, bars_held_avg}.
- **`backtest/run.py`** — IO/เน็ต. ดึง OHLCV (tf=240) ทุกเหรียญ → `simulate` ต่อเหรียญ →
  รวม trades (sort by exit_ts) เป็น equity curve เดียว → render HTML → เขียน `output/backtest_report.html`.
  - CLI: `python -m backtest.run`.

## Out of scope (กันคาดหวังเกิน)
- ไม่จำลอง slippage / สภาพคล่อง (สมมติได้ราคา target/SL เป๊ะ).
- long อย่างเดียว (ระบบไม่มี short).
- ไม่ optimize พารามิเตอร์ (k/r ชุดปัจจุบันชุดเดียว).
- ไม่ผูกกับ /report dashboard (เป็น report แยก).

## Testing
engine = money path → `test_backtest_engine.py` ด้วย OHLCV สังเคราะห์ที่รู้ผล:
- เคสราคาวิ่งแตะ target → 1 win, net_pnl = ผลที่คำนวณมือ (รวมหัก fee).
- เคสราคาร่วงแตะ SL → 1 loss, net_pnl ติดลบตามคำนวณ.
- เคส target+SL แท่งเดียว → นับ loss (SL-first).
- เคสไม่มีสัญญาณ trade → 0 เทรด.
- fee=0 vs fee>0 → net_pnl ต่างกันตามค่าธรรมเนียม.
