"""Shared fixtures. Golden fixture (TEST_PLAN §1) lives here as the single source."""
import pytest


@pytest.fixture(autouse=True)
def _isolate_real_cache(tmp_path, monkeypatch):
    """Safety net: no test may write the real output/_cache. The analyze job persists via
    server.CACHE_DIR/_cache_path; point them at tmp so a stubbed analyzer can never clobber
    real coin data. Regression: 4 server tests leaked stub entry:1/target:2 into the live
    cache, blanking the dashboard on every pytest run. A test asserting cache content uses
    its own tmp (overrides this); this just guarantees the *real* dir is never touched.

    Each cache path is bound at *import* time off config.CACHE_DIR — a separate binding
    per module, so patch every write surface. server is the analyze job; signals.feed
    leaks signal_feed.json: run.py:run_daily calls append_feed(fired) (no path=, and it
    writes even when fired is empty) on every smoke test.

    The signal_feed leak survives naive patching by TWO import-time bindings:
      1. append_feed(*, path=FEED_PATH) captures the real path as a keyword default
         (__kwdefaults__) — rebinding feed.FEED_PATH the attribute misses it.
      2. run_daily(*, append_feed=feed.append_feed) captured the same function object —
         so patching feed.append_feed the attribute misses it too.
    The one redirect that actually reaches the write is the live keyword default below.
    feed.py / run.py are owner-locked (can't fix at source: read FEED_PATH at call time).

    ponytail: config.CACHE_DIR deliberately NOT patched — its lone call-time reader
    (run.py:_default_load_current) only reads (can't dirty the real dir), and patching it
    breaks cross-binding invariant tests (SIGNAL_STATE↔CACHE_DIR, news_path↔NEWS_CACHE).
    Add per-constant patches only if a real *writer* off config.CACHE_DIR appears."""
    try:
        import server
        monkeypatch.setattr(server, "CACHE_DIR", tmp_path, raising=False)
        monkeypatch.setattr(server, "_cache_path", lambda c: tmp_path / f"{c}.json", raising=False)
    except Exception:
        pass
    try:
        import signals.feed as feed
        feed_tmp = tmp_path / "signal_feed.json"
        monkeypatch.setattr(feed, "FEED_PATH", feed_tmp, raising=False)
        # the write surface: redirect the captured keyword default append_feed actually uses
        for fn in (feed.append_feed, feed.read_feed):
            if fn.__kwdefaults__ and "path" in fn.__kwdefaults__:
                monkeypatch.setitem(fn.__kwdefaults__, "path", feed_tmp)
    except Exception:
        pass

# TEST_PLAN §1 — the one place these numbers are defined
GOLDEN = {
    "entry": 100_000,
    "atr": 2_000,
    "k": 2.0,
    "r": 2.0,
    "expected_sl": 96_000,
    "expected_target": 109_503.76,   # 108,000 raw + round-trip fee budgeted into the sell target
    "expected_rr": 2.0,              # net RR after fee (2:1 by construction)
}


@pytest.fixture
def golden():
    return dict(GOLDEN)


@pytest.fixture
def golden_indicators():
    """What indicators_fn would return for the golden fixture (stub the data layer)."""
    def _fn(df):
        return {"price": GOLDEN["entry"], "atr": GOLDEN["atr"],
                "rsi": 65.0, "volume_ok": True, "bars": 250}
    return _fn


@pytest.fixture
def fake_fetcher():
    """Pretend a coin always has data (the value is opaque; indicators_fn is stubbed)."""
    return lambda coin: [1, 2, 3]


@pytest.fixture
def liar_llm():
    """LLM stub that tries to smuggle fake numbers in — must never reach the result."""
    return lambda structured, model, endpoint: "ซื้อเลย! เป้า 999,999 การันตีกำไร"
