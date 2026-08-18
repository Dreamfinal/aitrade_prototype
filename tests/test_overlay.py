"""P7.1 §10 — GET /overlay/{coin}: lazy analysis overlay for the chart, and the
vendored charting lib route.

/overlay reads the cached analyze payload (LLM-free, SV-1) and runs the tested
chart_overlay assembler — top-3/drop-null logic stays in Python. Unknown coin -> 404
(mirrors /ohlcv); no cache -> honest-empty overlay, never 500.
"""
import pytest
from fastapi.testclient import TestClient

import server
from config import WATCHLIST
from output import cache


@pytest.fixture
def client():
    server.JOBS.clear()
    return TestClient(server.app)


_COIN = WATCHLIST[0]


def _payload():
    return {
        "coin": _COIN, "verdict": "trade", "entry": 100_000.0, "target": 108_000.0,
        "stop_loss": 96_000.0, "RR": 2.0,
        "ta_full": {
            "situation": "trending-up",
            "techniques": [{"name": "MACD", "rank": 1}, {"name": "EMA cross", "rank": 2},
                           {"name": "ADX", "rank": 3}, {"name": "OBV", "rank": 4}],
            "patterns": {"candlestick": {"engulfing": True, "doji": False},
                         "chart": {"support": 95_000.0, "resistance": 110_000.0, "breakout": None}},
        },
    }


def test_overlay_unknown_coin_404(client):
    assert client.get("/overlay/FAKECOIN").status_code == 404


def test_overlay_from_cached_payload(client, tmp_path):
    # conftest points server._cache_path at tmp_path; write the analyze cache there
    cache.write(server._cache_path(_COIN), _payload())
    r = client.get(f"/overlay/{_COIN}")
    assert r.status_code == 200
    ov = r.json()
    assert ov["levels"] == {"entry": 100_000.0, "target": 108_000.0,
                            "stop_loss": 96_000.0, "RR": 2.0}
    assert ov["situation"] == "trending-up"
    assert [t["name"] for t in ov["techniques"]] == ["MACD", "EMA cross", "ADX"]  # top-3 server-side
    assert ov["patterns"]["candlestick"] == ["engulfing"]                          # only fired
    assert "breakout" not in ov["patterns"]["chart"]                               # null dropped


def test_overlay_no_cache_honest_empty_not_500(client):
    r = client.get(f"/overlay/{_COIN}")        # nothing cached this run
    assert r.status_code == 200
    ov = r.json()
    assert ov["levels"] == {"entry": None, "target": None, "stop_loss": None, "RR": None}
    assert ov["techniques"] == [] and ov["situation"] is None


def test_techniques_unknown_coin_404(client):
    assert client.get("/techniques/FAKECOIN").status_code == 404


def test_techniques_from_cached_payload(client, tmp_path):
    p = dict(_payload())
    p["ta_full"] = dict(p["ta_full"], avoid=["ไล่ซื้อตาม", "FOMO"])
    cache.write(server._cache_path(_COIN), p)
    r = client.get(f"/techniques/{_COIN}")
    assert r.status_code == 200
    body = r.json()
    assert body["situation"] == "trending-up"
    # full ranked list (NOT truncated to 3 like the chart corner) so the selector has all
    assert [t["name"] for t in body["ranked"]] == ["MACD", "EMA cross", "ADX", "OBV"]
    assert body["avoid"] == ["ไล่ซื้อตาม", "FOMO"]


def test_techniques_no_cache_honest_empty_not_500(client):
    r = client.get(f"/techniques/{_COIN}")        # nothing cached this run
    assert r.status_code == 200
    body = r.json()
    assert body == {"situation": None, "ranked": [], "avoid": []}


def test_vendor_lib_served_for_offline(client):
    r = client.get("/vendor/lightweight-charts.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert "LightweightCharts" in r.text          # the real UMD global, served from our origin
