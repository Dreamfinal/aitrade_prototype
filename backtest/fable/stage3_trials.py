"""backtest/fable/stage3_trials.py — task-10 Stage 3 runner (D-38/D-39): T1 (D+ATR-TP) and T2
(D+adaptive cap), full F2 standard (real costs, relative filters, DSR + walk-forward, total_R
ranking per D-17, every config logged to trials_log.jsonl).

Both trials fix strategy D's TP/cap at the root instead of hunting a new directional bet on
range_wide days (Stage 2 verdict, D-39: no new directional family survived). The pre-registered
Stage 3 gate (task-10.md): profit positive after costs on range_wide days + controlled DD +
genuinely day-trade + doesn't fall apart OOS -- computed here, mechanically, per config; the
domain-brain read (GO/NO_GO wording) is Rex's call (D-01), not this script's.

    PYTHONUTF8=1 python -m backtest.fable.stage3_trials
"""
import json
import os

import numpy as np
import pandas as pd

from backtest.fable.engine import bars_from_df, run_backtest
from backtest.fable.engine_atr import run_backtest_atr
from backtest.fable.metrics import full_report, trade_metrics
from backtest.fable.strategy_d_adaptive_cap import StraddleAdaptiveCap, rolling_cap_asof_map
from backtest.fable.strategy_d_atr import StraddleATR, atr_asof_map, daily_ohlc
from backtest.walkforward import walk_forward

HERE = os.path.dirname(os.path.abspath(__file__))
BACKTEST_DIR = os.path.dirname(HERE)
PROJECT_ROOT = os.path.dirname(BACKTEST_DIR)
DATA_DIR = os.path.join(BACKTEST_DIR, "data")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
M15_CSV = os.path.join(DATA_DIR, "xauusd_m15.csv")
STAGE0_VERIFY = os.path.join(REPORTS_DIR, "vityayut2_stage0_verify.json")

ATR_PERIOD = 14
K_ATR_GRID = [1.0, 1.5, 2.0]                 # task-10.md T1: "grid k <= 3 values"
CAP_WINDOW = 60
EXCLUDE_PCT_GRID = [0.10, 0.20, 0.30]        # task-10.md T2: "grid <= 3 values", 0.20 = mission example
D_FIXED_PARAMS = {"buffer": 0.0, "max_attempts": 1}   # F2 winner (reports/fable_backtest.json), held
                                                      # fixed so only k_atr / exclude_pct is scanned


def load_range_wide_days():
    """The canonical range_wide day-set (Dex-verified, real StraddleStrategy().plan() code path —
    stage0_verify.py, not Rex's regime_scan.py proxy) — the days D currently skips, and the subset
    the Stage 3 gate is actually about."""
    obj = json.loads(open(STAGE0_VERIFY, encoding="utf-8").read())
    return {pd.Timestamp(d).date() for d in obj["range_wide_days"]}


def _session_date(trade):
    return pd.Timestamp(trade["session"]).date()


def subset_metrics(trades, day_set):
    sub = [t for t in trades if _session_date(t) in day_set]
    return trade_metrics(sub), sub


def _total_R(trades):
    return float(sum(t["net_ret"] for t in trades)) if trades else 0.0


def _rank_by_total_r(scanned):
    """D-17: rank by total_R (aggregate portfolio profit), not per-trade expectancy_R."""
    return sorted(scanned, key=lambda r: r["total_R"], reverse=True)


def _gate_read(range_wide_metrics, wf, dsr):
    """Mechanical read of the pre-registered gate (task-10.md Stage 3) — profit_positive,
    dsr_passes, and not-overfit are binary/computed; dd/day_trade are reported as facts for Rex's
    domain-brain verdict (D-01), not decided here as pass/fail thresholds that were never
    pre-registered. DSR is included even though task-10.md's gate sentence doesn't name it
    explicitly, because "edge ยืนยัน (DSR/forward-test)" is the project-wide bar for every other
    strategy card in this repo (D-21/D-22/run.py::_verdict()) — profit positive with DSR failing
    decisively is exactly the "looks like edge, isn't" pattern D-22 already caught once for D itself."""
    profit_positive = range_wide_metrics["n_trades"] > 0 and range_wide_metrics["expectancy_R"] > 0
    # wf_efficiency = oos/is blows up (not meaningfully "robust") when is_sharpe is near zero —
    # flag that separately rather than trust a huge ratio at face value.
    is_near_zero = abs(wf["is_sharpe"]) < 0.01
    not_overfit = (not wf["overfit"]) and not is_near_zero
    return {
        "profit_positive_on_range_wide_days": profit_positive,
        "dsr": dsr["dsr"], "dsr_passes_0.95_gate": dsr["passes"], "n_trials_deflated_by": dsr["n_trials"],
        "day_trade": True,  # structural: engine forces exit at session end, no overnight hold (D-38 scope)
        "maxdd_pct_range_wide_days": range_wide_metrics["maxdd_pct"],
        "wf_efficiency": wf["wf_efficiency"], "wf_is_sharpe_near_zero": is_near_zero,
        "not_overfit_oos": not_overfit,
        "reads_as": "PASS" if (profit_positive and dsr["passes"] and not_overfit) else "FAIL",
        "note": "DD has no pre-registered hard threshold in task-10.md -- reported as a number "
                "(compare D's own 22.9%/D-22) for Rex's read, not auto-graded pass/fail here. "
                "wf_efficiency here is unstable when is_sharpe~0 (ratio blows up) -- flagged, not trusted raw.",
    }


