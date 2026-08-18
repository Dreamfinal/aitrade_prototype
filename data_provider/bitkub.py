"""Bitkub OHLCV fetcher (REST /tradingview/history) -> DataFrame.

spike-p0.md: ccxt does NOT support Bitkub, so the primary source is the REST UDF
endpoint hit directly; ccxt is the *fallback* (Binance) only. Payload is parallel
arrays (TradingView UDF), not list-of-dict -> adapter builds the DataFrame.

Resilience (Design §4): rate limiter -> 429 backoff/retry -> provider fallback.
Requires pandas (Phase 1 dep, owner-gated install).
"""
import time

import pandas as pd
import requests

from config import WATCHLIST
from data_provider.base import TokenBucket, to_history_symbol

BASE = "https://api.bitkub.com"
_BUCKET = TokenBucket(rate=8.0, capacity=8.0)


def _udf_to_df(data):
    """UDF parallel arrays {t,o,h,l,c,v} -> DataFrame indexed old->new (DP-1/DP-7)."""
    df = pd.DataFrame(
        {
            "open": data["o"], "high": data["h"], "low": data["l"],
            "close": data["c"], "volume": data["v"],
        },
        index=pd.to_datetime(data["t"], unit="s"),
    )
    return df.astype(float).sort_index()


def fetch_ohlcv(coin, resolution="1D", days=300, *, session=None, bucket=None,
                retries=3, sleep=time.sleep):
    """Return OHLCV DataFrame for a coin, or None if unavailable (DP-2)."""
    session = session or requests
    bucket = bucket or _BUCKET
    symbol = to_history_symbol(coin)
    now = int(time.time())
    params = {"symbol": symbol, "resolution": resolution,
              "from": now - days * 86400, "to": now}

    for attempt in range(retries):
        bucket.take()                                  # DP-5 self-throttle
        try:
            resp = session.get(f"{BASE}/tradingview/history", params=params, timeout=15)
        except Exception:
            return _fallback(coin, resolution, days)   # DP-6 provider down
        if resp.status_code == 429:                     # DP-4 backoff + retry
            sleep(min(30, 2 ** attempt))
            continue
        if resp.status_code != 200:
            return None                                 # DP-2 skip this coin
        data = resp.json()
        if data.get("s") != "ok" or not data.get("t"):
            return None                                 # DP-2 empty/no pair
        return _udf_to_df(data)
    return None                                          # exhausted retries -> fail-loud(None)


def _fallback(coin, resolution, days):
    """DP-6: Bitkub down -> Binance via ccxt (the only thing ccxt is used for)."""
    try:
        import ccxt
    except ImportError:
        return None
    tf = {"1D": "1d", "60": "1h", "240": "4h", "15": "15m", "5": "5m", "1": "1m"}.get(
        resolution, "1d")
    coin = to_history_symbol(coin).split("_")[0]
    try:
        rows = ccxt.binance().fetch_ohlcv(f"{coin}/USDT", timeframe=tf, limit=min(days, 500))
    except Exception:
        return None
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    df.index = pd.to_datetime(df.pop("t"), unit="ms")
    return df.astype(float).sort_index()


def has_enough(df, window):
    """DP-3: enough bars for an indicator window? (don't fabricate, signal 'not enough')."""
    return df is not None and len(df) >= window


class BitkubProvider:
    """Crypto provider wrapped to the MarketProvider Protocol (MT5 pivot §1). The module-level
    fetch_ohlcv stays the underlying call, so the existing crypto tests keep working unchanged."""
    market = "crypto"

    def fetch_ohlcv(self, symbol, resolution="1D", count=300, **kwargs):
        # ponytail: count maps straight to days (Bitkub's window was always a days-lookback).
        # Per-resolution bar math is unneeded for T2 plumbing; default 300 keeps behaviour identical.
        # **kwargs forwards session=/bucket= so the provider stays injectable for tests.
        return fetch_ohlcv(symbol, resolution=resolution, days=count, **kwargs)

    def get_symbol_info(self, symbol):
        return None   # MT5-only feature (spec §1: symbol_info not backported to crypto)
