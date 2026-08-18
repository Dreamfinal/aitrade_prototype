"""sample_spread.py — live XAUUSDc spread sampler -> data/spread_samples.csv (append).

WHY: F2 audit card field 3 (costs) stays false while the backtest runs on the $0.30/oz
placeholder. Exness Cent is floating-spread, so the only honest number is one measured on the
real feed during the window we actually trade: NY equities open 09:30 ET -> ORB force-close
16:45 ET (13:30 -> 20:45 UTC in EDT). D-08: Rex samples this himself (needs the logged-in MT5
terminal; headless workers cannot).

Run with the MT5 Exness terminal OPEN + logged in to the Cent account:
    PYTHONUTF8=1 python -m backtest.sample_spread
Safe to stop/restart: appends, header once. Summarise with: python -m backtest.sample_spread --report
"""
import os
import sys
import time
from datetime import datetime, timezone

import MetaTrader5 as mt5

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(DATA, "spread_samples.csv")
SYM = "XAUUSDc"
INTERVAL_S = 10
POINT = 0.001            # digits=3 (config/exness_cent.yml)
# ponytail: stop at a wall-clock UTC hour rather than tracking DST — EDT is fixed for July.
END_HOUR_UTC = 20        # 16:00 ET; sampler stops at 20:45 UTC (ORB force-close)
END_MIN_UTC = 45


def sample():
    if not mt5.initialize():
        print("INIT FAILED:", mt5.last_error())
        return 1
    try:
        ai = mt5.account_info()
        if ai is None:
            print("not logged in:", mt5.last_error())
            return 1
        print(f"connected: {ai.login} @ {ai.server} ({ai.currency}) balance={ai.balance}")
        if not mt5.symbol_select(SYM, True):
            print("symbol_select failed:", mt5.last_error())
            return 1

        os.makedirs(DATA, exist_ok=True)
        # ponytail: line-buffered + flush per row. 6 samples/min is nothing on disk, and an
        # unflushed buffer means a 6-hour run cannot be checked until it is too late to restart.
        new = not os.path.exists(OUT) or os.path.getsize(OUT) == 0
        f = open(OUT, "a", encoding="utf-8", newline="\n", buffering=1)
        if new:
            f.write("ts_utc,bid,ask,spread_usd,spread_points\n")

        n = 0
        while True:
            now = datetime.now(timezone.utc)
            if (now.hour, now.minute) >= (END_HOUR_UTC, END_MIN_UTC):
                print(f"reached {END_HOUR_UTC:02d}:{END_MIN_UTC:02d} UTC -> stop ({n} samples)")
                break
            t = mt5.symbol_info_tick(SYM)
            if t is not None and t.ask > 0 and t.bid > 0:
                sp = t.ask - t.bid
                f.write(f"{now:%Y-%m-%dT%H:%M:%S},{t.bid:.3f},{t.ask:.3f},"
                        f"{sp:.3f},{sp / POINT:.0f}\n")
                f.flush()
                n += 1
                if n % 30 == 0:      # ~5 min heartbeat
                    print(f"{now:%H:%M}Z n={n} spread=${sp:.3f} ({sp / POINT:.0f}pts)", flush=True)
            time.sleep(INTERVAL_S)
        f.flush()
        f.close()
    finally:
        mt5.shutdown()
    return 0


def report():
    """Summarise samples: median/p90 overall + inside the ORB entry window (13:30-14:00 UTC)."""
    import pandas as pd
    if not os.path.exists(OUT):
        print("no samples yet:", OUT)
        return 1
    d = pd.read_csv(OUT, parse_dates=["ts_utc"])
    if not len(d):
        print("empty")
        return 1
    d["mod"] = d["ts_utc"].dt.hour * 60 + d["ts_utc"].dt.minute

    def stats(x, label):
        if not len(x):
            print(f"{label:28s} n=0")
            return
        print(f"{label:28s} n={len(x):5d}  median=${x.median():.3f} ({x.median()/POINT:5.0f}pts)  "
              f"p90=${x.quantile(0.9):.3f}  p99=${x.quantile(0.99):.3f}  max=${x.max():.3f}")

    print(f"span {d['ts_utc'].min()} -> {d['ts_utc'].max()} UTC")
    stats(d["spread_usd"], "ALL samples")
    stats(d[(d["mod"] >= 13 * 60 + 30) & (d["mod"] < 14 * 60)]["spread_usd"], "ORB open 13:30-14:00Z")
    stats(d[(d["mod"] >= 13 * 60 + 30) & (d["mod"] <= 20 * 60 + 45)]["spread_usd"], "NY session 13:30-20:45Z")
    return 0


if __name__ == "__main__":
    sys.exit(report() if "--report" in sys.argv else sample())
