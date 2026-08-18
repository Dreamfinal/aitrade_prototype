"""Fetch the FX/metals basket M15 history from the running MT5 Exness terminal -> backtest/data/fx/.

Track B of Phase 1 (D-23): strategy D's edge has to be proven by BREADTH, not by waiting -- gold
alone needs ~600 trades at ~0.57 trades/day = 4.5 years. The same rule across N instruments reaches
the same n in months, at the same cost ratio per trade (unlike trading faster, which multiplies the
fixed spread cost 5-15x -- see the M1 cost analysis, 2026-07-20).

Same paging trick as fetch_mt5_m15.py (copy_rates_from backward in 5000-bar chunks; 10k+ ->
'Invalid params'), same output contract (naive-UTC `time` + ohlc + volume) so backtest/fable can
consume these files with no reader changes. Broker depth is ~2023-01 for FX as it is for gold.

Symbols: every tradeable cent FX pair on the account (contract_size=1000, volume_min=0.01) plus
XAGUSDc. The 100000-contract *AUC/*CAC/*USC entries are excluded -- they are not real pairs
(digits=0, volume_min=0). Crypto (BTCUSDc/ETHUSDc) is deliberately OUT: 24/7 markets have no
end-of-day, which destroys D's session definition entirely (D-23).

Run with the MT5 Exness terminal OPEN + logged in:
    PYTHONUTF8=1 python -m backtest.fetch_mt5_fx
"""
import os, sys, hashlib, time
from datetime import datetime, timedelta
import pandas as pd
import MetaTrader5 as mt5

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, "data", "fx")
START = datetime(2023, 1, 1)   # broker depth floor -- nothing earlier is served
CHUNK = 5000                   # max reliable bars/call
MIN_BARS = 20000               # below this the pair is too thin to judge; report and keep going


def tradeable_symbols():
    """Real cent FX pairs (+ silver): contract 1000 / min-lot 0.01. Excludes the 100000-contract
    pseudo-symbols (digits=0, volume_min=0) and crypto (D-23)."""
    out = []
    for s in mt5.symbols_get():
        if s.name in ("BTCUSDc", "BTCUSDTc", "ETHUSDc", "ETHBTCc"):
            continue
        if s.trade_contract_size == 1000 and s.volume_min == 0.01:
            out.append(s.name)
        elif s.name == "XAGUSDc":          # silver: nearest neighbour to gold, worth the comparison
            out.append(s.name)
    return sorted(out)


def fetch(sym):
    """Page backward from now until the broker runs out. Returns a time/ohlc/volume frame or None."""
    if not mt5.symbol_select(sym, True):
        print(f"  {sym}: symbol_select failed: {mt5.last_error()}")
        return None
    anchor, frames, prev_earliest = datetime.utcnow(), [], None
    while True:
        r = mt5.copy_rates_from(sym, mt5.TIMEFRAME_M15, anchor, CHUNK)
        if r is None or len(r) == 0:
            break
        df = pd.DataFrame(r)
        frames.append(df)
        earliest = datetime.utcfromtimestamp(int(df["time"].iloc[0]))
        if prev_earliest is not None and earliest >= prev_earliest:
            break                          # no backward progress
        prev_earliest = earliest
        if len(df) < CHUNK or earliest <= START:
            break
        anchor = earliest - timedelta(minutes=15)
    if not frames:
        return None
    raw = pd.concat(frames, ignore_index=True)
    raw["time"] = pd.to_datetime(raw["time"], unit="s")        # naive UTC (server = GMT+0)
    return (raw[["time", "open", "high", "low", "close", "tick_volume"]]
            .rename(columns={"tick_volume": "volume"})
            .drop_duplicates(subset="time").sort_values("time").reset_index(drop=True))


def main():
    if not mt5.initialize():
        print("INIT FAILED:", mt5.last_error()); return 1
    try:
        ai = mt5.account_info()
        if ai is None:
            print("not logged in:", mt5.last_error()); return 1
        print(f"connected: {ai.login} @ {ai.server} ({ai.currency})")
        syms = tradeable_symbols()
        print(f"fetching {len(syms)} symbols -> {OUTDIR}\n")
        os.makedirs(OUTDIR, exist_ok=True)

        rows = []
        for i, sym in enumerate(syms, 1):
            out = fetch(sym)
            if out is None or len(out) == 0:
                print(f"[{i:2d}/{len(syms)}] {sym:<10} FAILED"); continue
            path = os.path.join(OUTDIR, f"{sym}_m15.csv")
            out.to_csv(path, index=False, lineterminator="\n")
            sha = hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]
            thin = "  <-- THIN" if len(out) < MIN_BARS else ""
            print(f"[{i:2d}/{len(syms)}] {sym:<10} {len(out):>6} bars  "
                  f"{out['time'].iloc[0]:%Y-%m-%d} -> {out['time'].iloc[-1]:%Y-%m-%d}  {sha}{thin}")
            rows.append({"symbol": sym, "bars": len(out), "start": out["time"].iloc[0],
                         "end": out["time"].iloc[-1], "sha256_16": sha, "file": os.path.basename(path)})
            time.sleep(0.2)                # be gentle on the terminal

        if not rows:
            print("nothing fetched"); return 1
        man = pd.DataFrame(rows)
        man.to_csv(os.path.join(OUTDIR, "_manifest.csv"), index=False, lineterminator="\n")
        print(f"\n=== {len(man)}/{len(syms)} symbols written (source: MT5 Exness, server GMT+0 = UTC) ===")
        print(f"thin (<{MIN_BARS} bars): {list(man[man['bars'] < MIN_BARS]['symbol']) or 'none'}")
        print(f"manifest: {os.path.join(OUTDIR, '_manifest.csv')}")
    finally:
        mt5.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
