"""T3 — GET /account + GET /positions: MT5 portfolio snapshot endpoints (MT5-only).

Contract: /account -> account dict (balance/equity/...) or {} honest-empty;
/positions -> open-positions list or [] honest-empty. Terminal offline / provider raise
-> 200 + honest-empty, NEVER 500 (spec risk #1: closed terminal = blank panel, not a
broken dashboard). get_provider is stubbed so the suite needs no MT5 terminal.
"""
import pytest
from fastapi.testclient import TestClient

import server
from data_provider.mt5_provider import MT5ConnectionError


@pytest.fixture
def client():
    return TestClient(server.app)


class _FakeProvider:
    def __init__(self, account=None, positions=None, raises=None):
        self._account, self._positions, self._raises = account, positions, raises

    def get_account(self):
        if self._raises:
            raise self._raises
        return self._account

    def get_positions(self):
        if self._raises:
            raise self._raises
        return self._positions


def _stub(monkeypatch, seen=None, **kw):
    def fake_get_provider(market):
        if seen is not None:
            seen["market"] = market
        return _FakeProvider(**kw)
    # endpoints do `from data_provider.registry import get_provider` at call time
    monkeypatch.setattr("data_provider.registry.get_provider", fake_get_provider)


def _account():
    return {"balance": 10000.0, "equity": 10050.0, "margin": 0.0, "margin_free": 10050.0,
            "profit": 50.0, "leverage": 100, "currency": "USD"}


def _positions(n=2):
    return [{"ticket": 1000 + i, "symbol": "XAUUSD", "volume": 0.1, "type": 0,
             "price_open": 2000.0 + i, "price_current": 2005.0 + i, "sl": 0.0,
             "tp": 0.0, "profit": 5.0, "swap": 0.0} for i in range(n)]


# ── /account ──────────────────────────────────────────────────────────────────
def test_account_returns_snapshot(client, monkeypatch):
    seen = {}
    _stub(monkeypatch, seen=seen, account=_account())
    r = client.get("/account")
    assert r.status_code == 200
    assert r.json() == _account()
    assert seen["market"] == "metals"          # MT5-only, never the crypto provider


def test_account_none_returns_empty_dict(client, monkeypatch):
    _stub(monkeypatch, account=None)           # provider reachable but no data
    r = client.get("/account")
    assert r.status_code == 200
    assert r.json() == {}                       # honest empty, not a fake balance


def test_account_provider_error_returns_empty_not_500(client, monkeypatch):
    _stub(monkeypatch, raises=MT5ConnectionError("terminal not connected"))
    r = client.get("/account")
    assert r.status_code == 200                 # closed terminal != broken dashboard
    assert r.json() == {}


# ── /positions ────────────────────────────────────────────────────────────────
def test_positions_returns_list(client, monkeypatch):
    seen = {}
    _stub(monkeypatch, seen=seen, positions=_positions(2))
    r = client.get("/positions")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list) and len(body) == 2
    assert set(body[0]) >= {"ticket", "symbol", "volume", "profit"}
    assert seen["market"] == "metals"


def test_positions_empty_returns_empty_list(client, monkeypatch):
    _stub(monkeypatch, positions=[])           # no open trades
    r = client.get("/positions")
    assert r.status_code == 200
    assert r.json() == []


def test_positions_provider_error_returns_empty_not_500(client, monkeypatch):
    _stub(monkeypatch, raises=MT5ConnectionError("terminal not connected"))
    r = client.get("/positions")
    assert r.status_code == 200
    assert r.json() == []
