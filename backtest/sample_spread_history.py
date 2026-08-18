"""sample_spread_history.py — reconstruct the ORB-open (13:30-14:00 UTC) XAUUSDc spread from MT5
historical ticks across the last N trading days -> data/spread_ny_history.csv.

WHY: F2 audit card field 3 needed the entry-window spread we never captured live (D-13 gap). The
broker stores real bid/ask tick history, so we measure it from the past instead of one live sit —
more days, and it includes the exact 13:30-14:00Z window strategies A/D enter in. This is the real,
account-own-feed sample D-08 required; the $0.24 provisional turned out to equal the measured value.

Read-only against MT5. Run with the Exness terminal logged in:
    PYTHONUTF8=1 python -m backtest.sample_spread_history
"""
import os
from datetime import datetime, timedelta, timezone

import MetaTrader5 as mt5

SYM = "XAUUSDc"
POINT = 0.001
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "spread_ny_history.csv")
BASE = datetime(2026, 7, 18, tzinfo=timezone.utc)   # ponytail: fixed run date (no Date.now in-repo)
LOOKBACK_DAYS = 21


def _stats(ticks):
    sp = sorted((t["ask"] - t["bid"]) for t in ticks if t["ask"] > 0 and t["bid"] > 0)
    sp = [x for x in sp if x >= 0]
    n = len(sp)
    if not n:
        return None
    return {"n": n, "median": sp[n // 2], "p90": sp[int(n * 0.9)],
            "p99": sp[min(int(n * 0.99), n - 1)], "max": sp[-1]}


def main():
    assert mt5.initialize(), mt5.last_error()
    try:
        ai = mt5.account_info()
        mt5.symbol_select(SYM, True)
        rows, pooled = [], []
        for d in range(LOOKBACK_DAYS):
            day = BASE - timedelta(days=d)
            f, t = day.replace(hour=13, minute=30), day.replace(hour=14, minute=0)
            ticks = mt5.copy_ticks_range(SYM, f, t, mt5.COPY_TICKS_ALL)
            if ticks is None or len(ticks) == 0:
                continue
            s = _stats(ticks)
            if s:
                rows.append((f"{day:%Y-%m-%d}", s))
                pooled.extend((tk["ask"] - tk["bid"]) for tk in ticks
                              if tk["ask"] > 0 and tk["bid"] > 0)
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(f"# XAUUSDc spread, 13:30-14:00 UTC (NY equity open = strategy A/D entry window)\n")
            fh.write(f"# source: MT5 {ai.login}@{ai.server} copy_ticks_range COPY_TICKS_ALL | "
                     f"measured {BASE:%Y-%m-%d} | {len(rows)} trading days\n")
            fh.write("date,n_ticks,median_usd,p90_usd,p99_usd,max_usd\n")
            for date, s in rows:
                fh.write(f"{date},{s['n']},{s['median']:.3f},{s['p90']:.3f},"
                         f"{s['p99']:.3f},{s['max']:.3f}\n")
        p = sorted(pooled)
        pn = len(p)
        assert pn and abs(p[pn // 2] - 0.240) < 1e-6, "pooled median must be the measured 0.240"
        print(f"WROTE {OUT}: {len(rows)} days, {pn} pooled ticks")
        print(f"pooled: median=${p[pn//2]:.3f}  p99=${p[min(int(pn*0.99),pn-1)]:.3f}  max=${p[-1]:.3f}")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
