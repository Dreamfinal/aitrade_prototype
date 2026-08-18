"""check_cot.py — D4 audit of backtest/data/cot_gold.csv (wuxia §3.2, no re-fetch).

Verifies the three CFTC lookahead/coverage traps the tesis calls out:
  1. release_date present? (CFTC publishes Fri 15:30 ET with Tue data -> backtest MUST lag by
     RELEASE date, not data date. Missing column = lookahead trap #1.)
  2. weekly cadence + coverage span; gaps > 9 days = missing weeks (shutdowns 2018-19 etc.)
     must be handled as MISSING, never interpolated.
  3. are report dates the Tuesday as-of dates?

Prints findings only; does not mutate the file (D4 = diagnose + record gaps + fix plan).
"""
import os

import pandas as pd

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
F = os.path.join(DATA, "cot_gold.csv")

df = pd.read_csv(F)
df["date"] = pd.to_datetime(df["date"])
df = df.sort_values("date").reset_index(drop=True)

print(f"file={F}")
print(f"columns={list(df.columns)}")
print(f"rows={len(df)}  span={df['date'].iloc[0].date()} .. {df['date'].iloc[-1].date()}")

has_release = "release_date" in df.columns
print(f"\n[trap 1] release_date column present: {has_release}")
if not has_release:
    print("  -> MISSING. lag must use release = report_date(Tue) + 3d (Fri 15:30 ET),")
    print("     with shutdown-period delays handled explicitly (see gaps below).")

wd = df["date"].dt.weekday.value_counts().to_dict()
print(f"\n[trap 3] report weekday counts (0=Mon..4=Fri): {wd}")
print(f"  -> report dates are {'Tuesday (as-of date, correct)' if wd.get(1,0)==len(df) else 'MIXED — inspect'}")

gaps = df["date"].diff().dt.days
big = df[gaps > 9]
print(f"\n[trap 2] weekly cadence: median gap={gaps.median():.0f}d, "
      f"n gaps>9d={len(big)} (missing weeks / shutdown batches)")
for _, r in big.iterrows():
    i = df.index[df["date"] == r["date"]][0]
    prev = df["date"].iloc[i - 1].date()
    print(f"  gap {int((r['date'].date()-prev).days)}d: {prev} -> {r['date'].date()}")

dup = df["date"].duplicated().sum()
print(f"\nduplicate report dates: {dup}")
print(f"net range: min={df['net'].min()} max={df['net'].max()} last={df['net'].iloc[-1]}")
