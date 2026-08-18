"""Fetch XAUUSDc M15 history from the running MT5 Exness terminal -> backtest/data/xauusd_m15.csv.

Primary source per wuxia s1.2 (real broker feed we actually trade). Server time = GMT+0 (verified:
latest bar matches now-UTC), so bar times are naive UTC, matching the Dukascopy CSV format that
ic_precheck.py expects (columns: time,open,high,low,close,volume).

Broker serves ~2023-01 -> now (older is 'Call failed'). MT5 errors on very large single requests, so
we page forward in 5000-bar chunks. Run with the MT5 Exness terminal OPEN + logged in:
    PYTHONUTF8=1 python -m backtest.fetch_mt5_m15
"""
import os, sys, hashlib, time
from datetime import datetime, timedelta
import pandas as pd
import MetaTrader5 as mt5

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(DATA, "xauusd_m15.csv")
SYM = "XAUUSDc"
START = datetime(2023, 1, 1)   # broker depth floor (~2022-12-30); nothing earlier is served
CHUNK = 5000                   # max reliable bars/call (10k+ -> 'Invalid params')


def main():
    if not mt5.initialize():
        print("INIT FAILED:", mt5.last_error()); return 1
    try:
        ai = mt5.account_info()
        if ai is None:
            print("not logged in / no account:", mt5.last_error()); return 1
        print(f"connected: {ai.login} @ {ai.server} ({ai.currency})  balance={ai.balance}")
        if not mt5.symbol_select(SYM, True):
            print("symbol_select failed:", mt5.last_error()); return 1
        time.sleep(1)

        # copy_rates_from(date, N) returns the N bars ENDING at `date` (looking back),
        # so we page BACKWARD from now until the broker runs out of history.
        anchor = datetime.utcnow()
        frames, prev_earliest = [], None
        while True:
            r = mt5.copy_rates_from(SYM, mt5.TIMEFRAME_M15, anchor, CHUNK)
            if r is None or len(r) == 0:
                print(f"  <= {anchor:%Y-%m-%d}: no more ({mt5.last_error()})"); break
            df = pd.DataFrame(r)
            frames.append(df)
            earliest = datetime.utcfromtimestamp(int(df["time"].iloc[0]))
            latest = datetime.utcfromtimestamp(int(df["time"].iloc[-1]))
            print(f"  {earliest:%Y-%m-%d} -> {latest:%Y-%m-%d}  (+{len(df)} bars)")
            if prev_earliest is not None and earliest >= prev_earliest:
                break                      # no backward progress -> stop
            prev_earliest = earliest
            if len(df) < CHUNK or earliest <= START:
                break                      # reached broker's oldest available / our floor
            anchor = earliest - timedelta(minutes=15)
        if not frames:
            print("no data fetched"); return 1

        raw = pd.concat(frames, ignore_index=True)
        raw["time"] = pd.to_datetime(raw["time"], unit="s")   # naive UTC
        out = (raw[["time", "open", "high", "low", "close", "tick_volume"]]
               .rename(columns={"tick_volume": "volume"})
               .drop_duplicates(subset="time")
               .sort_values("time")
               .reset_index(drop=True))

        os.makedirs(DATA, exist_ok=True)
        bak = OUT.replace(".csv", "_dukascopy_bak.csv")
        if os.path.exists(OUT) and not os.path.exists(bak):
            os.replace(OUT, bak)          # keep the original Dukascopy partial once
        out.to_csv(OUT, index=False, lineterminator="\n")

        sha = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
        print("\n=== xauusd_m15.csv written (source: MT5 Exness XAUUSDc, server GMT+0 = UTC) ===")
        print(f"rows   : {len(out)}")
        print(f"range  : {out['time'].iloc[0]} -> {out['time'].iloc[-1]}")
        print(f"sha256 : {sha}")
    finally:
        mt5.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
