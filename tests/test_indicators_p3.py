"""P3 ก้อน B — TA2-*: Stochastic/OBV + exposed +DI/-DI. Golden properties + cross-check
the two engines (plain pandas primary vs pandas-ta-classic oracle) within tolerance,
mirroring §13 CC-1..8. Needs the pandas stack -> importorskip until granted."""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")
pytest.importorskip("pandas_ta_classic")

from analysis import indicators, indicators_ta
from tests._fixtures_ohlcv import downtrend, flat, golden_series, uptrend, volatile

# new P3 columns + tolerance (rtol, atol) — Stoch/OBV are EXACT vs oracle; DIs converge
TOL = {
    "STOCH_K": (1e-6, 1e-3),
    "STOCH_D": (1e-6, 1e-3),
    "OBV": (1e-9, 1e-6),
    "PLUS_DI": (2e-2, 1.0),    # mirrors ADX field — double smoothing + DM convention
    "MINUS_DI": (2e-2, 1.0),
}
NEW_COLS = list(TOL)


def _both(df):
    return indicators.compute(df), indicators_ta.compute(df)


def test_ta2_new_columns_present():
    df = indicators.compute(uptrend())
    for col in NEW_COLS:
        assert col in df.columns, col


def test_ta2_summarize_exposes_classifier_scalars():
    s1 = indicators.summarize(uptrend())
    s2 = indicators_ta.summarize(uptrend())
    for k in ("adx", "plus_di", "minus_di", "stoch_k", "stoch_d", "obv"):
        assert k in s1 and k in s2, k
    assert set(s1) == set(s2)            # parity: identical shape across engines


def test_ta2_stoch_bounds_and_uptrend_high():
    df = uptrend()
    k = indicators.compute(df)["STOCH_K"].dropna()
    assert ((k >= -1e-9) & (k <= 100 + 1e-9)).all()      # %K bounded 0..100
    assert indicators.summarize(df)["stoch_k"] > 50       # rising series -> upper half


def test_ta2_stoch_downtrend_low():
    assert indicators.summarize(downtrend())["stoch_k"] < 50


def test_ta2_obv_rises_on_uptrend_falls_on_downtrend():
    up = indicators.compute(uptrend())["OBV"]
    down = indicators.compute(downtrend())["OBV"]
    assert up.iloc[-1] > up.iloc[20]      # accumulation trends up
    assert down.iloc[-1] < down.iloc[20]  # distribution trends down


def test_ta2_plus_minus_di_ordering_matches_trend():
    su = indicators.summarize(uptrend())
    sd = indicators.summarize(downtrend())
    assert su["plus_di"] > su["minus_di"]     # uptrend: +DI dominates
    assert sd["minus_di"] > sd["plus_di"]     # downtrend: -DI dominates


def test_ta2_short_history_no_throw():
    df = pd.DataFrame({"open": [100.0] * 8, "high": [101.0] * 8, "low": [99.0] * 8,
                       "close": [100.0] * 8, "volume": [1000.0] * 8})
    out = indicators.compute(df)              # < stoch/adx window -> NaN, not a crash
    assert pd.isna(out.iloc[-1]["STOCH_K"])
    s = indicators.summarize(df)
    assert s["stoch_k"] is None and s["adx"] is None      # scalar-safe Nones


# ── cross-check the two engines on the new columns (CC-style) ───────────────
def _row_parity(c1, c2, idx, cols=NEW_COLS):
    fails = []
    for col in cols:
        a, b = c1.iloc[idx][col], c2.iloc[idx][col]
        if pd.isna(a) and pd.isna(b):
            continue
        rtol, atol = TOL[col]
        if not np.isclose(a, b, rtol=rtol, atol=atol):
            fails.append((col, float(a), float(b)))
    assert not fails, f"row {idx} parity breach (investigate, don't widen): {fails}"


@pytest.mark.parametrize("fx", [uptrend, downtrend, volatile, golden_series])
def test_ta2_cross_check_last_row(fx):
    c1, c2 = _both(fx())
    _row_parity(c1, c2, -1)


@pytest.mark.parametrize("fx", [uptrend, downtrend, volatile])
def test_ta2_cross_check_last20_rows(fx):
    c1, c2 = _both(fx())
    for i in range(-20, 0):
        _row_parity(c1, c2, i)


def test_ta2_flat_market_stoch_obv_parity():
    # flat market: %K is genuinely undefined -> CC-5 precedent (both NaN OR both ~0),
    # not fake parity by forcing one engine to mimic the other's arbitrary 0.
    c1, c2 = _both(flat())
    l1, l2 = c1.iloc[-1], c2.iloc[-1]
    for l in (l1, l2):
        assert pd.isna(l["STOCH_K"]) or abs(l["STOCH_K"]) < 1e-6
    assert np.isclose(l1["OBV"], l2["OBV"], atol=1e-6)   # OBV flat both (seed only)
