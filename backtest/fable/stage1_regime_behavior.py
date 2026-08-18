"""backtest/fable/stage1_regime_behavior.py — task-10 Stage 1: behavior of range_wide days
(D-38, mission_id m-20260723-103955-065).

Consumes the range_wide day-set from stage0_verify.json (the real StraddleStrategy() code path,
not Rex's regime_scan.py proxy) and measures, on those days only, using bars from 06:00Z onward
ONLY (the box 00:00-06:00Z decides range_wide; nothing before 06:00Z is looked at again once that
label is fixed -- D-11 no-lookahead lesson):

  1. continuation vs reversal -- box direction (open->06:00Z close) vs 06:00Z->session-close move,
     one-sample t-test on the long-box and short-box subsets separately.
  2. intraday timing -- paired t-test, EU-window (06-13Z) range vs NY-window (13-20Z) range.
  3. afternoon move size vs cost -- one-sample t-test of |06:00Z->close move| against the $0.24
     spread (D-18).

Pre-registered read (task-10.md, Bonferroni ~3 hypotheses): any |t| > 2.4 => structure exists,
Stage 2 (Rex's call) may proceed. None pass => "no structure, stay flat is correct" and this
mission ends here. Numbers only -- no strategy verdict is made by this script (Rex interprets).

รัน:  PYTHONUTF8=1 python -m backtest.fable.stage1_regime_behavior   (จากรากโปรเจค AITrade)
"""
import json
import pathlib

import numpy as np
import pandas as pd
from scipy import stats

from backtest.fable.engine import bars_from_df

ROOT = pathlib.Path(__file__).resolve().parents[2]
CSV = ROOT / "backtest" / "data" / "xauusd_m15.csv"
STAGE0 = ROOT / "reports" / "vityayut2_stage0_verify.json"
OUT = ROOT / "reports" / "vityayut2_stage1_behavior.json"
SPREAD = 0.24            # D-18
T_THRESHOLD = 2.4        # task-10.md pre-registered, Bonferroni ~3 hypotheses


def day_bars(bars):
    """bars -> {date: [Bar,...]} for the 00:00-20:00Z session window (matches StraddleStrategy's
    session_id cut so Stage 1 stays on the same day boundary Stage 0 used)."""
    out = {}
    for b in bars:
        if b.time.hour > 20 or (b.time.hour == 20 and b.time.minute > 0):
            continue
        out.setdefault(b.time.normalize().date(), []).append(b)
    return out


def day_stats(bars_for_day):
    """One range_wide day's behavior stats, or None if the day has no post-06:00Z bars."""
    box = [b for b in bars_for_day if b.time.hour < 6]
    post = [b for b in bars_for_day if b.time.hour >= 6]
    if len(box) < 2 or not post:
        return None
    box_open, ref = box[0].open, box[-1].close
    box_dir = np.sign(ref - box_open)
    close_day = post[-1].close
    eu = [b for b in bars_for_day if 6 <= b.time.hour < 13]
    ny = [b for b in bars_for_day if 13 <= b.time.hour < 20]
    eu_range = (max(b.high for b in eu) - min(b.low for b in eu)) if eu else np.nan
    ny_range = (max(b.high for b in ny) - min(b.low for b in ny)) if ny else np.nan
    return {"box_dir": float(box_dir), "post_ret": close_day - ref,
            "eu_range": eu_range, "ny_range": ny_range}


def _t(sample, popmean=0.0):
    sample = np.asarray([x for x in sample if not np.isnan(x)], dtype=float)
    n = len(sample)
    if n < 2:
        return {"t": 0.0, "p": 1.0, "n": n, "mean": float(sample.mean()) if n else 0.0}
    t, p = stats.ttest_1samp(sample, popmean)
    return {"t": float(t), "p": float(p), "n": n, "mean": float(sample.mean())}


