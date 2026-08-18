"""Read contract for the analysis side (P2_GATE §3). Read-only, soft-fail [],
never triggers a fetch, never imports news.sources (P2INV-1 / STORE-7)."""
from pathlib import Path

from config import CACHE_TTL_MIN, NEWS_CACHE
from output import cache


def news_path(cache_dir=None):
    return NEWS_CACHE if cache_dir is None else Path(cache_dir) / "news.json"


def read_news(coin=None, cache_dir=None, now=None, ttl_min=CACHE_TTL_MIN):
    entry = cache.read(news_path(cache_dir))
    if entry is None:
        return []                                          # STORE-4/5 missing/corrupt
    if ttl_min is not None and cache.is_stale(entry, ttl_min, now=now):
        return []                                          # STORE-6 stale = no news
    payload = entry.get("payload") or {}
    items = payload.get("items") or []
    if coin is None:
        return items
    by_id = {it["id"]: it for it in items}
    ids = (payload.get("by_coin") or {}).get(coin, [])
    return [by_id[i] for i in ids if i in by_id]           # STORE-3/10 skip floating ids


def meta(cache_dir=None):
    entry = cache.read(news_path(cache_dir))
    if entry is None:
        return {}
    payload = entry.get("payload") or {}
    return {
        "ts": entry.get("ts"),
        "age_min": cache.age_minutes(entry),
        "fetched_sources": payload.get("fetched_sources", []),
        "window_days": payload.get("window_days"),
    }
