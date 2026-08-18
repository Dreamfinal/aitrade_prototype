"""P2 Step 2 — sentiment card wired into the dashboard (SENT-DB-*).
Sentiment is optional: omitting it must not change the existing report grid."""
import time

from config import DISCLAIMER
from output.dashboard import render_dashboard


def _ok_card(now):
    return {"coin": "BTC", "state": "ok", "label": "bullish",
            "reason": "แรงซื้อเข้าต่อเนื่อง", "sources": ["https://r/1", "https://hn/2"],
            "count": 2, "disclaimer": DISCLAIMER, "ts": now}


def _no_news_card(now):
    return {"coin": "BTC", "state": "no_news", "label": None, "reason": "ยังไม่มีข่าว",
            "sources": [], "count": 0, "disclaimer": DISCLAIMER, "ts": now}


def test_sentdb1_label_and_count_render():
    now = time.time()
    html = render_dashboard({"BTC": None}, now=now, sentiment={"BTC": _ok_card(now)})
    assert "bullish" in html
    assert "2" in html                       # count shown


def test_sentdb2_sources_rendered_as_links():
    now = time.time()
    html = render_dashboard({"BTC": None}, now=now, sentiment={"BTC": _ok_card(now)})
    assert 'href="https://r/1"' in html and 'href="https://hn/2"' in html


def test_sentdb3_no_news_state_honest():
    now = time.time()
    html = render_dashboard({"BTC": None}, now=now, sentiment={"BTC": _no_news_card(now)})
    assert "ยังไม่มีข่าว" in html


def test_sentdb4_optional_sentiment_unchanged_grid():
    now = time.time()
    base = render_dashboard({"BTC": None}, now=now)
    same = render_dashboard({"BTC": None}, now=now, sentiment=None)
    assert base == same                      # no sentiment -> byte-identical to before