def _t_paired(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    m = ~(np.isnan(a) | np.isnan(b))
    a, b = a[m], b[m]
    n = len(a)
    if n < 2:
        return {"t": 0.0, "p": 1.0, "n": n, "mean_diff": 0.0}
    t, p = stats.ttest_rel(a, b)
    return {"t": float(t), "p": float(p), "n": n, "mean_diff": float((a - b).mean())}


def measure_all(rows):
    """rows: list of day_stats() dicts (non-None). Returns the 3 pre-registered measures."""
    post_ret = np.array([r["post_ret"] for r in rows])
    box_dir = np.array([r["box_dir"] for r in rows])
    eu_range = [r["eu_range"] for r in rows]
    ny_range = [r["ny_range"] for r in rows]

    long_mask, short_mask = box_dir > 0, box_dir < 0
    m1 = {
        "long": _t(post_ret[long_mask]),
        "short": _t(post_ret[short_mask]),
        "all_signed": _t(box_dir * post_ret),   # positive mean -> continuation, negative -> reversal
        "note": "post_ret = close(session) - ref(06:00Z); box_dir = sign(ref - box_open, 00-06Z); "
               "long/short t-test H0 mean=0 (continuation shows same-sign significant mean)",
    }
    m2 = {
        "eu_vs_ny_range": _t_paired(eu_range, ny_range),
        "eu_range_median": float(np.nanmedian(eu_range)),
        "ny_range_median": float(np.nanmedian(ny_range)),
        "note": "paired t-test, EU-window (06-13Z) range vs NY-window (13-20Z) range, same days",
    }
    m3 = {
        "abs_move_vs_spread": _t(np.abs(post_ret), popmean=SPREAD),
        "mean_abs_move": float(np.mean(np.abs(post_ret))),
        "spread": SPREAD,
        "note": "one-sample t-test, |post_ret| vs the $0.24 spread (H0: mean == spread)",
    }
    t_values = {"m1_long": m1["long"]["t"], "m1_short": m1["short"]["t"],
               "m2_eu_vs_ny": m2["eu_vs_ny_range"]["t"], "m3_move_vs_spread": m3["abs_move_vs_spread"]["t"]}
    passes = {k: abs(v) > T_THRESHOLD for k, v in t_values.items()}
    return {"m1_continuation_vs_reversal": m1, "m2_intraday_timing": m2,
            "m3_move_size_vs_spread": m3, "t_values": t_values, "passes_threshold": passes,
            "any_pass": any(passes.values())}


def main():
    stage0 = json.loads(STAGE0.read_text(encoding="utf-8"))
    range_wide_dates = {pd.Timestamp(d).date() for d in stage0["range_wide_days"]}

    df = pd.read_csv(CSV, parse_dates=["time"])
    bars = bars_from_df(df)
    by_day = day_bars(bars)

    rows = []
    skipped_no_post = 0
    for d in range_wide_dates:
        b = by_day.get(d)
        if not b:
            continue
        s = day_stats(b)
        if s is None:
            skipped_no_post += 1
            continue
        rows.append(s)

    measures = measure_all(rows)
    read = ("structure exists -> Stage 2 (Rex's call) may proceed"
            if measures["any_pass"] else
            "no |t| > 2.4 on any measure -> no structure, stay flat is correct for range_wide days")

    result = {
        "generated_by": "backtest/fable/stage1_regime_behavior.py (Dex, task-10 stage 1, D-38)",
        "input": {"stage0_file": "reports/vityayut2_stage0_verify.json",
                  "n_range_wide_days_from_stage0": len(range_wide_dates),
                  "n_days_used": len(rows), "n_days_skipped_no_post06z_bars": skipped_no_post},
        "threshold": T_THRESHOLD,
        "measures": measures,
        "pre_registered_read": read,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"\nwritten -> {OUT}")
    print(f"\nt-values: {measures['t_values']}")
    print(f"any |t| > {T_THRESHOLD}: {measures['any_pass']}")
    print(read)


def _demo():
    """Self-check: a synthetic clear-continuation sample must trip m1_long; box_dir/eu/ny drawn
    independent of post_ret must NOT trip m1 or m2 (m3 is a size-vs-$0.24-spread check, not a
    randomness check, so it is not asserted here -- real gold moves dwarf $0.24 and are EXPECTED
    to trip it regardless of any exploitable direction)."""
    rng = np.random.RandomState(0)
    strong = [{"box_dir": 1.0, "post_ret": v, "eu_range": e1, "ny_range": e2}
             for v, e1, e2 in zip(rng.normal(loc=3.0, scale=1.0, size=40),
                                  rng.normal(loc=5.0, scale=0.1, size=40),
                                  rng.normal(loc=5.0, scale=0.1, size=40))]
    m = measure_all(strong)
    assert m["passes_threshold"]["m1_long"] and m["any_pass"], m["t_values"]

    box_dir = rng.choice([1.0, -1.0], size=200)
    post_ret = rng.normal(loc=0.0, scale=1.0, size=200)             # independent of box_dir
    eu_range = rng.normal(loc=5.0, scale=1.0, size=200)
    ny_range = rng.normal(loc=5.0, scale=1.0, size=200)              # independent of eu_range
    quiet = [{"box_dir": bd, "post_ret": pr, "eu_range": eu, "ny_range": ny}
            for bd, pr, eu, ny in zip(box_dir, post_ret, eu_range, ny_range)]
    m2 = measure_all(quiet)
    assert not m2["passes_threshold"]["m1_long"], m2["t_values"]
    assert not m2["passes_threshold"]["m1_short"], m2["t_values"]
    assert not m2["passes_threshold"]["m2_eu_vs_ny"], m2["t_values"]
    print("PASS stage1_regime_behavior: measure_all() detects a clear signal and stays quiet on "
          "randomized box_dir/eu/ny data")


if __name__ == "__main__":
    _demo()
    main()
