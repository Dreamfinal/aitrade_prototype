"""§7 cache — CA-1..CA-5."""
from output import cache


def test_ca1_write_then_read_roundtrip(tmp_path):
    p = tmp_path / "c.json"
    cache.write(p, {"coin": "BTC", "entry": 100_000}, now=1000)
    entry = cache.read(p)
    assert entry["payload"] == {"coin": "BTC", "entry": 100_000}
    assert entry["ts"] == 1000


def test_ca2_age_minutes(tmp_path):
    p = tmp_path / "c.json"
    cache.write(p, {"x": 1}, now=1000)
    assert cache.age_minutes(cache.read(p), now=1000 + 300) == 5.0


def test_ca3_stale_flag(tmp_path):
    p = tmp_path / "c.json"
    cache.write(p, {"x": 1}, now=1000)
    e = cache.read(p)
    assert cache.is_stale(e, ttl_min=2, now=1000 + 300)
    assert not cache.is_stale(e, ttl_min=10, now=1000 + 300)


def test_ca4_corrupt_returns_none(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{not valid json")
    assert cache.read(p) is None
    assert cache.read(tmp_path / "missing.json") is None


def test_ca5_read_is_pure(tmp_path, monkeypatch):
    # read must not import/trigger network or llm — prove by banning urlopen
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("network!")))
    p = tmp_path / "c.json"
    cache.write(p, {"x": 1}, now=1000)
    assert cache.read(p)["payload"] == {"x": 1}


def test_ca6_autouse_fixture_redirects_feed_writes(tmp_path):
    # Guard: append_feed binds path as a keyword default at IMPORT, so the autouse fixture
    # must redirect that live default — not just feed.FEED_PATH — or run.py's append_feed(fired)
    # writes the real output/_cache/signal_feed.json. Silent hole before (no test asserted it).
    # Exercise the *default* path (no path= kwarg) and prove the write lands under tmp.
    import signals.feed as feed
    feed.append_feed([{"coin": "GUARD"}], now=1)            # no path= -> uses the patched default
    assert (tmp_path / "signal_feed.json").exists()         # wrote to tmp, not the real dir
    assert feed.read_feed()[0]["coin"] == "GUARD"           # default read sees the tmp write
