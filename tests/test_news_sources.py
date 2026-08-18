"""P2.1 — news/sources/{reddit,hn}.py — NS-1..NS-9 (inject session, no real net)."""
from data_provider.base import TokenBucket
from news.sources import reddit, hn, rss, gnews
from tests._fixtures_news import (
    BoomSession, FakeResp, FakeSession, fast_bucket, gnews_payload, gnews_route,
    hn_payload, hn_route, reddit_payload, reddit_route, rss_payload, rss_route,
)

ITEM_FIELDS = {"id", "source", "title", "url", "author", "created_utc",
               "engagement", "engagement_score", "coins", "snippet"}


def _reddit(payload=None, status=200):
    return reddit.fetch(session=FakeSession([reddit_route(payload, status)]), bucket=fast_bucket())


def _hn(payload=None, status=200):
    return hn.fetch(session=FakeSession([hn_route(payload, status)]), bucket=fast_bucket())


def _rss(payload=None, status=200):
    return rss.fetch(session=FakeSession([rss_route(payload, status)]), bucket=fast_bucket())


def _gnews(payload=None, status=200):
    return gnews.fetch(session=FakeSession([gnews_route(payload, status)]), bucket=fast_bucket())


def test_ns1_reddit_normal_returns_items_with_full_schema():
    items = _reddit()
    assert isinstance(items, list) and items
    for it in items:
        assert ITEM_FIELDS <= set(it)
        assert it["source"] == "reddit"
        assert isinstance(it["engagement"], int)
        assert isinstance(it["coins"], list)
        assert isinstance(it["snippet"], str)


def test_ns2_id_is_stable_prefixed():
    assert all(it["id"].startswith("reddit:") for it in _reddit())
    assert all(it["id"].startswith("hn:") for it in _hn())


def test_ns3_every_item_has_nonempty_url_and_urlless_dropped():
    items = _reddit()
    assert all(it["url"] for it in items)
    assert all("Post with no url" not in it["title"] for it in items)  # r4 skipped


def test_ns4_hn_field_mapping():
    items = _hn()
    btc = next(it for it in items if it["id"] == "hn:101")
    assert btc["engagement"] == 200                      # points
    assert btc["created_utc"] > 0                          # from created_at_i
    null_url = next(it for it in items if it["id"] == "hn:102")
    assert null_url["url"].startswith("https://news.ycombinator.com/item?id=102")  # permalink fallback


def test_ns5_import_does_not_hit_net_and_uses_injected_session():
    # a BoomSession routed nowhere would raise; here we prove fetch only uses the session given
    items = reddit.fetch(session=FakeSession([reddit_route()]), bucket=fast_bucket())
    assert items is not None
    # if fetch ignored our session and used real requests, BoomSession proves the contract:
    assert reddit.fetch(session=BoomSession(), bucket=fast_bucket()) is None  # error -> None (NS-6)


def test_ns6_failure_returns_none_not_empty():
    assert _reddit(status=500) is None                    # non-200
    assert _reddit(payload={"garbage": 1}) is None        # parse blows up
    assert reddit.fetch(session=BoomSession(), bucket=fast_bucket()) is None  # connection error
    assert _reddit(payload={"data": {"children": []}}) == []  # success-but-empty != failure


def test_ns7_throttle_uses_injected_bucket_and_is_separate_per_source():
    slept = []
    bucket = TokenBucket(rate=1e-6, capacity=1, sleep=slept.append)
    sess = FakeSession([reddit_route()])
    reddit.fetch(session=sess, bucket=bucket)             # 1st take: ok
    reddit.fetch(session=sess, bucket=bucket)             # 2nd take: must throttle
    assert slept                                          # was held back
    assert reddit._BUCKET is not hn._BUCKET               # separate ceilings per source


def test_ns8_coins_word_boundary_no_false_positive():
    items = _reddit()
    by_id = {it["id"]: it for it in items}
    assert "BTC" in by_id["reddit:r1"]["coins"]           # "Bitcoin"
    assert "ETH" in by_id["reddit:r2"]["coins"]           # "Ethereum"
    assert "ADA" in by_id["reddit:r5"]["coins"]           # "Cardano ADA"
    assert by_id["reddit:r6"]["coins"] == []              # "Canada" must NOT match ADA


