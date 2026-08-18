"""P7.2 — GET /markers/{coin}: per-bar candlestick-pattern markers for the chart.

Contract: [{"time": <unix_sec>, "dir": +1|-1, "label": <thai>}, ...]. Every marker.time
MUST be one of the candle times /ohlcv returns — lightweight-charts silently drops markers
whose time isn't in the series it was setData'd with. Lazy/live via the server.FETCH_MARKERS
seam (mirrors FETCH_OHLCV). 404 unknown coin, 400 bad tf (fail-closed), error -> [] not 500.
"""
import pytest
from fastapi.testclient import TestClient

import server


@pytest.fixture
def client():
    server.JOBS.clear()
    return TestClient(server.app)


def test_markers_returns_list(client, monkeypatch):
    seen = {}
    def stub(coin, limit=None, resolution=None):
        seen.update(coin=coin, resolution=resolution)
        return [{"time": 1_700_000_000, "dir": 1, "label": "แท่งกลืน (engulfing)"}]
    monkeypatch.setattr(server, "FETCH_MARKERS", stub)
    r = client.get("/markers/BTC?tf=60")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list) and set(body[0]) == {"time", "dir", "label"}
    assert seen["coin"] == "BTC" and seen["resolution"] == "60"


def test_markers_unknown_coin_404(client):
    assert client.get("/markers/FAKECOIN").status_code == 404


def test_markers_bad_tf_rejected_400(client, monkeypatch):
    monkeypatch.setattr(server, "FETCH_MARKERS",
                        lambda coin, limit=None, resolution=None: [])
    assert client.get("/markers/BTC?tf=7").status_code == 400   # fail-closed allowlist


def test_markers_error_returns_empty_not_500(client, monkeypatch):
    def boom(coin, limit=None, resolution=None):
        raise RuntimeError("provider down")
    monkeypatch.setattr(server, "FETCH_MARKERS", boom)
    r = client.get("/markers/BTC")
    assert r.status_code == 200 and r.json() == []   # honest empty, never crash the chart


# ---- production seam: markers land inside the truncated candle time-domain --------
def test_marker_time_is_subset_of_candle_time(monkeypatch):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("pandas_ta_classic")
    import data_provider.bitkub as bk
    # 40 bars w/ datetime index; engulfing crafted on the last bar (idx 39)
    o = [10.0] * 38 + [9.9, 9.7]
    c = [10.0] * 38 + [9.8, 10.3]
    idx = pd.to_datetime([1_700_000_000 + i * 86400 for i in range(40)], unit="s")
    df = pd.DataFrame({"open": o, "high": [x + 0.2 for x in o], "low": [x - 0.3 for x in o],
                       "close": c, "volume": [1000.0] * 40}, index=idx)
    monkeypatch.setattr(bk, "fetch_ohlcv", lambda coin, resolution="1D", **kw: df)
    out = server.default_fetch_markers("BTC", limit=10)
    candle_times = {row["time"] for row in server.df_to_candles(df)[-10:]}
    assert out                                            # the engulfing bar is within last 10
    assert all(m["time"] in candle_times for m in out)    # hard rule: marker.time ∈ candle.time


# ---- P7.3 item4: a duplicate timestamp in the raw df (Bitkub forming-bar dup) must NOT
# shift the marker idx->time mapping. The fix dedups the df BEFORE both df_to_candles and
# candlestick_markers, so the marker idx stays 1:1 positional with the cleaned candle rows.
# If dedup happened only on the outgoing candle list, idx would drift and markers would point
# at the wrong bar (or off-series, silently dropped). ----
def test_markers_align_after_dedup(monkeypatch):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("pandas_ta_classic")
    import data_provider.bitkub as bk
    # 40 ascending bars, engulfing on the last (idx 39); then an out-of-order duplicate of an
    # early timestamp (idx 5's) appended at the end -> raw df is both unsorted AND non-unique.
    o = [10.0] * 38 + [9.9, 9.7] + [10.0]
    c = [10.0] * 38 + [9.8, 10.3] + [10.0]
    times = [1_700_000_000 + i * 86400 for i in range(40)] + [1_700_000_000 + 5 * 86400]
    idx = pd.to_datetime(times, unit="s")
    df = pd.DataFrame({"open": o, "high": [x + 0.2 for x in o], "low": [x - 0.3 for x in o],
                       "close": c, "volume": [1000.0] * 40 + [0.1]}, index=idx)
    monkeypatch.setattr(bk, "fetch_ohlcv", lambda coin, resolution="1D", **kw: df)
    out = server.default_fetch_markers("BTC", limit=200)
    candle_times = {row["time"] for row in server.default_fetch_ohlcv("BTC", limit=200)}
    assert out                                            # engulfing still fires after clean
    assert all(m["time"] in candle_times for m in out)    # marker.time ∈ candle.time, idx didn't drift