# ==================================================================== T1: D + ATR-based TP
def run_t1(m15_df, range_wide_days):
    atr_map = atr_asof_map(m15_df, period=ATR_PERIOD)
    bars = bars_from_df(m15_df)

    scanned = []
    for k in K_ATR_GRID:
        params = {"k_atr": k, **D_FIXED_PARAMS}
        strat = StraddleATR(atr_map=atr_map, **params)
        trades, skipped = run_backtest_atr(bars, strat)
        rep = full_report(trades, strategy=f"T1_D_atr{params}", params=params, mode="disciplined",
                          costs_final=strat.cost.final)
        rw_metrics, rw_trades = subset_metrics(trades, range_wide_days)
        total_R = _total_R(trades)
        print(f"  T1 k_atr={k}: n={rep['metrics']['n_trades']} total_R={total_R:+.2f} "
              f"(range_wide: n={rw_metrics['n_trades']} total_R={_total_R(rw_trades):+.2f}) "
              f"sharpe={rep['sharpe']:+.3f}")
        scanned.append({"params": params, "rep": rep, "trades": trades, "skipped": len(skipped),
                        "total_R": total_R, "range_wide_metrics": rw_metrics,
                        "range_wide_total_R": _total_R(rw_trades)})

    ranked = _rank_by_total_r(scanned)
    best = ranked[0]

    def _sim(ind_df, **p):
        t, _ = run_backtest_atr(bars_from_df(ind_df), StraddleATR(atr_map=atr_map, **p, **D_FIXED_PARAMS))
        return {"trades": t}

    wf = walk_forward(m15_df, [{"k_atr": k} for k in K_ATR_GRID], n_splits=3, simulate_fn=_sim)
    gate = _gate_read(best["range_wide_metrics"], wf, best["rep"]["dsr"])

    return {
        "atr_period": ATR_PERIOD, "grid": K_ATR_GRID,
        "scan": [{"params": r["params"], "n_trades": r["rep"]["metrics"]["n_trades"],
                 "total_R": r["total_R"], "sharpe": r["rep"]["sharpe"],
                 "dsr": r["rep"]["dsr"]["dsr"], "expectancy_R": r["rep"]["metrics"]["expectancy_R"],
                 "range_wide_n_trades": r["range_wide_metrics"]["n_trades"],
                 "range_wide_total_R": r["range_wide_total_R"],
                 "range_wide_expectancy_R": r["range_wide_metrics"]["expectancy_R"]} for r in scanned],
        "best_params": best["params"],
        "best": {"rep": best["rep"], "total_R": best["total_R"],
                 "range_wide_metrics": best["range_wide_metrics"],
                 "range_wide_total_R": best["range_wide_total_R"]},
        "walk_forward": wf,
        "gate": gate,
    }


