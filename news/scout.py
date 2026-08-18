"""Orchestrator: fetch every source -> engagement -> dedupe -> central cache.
The ONLY module that imports news.sources and hits the network (P2_GATE §1).
Degrade-aware: a source returning None is skipped, the run still writes (NS-14);
if every source is down, the last-good cache is preserved untouched (NS-15)."""
import time

from output import cache
from news import engagement
from news.sources import gnews, hn, reddit, rss
from news.store import news_path

DEFAULT_SOURCES = {"reddit": reddit.fetch, "hn": hn.fetch, "rss": rss.fetch,
                   "gnews": gnews.fetch}


def scout(session=None, now=None, cache_dir=None, sources=None,
          window_days=engagement.WINDOW_DAYS):
    now = time.time() if now is None else now
    sources = DEFAULT_SOURCES if sources is None else sources

    raw, fetched = [], []
    for name, fn in sources.items():
        items = fn(session=session)
        if items is None:                                  # NS-6/16 None = down
            continue
        fetched.append(name)                               # P2INV-8 only success counts
        raw.extend(items)

    if not fetched:                                        # NS-15 all down -> preserve last-good
        return None

    items = _dedupe(engagement.score(raw, now=now, window_days=window_days))
    payload = {
        "items": items,
        "by_coin": _by_coin(items),
        "window_days": window_days,
        "fetched_sources": fetched,
    }
    cache.write(news_path(cache_dir), payload, now=now)
    return payload


def _dedupe(items):
    """NS-13/P2INV-7: one item per id, keep the highest-engagement copy on collision."""
    best = {}
    for it in items:
        cur = best.get(it["id"])
        if cur is None or it.get("engagement", 0) > cur.get("engagement", 0):
            best[it["id"]] = it
    return list(best.values())


def _by_coin(items):
    idx = {}
    for it in items:
        for coin in it.get("coins", []):
            idx.setdefault(coin, []).append(it["id"])
    return idx
