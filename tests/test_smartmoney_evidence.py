"""Wave 6 evidence tests — gather live evidence into one dict for Rex to read.

Proves gather_evidence() reuses the rules/combine/sizing chain (weights COT=2) and stays
honest: a None df (MT5 down) or a COT fetch that raises must not crash — flat signal / 0.0.
Provider + COT rule are injected so no test touches MT5 or the live CFTC API.
"""
import pytest

pytest.importorskip("pandas")
pytest.importorskip("numpy")

from smartmoney.evidence import WEIGHTS, gather_evidence
from tests._fixtures_ohlcv import golden_series


class FakeProvider:
    def __init__(self, df):
        self._df = df

    def fetch_ohlcv(self, symbol, resolution="1D", count=300):
        return self._df


class FakeCot:
    name = "cot"

    def __init__(self, f):
        self._f = f

    def forecast(self, df=None):
        return self._f


def _ev(df=None, cot=10.0):
    return gather_evidence(provider=FakeProvider(golden_series() if df is None else df),
                           cot_rule=FakeCot(cot))


def test_has_all_keys():
    ev = _ev()
    for k in ("symbol", "price", "atr", "ts", "rules", "combined",
              "fdm", "weights", "signal", "trust"):
        assert k in ev


def test_weights_cot_is_2():
    assert _ev()["weights"]["cot"] == 2


def test_three_rules_present():
    names = {r["name"] for r in _ev()["rules"]}
    assert names == {"cot", "wyckoff", "volume_profile"}


def test_cot_forecast_flows_through():
    cot = next(r for r in _ev(cot=15.0)["rules"] if r["name"] == "cot")
    assert cot["forecast"] == 15.0


def test_signal_shaped():
    sig = _ev(cot=18.0)["signal"]
    for k in ("action", "size", "entry", "sl", "target", "rr"):
        assert k in sig


def test_mt5_none_is_flat_no_crash():
    ev = gather_evidence(provider=FakeProvider(None), cot_rule=FakeCot(18.0))
    assert "error" in ev
    assert ev["signal"]["action"] == "flat"
    assert ev["signal"]["size"] == 0.0


def test_cot_fetch_failure_is_honest_not_crash():
    class BoomCot:
        name = "cot"

        def forecast(self, df=None):
            raise RuntimeError("cftc down")

    ev = gather_evidence(provider=FakeProvider(golden_series()), cot_rule=BoomCot())
    cot = next(r for r in ev["rules"] if r["name"] == "cot")
    assert cot["forecast"] == 0.0
    assert "COT" in cot["note"]


def test_trust_block_is_constant_honest():
    ev = _ev()
    assert ev["trust"]["top_input"]
    assert "เบาะแส" in ev["trust"]["headline"]


def test_combined_is_capped_number():
    ev = _ev(cot=18.0)
    assert -20.0 <= ev["combined"] <= 20.0
    assert WEIGHTS["cot"] == 2.0
