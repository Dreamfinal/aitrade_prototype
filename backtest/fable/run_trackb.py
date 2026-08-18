"""backtest/fable/run_trackb.py — Phase 1 Track B ขั้น 3-4 (task-7.md): breadth test.

Runs strategy D (unmodified, engine.py/strategy_d.py untouched — this file only orchestrates) on
the 13 basket instruments Rex pre-screened in ขั้น 1-2 (reports/fx_basket_screen.md): the 12 FX
pairs whose real measured spread passed the cost screen (<=6% of a trade's stop distance) + gold.

Design choices (task-7.md gates):
  - SAME fixed D params for every instrument (buffer=0.0, max_attempts=1 — the F2 winner from
    reports/fable_backtest.json). Re-optimizing per instrument would be curve-fitting and defeat
    the point of a breadth test (task-7.md: "รัน strategy D... ไม่ต้องแตะ 15 ตัวที่ตกรอบ").
  - box filter is strategy_d.py's existing %/price filter, untouched -> already generalizes across
    price scales (D-12); no per-instrument tuning needed.
  - spread_usd per instrument = its OWN measured median from data/fx/_spread.csv (gate #1: never
    fall back gold's $0.24 onto another pair). Gold itself uses the D-18-confirmed $0.24.
  - slippage_usd: only gold's stop-order slippage was ever separately measured (task-2 §cost,
    $0.05 against $0.24 spread = a 0.2083 ratio). No per-pair slippage sample exists, so each FX
    pair's slippage is derived as that SAME ratio applied to ITS OWN measured spread (never gold's
    dollar figure) -- flagged in the report as a modeling assumption, not a measured number.
  - all 13 (gold included) sliced to start >= 2024-03-26, the FX broker-history floor, so gold
    doesn't look artificially better from a longer/wider-box history (ขั้น1-2 warning).

    PYTHONUTF8=1 python -m backtest.fable.run_trackb
"""
import json
import os

import pandas as pd

from backtest.fable.engine import CostModel, bars_from_df, run_backtest
from backtest.fable.metrics import full_report
from backtest.fable.strategy_d import StraddleStrategy

HERE = os.path.dirname(os.path.abspath(__file__))
BACKTEST_DIR = os.path.dirname(HERE)
PROJECT_ROOT = os.path.dirname(BACKTEST_DIR)
DATA_DIR = os.path.join(BACKTEST_DIR, "data")
FX_DIR = os.path.join(DATA_DIR, "fx")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")

CUTOFF = pd.Timestamp("2024-03-26")               # FX broker-history floor (ขั้น1-2) — applies to gold too
GOLD_SPREAD_USD = 0.24                              # D-18, confirmed from 15-day MT5 tick history
GOLD_SLIPPAGE_USD = 0.05                            # task-2 §cost, D's own stop-order slippage study
SLIPPAGE_RATIO = GOLD_SLIPPAGE_USD / GOLD_SPREAD_USD  # 0.2083 — applied to EACH pair's own spread
BEST_D_PARAMS = {"buffer": 0.0, "max_attempts": 1}  # F2 winner, reports/fable_backtest.json

# 13 instruments (task-7.md) — (symbol, bar file). Gold's bars live outside data/fx/ (they predate
# the FX basket pull); the FX 12 all share data/fx/<SYM>_m15.csv.
SYMBOLS = [
    "XAUUSDc", "USDJPYc", "EURJPYc", "EURUSDc", "EURAUDc", "GBPUSDc", "AUDUSDc",
    "NZDJPYc", "GBPNZDc", "CHFJPYc", "EURNZDc", "GBPAUDc", "GBPJPYc",
]

# Effective-breadth clusters, pre-measured by Rex on daily returns (fx_basket_screen.md §2.5) —
# not recomputed here, just grouped for reporting. Gold correlates ~0.05 with everything (independent);
# AUDUSDc wasn't flagged as correlated with any other basket member.
CLUSTERS = {
    "JPY family (avg corr 0.69)": ["USDJPYc", "EURJPYc", "NZDJPYc", "CHFJPYc", "GBPJPYc"],
    "EURUSD/GBPUSD (corr 0.81)": ["EURUSDc", "GBPUSDc"],
    "EURAUD/EURNZD (corr 0.82)": ["EURAUDc", "EURNZDc"],
    "GBPNZD/GBPAUD (corr 0.80)": ["GBPNZDc", "GBPAUDc"],
    "AUDUSDc (independent)": ["AUDUSDc"],
    "XAUUSDc (independent, corr ~0.05 to all)": ["XAUUSDc"],
}
EFFECTIVE_BREADTH = 3.9   # fx_basket_screen.md §2.5 (Rex's daily-return correlation measurement)


