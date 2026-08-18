"""RSS tier1 source (CoinDesk/Cointelegraph/Decrypt) — closes the ADA/DOGE/BNB
gap HN can't reach. stdlib-only parse (xml.etree + email.utils), no new dep.

Degrade-aware, but the opposite default from hn.py: a single feed failing is
skipped and the rest still merge; None is returned ONLY when EVERY feed is down.
(hn early-returns None on one bad call because HN is a single endpoint; RSS is
many independent endpoints, so one outage must not blank the whole source.)
"""
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

import requests

from config import clean_snippet, tag_coins
from data_provider.base import TokenBucket

FEEDS = (
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://cointelegraph.com/rss",
    "https://decrypt.co/feed",
)
_DC_CREATOR = "{http://purl.org/dc/elements/1.1/}creator"   # <dc:creator> namespaced tag
_BUCKET = TokenBucket(rate=1.0, capacity=5.0)               # own ceiling, separate per source (NS-7)


def _created_utc(pubdate):
    """RFC822 pubDate -> epoch float; 0.0 when missing/unparseable (recency still safe)."""
    if not pubdate:
        return 0.0
    try:
        return parsedate_to_datetime(pubdate).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _parse_feed(xml_text):
    """RSS 2.0 channel/item -> list[item]. Raises ParseError on malformed XML; the
    caller treats that (and any HTTP error) as 'this feed down' and skips it."""
    # ponytail: RSS 2.0 only. Atom (<entry>/<published>) feeds parse to [] here;
    # add an Atom branch if a chosen feed turns out to be Atom during verify.
    root = ET.fromstring(xml_text)
    items = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        guid = (it.findtext("guid") or "").strip()
        ident = guid or link
        if not ident or not link:
            continue                                        # NS-3: drop guid/url-less items
        title = (it.findtext("title") or "").strip()
        desc = it.findtext("description") or ""
        author = it.findtext(_DC_CREATOR)
        items.append({
            "id": f"rss:{ident}",
            "source": "rss",
            "title": title,
            "url": link,
            "author": author.strip() if author else None,
            "created_utc": _created_utc(it.findtext("pubDate")),
            "engagement": 0,                                # RSS has no upvotes; recency carries the weight
            "engagement_score": 0.0,                        # filled by engagement.score
            "coins": tag_coins(f"{title} {desc}"),
            "snippet": clean_snippet(desc or title),
        })
    return items


def fetch(session=None, bucket=None):
    session = session or requests
    bucket = bucket or _BUCKET

    by_id, any_ok = {}, False
    for feed in FEEDS:
        bucket.take()                                       # NS-7 self-throttle
        try:
            resp = session.get(feed, timeout=15)
            if getattr(resp, "status_code", 0) != 200:
                continue                                    # this feed down -> skip, try the rest
            items = _parse_feed(resp.text)
        except Exception:
            continue                                        # malformed XML / connection error -> skip feed
        any_ok = True
        for item in items:
            by_id.setdefault(item["id"], item)              # dedupe across feeds, keep first copy
    return list(by_id.values()) if any_ok else None         # None only when EVERY feed failed
