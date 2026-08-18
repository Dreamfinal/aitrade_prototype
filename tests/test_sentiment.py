"""P2 Step 2 — sentiment card SENT-* (mini-contract, Rey p2-step2).

Honest-by-construction: LLM only narrates a feeling (label + reason); it never
invents the news count or engagement (§4.4). Read goes through store only — the
sentiment path never imports news.sources and never hits the net (P2INV-1 kin).
LLM is injected (llm=) so tests never touch real Ollama (idiom = session=)."""
import ast
import urllib.request
from pathlib import Path

import config
import server
from analysis import sentiment
from output import dashboard


# --- fakes (no real Ollama, no real store) --------------------------------
def fake_read(items):
    return lambda coin, **k: list(items)


def boom_llm(*a, **k):
    raise AssertionError("LLM must NOT be called when there is no news (SENT-1)")


def llm_const(text):
    return lambda prompt, model=None: text


ITEMS = [
    {"id": "reddit:a", "title": "Bitcoin breaks out", "url": "https://r/1",
     "snippet": "big green candle", "engagement": 100},
    {"id": "hn:b", "title": "BTC ETF inflows", "url": "https://hn/2",
     "snippet": "institutions buying", "engagement": 200},
]


# --- SENT-1: empty -> no_news, honest, NO llm call ------------------------
def test_sent1_empty_no_news_skips_llm():
    card = sentiment.summarize("BTC", read=fake_read([]), llm=boom_llm, now=0)
    assert card["state"] == "no_news"
    assert card["label"] is None
    assert card["count"] == 0
    assert card["sources"] == []
    assert "ไม่ใช่คำแนะนำการลงทุน" in card["disclaimer"]


# --- SENT-2: news -> label in valid set + reason --------------------------
def test_sent2_label_valid_set():
    card = sentiment.summarize("BTC", read=fake_read(ITEMS),
                               llm=llm_const("bullish: แรงซื้อเข้า"), now=0)
    assert card["state"] == "ok"
    assert card["label"] in ("bullish", "bearish", "neutral")
    assert card["label"] == "bullish"
    assert card["reason"].strip()


def test_sent2b_each_label_parsed():
    for word, want in (("bullish ขึ้น", "bullish"),
                       ("bearish ลง", "bearish"),
                       ("neutral ทรง", "neutral")):
        card = sentiment.summarize("BTC", read=fake_read(ITEMS),
                                   llm=llm_const(word), now=0)
        assert card["label"] == want


# --- SENT-3: card carries sources [url...] from items ---------------------
def test_sent3_sources_from_items():
    card = sentiment.summarize("BTC", read=fake_read(ITEMS),
                               llm=llm_const("neutral"), now=0)
    assert card["sources"] == ["https://r/1", "https://hn/2"]


# --- SENT-13: sources dedupe + sort by engagement_score desc + cap N=5 ----
def test_sent13_sources_dedupe_sorted_capped():
    items = [
        {"id": "a", "url": "https://dup", "engagement_score": 5.0},   # dup, mid
        {"id": "b", "url": "https://top", "engagement_score": 99.0},  # highest
        {"id": "c", "url": "https://dup", "engagement_score": 1.0},   # same url as a
        {"id": "d", "url": "https://e1", "engagement_score": 50.0},
        {"id": "e", "url": "https://e2", "engagement_score": 40.0},
        {"id": "f", "url": "https://e3", "engagement_score": 30.0},
        {"id": "g", "url": "https://e4", "engagement_score": 20.0},
        {"id": "h", "url": "https://e5", "engagement_score": 10.0},   # would be 6th -> capped
    ]
    card = sentiment.summarize("BTC", read=fake_read(items),
                               llm=llm_const("neutral"), now=0)
    src = card["sources"]
    assert len(src) <= 5                                  # cap N=5
    assert len(src) == len(set(src))                      # dedupe url
    assert src[0] == "https://top"                        # sorted by engagement_score desc
    assert src == ["https://top", "https://e1", "https://e2", "https://e3", "https://e4"]


# --- SENT-4: disclaimer always present ------------------------------------
def test_sent4_disclaimer_present():
    card = sentiment.summarize("BTC", read=fake_read(ITEMS),
                               llm=llm_const("neutral"), now=0)
    assert card["disclaimer"] == config.DISCLAIMER


# --- SENT-5/6: count is OURS, LLM can't fabricate engagement (§4.4) --------
def test_sent5_count_from_items_not_llm():
    lying = llm_const("bullish — 999999 upvotes guaranteed moon")
    card = sentiment.summarize("BTC", read=fake_read(ITEMS), llm=lying, now=0)
    assert card["count"] == len(ITEMS) == 2          # not 999999


# --- SENT-7: unrecognised label -> neutral (safe default) -----------------
def test_sent7_unknown_label_defaults_neutral():
    card = sentiment.summarize("BTC", read=fake_read(ITEMS),
                               llm=llm_const("ก็ไม่รู้เหมือนกันนะ"), now=0)
    assert card["label"] == "neutral"