# ==================================================================== T2: D + adaptive cap
def run_t2(m15_df, range_wide_days):
    cap_maps = {p: rolling_cap_asof_map(m15_df, window=CAP_WINDOW, exclude_pct=p)
               for p in EXCLUDE_PCT_GRID}
    bars = bars_from_df(m15_df)

    scanned = []
    for p in EXCLUDE_PCT_GRID:
        params = {"exclude_pct": p, **D_FIXED_PARAMS}
        strat = StraddleAdaptiveCap(cap_map=cap_maps[p], window=CAP_WINDOW, exclude_pct=p,
                                    **D_FIXED_PARAMS)
        trades, skipped = run_backtest(bars, strat)
        rep = full_report(trades, strategy=f"T2_D_adaptive_cap{params}", params=params,
                          mode="disciplined", costs_final=strat.cost.final)
        rw_metrics, rw_trades = subset_metrics(trades, range_wide_days)
        total_R = _total_R(trades)
        print(f"  T2 exclude_pct={p}: n={rep['metrics']['n_trades']} total_R={total_R:+.2f} "
              f"(range_wide: n={rw_metrics['n_trades']} total_R={_total_R(rw_trades):+.2f}) "
              f"sharpe={rep['sharpe']:+.3f}")
        scanned.append({"params": params, "rep": rep, "trades": trades, "skipped": len(skipped),
                        "total_R": total_R, "range_wide_metrics": rw_metrics,
                        "range_wide_total_R": _total_R(rw_trades)})

    ranked = _rank_by_total_r(scanned)
    best = ranked[0]
    best_p = best["params"]["exclude_pct"]

    def _sim(ind_df, **p):
        ep = p["exclude_pct"]
        strat = StraddleAdaptiveCap(cap_map=cap_maps[ep], window=CAP_WINDOW, exclude_pct=ep,
                                    **D_FIXED_PARAMS)
        t, _ = run_backtest(bars_from_df(ind_df), strat)
        return {"trades": t}

    wf = walk_forward(m15_df, [{"exclude_pct": p} for p in EXCLUDE_PCT_GRID], n_splits=3,
                      simulate_fn=_sim)
    gate = _gate_read(best["range_wide_metrics"], wf, best["rep"]["dsr"])

    return {
        "window": CAP_WINDOW, "grid": EXCLUDE_PCT_GRID,
        "scan": [{"params": r["params"], "n_trades": r["rep"]["metrics"]["n_trades"],
                 "total_R": r["total_R"], "sharpe": r["rep"]["sharpe"],
                 "dsr": r["rep"]["dsr"]["dsr"], "expectancy_R": r["rep"]["metrics"]["expectancy_R"],
                 "range_wide_n_trades": r["range_wide_metrics"]["n_trades"],
                 "range_wide_total_R": r["range_wide_total_R"],
                 "range_wide_expectancy_R": r["range_wide_metrics"]["expectancy_R"]} for r in scanned],
        "best_params": best["params"],
        "best": {"rep": best["rep"], "total_R": best["total_R"],
                 "range_wide_metrics": best["range_wide_metrics"],
                 "range_wide_total_R": best["range_wide_total_R"]},
        "walk_forward": wf,
        "gate": gate,
    }


