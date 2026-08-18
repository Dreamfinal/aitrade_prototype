"""P5.1 ก้อน — in-page notification feed (persist + cap + soft-fail) + run_daily wiring.
SIG-FEED-* / SIG-RUN-FEED-* / SIG-SV-1 (feed module purity).

Red until `signals/feed.py` (append_feed/read_feed) exists and run_daily grows the
`append_feed` seam. Net-free, LLM-free: the feed persists through output.cache into a
tmp path; run_daily uses the same fully-stubbed seam harness as test_signals_run
(every collaborator injected, no net/LLM touched). The top-level `from signals.feed
import ...` is the intended collection-time red (mirrors test_signals_run / _rules).
"""
import ast
import json
from pathlib import Path

import config
from config import CACHE_DIR
from signals.feed import FEED_PATH, append_feed, read_feed
from signals.run import run_daily
from tests._fixtures_signals import ALL_ON, signal, state


# ── persist + cap (newest-first, ts-stamped) ─────────────────────────────────
def test_feed_path_defaults_under_cache_dir():
    assert FEED_PATH == CACHE_DIR / "signal_feed.json"


def test_feed_append_then_read_roundtrip(tmp_path):
    p = tmp_path / "f.json"
    append_feed([signal(coin="BTC"), signal(coin="ETH")], now=1000, path=p)
    out = read_feed(path=p)
    assert {s["coin"] for s in out} == {"BTC", "ETH"}
    assert all(s["ts"] == 1000 for s in out)            # each item stamped with `now`


def test_feed_preserves_original_signal_fields(tmp_path):
    p = tmp_path / "f.json"
    feed = append_feed([signal(coin="BTC")], now=1000, path=p)
    s = feed[0]
    assert s["message_th"] and s["type"] == "price_level" and "disclaimer" in s


def test_feed_newest_first(tmp_path):
    p = tmp_path / "f.json"
    append_feed([signal(coin="OLD")], now=1000, path=p)
    feed = append_feed([signal(coin="NEW")], now=2000, path=p)
    assert feed[0]["coin"] == "NEW"                     # new prepended to the front
    assert feed[-1]["coin"] == "OLD"
    assert read_feed(path=p)[0]["coin"] == "NEW"        # persisted in the same order


def test_feed_caps_at_50_newest(tmp_path):
    p = tmp_path / "f.json"
    feed = []
    for i in range(60):
        feed = append_feed([signal(coin=f"C{i}")], now=i, path=p)
    assert len(feed) == 50
    assert feed[0]["coin"] == "C59"                     # newest kept at the head
    assert all(s["coin"] != "C0" for s in feed)         # the 10 oldest dropped
    assert len(read_feed(path=p)) == 50                 # cap survives persist/read


def test_feed_default_now_is_time(tmp_path):
    p = tmp_path / "f.json"
    feed = append_feed([signal(coin="BTC")], path=p)    # now omitted -> time.time()
    assert isinstance(feed[0]["ts"], (int, float))


def test_feed_append_empty_keeps_existing(tmp_path):
    p = tmp_path / "f.json"
    append_feed([signal(coin="BTC")], now=1, path=p)
    feed = append_feed([], now=2, path=p)               # quiet round -> no new rows
    assert [s["coin"] for s in feed] == ["BTC"]


def test_feed_persists_via_cache_envelope(tmp_path):
    p = tmp_path / "f.json"
    append_feed([signal(coin="BTC")], now=1000, path=p)
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert isinstance(raw.get("payload"), list)         # cache.write {ts, payload} envelope


# ── soft-fail read (mirrors sentiment.read_cached / cache.read) ──────────────
def test_feed_read_missing_returns_empty(tmp_path):
    assert read_feed(path=tmp_path / "nope.json") == []


def test_feed_read_corrupt_returns_empty(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{bad json", encoding="utf-8")
    assert read_feed(path=p) == []                      # soft-fail, never throws


# ── run_daily wires fired signals into the feed (seam stub, net/LLM-free) ────
def _seams(signals_for=lambda coin: [signal(coin=coin)]):
    """Fully-stubbed collaborators + a capture of every append_feed call."""
    fed = []

    def append_feed_stub(fired, **kw):
        fed.append(list(fired))
        return list(fired)

    seams = dict(
        ingest=lambda: None,
        analyze_all=lambda: None,
        deepdive=lambda: None,
        load_current=lambda coin: state(price=110_000),
        read_state=lambda coin: None,
        write_state=lambda coin, current: None,
        evaluate=lambda coin, current, prev, config: signals_for(coin),
        push=lambda sig: None,
        append_feed=append_feed_stub,
        config=ALL_ON,
    )
    return fed, seams


def test_run_daily_feeds_fired_into_append_feed():
    fed, seams = _seams()
    out = run_daily(["BTC", "ETH"], **seams)
    assert fed, "append_feed was never called"
    assert {s["coin"] for s in fed[-1]} == {"BTC", "ETH"}   # both fired signals fed
    assert fed[-1] == out                                   # what's fed == what's returned


def test_run_daily_append_feed_called_once_after_loop():
    fed, seams = _seams()                                   # one batch call, post-loop
    run_daily(["BTC", "ETH"], **seams)
    assert len(fed) == 1


def test_run_daily_feeds_empty_when_nothing_fired():
    fed, seams = _seams(signals_for=lambda coin: [])
    run_daily(["BTC"], **seams)
    assert fed == [[]]                                      # still called once, empty batch


# ── SV-1 extension: feed module proven LLM-free + net-free by AST ────────────
FORBIDDEN_IMPORTS = ("requests", "urllib", "http.client", "socket", "analysis.llm")


def _imports(pyfile):
    tree = ast.parse(pyfile.read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    return mods


def test_sv1_feed_module_never_imports_net_or_llm():
    f = Path(config.__file__).parent / "signals" / "feed.py"
    bad = [m for m in _imports(f) for p in FORBIDDEN_IMPORTS
           if m == p or m.startswith(p + ".")]
    assert not bad, f"feed.py imports {bad} — feed must stay pure (SV-1)"
