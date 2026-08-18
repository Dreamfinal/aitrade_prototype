"""sample_spread_fx.py — measure the REAL per-pair spread for the Track B basket -> data/fx/_spread.csv.

WHY (D-23): a breadth test is worthless without per-pair costs. Gold's spread costs ~0.9% of a
typical trade's risk; a minor pair with a wide spread can eat the whole edge. Rule: a pair with no
MEASURED spread does not get a verdict.

Same method that closed D-18 for gold (copy_ticks_range on real bid/ask history, not the broker's
advertised number), extended across the basket. D's stop orders can fill anywhere in its
06:00-20:00 UTC trade window, so we sample windows across that span rather than gold's single
13:30-14:00Z ORB-open slot.

Read-only against MT5. Run with the Exness terminal logged in:
    PYTHONUTF8=1 python -m backtest.sample_spread_fx
"""
import os
from datetime import datetime, timedelta, timezone

import pandas as pd
import MetaTrader5 as mt5

HERE = os.path.dirname(os.path.abspath(__file__))
FXDIR = os.path.join(HERE, "data", "fx")
OUT = os.path.join(FXDIR, "_spread.csv")
BASE = datetime(2026, 7, 17, tzinfo=timezone.utc)   # ponytail: fixed run date (last full trading day)
LOOKBACK_DAYS = 14
WINDOWS = [(8, 0), (13, 30), (17, 0)]               # spread across D's 06:00-20:00 fill window


def _pct(sorted_vals, q):
    n = len(sorted_vals)
    return sorted_vals[min(int(n * q), n - 1)]


def main():
    assert mt5.initialize(), mt5.last_error()
    try:
        man = pd.read_csv(os.path.join(FXDIR, "_manifest.csv"))
        rows = []
        for i, sym in enumerate(man["symbol"], 1):
            if not mt5.symbol_select(sym, True):
                print(f"[{i:2d}] {sym}: select failed"); continue
            info = mt5.symbol_info(sym)
            pooled, days_seen = [], 0
            for d in range(LOOKBACK_DAYS):
                day = BASE - timedelta(days=d)
                if day.weekday() >= 5:
                    continue
                got_day = False
                for hh, mm in WINDOWS:
                    f = day.replace(hour=hh, minute=mm)
                    ticks = mt5.copy_ticks_range(sym, f, f + timedelta(minutes=30), mt5.COPY_TICKS_ALL)
                    if ticks is None or len(ticks) == 0:
                        continue
                    got_day = True
                    pooled += [t["ask"] - t["bid"] for t in ticks
                               if t["ask"] > 0 and t["bid"] > 0 and t["ask"] >= t["bid"]]
                days_seen += got_day
            if not pooled:
                print(f"[{i:2d}] {sym:<10} NO TICKS"); continue
            sp = sorted(pooled)
            mid = info.bid or info.ask or 1.0
            med = sp[len(sp) // 2]
            rows.append({"symbol": sym, "n_ticks": len(sp), "days": days_seen,
                         "median": med, "p90": _pct(sp, 0.90), "p99": _pct(sp, 0.99), "max": sp[-1],
                         "price": mid, "spread_pct_of_price": med / mid * 100 if mid else None})
            print(f"[{i:2d}] {sym:<10} n={len(sp):>7} days={days_seen:>2}  "
                  f"median={med:.5f}  p99={_pct(sp, 0.99):.5f}  = {med / mid * 100:.4f}% of price")

        out = pd.DataFrame(rows)
        out.to_csv(OUT, index=False, lineterminator="\n")
        print(f"\n=== {len(out)} symbols measured -> {OUT} ===")
        print("(median spread as % of price -- the number that decides whether an edge survives)")
    finally:
        mt5.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
