"""HN Algolia tier1 source. NS-4: id=hn:<objectID>, engagement=points,
created_utc from created_at_i, url falls back to the HN permalink when null."""
import requests

from config import clean_snippet, tag_coins
from data_provider.base import TokenBucket

BASE = "https://hn.algolia.com/api/v1/search_by_date"
# Algolia full-text has NO boolean OR ("a OR b" matches the literal word "OR"), so we
# query one bare term per request and merge — never a single OR-joined string again.
TERMS = ("bitcoin", "ethereum", "solana", "crypto",
         "xrp", "ripple", "cardano", "dogecoin",
         "bnb", "binance", "avalanche", "avax")
_BUCKET = TokenBucket(rate=1.0, capacity=5.0)        # own ceiling, separate from reddit (NS-7)


def fetch(session=None, bucket=None, terms=TERMS, hits=50):
    session = session or requests
    bucket = bucket or _BUCKET

    by_id = {}                                       # dedupe across terms, keep highest engagement
    for term in terms:
        bucket.take()
        try:
            resp = session.get(BASE, params={"query": term, "tags": "story",
                                             "hitsPerPage": hits}, timeout=15)
        except Exception:
            return None
        if getattr(resp, "status_code", 0) != 200:
            return None
        try:
            hits_data = resp.json()["hits"]
        except Exception:
            return None

        for h in hits_data:
            oid = h.get("objectID")
            title = h.get("title") or h.get("story_title") or ""
            if not oid or not title:
                continue
            url = h.get("url") or f"https://news.ycombinator.com/item?id={oid}"
            text = h.get("story_text") or h.get("comment_text") or ""
            item = {
                "id": f"hn:{oid}",
                "source": "hn",
                "title": title,
                "url": url,
                "author": h.get("author"),
                "created_utc": float(h.get("created_at_i") or 0),
                "engagement": int(h.get("points") or 0),
                "engagement_score": 0.0,
                "coins": tag_coins(f"{title} {text}"),
                "snippet": clean_snippet(text or title),
            }
            cur = by_id.get(item["id"])
            if cur is None or item["engagement"] > cur["engagement"]:
                by_id[item["id"]] = item
    return list(by_id.values())
