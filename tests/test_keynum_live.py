"""P3 §4(ก) regression — key_numbers must reach the deep-dive from a REAL analyze_coin
result, not a hand-fed indicators dict.

test_dddb5 fed indicators={"rsi":65.0} by hand, so it never exercised the production
wiring: analyze_coin -> default_deepdive -> chain handed the chain the *analyze payload*
(no top-level rsi/atr/...) -> _KEY_NUMBERS matched nothing -> key_numbers empty (honest
but the feature was dead). This drives the live path end to end and asserts non-empty.
Needs the pandas stack to run a real summarize -> importorskip.
"""
import pytest

pytest.importorskip("pandas")
pytest.importorskip("numpy")
pytest.importorskip("pandas_ta_classic")

from analysis import indicators
from analysis.analyze import analyze_coin
from deepdive import chain as dd
from tests._fixtures_ohlcv import uptrend


def _real_result():
    df = uptrend()
    return analyze_coin("BTC", fetcher=lambda c: df,
                        indicators_fn=indicators.summarize,
                        llm_client=lambda *a, **k: "ok")


def test_keynum_analyze_exposes_indicator_scalars():
    r = _real_result()
    assert r["indicators"], "analyze_coin must expose the scalar indicators"
    # `close` is the _KEY_NUMBERS name; ind only has `price` -> must be aliased
    assert r["indicators"]["close"] == r["indicators"]["price"]


def test_keynum_reaches_deepdive_data_section():
    r = _real_result()
    good = ('{"summary":"s","drivers":["d"],"narrative":"n",'
            '"stance":"bull","reasoning":"r","confidence":"สูง"}')
    card = dd.chain("BTC", news={"count": 0, "sources": []},
                    ta_full=r["ta_full"], indicators=r["indicators"],
                    llm=lambda p, m=None: good, now=0)
    kn = card["data_section"]["key_numbers"]
    assert kn, "key_numbers must not be empty on the live (analyze_coin) path"
    for k in ("rsi", "atr", "adx", "stoch_k", "obv"):
        assert k in kn, f"key_numbers missing {k}"