def test_ns10_hn_queries_per_term_never_boolean_or():
    """Regression lock for the Algolia OR-bug: HN fetches one bare term per query,
    never a ' OR ' string, and merges hits across terms into unique ids."""
    sess = FakeSession([hn_route()])
    items = hn.fetch(session=sess, bucket=fast_bucket())
    sent = [p.get("query") for p in sess.params]
    assert sent, "no query was recorded"
    assert len(sent) == len(hn.TERMS)                     # one request per configured term
    assert set(sent) == set(hn.TERMS)                     # each a bare single term
    assert all(" OR " not in (q or "") for q in sent)     # never the boolean-OR bug again
    ids = [it["id"] for it in items]
    assert ids and len(ids) == len(set(ids))              # multi-term hits deduped, fresh > 0


def test_ns12_hn_terms_cover_extended_coins():
    """TERMS must query each extended coin's keywords so XRP/ADA/BNB/AVAX aren't
    no_news at the source (Algolia only returns what we ask for). DOGE coverage on
    HN is ~0 in practice -> accepted no_news, not asserted here."""
    sess = FakeSession([hn_route()])
    hn.fetch(session=sess, bucket=fast_bucket())
    sent = {p.get("query") for p in sess.params}
    for term in ("xrp", "ripple", "cardano", "bnb", "binance", "avalanche", "avax"):
        assert term in sent, f"HN never queried {term!r}"
    assert all(" OR " not in (q or "") for q in sent)     # NS-10 invariant still holds


def test_ns13_tag_coins_maps_extended_aliases():
    """Lock COIN_ALIASES so extended-coin keywords keep tagging the right symbol.
    Note: BNB matches 'Binance Coin'/'Binancecoin', not the bare exchange word."""
    from config import tag_coins
    wl = ["XRP", "ADA", "AVAX", "BNB"]
    assert tag_coins("Ripple ledger upgrade ships", wl) == ["XRP"]
    assert tag_coins("Cardano staking rewards rise", wl) == ["ADA"]
    assert tag_coins("Avalanche subnet goes live", wl) == ["AVAX"]
    assert tag_coins("Binance Coin quarterly burn", wl) == ["BNB"]


def test_ns11_reddit_disabled_returns_none_without_net(monkeypatch):
    """option (b) honest-degrade: flag off + no injected session -> down, never hits net."""
    monkeypatch.setattr(reddit, "requests", BoomSession())  # any real net use would raise
    assert reddit.REDDIT_ENABLED is False
    assert reddit.fetch() is None


def test_ns9_snippet_is_capped_str_without_raw_html():
    long_html = "<p>spam</p>" + "x" * 1000
    payload = {"data": {"children": [{"data": {
        "id": "rh", "title": "Bitcoin", "url": "https://reddit.com/h",
        "author": "z", "created_utc": 1.0, "ups": 1, "selftext": long_html}}]}}
    it = _reddit(payload=payload)[0]
    assert isinstance(it["snippet"], str)
    assert len(it["snippet"]) <= 280
    assert "<" not in it["snippet"] and ">" not in it["snippet"]


# --- RSS tier1 (NS-17..23): closes ADA/DOGE/BNB, stdlib parse, degrade-aware ---

def test_ns17_rss_full_schema_id_prefix_and_url():
    items = _rss()
    assert isinstance(items, list) and items
    for it in items:
        assert ITEM_FIELDS <= set(it)
        assert it["source"] == "rss"
        assert it["id"].startswith("rss:")
        assert it["url"]                                   # NS-3 every item has a url
        assert it["engagement"] == 0                       # RSS has no upvotes
    titles = [it["title"] for it in items]
    assert all("no link" not in t for t in titles)         # link-less item dropped (NS-3)
    doge = next(it for it in items if "Dogecoin" in it["title"])
    assert doge["id"] == "rss:guid-doge-1"                 # guid preferred over link for id
    assert doge["url"] == "https://coindesk.com/doge"      # url stays the <link>


