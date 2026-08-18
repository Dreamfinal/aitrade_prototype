"""build_red_news.py — D2 red-news calendar + CME half-days (wuxia §4.1).

Output backtest/data/red_news.csv: date_utc,event,time_et,time_utc,source,confidence
  covers 2019-01 .. (today + ~3 months), matching the potential M15/D1 window + lookahead.

Events (whole-day skip in F2; timestamps used by the I4 event study):
  NFP  Employment Situation  08:30 ET, FIRST FRIDAY of month  (rule — BLS standard; rare shifts)
  CPI  Consumer Price Index  08:30 ET, hardcoded BLS-published dates (recent years) / rule fallback
  FOMC rate decision         14:00 ET, hardcoded authoritative Fed meeting dates (2-day, day 2)

ET->UTC uses zoneinfo America/New_York so DST is handled per-date (never a fixed offset —
the #1 trap in wuxia §1.5). CME half-days -> backtest/data/cme_half_days.csv (early COMEX close).

SOURCE-ACCESS CAVEAT: this sandbox cannot reach bls.gov (HTTP 403) or FRED release-date pages
(bot-blocked), so NFP/CPI dates are rule/hardcode with a per-row `confidence`. FOMC dates are
Fed-published. Recommend an online spot-check of 10 random rows before F2 relies on it.
"""
import csv
import datetime as dt
import os
from zoneinfo import ZoneInfo

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")

START = dt.date(2019, 1, 1)
END = dt.date.today() + dt.timedelta(days=93)

# --- FOMC rate-decision dates (day 2 of meeting), 14:00 ET. Fed-published, incl 2020 emergencies.
FOMC = [
    "2019-01-30", "2019-03-20", "2019-05-01", "2019-06-19", "2019-07-31", "2019-09-18",
    "2019-10-30", "2019-12-11",
    "2020-01-29", "2020-03-03", "2020-03-15", "2020-04-29", "2020-06-10", "2020-07-29",
    "2020-09-16", "2020-11-05", "2020-12-16",
    "2021-01-27", "2021-03-17", "2021-04-28", "2021-06-16", "2021-07-28", "2021-09-22",
    "2021-11-03", "2021-12-15",
    "2022-01-26", "2022-03-16", "2022-05-04", "2022-06-15", "2022-07-27", "2022-09-21",
    "2022-11-02", "2022-12-14",
    "2023-02-01", "2023-03-22", "2023-05-03", "2023-06-14", "2023-07-26", "2023-09-20",
    "2023-11-01", "2023-12-13",
    "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31", "2024-09-18",
    "2024-11-07", "2024-12-18",
    "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30", "2025-09-17",
    "2025-10-29", "2025-12-10",
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16",
    "2026-10-28", "2026-12-09",
]
FOMC_EMERGENCY = {"2020-03-03", "2020-03-15"}  # intermeeting cuts (14:00 / Sun evening)

# --- CPI release dates (08:30 ET). BLS-published; hardcoded for the window we can attest.
CPI = [
    "2019-01-11", "2019-02-13", "2019-03-12", "2019-04-10", "2019-05-10", "2019-06-12",
    "2019-07-11", "2019-08-13", "2019-09-12", "2019-10-10", "2019-11-13", "2019-12-11",
    "2020-01-14", "2020-02-13", "2020-03-11", "2020-04-10", "2020-05-12", "2020-06-10",
    "2020-07-14", "2020-08-12", "2020-09-11", "2020-10-13", "2020-11-12", "2020-12-10",
    "2021-01-13", "2021-02-10", "2021-03-10", "2021-04-13", "2021-05-12", "2021-06-10",
    "2021-07-13", "2021-08-11", "2021-09-14", "2021-10-13", "2021-11-10", "2021-12-10",
    "2022-01-12", "2022-02-10", "2022-03-10", "2022-04-12", "2022-05-11", "2022-06-10",
    "2022-07-13", "2022-08-10", "2022-09-13", "2022-10-13", "2022-11-10", "2022-12-13",
    "2023-01-12", "2023-02-14", "2023-03-14", "2023-04-12", "2023-05-10", "2023-06-13",
    "2023-07-12", "2023-08-10", "2023-09-13", "2023-10-12", "2023-11-14", "2023-12-12",
    "2024-01-11", "2024-02-13", "2024-03-12", "2024-04-10", "2024-05-15", "2024-06-12",
    "2024-07-11", "2024-08-14", "2024-09-11", "2024-10-10", "2024-11-13", "2024-12-11",
    "2025-01-15", "2025-02-12", "2025-03-12", "2025-04-10", "2025-05-13", "2025-06-11",
    "2025-07-15", "2025-08-12", "2025-09-11", "2025-10-15", "2025-11-13", "2025-12-10",
    "2026-01-14", "2026-02-11", "2026-03-11", "2026-04-10", "2026-05-13", "2026-06-10",
    "2026-07-15", "2026-08-12", "2026-09-11", "2026-10-14",
]