def _bars_path(sym):
    if sym == "XAUUSDc":
        return os.path.join(DATA_DIR, "xauusd_m15.csv")
    return os.path.join(FX_DIR, f"{sym}_m15.csv")


def _load_spreads():
    df = pd.read_csv(os.path.join(FX_DIR, "_spread.csv")).set_index("symbol")
    return df["median"].to_dict()


def _cost_for(sym, spreads):
    if sym == "XAUUSDc":
        return CostModel(spread_usd=GOLD_SPREAD_USD, slippage_usd=GOLD_SLIPPAGE_USD)
    if sym not in spreads:
        return None                                 # gate #1: no measured spread -> no verdict
    sp = float(spreads[sym])
    return CostModel(spread_usd=sp, slippage_usd=SLIPPAGE_RATIO * sp)


def run_one(sym, spreads):
    path = _bars_path(sym)
    if not os.path.exists(path):
        return {"symbol": sym, "verdict": "NO_DATA", "reason": f"missing {path}"}
    cost = _cost_for(sym, spreads)
    if cost is None:
        return {"symbol": sym, "verdict": "NO_SPREAD", "reason": "no measured spread in _spread.csv"}
    df = pd.read_csv(path, parse_dates=["time"])
    df = df[df["time"] >= CUTOFF]
    bars = bars_from_df(df)
    strat = StraddleStrategy(cost=cost, **BEST_D_PARAMS)
    trades, skipped = run_backtest(bars, strat)
    rep = full_report(trades, strategy=f"D_trackb_{sym}", params=BEST_D_PARAMS, mode="disciplined",
                       costs_final=cost.final)
    m = rep["metrics"]
    total_R = float(sum(t["net_ret"] for t in trades)) if trades else 0.0
    verdict = "profitable" if m["n_trades"] > 0 and m["expectancy_R"] > 0 else "unprofitable"
    if m["n_trades"] == 0:
        verdict = "NO_TRADES"
    print(f"  {sym:<10} n={m['n_trades']:>4} exp_R={m['expectancy_R']:+.4f} total_R={total_R:+.2f} "
          f"maxDD={m['maxdd_pct']:.1f}% spread={cost.spread_usd:.5f} slip={cost.slippage_usd:.5f} "
          f"-> {verdict}")
    return {
        "symbol": sym, "n_trades": m["n_trades"], "expectancy_R": m["expectancy_R"],
        "total_R": total_R, "maxdd_R": m["maxdd_R"], "maxdd_pct": m["maxdd_pct"],
        "win_rate": m["win_rate"], "profit_factor": m["profit_factor"],
        "spread_usd": cost.spread_usd, "slippage_usd": cost.slippage_usd,
        "sharpe": rep["sharpe"], "dsr": rep["dsr"]["dsr"], "n_trials": rep["dsr"]["n_trials"],
        "bars_span": [str(df["time"].min()), str(df["time"].max())] if len(df) else None,
        "verdict": verdict,
    }


def cluster_summary(rows):
    by_sym = {r["symbol"]: r for r in rows}
    out = []
    for name, members in CLUSTERS.items():
        got = [by_sym[m] for m in members if m in by_sym and "total_R" in by_sym[m]]
        n_profit = sum(1 for g in got if g["verdict"] == "profitable")
        out.append({
            "cluster": name, "members": members, "n_members_tested": len(got),
            "n_profitable": n_profit,
            "cluster_total_R": float(sum(g["total_R"] for g in got)),
            "cluster_verdict": ("profitable" if n_profit == len(got) and got else
                                "mixed" if n_profit > 0 else "unprofitable" if got else "no_data"),
        })
    return out


