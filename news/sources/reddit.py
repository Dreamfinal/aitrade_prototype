"""Reddit .json tier1 source. Inject session for tests (NS-5/7); returns
list[item] on success ([] when empty), None on failure (NS-6, bitkub idiom)."""
import requests

from config import clean_snippet, tag_coins
from data_provider.base import TokenBucket

BASE = "https://www.reddit.com"
SUBREDDITS = ("CryptoCurrency", "Bitcoin", "ethereum", "solana")
UA = {"User-Agent": "aitrade-newsscout/0.1 (by /u/aitrade)"}
_BUCKET = TokenBucket(rate=10 / 60, capacity=10.0)   # ~10 req/min (P2_GATE §6), own ceiling

# ponytail: reddit public .json returns 403 permanently (UA block, not transient);
# restore = OAuth client_credentials app-only flow — owner-gated, parked until Step 3b.
# Off => live ingest never fires the guaranteed-403 request; injected-session tests still run.
REDDIT_ENABLED = False


def _url():
    return f"{BASE}/r/{'+'.join(SUBREDDITS)}/hot.json"


def fetch(session=None, bucket=None, limit=50):
    if session is None and not REDDIT_ENABLED:
        return None                                   # down: skip the net call that always 403s
    session = session or requests
    bucket = bucket or _BUCKET
    bucket.take()                                     # NS-7 self-throttle
    try:
        resp = session.get(_url(), params={"limit": limit}, headers=UA, timeout=15)
    except Exception:
        return None                                   # NS-6 connection error -> down
    if getattr(resp, "status_code", 0) != 200:
        return None                                   # NS-6 non-200 -> down
    try:
        children = resp.json()["data"]["children"]
    except Exception:
        return None                                   # NS-6 parse blew up -> down

    items = []
    for ch in children:
        d = ch.get("data", {})
        url, nid = d.get("url") or "", d.get("id")
        if not url or not nid:
            continue                                  # NS-3 skip url-less / id-less
        title = d.get("title") or ""
        body = d.get("selftext") or ""
        items.append({
            "id": f"reddit:{nid}",
            "source": "reddit",
            "title": title,
            "url": url,
            "author": d.get("author"),
            "created_utc": float(d.get("created_utc") or 0),
            "engagement": int(d.get("ups") or 0),
            "engagement_score": 0.0,                  # filled by engagement.score
            "coins": tag_coins(f"{title} {body}"),
            "snippet": clean_snippet(body or title),
        })
    return items
