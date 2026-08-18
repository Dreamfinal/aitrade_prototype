"""§14 engine-toggle — ET-1..ET-7: the indicator-engine A/B selector. Behavioural hook
is the echoed `engine` key (assertable without comparing floats). Needs the pandas
stack (engines imports both indicator modules) -> importorskip until granted.
"""
import time

import pytest

pytest.importorskip("pandas")
pytest.importorskip("pandas_ta_classic")

from fastapi.testclient import TestClient

from analysis import engines, indicators
from analysis.analyze import analyze_coin
from config import DEFAULT_ENGINE, DISCLAIMER, ENGINES
from output.dashboard import render_dashboard


def _engine_select(html):
    """Slice out just the <select class="ab-engine">...</select> block."""
    start = html.index('class="ab-engine"')
    return html[start:html.index("</select>", start)]


# ---- ET-1: selector contract ----
def test_et1_engine_selector_two_options_default_pandas():
    html = render_dashboard({"BTC": None}, now=time.time())
    sel = _engine_select(html)
    assert sel.count("<option") == 2 == len(ENGINES)        # exactly the 2 engines
    assert 'value="pandas"' in sel and 'value="pandas-ta-classic"' in sel
    # default = first option = pandas (HTML selects the first option absent `selected`)
    assert sel.index('value="pandas"') < sel.index('value="pandas-ta-classic"')
    assert DEFAULT_ENGINE == "pandas"
    assert "เคี่ยวเอง" in sel                                # primary carries a human label


# ---- ET-2: default path resolves to plain pandas ----
def test_et2_default_resolves_to_plain_pandas():
    assert engines.resolve(None) is indicators.summarize
    assert engines.resolve(None) is engines.ENGINE_FNS[DEFAULT_ENGINE]
    assert engines.resolve_key(None) == "pandas"


# ---- ET-3: selecting an engine changes what actually computes (echoed key) ----
def test_et3_selecting_oracle_changes_engine(fake_fetcher, golden_indicators):
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=lambda *a: "ok", engine="pandas-ta-classic")
    assert r["engine"] == "pandas-ta-classic"
    r2 = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                      llm_client=lambda *a: "ok")            # default
    assert r2["engine"] == "pandas"                          # a real toggle, not a constant


def test_et3_echoed_key_maps_to_the_real_fn():
    # the echo isn't a lie: ENGINE_FNS[resolve_key(k)] is exactly the fn resolve(k) returns
    for key in ENGINES:
        assert engines.ENGINE_FNS[engines.resolve_key(key)] is engines.resolve(key)


def test_et3_server_passes_engine_param():
    seen = {}

    def stub(coin, engine="pandas"):
        seen["engine"] = engine
        return {"coin": coin, "verdict": "trade", "entry": 1, "target": 2,
                "stop_loss": 0, "RR": 2.0, "confidence": 0.5, "commentary": "",
                "engine": engine, "disclaimer": DISCLAIMER, "ts": time.time()}

    import server
    server.JOBS.clear()
    orig = server.ANALYZE
    server.ANALYZE = stub
    try:
        TestClient(server.app).post("/analyze/BTC?engine=pandas-ta-classic")
    finally:
        server.ANALYZE = orig
    assert seen["engine"] == "pandas-ta-classic"


# ---- ET-4: unknown engine key -> safe fallback to default ----
def test_et4_unknown_engine_falls_back_to_default(fake_fetcher, golden_indicators):
    assert engines.resolve("foo") is engines.ENGINE_FNS[DEFAULT_ENGINE]
    assert engines.resolve_key("foo") == "pandas"
    # echo the *resolved* safe key (stub the data layer; real compute is covered by ET-6/CC)
    key = engines.resolve_key("foo")
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=lambda *a: "ok", engine=key)
    assert r["engine"] == "pandas"


# ---- ET-5: invariants hold under BOTH engines (honest / no-LLM-numbers) ----
def test_et5_invariants_hold_under_both_engines(fake_fetcher, golden_indicators, liar_llm):
    for eng in ENGINES:
        r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                         llm_client=liar_llm, engine=eng)
        assert "ไม่ใช่คำแนะนำการลงทุน" in r["disclaimer"]          # honest (INV-2)
        for banned in ("การันตี", "รับรองกำไร", "ชัวร์"):
            assert banned not in str(r["verdict"])
        assert r["target"] == 109_503.76 and r["stop_loss"] == 96_000  # no-LLM-numbers (INV-3); target net of fee
        assert r["engine"] == eng


def test_et5_no_auto_buy_route_engine_independent():
    import server
    paths = " ".join(getattr(r, "path", "") for r in server.app.routes).lower()
    assert "order" not in paths and "trade" not in paths        # INV-4 (route-level, engine-agnostic)


# ---- ET-6: same coin via 2 engines -> entry/SL/target/RR agree within tolerance ----
def test_et6_two_engines_agree_downstream():
    from analysis import indicators_ta
    from analysis.ta_advisor import compute_levels
    from tests._fixtures_ohlcv import golden_series
    import numpy as np

    df = golden_series()
    s1, s2 = indicators.summarize(df), indicators_ta.summarize(df)
    lv1 = compute_levels(s1["price"], s1["atr"])
    lv2 = compute_levels(s2["price"], s2["atr"])
    assert lv1.entry == lv2.entry and lv1.rr == lv2.rr           # entry/RR exact (CC-6 link)
    assert np.isclose(lv1.stop_loss, lv2.stop_loss, rtol=1e-2, atol=2e-6)
    assert np.isclose(lv1.target, lv2.target, rtol=1e-2, atol=2e-6)


# ---- ET-7: the card surfaces which engine the numbers came from ----
def test_et7_card_shows_engine():
    now = time.time()
    report = {"coin": "BTC", "verdict": "trade", "entry": 100_000, "target": 108_000,
              "stop_loss": 96_000, "RR": 2.0, "confidence": 0.7, "commentary": "",
              "engine": "pandas-ta-classic", "disclaimer": DISCLAIMER, "ts": now}
    html = render_dashboard({"BTC": report}, now=now)
    assert 'data-engine="pandas-ta-classic"' in html
