"""§9 server — SV-1..SV-6 (FastAPI endpoints, no trading route)."""
import time

import pytest
from fastapi.testclient import TestClient

import server
from config import DISCLAIMER


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(server, "_cache_path", lambda c: tmp_path / f"{c}.json")
    server.JOBS.clear()

    def stub(coin):
        return {"coin": coin, "verdict": "trade", "entry": 100_000, "target": 108_000,
                "stop_loss": 96_000, "RR": 2.0, "confidence": 0.7,
                "commentary": "ok", "disclaimer": DISCLAIMER, "ts": time.time()}
    monkeypatch.setattr(server, "ANALYZE", stub)
    return TestClient(server.app)


def test_sv1_report_reads_cache_no_network(client, monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("network!")))
    r = client.get("/report")
    assert r.status_code == 200
    assert "AITrade" in r.text


def test_sv2_analyze_runs_job_and_updates_cache(client):
    r = client.post("/analyze/BTC")
    assert r.status_code == 200
    # TestClient runs the background task before returning -> job done, cache written
    assert client.get("/jobs/BTC").json()["state"] == "done"
    assert "96,000" in client.get("/report").text


def test_sv3_unknown_coin_404(client):
    assert client.post("/analyze/FAKECOIN").status_code == 404


def test_sv4_analyze_all_triggers_watchlist(client):
    r = client.post("/analyze-all")
    assert r.status_code == 200
    assert set(r.json()["states"]) == set(server.WATCHLIST)


def test_sv4_one_bad_coin_does_not_sink_batch(client, monkeypatch):
    def flaky(coin):
        if coin == "ETH":
            raise RuntimeError("boom")
        return {"coin": coin, "verdict": "trade", "entry": 1, "target": 2,
                "stop_loss": 0, "RR": 2.0, "confidence": 0.5, "commentary": "",
                "disclaimer": DISCLAIMER, "ts": time.time()}
    monkeypatch.setattr(server, "ANALYZE", flaky)
    client.post("/analyze-all")
    assert client.get("/jobs/ETH").json()["state"] == "error"
    assert client.get("/jobs/BTC").json()["state"] == "done"


# ---- P2 Step 3a: /ingest job = scout (news) then sentiment.refresh --------
def test_ingest_schedules_refresh_job(client, monkeypatch):
    called = {}
    monkeypatch.setattr(server, "INGEST", lambda: called.setdefault("ran", True))
    r = client.post("/ingest")
    assert r.status_code == 200
    assert called.get("ran")                       # background task ran the refresh job


def test_ingest_runs_scout_before_refresh(monkeypatch):
    from news import scout as scout_mod
    from analysis import sentiment as sent_mod
    order = []
    monkeypatch.setattr(scout_mod, "scout", lambda *a, **k: order.append("scout"))
    monkeypatch.setattr(sent_mod, "refresh", lambda *a, **k: order.append("refresh"))
    server.default_ingest()
    assert order == ["scout", "refresh"]           # news fresh first, then narrate over it


def test_report_shows_cached_sentiment(client, monkeypatch, tmp_path):
    # render reads the sentiment cache LLM-free and surfaces the cached card
    from analysis import sentiment
    sentiment.refresh(server.WATCHLIST[:1], read=lambda c, **k: [
        {"id": "r:1", "title": "t", "url": "https://x/1", "snippet": "s", "engagement": 9}],
        llm=lambda p, m=None: "bullish ขึ้นแรง", now=time.time(), cache_dir=tmp_path)
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("network!")))
    html = client.get("/report").text
    assert "bullish" in html                        # cached label rendered, no LLM on render


def test_sv6_no_trading_route():
    # SV-6: no trading/mutation route. /account & /positions = read-only MT5
    # snapshots (owner-approved MT5 pivot spec, T3) — not trading actions.
    paths = " ".join(getattr(r, "path", "") for r in server.app.routes).lower()
    assert not any(w in paths for w in ("trade", "order", "/buy", "/sell"))


# ---- model A/B param flows server -> analyze (mirrors ET-3's engine-echo lock) ----
def _model_stub(seen):
    def stub(coin, engine="pandas", model="qwen2.5:7b"):
        seen.update(coin=coin, engine=engine, model=model)
        return {"coin": coin, "verdict": "trade", "entry": 1, "target": 2,
                "stop_loss": 0, "RR": 2.0, "confidence": 0.5, "commentary": "",
                "engine": engine, "disclaimer": DISCLAIMER, "ts": time.time()}
    return stub


def test_sv_model_param_reaches_analyze(monkeypatch):
    seen = {}
    server.JOBS.clear()
    monkeypatch.setattr(server, "ANALYZE", _model_stub(seen))
    TestClient(server.app).post("/analyze/BTC?engine=pandas-ta-classic&model=qwen3:8b")
    assert seen["model"] == "qwen3:8b"          # model threaded through, not dropped
    assert seen["engine"] == "pandas-ta-classic"  # engine still works alongside


def test_sv_analyze_all_passes_model(monkeypatch):
    seen = {}
    server.JOBS.clear()
    monkeypatch.setattr(server, "ANALYZE", _model_stub(seen))
    TestClient(server.app).post("/analyze-all?model=llama3.1:8b")
    assert seen["model"] == "llama3.1:8b"


def test_sv_model_defaults_when_omitted(monkeypatch):
    seen = {}
    server.JOBS.clear()
    monkeypatch.setattr(server, "ANALYZE", _model_stub(seen))
    TestClient(server.app).post("/analyze/BTC")
    assert seen["model"] == server.DEFAULT_MODEL  # absent param -> config default
