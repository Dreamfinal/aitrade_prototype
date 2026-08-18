"""P2.2 — news/scout.py — NS-10..NS-16 (orchestrate -> central cache, degrade-aware)."""
from output import cache
from news import scout
from news.store import news_path
from tests._fixtures_news import (
    FakeSession, NOW, fast_bucket, hn_payload, hn_route, reddit_payload, reddit_route,
)

ITEM_FIELDS = {"id", "source", "title", "url", "author", "created_utc",
               "engagement", "engagement_score", "coins", "snippet"}


def _sources(reddit_items, hn_items):
    """Build a sources map returning canned lists/None, bypassing the network entirely."""
    return {"reddit": lambda session=None: reddit_items, "hn": lambda session=None: hn_items}


def _live_sources():
    """Real source fns, fed a routed FakeSession (exercises reddit.py + hn.py too)."""
    return None  # scout uses DEFAULT_SOURCES; caller passes session=


def test_ns10_writes_central_cache_readable_back(tmp_path):
    sess = FakeSession([reddit_route(), hn_route()])
    payload = scout.scout(session=sess, now=NOW, cache_dir=tmp_path)
    entry = cache.read(news_path(tmp_path))
    assert entry["ts"] == NOW
    assert entry["payload"]["items"] == payload["items"]


def test_ns11_payload_schema_complete(tmp_path):
    p = scout.scout(session=FakeSession([reddit_route(), hn_route()]), now=NOW, cache_dir=tmp_path)
    assert p["window_days"] == 30
    assert set(p["fetched_sources"]) == {"reddit", "hn"}
    assert p["items"]
    for it in p["items"]:
        assert ITEM_FIELDS <= set(it)
        assert it["url"]                                   # P2INV-3
        assert isinstance(it["engagement_score"], float)  # filled by engagement


def test_ns12_by_coin_index_consistent(tmp_path):
    p = scout.scout(session=FakeSession([reddit_route(), hn_route()]), now=NOW, cache_dir=tmp_path)
    ids = {it["id"] for it in p["items"]}
    for coin, id_list in p["by_coin"].items():
        for i in id_list:
            assert i in ids                               # no floating ids
    btc_ids = set(p["by_coin"].get("BTC", []))
    real_btc = {it["id"] for it in p["items"] if "BTC" in it["coins"]}
    assert btc_ids == real_btc                            # exact, not over/under


def test_ns13_dedupe_keeps_highest_engagement(tmp_path):
    dup_lo = {**_one("dup", 5)}
    dup_hi = {**_one("dup", 99)}
    src = _sources([dup_lo, _one("a", 1)], [dup_hi])
    p = scout.scout(session=None, now=NOW, cache_dir=tmp_path, sources=src)
    ids = [it["id"] for it in p["items"]]
    assert ids.count("dup") == 1
    kept = next(it for it in p["items"] if it["id"] == "dup")
    assert kept["engagement"] == 99


def test_ns14_one_source_down_still_writes(tmp_path):
    src = _sources(None, [_one("h", 10)])                 # reddit down (None)
    p = scout.scout(session=None, now=NOW, cache_dir=tmp_path, sources=src)
    assert p["fetched_sources"] == ["hn"]
    assert p["items"] and not _raises(lambda: p)
    assert cache.read(news_path(tmp_path)) is not None


def test_ns15_all_down_preserves_last_good(tmp_path):
    good = scout.scout(session=FakeSession([reddit_route(), hn_route()]), now=NOW, cache_dir=tmp_path)
    before = cache.read(news_path(tmp_path))
    src = _sources(None, None)                            # everything down
    p = scout.scout(session=None, now=NOW + 60, cache_dir=tmp_path, sources=src)
    assert p is None                                      # nothing fresh written
    after = cache.read(news_path(tmp_path))
    assert after == before                                # old good cache untouched
    assert good["items"]


def test_ns16_fetched_sources_honest_empty_vs_down(tmp_path):
    src = _sources([], [_one("h", 1)])                    # reddit ran but 0 news ([]), hn ok
    p = scout.scout(session=None, now=NOW, cache_dir=tmp_path, sources=src)
    assert set(p["fetched_sources"]) == {"reddit", "hn"}  # [] still counts as success


def _one(id_, eng, coins=("BTC",)):
    return {"id": id_, "source": "x", "title": "t", "url": "https://u/" + id_,
            "author": "a", "created_utc": NOW - 86400, "engagement": eng,
            "engagement_score": 0.0, "coins": list(coins), "snippet": "s"}


def _raises(fn):
    try:
        fn(); return False
    except Exception:
        return True
