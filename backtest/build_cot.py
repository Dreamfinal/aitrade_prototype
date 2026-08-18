"""build_cot.py — refresh backtest/data/cot_gold.csv + add real release_date (wuxia §3.2 / D4).

`net` = CFTC Legacy futures-only COMMERCIAL net for GOLD (088691):
    Commercial Positions-Long (All) - Commercial Positions-Short (All).
Verified: reproduces every pre-existing row exactly (see _repro_cot audit). FROZEN definition
(wuxia §3.1 "ห้ามเปลี่ยนนิยามกลางทาง") — we only APPEND newer reports, never rewrite old net.

`release_date` = the CFTC publication date, NOT report_date+3d. CFTC releases the Tuesday report
the following Friday 15:30 ET; a US federal holiday in the report week pushes it to the next
business day. Modelled as report_date + 3 US-federal business days (Tue->Fri normally, Tue->Mon
for a single mid-week holiday). This is the *documented schedule rule*, strictly better than the
blind +3d it replaces — HIGH confidence for normal/holiday weeks. The 2018-19 government-shutdown
backlog (report dates ~2018-12-25..2019-01-22) was released late in a Feb-Mar 2019 catch-up; the
rule underestimates that lag (flagged LOW-confidence in the report), but those rows sit inside the
COT-percentile warmup (min_periods 52wk -> first signal ~Oct 2019) so they never act as a signal.

Source: CFTC Commitments of Traders, Legacy futures-only annual files (free, public):
    https://www.cftc.gov/files/dea/history/deacot<YEAR>.zip  (annual.txt)
Run: python -X utf8 build_cot.py
"""
import hashlib
import io
import os
import zipfile

import pandas as pd
import requests
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
OUT = os.path.join(DATA, "cot_gold.csv")
GOLD = "088691"  # GOLD - COMMODITY EXCHANGE INC.
URL = "https://www.cftc.gov/files/dea/history/deacot{}.zip"
YEARS = range(2018, 2027)
BDAY = CustomBusinessDay(calendar=USFederalHolidayCalendar())
# shutdown-affected report dates (released late in the Feb-Mar 2019 catch-up, not on rule-Friday)
SHUTDOWN = (pd.Timestamp("2018-12-24"), pd.Timestamp("2019-01-29"))


def fetch_year(y):
    r = requests.get(URL.format(y), timeout=90)
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    df = pd.read_csv(z.open(z.namelist()[0]), low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    d = df[df["CFTC Contract Market Code"].astype(str).str.zfill(6) == GOLD].copy()
    d["date"] = pd.to_datetime(d["As of Date in Form YYYY-MM-DD"])
    d["net"] = (d["Commercial Positions-Long (All)"]
                - d["Commercial Positions-Short (All)"]).astype(int)
    return d[["date", "net"]]


def main():
    cftc = pd.concat([fetch_year(y) for y in YEARS], ignore_index=True)
    cftc = cftc.drop_duplicates("date").sort_values("date").reset_index(drop=True)

    old = pd.read_csv(OUT, parse_dates=["date"])[["date", "net"]]
    old["net"] = old["net"].astype(int)

    # sanity: our formula must reproduce every pre-existing row (trust before we extend)
    m = old.merge(cftc, on="date", how="left", suffixes=("_old", "_cftc"))
    missing = m["net_cftc"].isna().sum()
    mism = m[(m["net_cftc"].notna()) & (m["net_old"] != m["net_cftc"])]
    print(f"reproduction: {len(old)} existing rows, not-in-CFTC={missing}, mismatches={len(mism)}")
    for _, r in mism.head(20).iterrows():
        print(f"  MISMATCH {r['date'].date()}: existing={r['net_old']} cftc={int(r['net_cftc'])}")

    # preserve existing net verbatim; append only report dates newer than last existing
    last_old = old["date"].max()
    new = cftc[cftc["date"] > last_old].copy()
    print(f"appending {len(new)} new reports: "
          f"{new['date'].min().date() if len(new) else '-'}..{new['date'].max().date() if len(new) else '-'}")
    df = pd.concat([old, new[["date", "net"]]], ignore_index=True).sort_values("date").reset_index(drop=True)

    df["release_date"] = df["date"] + 3 * BDAY

    # invariant: release_date >= date, every row
    bad = df[df["release_date"] < df["date"]]
    assert len(bad) == 0, f"INVARIANT VIOLATED on {len(bad)} rows:\n{bad}"

    sd = df[(df["date"] >= SHUTDOWN[0]) & (df["date"] <= SHUTDOWN[1])]
    print(f"shutdown-flagged rows (LOW confidence, warmup, non-signal): {len(sd)} "
          f"[{sd['date'].min().date()}..{sd['date'].max().date()}]" if len(sd) else "no shutdown rows")

    out = df.copy()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    out["release_date"] = out["release_date"].dt.strftime("%Y-%m-%d")
    out.to_csv(OUT, index=False, lineterminator="\n")

    h = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
    print(f"\nWROTE {OUT}")
    print(f"rows={len(df)}  span={df['date'].min().date()}..{df['date'].max().date()}")
    print(f"release span={df['release_date'].min().date()}..{df['release_date'].max().date()}")
    print(f"invariant release_date>=date: PASS (all {len(df)} rows)")
    print(f"sha256={h}")


if __name__ == "__main__":
    main()
