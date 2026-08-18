"""§2 data_provider bitkub — DP-1..DP-7. Needs pandas (owner-gated install) ->
importorskip until granted."""
import pytest

pd = pytest.importorskip("pandas")

from data_provider import bitkub
from data_provider.base import TokenBucket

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
    def __init__(self, *responses):
        self._responses = list(responses)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self._responses.pop(0)


def test_dp1_normal_ohlcv_to_dataframe():
    df = bitkub.fetch_ohlcv("BTC", session=FakeSession(FakeResp(200, UDF_OK)),
                            bucket=_NOSLEEP_BUCKET())
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert len(df) == 3
    assert df.index.is_monotonic_increasing       # old -> new


def test_dp2_no_pair_returns_none():
    df = bitkub.fetch_ohlcv("BTC", session=FakeSession(FakeResp(200, {"s": "no_data"})),
                            bucket=_NOSLEEP_BUCKET())
    assert df is None


def test_dp4_429_backs_off_then_succeeds():
    sess = FakeSession(FakeResp(429), FakeResp(200, UDF_OK))
    slept = []
    df = bitkub.fetch_ohlcv("BTC", session=sess, bucket=_NOSLEEP_BUCKET(),
                            sleep=slept.append)
    assert df is not None and sess.calls == 2 and slept


def test_dp6_connection_error_triggers_fallback(monkeypatch):
    class Boom:
        def get(self, *a, **k):
            raise ConnectionError("bitkub down")
    called = {}
    monkeypatch.setattr(bitkub, "_fallback",
                        lambda *a, **k: called.setdefault("hit", True) or pd.DataFrame())
    bitkub.fetch_ohlcv("BTC", session=Boom(), bucket=_NOSLEEP_BUCKET())
    assert called.get("hit")


def test_dp7_no_nan_in_body():
    df = bitkub.fetch_ohlcv("BTC", session=FakeSession(FakeResp(200, UDF_OK)),
                            bucket=_NOSLEEP_BUCKET())
    assert not df.isna().any().any()
