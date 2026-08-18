"""Google News RSS per-coin search — closes the ADA/DOGE/BNB coverage gap the broad
tier1 feeds (CoinDesk/Cointelegraph/Decrypt 'latest headlines') miss when the real
news cycle has nothing on the smaller coins.

One targeted RSS search per watchlist coin, parsed by rss._parse_feed (Google News
returns the same RSS 2.0 <item> shape), then re-stamped to source/id 'gnews' so
fetched_sources stays honest (owner sees Google News land separately from rss).
stdlib parse + requests only, no new dep. Degrade-aware like rss.py: one coin query
failing is skipped and the rest merge; None only when EVERY query is down.
"""
from urllib.parse import quote

import requests

from data_provider.base import TokenBucket
from news.sources.rss import _parse_feed  # reuse the RSS 2.0 parser (pubDate->created_utc, tag_coins) — no copy

# coin -> targeted search (full name + symbol so tag_coins maps the result back to the coin).
QUERIES = {
    "BTC": "Bitcoin BTC crypto",
    "ETH": "Ethereum ETH crypto",
    "SOL": "Solana SOL crypto",
    "XRP": "XRP Ripple crypto",
    "ADA": "Cardano ADA crypto",        # gap the tier1 feeds miss
    "DOGE": "Dogecoin DOGE crypto",     # gap
    "BNB": "BNB Binance Coin crypto",   # gap
    "AVAX": "Avalanche AVAX crypto",
}
_URL = "https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
_BUCKET = TokenBucket(rate=1.0, capacity=5.0)        # own ceiling, separate per source (NS-7)


def fetch(session=None, bucket=None, queries=QUERIES):
    session = session or requests
    bucket = bucket or _BUCKET

    by_id, any_ok = {}, False
    for query in queries.values():
        bucket.take()                                # NS-7 self-throttle
        url = _URL.format(q=quote(query))
        try:
            resp = session.get(url, timeout=15)
            if getattr(resp, "status_code", 0) != 200:
                continue                             # this query down -> skip, try the rest
            items = _parse_feed(resp.text)
        except Exception:
            continue                                 # malformed XML / connection error -> skip query
        any_ok = True
        for item in items:
            item["source"] = "gnews"                 # _parse_feed stamps rss:* / source=rss -> re-stamp
            item["id"] = "gnews:" + item["id"].split(":", 1)[1]
            by_id.setdefault(item["id"], item)       # dedupe across coin queries, keep first
    return list(by_id.values()) if any_ok else None  # None only when EVERY query failed
