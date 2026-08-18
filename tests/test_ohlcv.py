"""P7 §10 — GET /ohlcv/{coin}: lazy candle feed for lightweight-charts.

Contract: [{"time": <unix_sec>, "open","high","low","close","volume"}, ...] sorted old->new.
Lazy/live via the server.FETCH_OHLCV seam (mirrors server.ANALYZE) so tests inject a stub
and need no network/pandas. Watchlist guard -> 404 (mirrors /analyze). No data -> [] not 500.
"""
import pytest
from fastapi.testclient import TestClient

import server


@pytest.fixture
def client(monkeypatch):
    server.JOBS.clear()
    return TestClient(server.app)


def _candles(n=3):
    return [{"time": 1_700_000_000 + i * 86400, "open": 1.0 + i, "high": 2.0 + i,
             "low": 0.5 + i, "close": 1.5 + i, "volume": 100.0 + i} for i in range(n)]


def test_ohlcv_returns_candle_array(client, monkeypatch):
    seen = {}
    def stub(coin, limit=None):
        seen.update(coin=coin, limit=limit)
        return _candles(3)
    monkeypatch.setattr(server, "FETCH_OHLCV", stub)
    r = client.get("/ohlcv/BTC")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list) and len(body) == 3
    assert set(body[0]) == {"time", "open", "high", "low", "close", "volume"}
    assert seen["coin"] == "BTC"


def test_ohlcv_unknown_coin_404(client):
    assert client.get("/ohlcv/FAKECOIN").status_code == 404


def test_ohlcv_no_data_returns_empty_not_500(client, monkeypatch):
    monkeypatch.setattr(server, "FETCH_OHLCV", lambda coin, limit=None: [])
    r = client.get("/ohlcv/BTC")
    assert r.status_code == 200
    assert r.json() == []


def test_ohlcv_fetch_error_returns_empty_not_500(client, monkeypatch):
    def boom(coin, limit=None):
        raise RuntimeError("provider down")
    monkeypatch.setattr(server, "FETCH_OHLCV", boom)
    r = client.get("/ohlcv/BTC")
    assert r.status_code == 200          # honest empty, never crash the dashboard
    assert r.json() == []


def test_ohlcv_passes_limit_param(client, monkeypatch):
    seen = {}
    def stub(coin, limit=None):
        seen["limit"] = limit
        return _candles(2)
    monkeypatch.setattr(server, "FETCH_OHLCV", stub)
    client.get("/ohlcv/BTC?limit=200")
    assert seen["limit"] == 200


def test_ohlcv_has_default_limit_when_omitted(client, monkeypatch):
    seen = {}
    def stub(coin, limit=None):
        seen["limit"] = limit
        return _candles(1)
    monkeypatch.setattr(server, "FETCH_OHLCV", stub)
    client.get("/ohlcv/BTC")
    assert seen["limit"] is not None and seen["limit"] > 0   # a sane default cap, not unbounded


# ---- P7.2 timeframe selector: ?tf= -> resolution, allowlist fail-closed ----------
def test_ohlcv_passes_tf_as_resolution(client, monkeypatch):
    seen = {}
    def stub(coin, limit=None, resolution=None):
        seen.update(limit=limit, resolution=resolution)
        return _candles(1)
    monkeypatch.setattr(server, "FETCH_OHLCV", stub)
    client.get("/ohlcv/BTC?tf=60")
    assert seen["resolution"] == "60"          # wired through the seam as resolution


def test_ohlcv_default_tf_is_1d(client, monkeypatch):
    seen = {}
    def stub(coin, limit=None, resolution=None):
        seen["resolution"] = resolution
        return _candles(1)
    monkeypatch.setattr(server, "FETCH_OHLCV", stub)
    client.get("/ohlcv/BTC")
    assert seen["resolution"] == "1D"          # optional tf defaults 1D (back-compat)


def test_ohlcv_bad_tf_rejected_400(client, monkeypatch):
    monkeypatch.setattr(server, "FETCH_OHLCV",
                        lambda coin, limit=None, resolution=None: _candles(1))
    assert client.get("/ohlcv/BTC?tf=99").status_code == 400   # fail-closed allowlist


# ---- the production seam: DataFrame -> candle list (df_to_candles) --------
def test_df_to_candles_converts_dataframe():
    pd = pytest.importorskip("pandas")
    from server import df_to_candles
    idx = pd.to_datetime([1_700_000_000, 1_700_086_400], unit="s")
    df = pd.DataFrame({"open": [1.0, 2.0], "high": [2.0, 3.0], "low": [0.5, 1.5],
                       "close": [1.5, 2.5], "volume": [10.0, 20.0]}, index=idx)
    out = df_to_candles(df)
    assert out[0] == {"time": 1_700_000_000, "open": 1.0, "high": 2.0,
                      "low": 0.5, "close": 1.5, "volume": 10.0}
    assert out[1]["time"] == 1_700_086_400


def test_df_to_candles_none_is_empty():
    from server import df_to_candles
    assert df_to_candles(None) == []


# ---- P7.3 item4: Bitkub sends the current day twice (closed bar + tiny-volume forming
# bar) => duplicate timestamp. lightweight-charts rejects the WHOLE series on a non-unique
# or unsorted time, so EVERY candle vanishes (the XRP 'no candles' bug). The fetch seam must
# hand back strictly-ascending unique times. Dedup keep=last so the freshest bar wins. ----
def test_default_fetch_ohlcv_dedups_and_sorts(monkeypatch):
    pd = pytest.importorskip("pandas")
    import data_provider.bitkub as bk
    # idx 2 & 3 share a timestamp (the forming dup), and the rows arrive out of order
    times = [1_700_000_000, 1_700_172_800, 1_700_172_800, 1_700_086_400]
    idx = pd.to_datetime(times, unit="s")
    df = pd.DataFrame({"open": [1., 3., 3.1, 2.], "high": [2., 4., 4.1, 3.],
                       "low": [.5, 2.5, 2.6, 1.5], "close": [1.5, 3.5, 3.6, 2.5],
                       "volume": [10., 30., 0.1, 20.]}, index=idx)
    monkeypatch.setattr(bk, "fetch_ohlcv", lambda coin, resolution="1D", **kw: df)
    out = server.default_fetch_ohlcv("BTC")
    ts = [c["time"] for c in out]
    assert ts == sorted(set(ts))          # strictly ascending + unique (else LW drops all candles)
    assert len(ts) == 3                    # the dup collapsed to a single bar
    dup = [c for c in out if c["time"] == 1_700_172_800][0]
    assert dup["close"] == 3.6             # keep="last": the freshest (forming) bar wins the dedup
