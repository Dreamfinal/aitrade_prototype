"""fetch_fred.py — free daily macro series from FRED (wuxia §5.2 / D3).

DFII10  = 10-Year TIPS constant-maturity real yield (real-yield regime, family 5).
DTWEXBGS = Nominal Broad USD Index (dollar trend, family 3/5).

FRED public CSV endpoint (no key): fredgraph.csv?id=<SERIES>. Missing obs come as "."
(holidays/weekends) — we keep the raw as-of dates; downstream forward-fills at use time.
Writes <id>.csv (observation_date,<id>) + prints sha256 + range for the provenance card.
"""
import hashlib
import io
import os

import pandas as pd
import requests

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SERIES = ["DFII10", "DTWEXBGS"]
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"


def fetch(series):
    r = requests.get(URL.format(series), timeout=30)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = ["observation_date", series]
    df[series] = pd.to_numeric(df[series], errors="coerce")  # "." -> NaN (missing obs)
    out = os.path.join(DATA, f"{series}.csv")
    df.to_csv(out, index=False, lineterminator="\n")
    h = hashlib.sha256(open(out, "rb").read()).hexdigest()
    nn = df[series].notna().sum()
    print(f"{series}: rows={len(df)} nonnull={nn} "
          f"range={df['observation_date'].iloc[0]}..{df['observation_date'].iloc[-1]}")
    print(f"  source={URL.format(series)}")
    print(f"  sha256={h}")


if __name__ == "__main__":
    for s in SERIES:
        fetch(s)
