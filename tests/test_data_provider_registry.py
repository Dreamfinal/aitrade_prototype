"""T2 — provider registry + BitkubProvider shape + MT5 symbol resolution (MT5 pivot spec §1).
Needs pandas (-> importorskip). Never touches a live MT5 terminal: MT5 routing is asserted by
identity only, and resolve_symbol reads symbols.yml (no connection)."""
import pytest

pd = pytest.importorskip("pandas")

from data_provider import bitkub, mt5_provider
from data_provider.base import TokenBucket
from data_provider.registry import get_provider

_NOSLEEP_BUCKET = lambda: TokenBucket(rate=1e9, capacity=1e9)
UDF_OK = {"s": "ok", "t": [1, 2, 3], "o": [10, 11, 12], "h": [11, 12, 13],
          "l": [9, 10, 11], "c": [10.5, 11.5, 12.5], "v": [100, 110, 120]}


class FakeResp:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload


class FakeSession:
    def get(self, url, params=None, timeout=None):
        return FakeResp(200, UDF_OK)


def test_crypto_routes_to_bitkub_provider():
    p = get_provider("crypto")
    assert isinstance(p, bitkub.BitkubProvider)
    assert p.market == "crypto"


@pytest.mark.parametrize("market", ["forex", "metals", "indices"])
def test_mt5_markets_route_to_mt5_provider(market):
    # identity only — no fetch/connect, so no live terminal is touched
    assert isinstance(get_provider(market), mt5_provider.MT5Provider)


def test_unknown_market_raises():
    with pytest.raises(ValueError):
        get_provider("commodities")


def test_bitkub_provider_returns_bitkub_shaped_df():
    df = get_provider("crypto").fetch_ohlcv("BTC", session=FakeSession(), bucket=_NOSLEEP_BUCKET())
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert isinstance(df.index, pd.DatetimeIndex)
    assert df.index.is_monotonic_increasing


def test_bitkub_provider_count_maps_to_days(monkeypatch):
    """Protocol's `count` must reach the module-level fetch_ohlcv as `days` (the unify rule)."""
    seen = {}
    monkeypatch.setattr(bitkub, "fetch_ohlcv", lambda symbol, **kw: seen.update(kw))
    bitkub.BitkubProvider().fetch_ohlcv("BTC", count=42)
    assert seen["days"] == 42


def test_resolve_symbol_alias_and_passthrough():
    assert mt5_provider.resolve_symbol("GOLD") == "XAUUSDm"
    assert mt5_provider.resolve_symbol("XAUUSD") == "XAUUSDm"
    assert mt5_provider.resolve_symbol("XAUUSDm") == "XAUUSDm"      # identity for a real broker symbol
    assert mt5_provider.resolve_symbol("NOPExyz") == "NOPExyz"      # unknown passes through unchanged