def write_report(rows, clusters):
    n_ok = [r for r in rows if "total_R" in r]
    n_profit_clusters = sum(1 for c in clusters if c["cluster_verdict"] == "profitable")
    n_clusters_total = len(clusters)
    profitable_syms = [r["symbol"] for r in n_ok if r["verdict"] == "profitable"]

    if n_profit_clusters >= 2:
        reading = ("กำไรหลังต้นทุนกระจายหลายกลุ่มที่ไม่ correlate กัน -> "
                   "edge เชิงโครงสร้าง (structural edge, path 1 ของ task-7.md)")
    elif n_profit_clusters == 1:
        reading = ("กำไรกระจุกอยู่กลุ่มเดียว (หรือทองอย่างเดียว) -> "
                   "overfit ระดับ asset (path 2 ของ task-7.md) — ระแวง +48% ของทองหนักขึ้น")
    else:
        reading = ("ไม่กำไรเลยทุกกลุ่ม รวมทอง -> ไม่มี edge ที่พิสูจน์ได้ (path 3 ของ task-7.md) — "
                   "หยุด รายงาน Rex ก่อนลงแรงต่อ; นี่คือคำตอบที่ใช้ได้ ไม่ใช่ความล้มเหลว (D-24)")

    lines = []
    lines.append("# Track B ขั้น 3-4 — D บน 13 ตราสาร FX+ทอง (breadth test result)\n")
    lines.append(f"> mission: `m-20260721-090001-trkb` · params เดียวกันทุกตราสาร: `{BEST_D_PARAMS}` "
                 f"(F2 winner, `reports/fable_backtest.json`) · cutoff `{CUTOFF.date()}` ทุกตัวรวมทอง\n")
    lines.append("## MATRIX ต่อตราสาร\n")
    lines.append("| symbol | n_trades | expectancy_R | total_R | maxDD% | spread_usd | slippage_usd | verdict |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in rows:
        if "total_R" not in r:
            lines.append(f"| {r['symbol']} | - | - | - | - | - | - | {r['verdict']} ({r.get('reason','')}) |")
            continue
        lines.append(f"| {r['symbol']} | {r['n_trades']} | {r['expectancy_R']:+.4f} | "
                     f"{r['total_R']:+.2f} | {r['maxdd_pct']:.1f}% | {r['spread_usd']:.5f} | "
                     f"{r['slippage_usd']:.5f} | {r['verdict']} |")

    lines.append("\n## Cluster grouping (effective breadth, ไม่ใช่นับคู่ดิบ)\n")
    lines.append(f"**Effective breadth = {EFFECTIVE_BREADTH} ตัวเดิมพันอิสระ** "
                 f"(`reports/fx_basket_screen.md` §2.5, Rex วัด daily-return correlation ไว้ก่อนรัน — ไม่ใช่เลขที่คำนวณในไฟล์นี้)\n")
    lines.append("| cluster | members tested | n_profitable | cluster total_R | cluster verdict |")
    lines.append("|---|---|---|---|---|")
    for c in clusters:
        lines.append(f"| {c['cluster']} | {c['n_members_tested']} | {c['n_profitable']} | "
                     f"{c['cluster_total_R']:+.2f} | {c['cluster_verdict']} |")

    lines.append(f"\n**{n_profit_clusters}/{n_clusters_total} clusters profitable** "
                 f"({len(profitable_syms)}/{len(n_ok)} instruments tested profitable: {profitable_syms})\n")
    lines.append("## สรุปเส้นทางอ่านผล (ตั้งไว้ก่อนเห็นเลข, task-7.md ข้อ 3)\n")
    lines.append(f"**{reading}**\n")
    lines.append("## หมายเหตุ/สมมติฐานที่ต้อง flag\n")
    lines.append(f"- **slippage ของคู่ FX = derived ไม่ใช่ measured**: ใช้ ratio "
                 f"{SLIPPAGE_RATIO:.4f} (= gold slippage $0.05 / gold spread $0.24, task-2 §cost) "
                 f"คูณกับ spread ที่วัดจริงของคู่นั้น (ไม่ใช่เอาค่า $ ของทองไปใช้ตรงๆ — กัน gate #1) "
                 f"เพราะไม่มีการวัด stop-order slippage แยกต่อคู่ FX; **ควรวัดจริงถ้า Track B ผ่านและเดินต่อ Phase 2**\n")
    lines.append("- box filter (range_floor_pct/range_cap_pct) ใช้ค่า default เดิมของ `strategy_d.py` "
                 "(relative %, ไม่แก้) ทุกตราสาร — ไม่ได้ปรับต่อคู่ (breadth test ต้องใช้ท่าเดียวกันทุกตัว ไม่งั้นกลายเป็น curve-fit ราย instrument)\n")
    return "\n".join(lines)


def main():
    spreads = _load_spreads()
    print("=== Track B: D on 13 basket instruments ===")
    rows = [run_one(sym, spreads) for sym in SYMBOLS]
    clusters = cluster_summary(rows)

    os.makedirs(REPORTS_DIR, exist_ok=True)
    json_path = os.path.join(REPORTS_DIR, "fx_basket_trackb.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "clusters": clusters, "effective_breadth": EFFECTIVE_BREADTH,
                   "params": BEST_D_PARAMS}, f, ensure_ascii=False, indent=2, default=str)
    print(f"WROTE {json_path}")

    md = write_report(rows, clusters)
    md_path = os.path.join(REPORTS_DIR, "fx_basket_trackb.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"WROTE {md_path}")
    return rows, clusters


if __name__ == "__main__":
    main()