# --- CME/COMEX early-close (half) days: day after Thanksgiving, Christmas Eve, July 3, etc.
#     COMEX metals typically close 13:30 ET on these. Owner/F2 excludes them (wuxia §1.5 #4).
CME_HALF = [
    "2019-07-03", "2019-11-29", "2019-12-24",
    "2020-11-27", "2020-12-24",
    "2021-11-26", "2021-12-23",  # 2021-12-24 was a Fri holiday (Christmas observed)
    "2022-11-25",
    "2023-07-03", "2023-11-24",
    "2024-07-03", "2024-11-29", "2024-12-24",
    "2025-07-03", "2025-11-28", "2025-12-24",
    "2026-07-02", "2026-11-27", "2026-12-24",
]


def first_friday(y, m):
    d = dt.date(y, m, 1)
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)


def et_to_utc(d, hh, mm):
    aware = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=ET)
    return aware.astimezone(UTC)


def build():
    rows = []
    # NFP — first Friday rule
    y, m = START.year, START.month
    while dt.date(y, m, 1) <= END:
        d = first_friday(y, m)
        if START <= d <= END:
            u = et_to_utc(d, 8, 30)
            rows.append((u.date().isoformat(), "NFP", "08:30",
                         u.strftime("%Y-%m-%d %H:%M"), "rule:first-friday", "high"))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    # CPI — hardcoded BLS dates
    for s in CPI:
        d = dt.date.fromisoformat(s)
        if START <= d <= END:
            u = et_to_utc(d, 8, 30)
            rows.append((u.date().isoformat(), "CPI", "08:30",
                         u.strftime("%Y-%m-%d %H:%M"), "hardcode:BLS-schedule", "med"))
    # FOMC — hardcoded Fed dates
    for s in FOMC:
        d = dt.date.fromisoformat(s)
        if START <= d <= END:
            hh, mm = (14, 0)
            u = et_to_utc(d, hh, mm)
            conf = "high" if s not in FOMC_EMERGENCY else "med"
            rows.append((u.date().isoformat(), "FOMC", f"{hh:02d}:{mm:02d}",
                         u.strftime("%Y-%m-%d %H:%M"), "hardcode:Fed-calendar", conf))
    rows.sort(key=lambda r: (r[0], r[1]))
    out = os.path.join(DATA, "red_news.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date_utc", "event", "time_et", "time_utc", "source", "confidence"])
        w.writerows(rows)

    half = [d for d in CME_HALF if START <= dt.date.fromisoformat(d) <= END]
    outh = os.path.join(DATA, "cme_half_days.csv")
    with open(outh, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "note"])
        for d in sorted(half):
            w.writerow([d, "COMEX early close ~13:30 ET"])

    # internal sanity spot-checks (we cannot reach BLS/Fed to cross-check live)
    from collections import Counter
    ev = Counter(r[1] for r in rows)
    fomc_per_year = Counter(r[0][:4] for r in rows if r[1] == "FOMC")
    nfp_all_fri = all(dt.date.fromisoformat(r[0]).weekday() in (4,) or r[1] != "NFP"
                      for r in rows)  # NFP UTC date is same Fri (08:30 ET -> 12:30/13:30 UTC)
    print(f"wrote {out}: {len(rows)} events {dict(ev)}")
    print(f"wrote {outh}: {len(half)} CME half-days")
    print(f"[check] FOMC/year: {dict(sorted(fomc_per_year.items()))}  (expect ~8; 2020=9 emergencies)")
    print(f"[check] all NFP rows land on Friday (UTC): {nfp_all_fri}")
    print(f"[check] date span: {rows[0][0]} .. {rows[-1][0]}")


if __name__ == "__main__":
    build()