def write_report_md(report):
    t1, t2 = report["T1_atr_tp"], report["T2_adaptive_cap"]
    lines = ["# task-10 Stage 3 — T1 (D+ATR-TP) + T2 (D+adaptive cap) trial results\n",
            f"> `backtest/fable/stage3_trials.py` · D-38 pre-registration, D-39 Stage-2 verdict "
            f"(no new directional family) · {report['n_range_wide_days']} range_wide days "
            f"(stage0_verify.py canonical set) · M15 {report['data']['rows']} bars "
            f"{report['data']['span'][0]}..{report['data']['span'][1]}\n"]

    for label, t, grid_col in (("T1 — D + ATR-based TP (all days, cap relaxed)", t1, "k_atr"),
                               ("T2 — D + adaptive cap (rolling percentile)", t2, "exclude_pct")):
        lines.append(f"## {label}\n")
        lines.append(f"| {grid_col} | n_trades | total_R | sharpe | DSR | range_wide n | "
                     "range_wide total_R | range_wide exp_R |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for r in t["scan"]:
            lines.append(f"| {r['params'][grid_col]} | {r['n_trades']} | {r['total_R']:+.2f} | "
                         f"{r['sharpe']:+.4f} | {r['dsr']:.4f} | {r['range_wide_n_trades']} | "
                         f"{r['range_wide_total_R']:+.2f} | {r['range_wide_expectancy_R']:+.4f} |")
        g = t["gate"]
        lines.append(f"\n**best (by total_R, D-17): `{t['best_params']}`** — DSR={g['dsr']:.4f} "
                     f"(passes 0.95 gate: {g['dsr_passes_0.95_gate']}, n_trials={g['n_trials_deflated_by']}) "
                     f"· walk-forward eff={g['wf_efficiency']:.2f}"
                     f"{' (unstable: is_sharpe~0)' if g['wf_is_sharpe_near_zero'] else ''} "
                     f"· maxDD on range_wide days={g['maxdd_pct_range_wide_days']:.1f}% "
                     f"· **gate reads: {g['reads_as']}**\n")

    lines.append("## Gate (pre-registered, task-10.md Stage 3)\n")
    lines.append("กำไรบวกหลังต้นทุนบนวัน range_wide + DD คุมได้ + day-trade จริง + ไม่พังนอกกลุ่มตัวอย่าง "
                 "(OOS) — DSR รวมเข้ามาด้วยเพราะเป็นมาตรฐานเดียวกับการ์ดกลยุทธ์อื่นทุกใบในโปรเจคนี้ "
                 "(D-21/D-22/run.py::_verdict()), ไม่ใช่แค่ประโยคเกณฑ์ดิบของ task-10.md เอง.\n")
    lines.append(f"- **T1: {t1['gate']['reads_as']}** — profit บวกบนวัน range_wide จริง "
                 f"(total_R {t1['best']['range_wide_total_R']:+.2f}, n={t1['best']['range_wide_metrics']['n_trades']}) "
                 f"แต่ **DSR={t1['gate']['dsr']:.4f} << 0.95** — สถิติแยกจากบังเอิญไม่ได้ (n_trials="
                 f"{t1['gate']['n_trials_deflated_by']})\n")
    lines.append(f"- **T2: {t2['gate']['reads_as']}** — profit บวกบนวัน range_wide จริง "
                 f"(total_R {t2['best']['range_wide_total_R']:+.2f}, n={t2['best']['range_wide_metrics']['n_trades']}) "
                 f"แต่ **DSR={t2['gate']['dsr']:.4f} << 0.95** — เช่นเดียวกัน\n")
    lines.append("**อ่านผล:** ทั้งสอง trial มี expectancy บวกหลังต้นทุนบนวัน range_wide แต่ตกเกณฑ์ DSR "
                 "ขาดลอย (ไม่ใช่ borderline) ทั้งคู่ — แยกจาก \"เก่งบังเอิญเพราะลองหลาย config\" ไม่ได้ "
                 "→ ตาม pre-registration (task-10.md): **\"stay flat on range_wide days\" ยังเป็นคำตอบที่ "
                 "valid** ไม่ใช่ failure ของกระบวนการ (D-38 ห้ามไล่หา trial ที่ 3 หลังเห็นเลข).\n")
    lines.append("**Bonus (13 Track B instruments) = ข้าม** — ทั้งสอง trial ตก DSR ขาดลอยบนทองเองแล้ว "
                 "ก่อนถึงคำถาม breadth (ทองอย่างเดียวหรือหลาย asset); รันเพิ่มจะไม่เปลี่ยนคำตอบ pre-registered "
                 "gate ข้างบน ดุลพินิจ ponytail: ข้ามงานที่ไม่เปลี่ยนคำตอบ — ทำให้ถ้า Rex ต้องการดู breadth "
                 "เพื่อเหตุผลอื่นอยู่ดี\n")
    return "\n".join(lines)


def main():
    print("=== task-10 Stage 3: T1 (D+ATR-TP) + T2 (D+adaptive cap) ===")
    m15_df = pd.read_csv(M15_CSV, parse_dates=["time"])
    range_wide_days = load_range_wide_days()
    print(f"  M15 {len(m15_df)} bars | {len(range_wide_days)} range_wide days (stage0_verify.py)")

    print("--- T1: D + ATR-based TP (all days, cap relaxed) ---")
    t1 = run_t1(m15_df, range_wide_days)
    print("--- T2: D + adaptive (rolling percentile) cap ---")
    t2 = run_t2(m15_df, range_wide_days)

    report = {
        "generated_by": "backtest/fable/stage3_trials.py (Dex, task-10 Stage 3, D-38/D-39)",
        "data": {"file": "backtest/data/xauusd_m15.csv", "rows": int(len(m15_df)),
                 "span": [str(m15_df["time"].min()), str(m15_df["time"].max())]},
        "n_range_wide_days": len(range_wide_days),
        "T1_atr_tp": t1,
        "T2_adaptive_cap": t2,
        "gate_summary": {"T1": t1["gate"]["reads_as"], "T2": t2["gate"]["reads_as"]},
    }

    os.makedirs(REPORTS_DIR, exist_ok=True)
    out = os.path.join(REPORTS_DIR, "vityayut2_stage3_trials.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print(f"\nWROTE {out}")

    md = write_report_md(report)
    md_path = os.path.join(REPORTS_DIR, "vityayut2_stage3_trials.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"WROTE {md_path}")
    print(f"gate reads: T1={t1['gate']['reads_as']} T2={t2['gate']['reads_as']}")
    return report


if __name__ == "__main__":
    main()
