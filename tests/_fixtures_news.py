"""News fixtures + fake HTTP — no real net (P2INV-6). Mirrors test_data_provider_bitkub style."""
from data_provider.base import TokenBucket

NOW = 1_700_000_000.0
DAY = 86400.0


def fast_bucket():
    """No-throttle bucket for tests that don't exercise rate limiting."""
    return TokenBucket(rate=1e9, capacity=1e9)


def reddit_payload():
    def post(i, ups, author, off_days, title, url="https://reddit.com/x", self_=""):
        return {"data": {"id": f"r{i}", "title": title, "url": url, "author": author,
                         "created_utc": NOW - off_days * DAY, "ups": ups, "selftext": self_}}
    return {"data": {"children": [
        post(1, 100, "alice", 1, "Bitcoin hits new high", "https://reddit.com/1"),
        post(2, 50, "bob", 2, "Ethereum upgrade is live", "https://reddit.com/2"),
        post(3, 10, "carol", 40, "Old Solana news", "https://reddit.com/3"),  # >30d window
        post(4, 5, "dave", 1, "Post with no url", url=""),                     # NS-3: skip
        post(5, 80, "alice", 1, "Cardano ADA staking update", "https://reddit.com/5"),
        post(6, 7, "erin", 1, "Canada tightens regulation", "https://reddit.com/6"),  # ADA false-pos
    ]}}


def hn_payload():
    def hit(oid, points, author, off_days, title, url="https://example.com/x", text=""):
        return {"objectID": str(oid), "title": title, "url": url, "author": author,
                "created_at_i": int(NOW - off_days * DAY), "points": points, "story_text": text}
    return {"hits": [
        hit(101, 200, "h_alice", 1, "Bitcoin ETF approved by regulator"),
        hit(102, 30, "h_bob", 3, "Solana network outage report", url=None),  # url null -> permalink
    ]}


def rss_payload():
    """RSS 2.0 XML string. Items tag ADA/DOGE/BNB (the gap HN misses) + a word-boundary
    trap (Canada/Nevada must NOT match ADA) + a link-less item that must be dropped (NS-3)."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>CoinDesk</title>
    <item>
      <title>Cardano ADA staking rewards climb</title>
      <link>https://coindesk.com/ada</link>
      <guid>https://coindesk.com/ada</guid>
      <description>ADA holders see yields rise this quarter.</description>
      <pubDate>Sat, 21 Jun 2026 10:00:00 +0000</pubDate>
      <dc:creator>Alice</dc:creator>
    </item>
    <item>
      <title>Dogecoin rallies on fresh meme hype</title>
      <link>https://coindesk.com/doge</link>
      <guid>guid-doge-1</guid>
      <description>DOGE jumps 20% overnight.</description>
      <pubDate>Sat, 21 Jun 2026 11:00:00 +0000</pubDate>
    </item>
    <item>
      <title>BNB chain ships major upgrade</title>
      <link>https://coindesk.com/bnb</link>
      <description>BNB network throughput improves.</description>
      <pubDate>Sat, 21 Jun 2026 12:00:00 +0000</pubDate>
    </item>
    <item>
      <title>Canada tightens crypto rules</title>
      <link>https://coindesk.com/canada</link>
      <description>Nevada regulators also weigh a ban.</description>
      <pubDate>Sat, 21 Jun 2026 13:00:00 +0000</pubDate>
    </item>
    <item>
      <title>Headline with no link or guid</title>
      <description>should be dropped, no url</description>
    </item>
  </channel>
</rss>"""


def gnews_payload():
    """Google News RSS search result (RSS 2.0 <item>) — one per gap coin (ADA/DOGE/BNB),
    a word-boundary trap (Canada/Nevada must NOT tag ADA) + a link-less item dropped (NS-3)."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>crypto - Google News</title>
    <item>
      <title>Cardano ADA staking rewards climb - CoinDesk</title>
      <link>https://news.google.com/rss/articles/ada1</link>
      <guid isPermaLink="false">gnews-ada-1</guid>
      <description>ADA holders see yields rise this quarter.</description>
      <pubDate>Sat, 21 Jun 2026 10:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Dogecoin rallies on fresh meme hype - Decrypt</title>
      <link>https://news.google.com/rss/articles/doge1</link>
      <guid isPermaLink="false">gnews-doge-1</guid>
      <description>DOGE jumps 20% overnight.</description>
      <pubDate>Sat, 21 Jun 2026 11:00:00 GMT</pubDate>
    </item>
    <item>
      <title>BNB Binance Coin chain ships major upgrade - Cointelegraph</title>
      <link>https://news.google.com/rss/articles/bnb1</link>
      <guid isPermaLink="false">gnews-bnb-1</guid>
      <description>BNB network throughput improves.</description>
      <pubDate>Sat, 21 Jun 2026 12:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Canada tightens crypto rules - Reuters</title>
      <link>https://news.google.com/rss/articles/canada1</link>
      <guid isPermaLink="false">gnews-canada-1</guid>
      <description>Nevada regulators also weigh a ban.</description>
      <pubDate>Sat, 21 Jun 2026 13:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Headline with no link or guid</title>
      <description>should be dropped, no url</description>
    </item>
  </channel>
</rss>"""


class FakeResp:
    def __init__(self, status, payload=None, text=None):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.text = text or ""
        self.content = (text or "").encode("utf-8")

    def json(self):
        return self._payload


class FakeSession:
    """Routes a GET by url-substring -> FakeResp, so one session serves reddit + hn."""
    def __init__(self, routes):
        self.routes = routes        # list[(substr, FakeResp)]
        self.calls = 0
        self.params = []            # records each GET's params (regression-lock for HN OR-bug)
        self.urls = []              # records each GET's url (gnews puts query in url, not params)

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls += 1
        self.params.append(params or {})
        self.urls.append(url)
        for sub, resp in self.routes:
            if sub in url:
                return resp
        return FakeResp(404)


class BoomSession:
    """Any network use blows up — proves a path actually injected its session."""
    def get(self, *a, **k):
        raise AssertionError("real network was hit — test must inject a session/fixture")


def reddit_route(payload=None, status=200):
    return ("reddit.com", FakeResp(status, payload if payload is not None else reddit_payload()))


def hn_route(payload=None, status=200):
    return ("algolia", FakeResp(status, payload if payload is not None else hn_payload()))


def rss_route(payload=None, status=200):
    """Routes the coindesk feed (1st in FEEDS); the other two feeds stay unrouted ->
    404 -> skipped, which doubles as the 'some feeds down' degrade case."""
    return ("coindesk", FakeResp(status, text=payload if payload is not None else rss_payload()))


def gnews_route(payload=None, status=200):
    """All coin queries hit news.google.com; one route serves them, so the same items
    arrive on every query -> also exercises cross-query dedupe."""
    return ("news.google.com", FakeResp(status, text=payload if payload is not None else gnews_payload()))