# --- SENT-8: empty/failed llm text -> still ok, neutral, honest reason -----
def test_sent8_blank_llm_text_safe():
    card = sentiment.summarize("BTC", read=fake_read(ITEMS),
                               llm=llm_const(""), now=0)
    assert card["label"] == "neutral"
    assert card["reason"].strip()                    # never blank


# --- SENT-9: guarantee-claims scrubbed (honest, INV-2 kin) ----------------
def test_sent9_scrub_guarantee():
    card = sentiment.summarize("BTC", read=fake_read(ITEMS),
                               llm=llm_const("bullish การันตีกำไรแน่นอน"), now=0)
    assert "การันตี" not in card["reason"]


# --- SENT-10: read seam carries coin through ------------------------------
def test_sent10_read_receives_coin():
    seen = {}
    def spy_read(coin, **k):
        seen["coin"] = coin
        return ITEMS
    sentiment.summarize("ETH", read=spy_read, llm=llm_const("neutral"), now=0)
    assert seen["coin"] == "ETH"


# --- SENT-INV: sentiment path never imports news.sources / requests -------
def test_sentinv_no_sources_no_net_import():
    src = Path(sentiment.__file__).read_text(encoding="utf-8")
    mods = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    assert not any(m.startswith("news.sources") for m in mods)
    assert "requests" not in mods                    # news-net lib stays out of analysis


# =========================================================================
# Step 3a — sentiment-cache wire (P2_GATE §7): compute@job -> cache -> render
# =========================================================================

def _module_imports(module):
    mods = set()
    for n in ast.walk(ast.parse(Path(module.__file__).read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    return mods


def _funcdef(module, name):
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    return next(n for n in ast.walk(tree)
               if isinstance(n, ast.FunctionDef) and n.name == name)


# --- SV-1: /report render path never imports/calls LLM or net -------------
def test_sv1_report_render_path_is_llm_free():
    # static: render-path modules import no net/LLM lib directly (mirror P2INV-1)
    for mod in (server, dashboard):
        mods = _module_imports(mod)
        assert "requests" not in mods
        assert "urllib" not in mods and "urllib.request" not in mods
        assert "analysis.llm" not in mods
        assert not any(m.startswith("news.sources") for m in mods)
    # behavioural: report() body calls none of the compute/LLM/fetch entrypoints
    called = {n.func.attr for n in ast.walk(_funcdef(server, "report"))
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not (called & {"summarize", "refresh", "scout"})         # cache reads only


# --- refresh -> write cache; read_cached -> read it back (roundtrip) -------
def test_refresh_writes_and_read_cached_reads(tmp_path):
    payload = sentiment.refresh(["BTC", "ETH"], read=fake_read(ITEMS),
                                llm=llm_const("bullish แรงซื้อ"), now=0, cache_dir=tmp_path)
    assert set(payload["by_coin"]) == {"BTC", "ETH"}
    assert payload["model"]                                          # records who narrated
    card = sentiment.read_cached("BTC", cache_dir=tmp_path, now=0)
    assert card["label"] == "bullish" and card["count"] == 2
    assert card["sources"] == ["https://r/1", "https://hn/2"]
    assert set(sentiment.read_cached(cache_dir=tmp_path, now=0)) == {"BTC", "ETH"}  # map form


# --- read_cached soft-fail: missing / corrupt cache -> no_news, never throws
def test_read_cached_soft_fail_missing(tmp_path):
    card = sentiment.read_cached("BTC", cache_dir=tmp_path, now=0)   # nothing written yet
    assert card["state"] == "no_news" and card["label"] is None
    assert sentiment.read_cached(cache_dir=tmp_path, now=0) == {}    # map form -> {}


def test_read_cached_soft_fail_corrupt(tmp_path):
    (tmp_path / "sentiment.json").write_text("{bad json", encoding="utf-8")
    assert sentiment.read_cached("BTC", cache_dir=tmp_path, now=0)["state"] == "no_news"


# --- stale cache -> no_news (mirror STORE-6) ------------------------------
def test_read_cached_stale_is_no_news(tmp_path):
    sentiment.refresh(["BTC"], read=fake_read(ITEMS), llm=llm_const("bullish"),
                      now=0, cache_dir=tmp_path)
    assert sentiment.read_cached("BTC", cache_dir=tmp_path, now=60, ttl_min=30)["state"] == "ok"
    stale = sentiment.read_cached("BTC", cache_dir=tmp_path, now=31 * 60, ttl_min=30)
    assert stale["state"] == "no_news"                              # >30 min = stale


# --- SENT-INV-2 (GAP-2): real net is boobytrapped; every path injects ------
def test_sentinv2_net_boobytrap(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("real network/Ollama must never be hit (SENT-INV-2)")
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    sentiment.refresh(["BTC"], read=fake_read(ITEMS), llm=llm_const("bullish"),
                      now=0, cache_dir=tmp_path)                     # injected llm, no net
    assert sentiment.read_cached("BTC", cache_dir=tmp_path, now=0)["label"] == "bullish"
    assert sentiment.summarize("BTC", read=fake_read([]), now=0)["state"] == "no_news"  # short-circuit
