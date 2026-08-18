"""backtest/fable/regime_scan.py — task-10 Stage 0: วัดขนาดโอกาสวัน range_wide + regime shift (D-38)

รันโดย Rex 2026-07-24 (interactive) ตอบคำถาม owner "เช้าตลาดนิ่ง ควรเล่นไหม" — เจอ regime shift
เลยยกเป็น Stage-0 canonical. ผลตัวเลข frozen ที่ reports/vityayut2_stage0_regime.json (กฎเหล็ก #2)

หมายเหตุวิธี (Dex verify ตอนรับไม้ต่อ):
  - filter จำลองสูตร strategy_d (floor=max(0.15%*ref, 10*spread), cap=1.0%*ref) โดย ref = close
    แท่งสุดท้ายของ box — เป็น approximation; ของจริงให้เรียก StraddleStrategy.plan() ทับประวัติ
    (ต่างกันได้เล็กน้อย + ที่นี่ยังไม่ตัดวันข่าว → % ที่ D ได้เล่นจริงต่ำกว่านี้ ไม่ใช่สูงกว่า)
  - fade test = ท่าหยาบ M15 (กรอบ 00-02Z, เล่น 02-06Z, SL ครึ่งกรอบ, TP กลับ mid, ทั้งคู่ในชุดเดียว
    นับแพ้ตาม pessimism rule ของ engine) — เจตนาคือวัดทิศพฤติกรรม ไม่ใช่ backtest เต็ม

รัน:  PYTHONUTF8=1 python -m backtest.fable.regime_scan   (จากรากโปรเจค AITrade)
"""
import json
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
CSV = ROOT / "backtest" / "data" / "xauusd_m15.csv"
OUT = ROOT / "reports" / "vityayut2_stage0_regime.json"
SPREAD = 0.24                      # D-18
FLOOR_PCT, CAP_PCT = 0.0015, 0.010   # strategy_d.py defaults (D-12)


def _windows(df):
    out = {}
    for name, (a, b) in {"box_00_06Z": (0, 6), "eu_06_13Z": (6, 13), "ny_13_20Z": (13, 20)}.items():
        w = df[(df["h"] >= a) & (df["h"] < b)]
        g = w.groupby("day")
        rng = (g["high"].max() - g["low"].min()).dropna()
        rng = rng[rng > 0]
        eff = g.apply(lambda x: abs(x["close"].iloc[-1] - x["open"].iloc[0]) / c
                      if (c := x["close"].diff().abs().sum()) > 0 else np.nan,
                      include_groups=False).dropna()
        out[name] = {"n_days": int(len(rng)), "range_median": round(rng.median(), 2),
                     "range_p25": round(rng.quantile(.25), 2), "range_p75": round(rng.quantile(.75), 2),
                     "spread_pct_of_range": round(SPREAD / rng.median() * 100, 2),
                     "efficiency_ratio_median": round(eff.median(), 3)}
    return out


def _filter_by_year(df):
    box = df[df["h"] < 6].groupby("day").agg(hi=("high", "max"), lo=("low", "min"),
                                             ref=("close", "last"))
    box["rng"] = box.hi - box.lo
    floor = (FLOOR_PCT * box.ref).clip(lower=10 * SPREAD)
    cap = CAP_PCT * box.ref
    box["verdict"] = "pass"
    box.loc[box.rng < floor, "verdict"] = "range_narrow"
    box.loc[box.rng > cap, "verdict"] = "range_wide"
    box["yr"] = box.index.year
    out = {}
    for yr, g in box.groupby("yr"):
        vc = g["verdict"].value_counts(normalize=True).mul(100).round(1)
        out[int(yr)] = {"n_days": int(len(g)),
                        "pct_pass": float(vc.get("pass", 0.0)),
                        "pct_range_wide": float(vc.get("range_wide", 0.0)),
                        "pct_range_narrow": float(vc.get("range_narrow", 0.0)),
                        "box_median_usd": round(g.rng.median(), 2),
                        "box_median_pct_of_price": round((g.rng / g.ref).median() * 100, 3)}
    return out


def _fade_test(df):
    first = df[df["h"] < 2].groupby("day").agg(hi=("high", "max"), lo=("low", "min"))
    rest = df[(df["h"] >= 2) & (df["h"] < 6)]
    res = []
    for d, g in rest.groupby("day"):
        if d not in first.index:
            continue
        hi, lo = first.loc[d, "hi"], first.loc[d, "lo"]
        mid, w = (hi + lo) / 2, hi - lo
        if w <= 0 or g["high"].max() < hi:
            continue
        after = g[g["high"] >= hi]
        hit_t, hit_s = (after["low"] <= mid).any(), (after["high"] >= hi + w / 2).any()
        if hit_t and hit_s:      # both in the surviving set -> SL first (pessimism)
            res.append(1 if after.index[after["low"] <= mid][0]
                       < after.index[after["high"] >= hi + w / 2][0] else 0)
        elif hit_t or hit_s:
            res.append(1 if hit_t else 0)
    wr = sum(res) / len(res)
    return {"n_days": len(res), "winrate": round(wr, 3),
            "expectancy_R_before_costs": round(wr - (1 - wr), 3),
            "note": "fade upper edge of 00-02Z box during 02-06Z, RR~1:1 — breakeven needs 50%"}


def main():
    df = pd.read_csv(CSV, parse_dates=["time"])
    df["day"] = df["time"].dt.normalize()
    df["h"] = df["time"].dt.hour
    result = {
        "generated_by": "backtest/fable/regime_scan.py (Rex, task-10 stage 0, D-38)",
        "data": {"file": "backtest/data/xauusd_m15.csv", "sha256_prefix": "24f932a74f3bcbc1",
                 "rows": int(len(df)), "span": [str(df.time.min()), str(df.time.max())]},
        "session_windows": _windows(df),
        "d_filter_by_year": _filter_by_year(df),
        "morning_fade_test": _fade_test(df),
    }
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"\nwritten -> {OUT}")


if __name__ == "__main__":
    main()
