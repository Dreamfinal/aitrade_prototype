"""วิทยายุทธ 3 (สำนักเกาะรถหลังชนกำแพง) — Stage 0: วัด premise ก่อนคิดจะทำกลยุทธ์

โจทย์เดียว: **หลังราคาทะลุแนวโครงสร้างจริง มันไหลต่อไปไกลแค่ไหน นานแค่ไหน**
ถ้าไม่มีแรงเฉื่อยจริง = วิชานี้ตายตั้งแต่ต้น ไม่ต้องคุยพารามิเตอร์ (D-44)

นิยามตรึงล่วงหน้าตามที่ Sara กำหนด (BACKLOG.md §วิทยายุทธ 3) — ห้ามจูน:
  - แนว = swing pivot จริง (fractal k=2: ต้องมี 2 แท่งขนาบทั้งสองข้าง) ยืนยันช้า k แท่ง = ไม่มี lookahead
  - ทะลุ = ปิดแท่งเลย level >= 1 สเปรด ($0.24) · ไส้แตะไม่นับ
  - SL = swing ฝั่งตรงข้ามที่ยังไม่ถูกทำลาย (โครงสร้าง ตามรูป owner) · TP = 1R เป้าเดียว
  - ถือทีละไม้ · level ที่ใช้แล้วถือว่าใช้หมด (ห้ามเข้าซ้ำ) · entry เฉพาะ 06:00-20:00Z · ปิดบังคับ 19:45Z
  - SL ชนะเมื่อแท่งเดียวกันแตะทั้ง SL และ TP (conservative ตาม D-31)

รันเดี่ยว ๆ ได้: python -m backtest.fable.vityayut3_premise
"""
import sys
from pathlib import Path

import pandas as pd

SPREAD = 0.24          # D-18 ยืนยันจาก tick history จริง
PIVOT_K = 2            # Sara: swing ต้องมี >=2 แท่งขนาบสองข้าง
SESSION_START, SESSION_END = 6, 20      # UTC — ชั่วโมงที่ MT5 owner เปิดจริง
FORCE_CLOSE_HOUR, FORCE_CLOSE_MIN = 19, 45

DATA = Path(__file__).resolve().parents[2] / "backtest" / "data" / "xauusd_m15.csv"


def load(tf):
    d = pd.read_csv(DATA, parse_dates=["time"]).set_index("time")
    if tf != "15min":
        d = d.resample(tf).agg({"open": "first", "high": "max", "low": "min",
                                "close": "last", "volume": "sum"}).dropna()
    return d


def pivots(d, k=PIVOT_K):
    """คืน series ของ swing high/low ที่ 'รู้ได้จริง ณ เวลานั้น' (เลื่อน k แท่ง กัน lookahead)"""
    h, l = d["high"], d["low"]
    is_hi = h == h.rolling(2 * k + 1, center=True).max()
    is_lo = l == l.rolling(2 * k + 1, center=True).min()
    # pivot ที่แท่ง i ยืนยันได้ตอนแท่ง i+k → เลื่อนไป k แล้ว ffill
    last_hi = h.where(is_hi).shift(k).ffill()
    last_lo = l.where(is_lo).shift(k).ffill()
    return last_hi, last_lo


def run(d, tf_label):
    last_hi, last_lo = pivots(d)
    hour = d.index.hour
    in_session = (hour >= SESSION_START) & (hour < SESSION_END)

    highs, lows, closes = d["high"].values, d["low"].values, d["close"].values
    hi_lv, lo_lv = last_hi.values, last_lo.values
    times = d.index
    n = len(d)

    trades = []
    used = set()          # level ที่ใช้ยิงไปแล้ว — ห้ามเข้าซ้ำ
    i = 0
    while i < n - 1:
        if not in_session[i] or pd.isna(hi_lv[i]) or pd.isna(lo_lv[i]):
            i += 1
            continue

        side = sl = None
        if closes[i] < lo_lv[i] - SPREAD:            # ทะลุแนวรับลง → SELL
            side, level, sl = -1, lo_lv[i], hi_lv[i]
        elif closes[i] > hi_lv[i] + SPREAD:          # ทะลุแนวต้านขึ้น → BUY
            side, level, sl = 1, hi_lv[i], lo_lv[i]
        if side is None or round(level, 3) in used:
            i += 1
            continue
        used.add(round(level, 3))

        entry = closes[i]
        R = (sl - entry) if side < 0 else (entry - sl)
        if R <= 0:                                    # SL อยู่ผิดฝั่ง = ตั้งไม่ได้
            i += 1
            continue
        tp = entry - R if side < 0 else entry + R

        # เดินหน้าทีละแท่งจนกว่าจะจบ — SL ชนะถ้าโดนทั้งคู่ในแท่งเดียว
        outcome, bars, mfe, mae = "force_close", 0, 0.0, 0.0
        j = i + 1
        while j < n:
            bars = j - i
            fav = (entry - lows[j]) if side < 0 else (highs[j] - entry)
            adv = (highs[j] - entry) if side < 0 else (entry - lows[j])
            mfe, mae = max(mfe, fav), max(mae, adv)
            hit_sl = highs[j] >= sl if side < 0 else lows[j] <= sl
            hit_tp = lows[j] <= tp if side < 0 else highs[j] >= tp
            if hit_sl:
                outcome = "sl"
                break
            if hit_tp:
                outcome = "tp"
                break
            t = times[j]
            if (t.hour, t.minute) >= (FORCE_CLOSE_HOUR, FORCE_CLOSE_MIN) or t.date() != times[i].date():
                outcome = "force_close"
                break
            j += 1

        exit_px = closes[min(j, n - 1)]
        realized = ((entry - exit_px) if side < 0 else (exit_px - entry)) / R
        if outcome == "tp":
            realized = 1.0
        elif outcome == "sl":
            realized = -1.0
        trades.append({"time": times[i], "side": side, "R_usd": R, "outcome": outcome,
                       "bars": bars, "mfe_R": mfe / R, "mae_R": mae / R, "realized_R": realized})
        i = j + 1                                     # ถือทีละไม้: ข้ามไปหลังไม้ปิด

    return pd.DataFrame(trades)


