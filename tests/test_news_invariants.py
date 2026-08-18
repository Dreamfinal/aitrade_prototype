"""P2.5 — Phase-2 invariants — P2INV-1..P2INV-8 (iron rules, every build)."""
import ast
from pathlib import Path

import config
from output import cache
from news import scout, store
from news.sources import reddit, hn
from tests._fixtures_news import (
    BoomSession, FakeSession, NOW, fast_bucket, hn_route, reddit_route,
)

ANALYSIS_DIR = Path(config.__file__).parent / "analysis"


def _imports(pyfile):
    tree = ast.parse(pyfile.read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    return mods


def test_p2inv1_analysis_never_imports_news_sources():
    for f in ANALYSIS_DIR.glob("*.py"):
        mods = _imports(f)
        assert not any(m.startswith("news.sources") for m in mods), f


def test_p2inv2_free_first_no_paid_endpoint():
    for mod in (reddit, hn):
        for url in (getattr(mod, "BASE", ""),):
            assert url and not config.is_paid_endpoint(url)


def test_p2inv3_url_on_every_item(tmp_path):
    p = scout.scout(session=FakeSession([reddit_route(), hn_route()]), now=NOW, cache_dir=tmp_path)
    assert p["items"] and all(it["url"] for it in p["items"])


def test_p2inv4_degrade_never_throws(tmp_path):
    down = {"reddit": lambda session=None: None, "hn": lambda session=None: None}
    assert scout.scout(session=None, now=NOW, cache_dir=tmp_path, sources=down) is None  # no throw


def test_p2inv5_read_soft_fail_all_states(tmp_path):
    assert store.read_news(cache_dir=tmp_path, now=NOW) == []           # missing
    store.news_path(tmp_path).write_text("{bad", encoding="utf-8")
    assert store.read_news(cache_dir=tmp_path, now=NOW) == []           # corrupt


def test_p2inv6_no_real_net_paths_inject():
    assert reddit.fetch(session=BoomSession(), bucket=fast_bucket()) is None
    assert hn.fetch(session=BoomSession(), bucket=fast_bucket()) is None


def test_p2inv7_dedupe_no_duplicate_ids(tmp_path):
    p = scout.scout(session=FakeSession([reddit_route(), hn_route()]), now=NOW, cache_dir=tmp_path)
    ids = [it["id"] for it in p["items"]]
    assert len(ids) == len(set(ids))


def test_p2inv8_fetched_sources_only_on_success(tmp_path):
    src = {"reddit": lambda session=None: None,          # down
           "hn": lambda session=None: []}               # success, empty
    p = scout.scout(session=None, now=NOW, cache_dir=tmp_path, sources=src)
    assert p["fetched_sources"] == ["hn"]               # down source excluded
