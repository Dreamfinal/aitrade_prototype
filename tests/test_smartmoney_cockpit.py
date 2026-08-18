"""Wave 6 cockpit tests — /smartmoney, /smartmoney/verdict, /cockpit + render.

Evidence gather is stubbed (server.GATHER_EVIDENCE) so no test hits MT5/CFTC; the verdict
cache is redirected to tmp. Covers: evidence JSON passthrough, verdict validation (good -> 200
+ atomic write, bad action / NaN / confidence>100 -> 400 no write), and the page renders the
honesty bar + "ยังไม่ตัดสิน" when empty / Rex's call when present — never crashing.
"""
import pytest
from fastapi.testclient import TestClient

import server
from output import cockpit


def _fake_evidence():
    return {
        "symbol": "XAUUSD", "price": 2000.0, "atr": 5.0, "ts": 1,
        "rules": [{"name": "cot", "forecast": 12.0, "note": "เอนขึ้น"},
                  {"name": "wyckoff", "forecast": 3.0, "note": "เอนขึ้น"},
                  {"name": "volume_profile", "forecast": -2.0, "note": "เอนลง"}],
        "combined": 8.0, "fdm": 1.2, "weights": {"cot": 2, "wyckoff": 1, "volume_profile": 1},
        "signal": {"action": "long", "size": 0.5, "entry": 2000.0, "sl": 1990.0,
                   "target": 2020.0, "rr": 2.0},
        "trust": {"headline": "เบาะแสอ่อน — engine ไม่ผ่าน DSR",
                  "short_side": "short เชื่อไม่ได้", "top_input": "cot (fade)"},
    }


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(server, "GATHER_EVIDENCE", _fake_evidence)
    # cockpit page fetches candles via default_fetch_ohlcv -> stub away MT5
    monkeypatch.setattr(server, "default_fetch_ohlcv", lambda *a, **k: [])
    return TestClient(server.app)


_GOOD = {"action": "long", "size": 0.5, "entry": 2000.0, "sl": 1990.0, "target": 2020.0,
         "rr": 2.0, "confidence": 70, "reasoning": "COT-fade เด่น เกาะ long ตามเทรนด์"}


def test_get_smartmoney_returns_evidence(client):
    r = client.get("/smartmoney")
    assert r.status_code == 200
    assert r.json()["combined"] == 8.0


def test_post_verdict_good_writes_cache(client):
    r = client.post("/smartmoney/verdict", json=_GOOD)
    assert r.status_code == 200
    assert (server.CACHE_DIR / "rex_verdict.json").exists()
    assert server._read_verdict()["action"] == "long"


def test_post_verdict_bad_action_400_no_write(client):
    bad = dict(_GOOD, action="moon")
    r = client.post("/smartmoney/verdict", json=bad)
    assert r.status_code == 400
    assert not (server.CACHE_DIR / "rex_verdict.json").exists()


def test_post_verdict_confidence_over_100_rejected(client):
    r = client.post("/smartmoney/verdict", json=dict(_GOOD, confidence=150))
    assert r.status_code == 400


def test_post_verdict_nan_number_rejected(client):
    r = client.post("/smartmoney/verdict", json=dict(_GOOD, entry="not-a-number"))
    assert r.status_code == 400


def test_post_verdict_flat_minimal_ok(client):
    r = client.post("/smartmoney/verdict",
                    json={"action": "flat", "confidence": 0, "reasoning": "ไม่ชัด อยู่นอกตลาด"})
    assert r.status_code == 200
    assert server._read_verdict()["action"] == "flat"


def test_cockpit_no_verdict_shows_undecided(client):
    r = client.get("/cockpit")
    assert r.status_code == 200
    assert "ยังไม่ตัดสิน" in r.text
    assert "เบาะแสอ่อน" in r.text          # honesty bar always present


def test_cockpit_with_verdict_shows_call(client):
    client.post("/smartmoney/verdict", json=_GOOD)
    r = client.get("/cockpit")
    assert r.status_code == 200
    assert "LONG" in r.text
    assert "COT-fade" in r.text


# ── pure render unit (no server) ──────────────────────────────────────────────
def test_render_empty_verdict_no_crash():
    out = cockpit.render_cockpit(_fake_evidence(), None, [])
    assert "ยังไม่ตัดสิน" in out


def test_render_error_evidence_no_crash():
    out = cockpit.render_cockpit({"error": "terminal ปิด", "trust": {}}, None, [])
    assert "terminal" in out


def test_render_forecast_bar_clamps():
    # |f|>20 must not blow the bar width past 50%
    assert "width:50%" in cockpit._forecast_bar(99.0)
