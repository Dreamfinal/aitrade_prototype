"""P2.4 — news/store.py — STORE-1..STORE-10 (read-only, soft-fail [], no fetch)."""
from pathlib import Path

from output import cache
from news import store
from tests._fixtures_news import NOW

import config


def _write(tmp_path, items, by_coin=None, ts=NOW, sources=("reddit", "hn")):
    payload = {"items": items, "by_coin": by_coin or {}, "window_days": 30,
               "fetched_sources": list(sources)}
    cache.write(store.news_path(tmp_path), payload, now=ts)


def _item(id_, coins=()):
    return {"id": id_, "coins": list(coins), "url": "u", "title": "t"}


def test_store1_read_all_items(tmp_path):
    _write(tmp_path, [_item("a"), _item("b")])
    out = store.read_news(cache_dir=tmp_path, now=NOW, ttl_min=None)
    assert {it["id"] for it in out} == {"a", "b"}


def test_store2_filter_by_coin_via_index(tmp_path):
    _write(tmp_path, [_item("a", ["BTC"]), _item("b", ["ETH"])],
           by_coin={"BTC": ["a"], "ETH": ["b"]})
    out = store.read_news("BTC", cache_dir=tmp_path, now=NOW, ttl_min=None)
    assert [it["id"] for it in out] == ["a"]


def test_store3_unknown_coin_returns_empty(tmp_path):
    _write(tmp_path, [_item("a", ["BTC"])], by_coin={"BTC": ["a"]})
    assert store.read_news("DOGE", cache_dir=tmp_path, now=NOW, ttl_min=None) == []


def test_store4_missing_cache_soft_fail(tmp_path):
    assert store.read_news(cache_dir=tmp_path, now=NOW) == []


def test_store5_corrupt_cache_soft_fail(tmp_path):
    store.news_path(tmp_path).write_text("{bad json", encoding="utf-8")
    assert store.read_news(cache_dir=tmp_path, now=NOW) == []


def test_store6_stale_returns_empty(tmp_path):
    _write(tmp_path, [_item("a")], ts=NOW)
    late = NOW + (config.CACHE_TTL_MIN + 1) * 60
    assert store.read_news(cache_dir=tmp_path, now=late) == []          # past TTL
    assert store.read_news(cache_dir=tmp_path, now=NOW, ttl_min=None)   # fresh enough


def test_store7_read_does_not_import_sources():
    import ast
    tree = ast.parse(Path(store.__file__).read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    assert not any(m.startswith("news.sources") for m in mods)
    assert "requests" not in mods                           # no net in the read path


def test_store8_meta_returns_shape_even_when_stale(tmp_path):
    _write(tmp_path, [_item("a")], ts=NOW)
    m = store.meta(tmp_path)
    assert set(m) == {"ts", "age_min", "fetched_sources", "window_days"}
    assert m["fetched_sources"] == ["reddit", "hn"] and m["window_days"] == 30
    assert store.meta(tmp_path / "nope") == {}


def test_store9_news_path_default_vs_dir(tmp_path):
    assert store.news_path() == config.NEWS_CACHE
    assert store.news_path(tmp_path) == tmp_path / "news.json"


def test_store10_floating_index_id_skipped(tmp_path):
    _write(tmp_path, [_item("a", ["BTC"])], by_coin={"BTC": ["a", "ghost"]})
    out = store.read_news("BTC", cache_dir=tmp_path, now=NOW, ttl_min=None)
    assert [it["id"] for it in out] == ["a"]                            # ghost skipped, no KeyError
