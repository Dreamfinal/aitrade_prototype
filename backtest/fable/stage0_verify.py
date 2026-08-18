"""backtest/fable/stage0_verify.py — task-10 Stage 0 Dex-verify (D-38, mission_id
m-20260723-103955-065).

Rex's regime_scan.py (`_filter_by_year`) approximates the daily filter with a pandas groupby and
does NOT exclude news days. This script calls the REAL `StraddleStrategy.plan()` per UTC session
(same session grouping engine.run_backtest uses) and tallies `self.skips` — the actual code path,
news-day exclusion included — then compares the 2026 range_wide% against Rex's headline number
(58.3%, `reports/vityayut2_stage0_regime.json`) before Stage 1 trusts that set of days.

รัน:  PYTHONUTF8=1 python -m backtest.fable.stage0_verify   (จากรากโปรเจค AITrade)
"""
import json
import pathlib
from collections import Counter, defaultdict

import pandas as pd

from backtest.fable.engine import bars_from_df
from backtest.fable.strategy_d import StraddleStrategy

ROOT = pathlib.Path(__file__).resolve().parents[2]
CSV = ROOT / "backtest" / "data" / "xauusd_m15.csv"
OUT = ROOT / "reports" / "vityayut2_stage0_verify.json"
REX_2026_PCT_RANGE_WIDE = 58.3
TOLERANCE_PTS = 10.0


def sessions_by_day(bars, strat):
    """Group bars into UTC-day sessions exactly like engine.run_backtest (strat.session_id buckets
    by date, dropping bars at/after the 20:00 rollover)."""
    sessions, cur_id, cur = [], object(), []
    for b in bars:
        sid = strat.session_id(b.time)
        if sid is None:
            continue
        if sid != cur_id:
            if cur:
                sessions.append((cur_id, cur))
            cur_id, cur = sid, [b]
        else:
            cur.append(b)
    if cur:
        sessions.append((cur_id, cur))
    return sessions


def classify(sessions, strat):
    """Call the real plan() per session; return {year: Counter(reason/"pass" -> n)} and the list of
    range_wide day-strings (for Stage 1 to consume — the actual code-path day-set, not Rex's proxy)."""
    per_year = defaultdict(Counter)
    range_wide_days = []
    for day, bars in sessions:
        before = dict(strat.skips)
        plan = strat.plan(bars)
        if plan is None:
            reason = next(k for k, v in strat.skips.items() if v != before.get(k, 0))
            per_year[day.year][reason] += 1
            if reason == "range_wide":
                range_wide_days.append(str(day))
        else:
            per_year[day.year]["pass"] += 1
    return per_year, range_wide_days


def summarize(per_year):
    out = {}
    for yr in sorted(per_year):
        c = per_year[yr]
        n = sum(c.values())
        row = {"n_days": n}
        for reason, cnt in c.items():
            row[f"pct_{reason}"] = round(cnt / n * 100, 1)
        out[str(yr)] = row
    return out


def main():
    df = pd.read_csv(CSV, parse_dates=["time"])
    bars = bars_from_df(df)
    strat = StraddleStrategy()          # defaults == D-12 floor/cap, D-18 spread (same as Rex's proxy)
    sessions = sessions_by_day(bars, strat)
    per_year, range_wide_days = classify(sessions, strat)
    by_year = summarize(per_year)

    dex_2026 = by_year.get("2026", {}).get("pct_range_wide", 0.0)
    diff = round(dex_2026 - REX_2026_PCT_RANGE_WIDE, 1)
    within = abs(diff) <= TOLERANCE_PTS

    result = {
        "generated_by": "backtest/fable/stage0_verify.py (Dex, task-10 stage 0 verify, D-38)",
        "data": {"file": "backtest/data/xauusd_m15.csv", "rows": int(len(df)),
                 "span": [str(df.time.min()), str(df.time.max())]},
        "method": "real StraddleStrategy().plan() per UTC session (strat.session_id groups the "
                  "bars, strat.skips categorizes every decline) -- includes news-day exclusion, "
                  "which Rex's regime_scan.py approximation did not apply",
        "by_year": by_year,
        "comparison_2026": {"rex_pct_range_wide": REX_2026_PCT_RANGE_WIDE,
                            "dex_pct_range_wide": dex_2026, "diff_points": diff,
                            "tolerance_points": TOLERANCE_PTS, "within_tolerance": within},
        "range_wide_days": range_wide_days,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "range_wide_days"},
                     indent=2, ensure_ascii=False))
    print(f"\n{len(range_wide_days)} range_wide days total (all years)")
    print(f"written -> {OUT}")
    verdict = "WITHIN" if within else "OUTSIDE"
    print(f"\n2026: Dex {dex_2026}% vs Rex {REX_2026_PCT_RANGE_WIDE}% "
          f"(diff {diff:+.1f}pt) -- {verdict} +/-{TOLERANCE_PTS}pt tolerance")


def _demo():
    """Self-check: classify() must tally exactly one reason per declined session and never miss a
    range_wide day (regression guard for the before/after Counter-diff trick)."""
    from backtest.fable.engine import Bar

    day = pd.Timestamp("2024-03-05")

    def _day_bars(hi, lo):
        box = [Bar(day + pd.Timedelta(minutes=15 * i), 2000.0, hi, lo, 2000.0) for i in range(24)]
        tail = [Bar(day + pd.Timedelta(hours=6) + pd.Timedelta(minutes=15 * i),
                    2000.0, 2001.0, 1999.0, 2000.0) for i in range(4)]
        return box + tail

    strat = StraddleStrategy()
    strat._news = set()
    wide_day = day
    narrow_day = day + pd.Timedelta(days=1)
    pass_day = day + pd.Timedelta(days=2)
    sessions = [(wide_day.date(), _day_bars(2030.0, 1980.0)),      # range 50 > cap 20 -> range_wide
               (narrow_day.date(), _day_bars(2000.4, 1999.6)),     # range 0.8 < floor -> range_narrow
               (pass_day.date(), _day_bars(2005.0, 1995.0))]       # range 10, within [floor,cap] -> pass
    per_year, range_wide_days = classify(sessions, strat)
    assert range_wide_days == [str(wide_day.date())], range_wide_days
    yr = per_year[wide_day.year]
    assert yr["range_wide"] == 1 and yr["range_narrow"] == 1 and yr["pass"] == 1, yr
    print("PASS stage0_verify: classify() tallies range_wide/range_narrow/pass correctly")


if __name__ == "__main__":
    _demo()
    main()
