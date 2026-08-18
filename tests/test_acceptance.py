"""§10 acceptance — DoD Phase 1 end-to-end (mock Bitkub=golden fixture, stub Ollama).

The golden numbers flow through the REAL ta_advisor/analyze/cache/server/dashboard
stack — only the data+LLM boundaries are stubbed (TEST_PLAN §1: fixture = the
indicators output; INV-1: no paid API).
"""
import time

import pytest
from fastapi.testclient import TestClient

import server
from analysis.analyze import analyze_coin
from conftest import GOLDEN


@pytest.fixture
def client(tmp_path, monkeypatch, golden_indicators, liar_llm):
    monkeypatch.setattr(server, "_cache_path", lambda c: tmp_path / f"{c}.json")
    server.JOBS.clear()
    # real analyze_coin, only data + LLM boundaries stubbed
    monkeypatch.setattr(server, "ANALYZE", lambda coin: analyze_coin(
        coin, fetcher=lambda c: [1, 2, 3], indicators_fn=golden_indicators,
        llm_client=liar_llm))
    return TestClient(server.app)


def test_ac1_report_loads_with_rows(client):
    r = client.get("/report")
    assert r.status_code == 200
    assert 'class="coin-row"' in r.text                   # P7.3: light list of coin rows


def test_ac2_analyze_btc_shows_golden_levels(client):
    client.post("/analyze/BTC")
    assert client.get("/jobs/BTC").json()["state"] == "done"
    html = client.get("/report").text
    assert f"{GOLDEN['expected_sl']:,.0f}" in html       # 96,000
    assert f"{GOLDEN['expected_target']:,.0f}" in html   # 109,504 (display rounds whole-baht; target net of fee)
    assert "RR" in html and ": 2.0" in html   # ? help bubble sits between label and value


def test_ac3_honest_language(client):
    client.post("/analyze/BTC")
    html = client.get("/report").text
    assert "ไม่ใช่คำแนะนำการลงทุน" in html
    assert "แนะนำ" in html
    assert "ความเชื่อมั่น" in html
    for banned in ("การันตี", "รับรองกำไร", "ชัวร์"):
        assert banned not in html


def test_ac4_no_paid_api_call(client, monkeypatch):
    # ban any outbound http during the whole flow -> proves free/local-only
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("outbound!")))
    client.post("/analyze/BTC")
    assert client.get("/jobs/BTC").json()["state"] == "done"
