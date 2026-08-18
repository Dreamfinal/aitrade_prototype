"""news_calendar.py — ForexFactory weekly economic calendar, weekly-cached.

The ONLY economic-calendar fetch (mirrors news/scout.py's "one module hits the net" rule).
ForexFactory's weekly JSON is rate-limited (~2 req / 5 min) so we cache it for a whole week
via the existing output.cache (atomic JSON) and self-throttle with the existing TokenBucket —
no new dependency, same `requests` + injectable `session` idiom the news sources use.

env_layer consumes `high_impact_events()` -> [{ts, impact, title}] and never touches the net.
"""
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from output import cache
from data_provider.base import TokenBucket

URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
TTL_MIN = 7 * 24 * 60                         # weekly file -> refresh at most once a week
_BUCKET = TokenBucket(rate=2 / 300, capacity=2.0)   # ForexFactory ceiling: 2 req / 5 min
UA = {"User-Agent": "aitrade-newscal/0.1"}


def _cal_path(cache_dir=None):
    base = Path(cache_dir) if cache_dir else Path(__file__).parent.parent / "output" / "_cache"
    return base / "ff_calendar.json"


def _parse_ts(raw):
    """FF dates are ISO8601 with offset (e.g. '2026-06-26T08:30:00-04:00'); -> epoch seconds.
    Naive/odd strings fall back to UTC. None on anything unparseable (event dropped)."""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def high_impact_events(now=None, session=None, cache_dir=None, fetcher=None):
    """High-impact events as [{ts, impact:'High', title, country}], weekly-cached.

    Refetches only when the cache is missing/stale; a failed fetch keeps the last-good file
    (degrade-aware) and returns [] only when there is nothing cached at all. Pass `fetcher`
    (or `session`) in tests so no real network call is made."""
    path = _cal_path(cache_dir)
    entry = cache.read(path)
    if entry is None or cache.is_stale(entry, TTL_MIN, now=now):
        data = (fetcher or _fetch)(session)
        if data is not None:
            entry = cache.write(path, data, now=now)
        elif entry is None:
            return []                                  # nothing fresh, nothing cached
    return _high_impact(entry["payload"])


def _high_impact(rows):
    out = []
    for ev in rows or []:
        if str(ev.get("impact", "")).lower() != "high":
            continue
        ts = _parse_ts(ev.get("date"))
        if ts is None:
            continue
        out.append({"ts": ts, "impact": "High",
                    "title": ev.get("title") or ev.get("event") or "high-impact",
                    "country": ev.get("country")})
    return out


def _fetch(session=None):
    """Hit ForexFactory once (throttled). None on any failure -> caller keeps last-good."""
    session = session or requests
    _BUCKET.take()
    try:
        resp = session.get(URL, headers=UA, timeout=15)
    except Exception:
        return None
    if getattr(resp, "status_code", 0) != 200:
        return None
    try:
        return resp.json()
    except Exception:
        return None


def demo():
    """ponytail self-check — parse + cache + degrade, no network (injected fetcher)."""
    import tempfile
    d = Path(tempfile.mkdtemp())
    rows = [{"title": "Non-Farm Payrolls", "country": "USD", "impact": "High",
             "date": "2026-06-26T12:30:00+00:00"},
            {"title": "Some chatter", "country": "EUR", "impact": "Low",
             "date": "2026-06-26T09:00:00+00:00"}]
    evs = high_impact_events(now=1000, cache_dir=d, fetcher=lambda s: rows)
    assert len(evs) == 1 and evs[0]["title"] == "Non-Farm Payrolls", evs
    assert evs[0]["ts"] == _parse_ts("2026-06-26T12:30:00+00:00")
    # second call within TTL must NOT refetch (fetcher would explode if called)
    def _boom(s):
        raise AssertionError("refetched inside TTL")
    again = high_impact_events(now=1000 + 60, cache_dir=d, fetcher=_boom)
    assert len(again) == 1, again
    # failed fetch with no cache -> [] (degrade), never a crash
    assert high_impact_events(now=0, cache_dir=Path(tempfile.mkdtemp()),
                              fetcher=lambda s: None) == []
    print("news_calendar demo OK")


if __name__ == "__main__":
    demo()
