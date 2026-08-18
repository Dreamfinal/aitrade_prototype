"""fix_red_news_cpi.py — verify/correct CPI release dates in red_news.csv (F2 TASK 2).

Scope: ONLY CPI rows with date_utc in [2022-11-01 .. 2026-07-16] (the M15-intraday window).
NFP/FOMC rows and out-of-range CPI rows are left byte-for-byte untouched.

Source of truth: FRED/ALFRED *vintage dates* for the CPI series = the calendar dates BLS
actually published each report. Cross-confirmed by TWO independent series that agree exactly
on all 44 in-range dates:
    CPIAUCNS (not seasonally adjusted) https://alfred.stlouisfed.org/series?seid=CPIAUCNS
    CPIAUCSL (seasonally adjusted)     https://alfred.stlouisfed.org/series?seid=CPIAUCSL
Validation: 35 consecutive months (2022-10..2025-09) match the pre-existing hardcoded
BLS-schedule dates EXACTLY -> proves vintage==release with zero ingestion offset. The
divergences below therefore reflect the real 2025 government-shutdown reshuffle (releases
delayed; one monthly release skipped) + the post-shutdown forward-schedule revision, which the
pre-baked schedule in red_news.csv could not know.

Changes (all upgraded to confidence=high, source=alfred:CPIAUCNS-vintage):
  wrong date -> actual release date:
    2025-10-15 -> 2025-10-24   (Sep-2025 CPI delayed by shutdown)
    2025-12-10 -> 2025-12-18   (delayed resumption)
    2026-01-14 -> 2026-01-13
    2026-02-11 -> 2026-02-13
    2026-05-13 -> 2026-05-12
    2026-07-15 -> 2026-07-14
  phantom (no CPI released that day -> remove):
    2025-11-13   (vintage gap: only 2025-10-24 and 2025-12-18 exist between Sep-25 and Jan-26)
  all other in-range CPI rows: date already correct -> just upgrade med->high + real source.

DST note: each date fix stays within the same DST regime, so time_utc keeps its HH:MM and only
the date prefix moves (verified per row).
Run: python -X utf8 fix_red_news_cpi.py
"""
import hashlib
import os

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
CSV = os.path.join(DATA, "red_news.csv")
LO, HI = "2022-11-01", "2026-07-16"
SRC = "alfred:CPIAUCNS-vintage"

DATE_FIX = {
    "2025-10-15": "2025-10-24",
    "2025-12-10": "2025-12-18",
    "2026-01-14": "2026-01-13",
    "2026-02-11": "2026-02-13",
    "2026-05-13": "2026-05-12",
    "2026-07-15": "2026-07-14",
}
REMOVE = {"2025-11-13"}

# authoritative in-range CPI release dates (CPIAUCNS vintage, == CPIAUCSL vintage). 44 dates.
VINTAGE = {
    "2022-11-10", "2022-12-13",
    "2023-01-12", "2023-02-14", "2023-03-14", "2023-04-12", "2023-05-10", "2023-06-13",
    "2023-07-12", "2023-08-10", "2023-09-13", "2023-10-12", "2023-11-14", "2023-12-12",
    "2024-01-11", "2024-02-13", "2024-03-12", "2024-04-10", "2024-05-15", "2024-06-12",
    "2024-07-11", "2024-08-14", "2024-09-11", "2024-10-10", "2024-11-13", "2024-12-11",
    "2025-01-15", "2025-02-12", "2025-03-12", "2025-04-10", "2025-05-13", "2025-06-11",
    "2025-07-15", "2025-08-12", "2025-09-11", "2025-10-24", "2025-12-18",
    "2026-01-13", "2026-02-13", "2026-03-11", "2026-04-10", "2026-05-12", "2026-06-10",
    "2026-07-14",
}


def main():
    with open(CSV, encoding="utf-8", newline="") as f:
        raw = f.read()
    term = "\r\n" if "\r\n" in raw else "\n"   # preserve original EOL, no reflow
    lines = raw.split(term)
    header, body = lines[0], lines[1:]

    out = [header]
    changed = fixed = removed = confirmed = 0
    for ln in body:
        if not ln.strip():
            out.append(ln)
            continue
        f0 = ln.split(",")
        date_utc, event, time_et, time_utc, source, conf = f0[0], f0[1], f0[2], f0[3], f0[4], f0[5]
        if event != "CPI" or not (LO <= date_utc <= HI):
            out.append(ln)          # untouched: NFP/FOMC or out-of-range CPI
            continue
        if date_utc in REMOVE:
            removed += 1
            continue                 # drop phantom event
        if date_utc in DATE_FIX:
            nd = DATE_FIX[date_utc]
            time_utc = nd + time_utc[10:]   # keep " HH:MM", swap date prefix
            date_utc = nd
            fixed += 1
        else:
            confirmed += 1
        out.append(",".join([date_utc, event, time_et, time_utc, SRC, "high"]))
        changed += 1

    with open(CSV, "w", encoding="utf-8", newline="") as f:
        f.write(term.join(out))

    # ---- invariants ----
    cpi_in_range = {l.split(",")[0] for l in out[1:]
                    if l.strip() and l.split(",")[1] == "CPI" and LO <= l.split(",")[0] <= HI}
    assert cpi_in_range == VINTAGE, (
        f"in-range CPI set != authoritative vintage\n missing={VINTAGE - cpi_in_range}"
        f"\n extra={cpi_in_range - VINTAGE}")
    for l in out[1:]:
        p = l.split(",")
        if l.strip() and p[1] == "CPI" and LO <= p[0] <= HI:
            assert p[4] == SRC and p[5] == "high", f"un-upgraded in-range CPI: {l}"
    assert removed == 1 and fixed == 6, f"unexpected removed={removed} fixed={fixed}"

    h = hashlib.sha256(open(CSV, "rb").read()).hexdigest()
    print(f"CPI in-range: fixed={fixed} confirmed+upgraded={confirmed} removed={removed} "
          f"(total in-range now {len(cpi_in_range)})")
    print(f"invariant in-range-CPI == authoritative vintage (44 dates): PASS")
    print(f"rows: {len(body)} -> {len([l for l in out[1:] if l.strip()])}  sha256={h}")


if __name__ == "__main__":
    main()
