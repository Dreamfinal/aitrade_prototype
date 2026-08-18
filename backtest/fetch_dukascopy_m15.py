"""fetch_dukascopy_m15.py — free XAUUSD M15 OHLC (UTC) from Dukascopy tick feed.

Source: Dukascopy historical datafeed, per-hour LZMA .bi5 tick files (UTC).
  URL: datafeed.dukascopy.com/datafeed/XAUUSD/{YYYY}/{MM0:02d}/{DD:02d}/{HH:02d}h_ticks.bi5
  NOTE: month in the URL is 0-indexed (Jan=00 ... Dec=11) — a classic Dukascopy trap.
  bi5 body = LZMA stream of 20-byte big-endian records:
    uint32 ms_offset_in_hour, uint32 ask, uint32 bid, float32 ask_vol, float32 bid_vol
  XAUUSD price scale = 1e-3 (3 decimals). We build M15 OHLC from the MID price
  ((bid+ask)/2) and set volume = tick count in the bar (Dukascopy tick-count, NOT real
  contract volume — same caveat as MT5 tick volume, wuxia §2.2).

Resumable: each UTC day's M15 bars are cached under data/_m15cache/YYYY-MM-DD.csv.
Re-running skips days already cached. Fetches NEWEST-FIRST so a truncated run still
yields the most-recent contiguous window (the regime that matters most for IC).

Finalize (--build): concatenate cache -> data/xauusd_m15.csv (UTC, ascending) and print
sha256 + row count + date range for the provenance card (wuxia §1.2 / audit card field 5).

Usage:
  python -X utf8 fetch_dukascopy_m15.py --start 2021-01-01           # fetch loop (resumable)
  python -X utf8 fetch_dukascopy_m15.py --build                       # assemble final csv
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import lzma
import os
import struct
import sys
import time

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
CACHE = os.path.join(DATA, "_m15cache")
OUT = os.path.join(DATA, "xauusd_m15.csv")
SCALE = 1e-3
BASE = "https://datafeed.dukascopy.com/datafeed/XAUUSD"
REC = struct.Struct(">3I2f")

_S = requests.Session()
_S.headers.update({"User-Agent": "Mozilla/5.0"})


class HourFailed(Exception):
    """A single hour exhausted all retries — the day is incomplete, leave it uncached to retry."""


def _fetch_hour(day, h):
    """Return list of (epoch_ms_utc, mid_price) for one UTC hour, [] if empty/holiday.
    Raises HourFailed only after retries are exhausted (transient network)."""
    url = f"{BASE}/{day.year}/{day.month - 1:02d}/{day.day:02d}/{h:02d}h_ticks.bi5"
    hour_epoch_ms = int(dt.datetime(day.year, day.month, day.day, h,
                                    tzinfo=dt.timezone.utc).timestamp() * 1000)
    for attempt in range(6):
        try:
            r = _S.get(url, timeout=60)
            if r.status_code == 404 or not r.content:
                return []
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            raw = lzma.decompress(r.content)
            out = []
            for off in range(0, len(raw), 20):
                ms, ask, bid, _av, _bv = REC.unpack_from(raw, off)
                out.append((hour_epoch_ms + ms, (ask + bid) * 0.5 * SCALE))
            return out
        except Exception:  # noqa: BLE001 — network is flaky; retry with backoff
            time.sleep(2.0 * (attempt + 1))
    raise HourFailed(url)


def _day_to_m15(day):
    """Fetch all 24 hours of a UTC day, return M15 OHLCV DataFrame (empty on weekends).
    Raises HourFailed if any hour could not be fetched (caller leaves day uncached)."""
    ticks = []
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(lambda h: _fetch_hour(day, h), range(24)):
            ticks.extend(res)
    if not ticks:
        return pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])
    df = pd.DataFrame(ticks, columns=["ms", "mid"])
    df["time"] = pd.to_datetime(df["ms"], unit="ms", utc=True)
    df = df.set_index("time").sort_index()
    bars = df["mid"].resample("15min", label="left", closed="left").ohlc()
    bars["volume"] = df["mid"].resample("15min", label="left", closed="left").count()
    bars = bars.dropna(subset=["open"])
    bars = bars[bars["volume"] > 0]
    bars.index = bars.index.tz_localize(None)  # store naive UTC (matches xauusd_d1.csv style)
    return bars.reset_index().rename(columns={"index": "time"})


def fetch_loop(start_date):
    os.makedirs(CACHE, exist_ok=True)
    today = dt.date.today()
    end = today - dt.timedelta(days=1)  # skip partial current day
    days = []
    d = end
    while d >= start_date:
        days.append(d)  # newest-first
        d -= dt.timedelta(days=1)
    done = skipped = 0
    t0 = time.time()
    for i, day in enumerate(days):
        cf_path = os.path.join(CACHE, f"{day.isoformat()}.csv")
        if os.path.exists(cf_path):
            skipped += 1
            continue
        try:
            bars = _day_to_m15(day)
        except HourFailed as e:
            with open(os.path.join(CACHE, "_failed.log"), "a") as fh:
                fh.write(f"{day.isoformat()} {e}\n")
            print(f"  SKIP-uncached {day}: {e}", flush=True)
            continue  # leave uncached so a later run retries this day
        bars.to_csv(cf_path, index=False)  # empty file for holidays = "checked, nothing"
        done += 1
        if done % 10 == 0:
            el = time.time() - t0
            print(f"[{i + 1}/{len(days)}] {day} done={done} skip={skipped} "
                  f"rate={el / done:.1f}s/day", flush=True)
    print(f"fetch_loop finished: {done} fetched, {skipped} cached, "
          f"{time.time() - t0:.0f}s", flush=True)


def build():
    files = sorted(f for f in os.listdir(CACHE) if f.endswith(".csv"))
    frames = []
    for f in files:
        p = os.path.join(CACHE, f)
        if os.path.getsize(p) == 0:
            continue
        try:
            frames.append(pd.read_csv(p))
        except pd.errors.EmptyDataError:
            continue
    if not frames:
        print("no cached data yet", file=sys.stderr)
        return
    df = pd.concat(frames, ignore_index=True)
    df["time"] = pd.to_datetime(df["time"])
    df = df.drop_duplicates(subset="time").sort_values("time").reset_index(drop=True)
    for c in ("open", "high", "low", "close"):
        df[c] = df[c].round(3)
    df["volume"] = df["volume"].astype(int)
    df.to_csv(OUT, index=False, lineterminator="\n")
    h = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
    print(f"WROTE {OUT}")
    print(f"rows={len(df)} range={df['time'].iloc[0]} .. {df['time'].iloc[-1]}")
    print(f"sha256={h}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2021-01-01")
    ap.add_argument("--build", action="store_true")
    a = ap.parse_args()
    if a.build:
        build()
    else:
        fetch_loop(dt.date.fromisoformat(a.start))
