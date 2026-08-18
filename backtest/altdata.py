"""backtest/altdata.py — free historical alternative-data for edge research.

Two sources, both free + no key + with history (so they can be backtested, today's lesson):
- Fear & Greed Index (alternative.me): daily market-wide sentiment 0-100, since 2018.
- Funding rate (Binance USD-M perp): per-symbol 8h funding; negative = shorts crowded.

attach() bolts these onto a daily indicator df as FNG / FUNDING columns so the existing
engine + entry triggers can use them. Network lives here; engine/triggers stay pure.
"""
import datetime as dt

import requests

FNG_URL = "https://api.alternative.me/fng/"
FUNDING_URL = "https://fapi.binance.com/fapi/v1/fundingRate"
# Bitkub watchlist coin -> Binance USD-M perp symbol (all 8 trade as <COIN>USDT perps)
_PERP = {c: f"{c}USDT" for c in ("BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "BNB", "AVAX")}


def _day(ts_sec):
    return dt.datetime.utcfromtimestamp(int(ts_sec)).strftime("%Y-%m-%d")


def fear_greed_history(limit=0, session=requests):
    """{ 'YYYY-MM-DD' -> int 0..100 }. limit=0 -> full history. Market-wide (same for every coin)."""
    r = session.get(FNG_URL, params={"limit": limit, "format": "json"}, timeout=20)
    return {_day(e["timestamp"]): int(e["value"]) for e in r.json().get("data", [])}


def funding_daily(coin, limit=1000, session=requests):
    """{ 'YYYY-MM-DD' -> mean fundingRate that day } for a coin's Binance perp. ~1000 points
    of 8h funding ≈ 330 days back (covers our 1D price window). Unknown coin / no perp -> {}."""
    sym = _PERP.get(coin)
    if sym is None:
        return {}
    r = session.get(FUNDING_URL, params={"symbol": sym, "limit": limit}, timeout=20)
    by_day = {}
    for e in r.json():
        by_day.setdefault(_day(int(e["fundingTime"]) / 1000), []).append(float(e["fundingRate"]))
    return {d: sum(v) / len(v) for d, v in by_day.items()}


def attach(ind_df, fng=None, funding=None):
    """Return ind_df with FNG / FUNDING columns aligned by calendar day (missing -> NaN).
    Pure given the dicts — the comparison fetches once and reuses across configs."""
    out = ind_df.copy()
    days = [ts.strftime("%Y-%m-%d") for ts in out.index]
    if fng is not None:
        out["FNG"] = [fng.get(d) for d in days]
    if funding is not None:
        out["FUNDING"] = [funding.get(d) for d in days]
    return out