def report(t, tf_label, bar_hours):
    n = len(t)
    if n == 0:
        print(f"  {tf_label}: ไม่มีสัญญาณ")
        return
    hrs = t["bars"] * bar_hours
    cost_R = SPREAD / t["R_usd"].median()
    wins = (t.outcome == "tp").mean()
    days = t["time"].dt.date.nunique()
    span_years = (t["time"].max() - t["time"].min()).days / 365.25

    print(f"\n=== {tf_label} — {n} ไม้ / {days} วันที่มีไม้ / {span_years:.2f} ปี "
          f"({n/span_years:.0f} ไม้ต่อปี, {n/days:.2f} ไม้ต่อวันที่เล่น) ===")
    print(f"  R median          : ${t.R_usd.median():.2f}   (สเปรด = {cost_R*100:.1f}% ของ R)")
    print(f"  ผลลัพธ์            : TP {wins*100:.1f}%  |  SL {(t.outcome=='sl').mean()*100:.1f}%  "
          f"|  ปิดบังคับ {(t.outcome=='force_close').mean()*100:.1f}%")
    print(f"  expectancy (ดิบ)   : {t.realized_R.mean():+.4f} R/ไม้")
    print(f"  expectancy (หักสเปรด): {t.realized_R.mean()-cost_R:+.4f} R/ไม้   <-- ตัวตัดสิน")
    print(f"  รวมทั้งช่วง        : {t.realized_R.sum()-cost_R*n:+.1f} R (หักสเปรดแล้ว)")
    print(f"  --- premise: แรงเฉื่อยหลังทะลุ ---")
    print(f"  MFE (ไหลต่อได้ไกลสุด): median {t.mfe_R.median():.2f}R | p75 {t.mfe_R.quantile(.75):.2f}R "
          f"| p90 {t.mfe_R.quantile(.90):.2f}R")
    print(f"  แตะ 1R ระหว่างทาง   : {(t.mfe_R>=1).mean()*100:.1f}% ของไม้")
    print(f"  เวลาถือ (ชม.)      : median {hrs.median():.1f} | p75 {hrs.quantile(.75):.1f} "
          f"| p90 {hrs.quantile(.90):.1f}  (เพดาน session ~14)")


if __name__ == "__main__":
    print(f"วิทยายุทธ 3 Stage 0 — premise test | spread ${SPREAD} | pivot k={PIVOT_K} "
          f"| session {SESSION_START:02d}-{SESSION_END:02d}Z")
    results = {}
    for tf, label, bh in [("15min", "M15", 0.25), ("1h", "H1", 1.0)]:
        t = run(load(tf), label)
        results[label] = t
        report(t, label, bh)

    # self-check: กติกาพื้นฐานต้องไม่พัง
    for label, t in results.items():
        if len(t) == 0:
            continue
        assert (t.R_usd > 0).all(), f"{label}: R ต้องเป็นบวกทุกไม้"
        assert t.time.is_monotonic_increasing, f"{label}: ไม้ต้องเรียงเวลา (ถือทีละไม้)"
        assert (t.mfe_R >= -1e-9).all(), f"{label}: MFE ต้องไม่ติดลบ"
        assert t.realized_R.between(-1.001, 1.001).all(), f"{label}: realized_R ต้องอยู่ใน [-1,1]"
    print("\n[self-check] ผ่าน — R>0, ไม้ไม่ทับเวลากัน, MFE>=0, realized_R อยู่ในกรอบ")

    out = Path(__file__).resolve().parents[2] / "reports" / "vityayut3_stage0.json"
    pd.concat([t.assign(tf=k) for k, t in results.items()]).to_json(out, orient="records",
                                                                   date_format="iso", indent=1)
    print(f"[saved] {out}")
    sys.exit(0)