def test_ns18_rss_closes_ada_doge_bnb_gap():
    items = _rss()
    tagged = {c for it in items for c in it["coins"]}
    assert {"ADA", "DOGE", "BNB"} <= tagged                # the heart: coins HN can't reach
    canada = next(it for it in items if "Canada" in it["title"])
    assert canada["coins"] == []                           # word-boundary: Canada/Nevada != ADA


def test_ns19_pubdate_becomes_created_utc():
    items = _rss()
    assert all(it["created_utc"] > 0 for it in items)      # RFC822 pubDate parsed for every item
    ada = next(it for it in items if "Cardano" in it["title"])
    assert ada["author"] == "Alice"                        # <dc:creator>
    assert next(it for it in items if "BNB" in it["title"])["author"] is None  # missing -> None


def test_ns20_all_feeds_non200_returns_none():
    assert rss.fetch(session=FakeSession([rss_route(status=500)]), bucket=fast_bucket()) is None


def test_ns21_malformed_xml_returns_none():
    assert rss.fetch(session=FakeSession([rss_route(payload="<rss><broken")]),
                     bucket=fast_bucket()) is None         # parse blows up on the only live feed


def test_ns22_boom_session_proves_injection_no_real_net():
    assert rss.fetch(session=BoomSession(), bucket=fast_bucket()) is None  # P2INV-6


def test_ns23_degrade_some_down_list_all_down_none():
    assert isinstance(_rss(), list) and _rss()             # coindesk ok, other 2 feeds 404 -> still a list
    assert rss.fetch(session=FakeSession([]), bucket=fast_bucket()) is None  # every feed down -> None


# --- Google News RSS per-coin (NS-24..30): closes ADA/DOGE/BNB the tier1 feeds miss ---

def test_ns24_gnews_full_schema_id_prefix_url_and_dedupe():
    items = _gnews()
    assert isinstance(items, list) and items
    for it in items:
        assert ITEM_FIELDS <= set(it)
        assert it["source"] == "gnews"                     # re-stamped off the rss parser
        assert it["id"].startswith("gnews:")
        assert it["url"]                                    # NS-3 every item has a url
        assert it["engagement"] == 0                        # RSS has no upvotes
    titles = [it["title"] for it in items]
    assert all("no link" not in t for t in titles)          # link-less item dropped (NS-3)
    ids = [it["id"] for it in items]
    assert len(ids) == len(set(ids))                        # deduped across the 8 coin queries


def test_ns25_gnews_closes_ada_doge_bnb_gap_word_boundary_safe():
    items = _gnews()
    tagged = {c for it in items for c in it["coins"]}
    assert {"ADA", "DOGE", "BNB"} <= tagged                 # the heart: coins HN/tier1 can't reach
    canada = next(it for it in items if "Canada" in it["title"])
    assert canada["coins"] == []                            # word-boundary: Canada/Nevada != ADA


def test_ns26_gnews_pubdate_becomes_created_utc():
    assert all(it["created_utc"] > 0 for it in _gnews())     # RFC822 pubDate parsed for every item


def test_ns27_gnews_all_queries_non200_returns_none():
    assert gnews.fetch(session=FakeSession([gnews_route(status=500)]), bucket=fast_bucket()) is None


def test_ns28_gnews_malformed_xml_returns_none():
    assert gnews.fetch(session=FakeSession([gnews_route(payload="<rss><broken")]),
                       bucket=fast_bucket()) is None        # every query parse blows up -> None


def test_ns29_gnews_boom_session_proves_injection_no_real_net():
    assert gnews.fetch(session=BoomSession(), bucket=fast_bucket()) is None  # P2INV-6


def test_ns30_gnews_targets_each_coin_with_urlencoded_query():
    """Lock the per-coin targeting: one search per coin (never one broad query) and the
    gap coins' queries are actually issued, url-encoded (space -> %20)."""
    sess = FakeSession([gnews_route()])
    gnews.fetch(session=sess, bucket=fast_bucket())
    assert sess.calls == len(gnews.QUERIES)                 # one targeted search per coin
    joined = " ".join(sess.urls)
    assert "Cardano%20ADA" in joined                        # ADA gap queried, space url-encoded
    assert "Dogecoin%20DOGE" in joined                      # DOGE gap
    assert "BNB%20Binance%20Coin" in joined                 # BNB gap
    assert all("news.google.com/rss/search" in u for u in sess.urls)
