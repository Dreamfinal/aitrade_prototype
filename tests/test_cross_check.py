"""§13 cross-check — CC-1..CC-8: the two indicator engines must agree within tolerance
on identical OHLCV (oracle parity). A breach is a *bug to investigate* (§13 stance),
not a cue to widen tolerance. Needs the pandas stack -> importorskip until granted.
"""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")
pytest.importorskip("pandas_ta_classic")

from analysis import indicators, indicators_ta
from analysis.ta_advisor import VERDICT_TRADE, compute_levels
from tests._fixtures_ohlcv import (downtrend, flat, golden_series, uptrend, volatile)

# §13.2 tolerance per field — (rtol, atol). EXACT-algo: 1e-9/1e-6; converge: looser.
TOL = {
    "RSI": (1e-2, 0.5),
    "SMA20": (1e-9, 1e-6),
    "SMA50": (1e-9, 1e-6),
    "EMA20": (1e-3, 1e-6),
    "MACD": (1e-3, 1e-3),
    "BB_upper": (1e-9, 1e-6),
    "BB_mid": (1e-9, 1e-6),
    "BB_lower": (1e-9, 1e-6),
    "ATR14": (1e-2, 1e-6),
    "ADX14": (2e-2, 1.0),   # §13.2 riskiest field — double smoothing + DM convention
}
COLS = list(TOL)


def _both(df):
    return indicators.compute(df), indicators_ta.compute(df)


def _nan_parity(c1, c2, idx):
    """§13.4: NaN in one <=> NaN in the other (same row, same field)."""
    for col in COLS:
        a, b = c1.iloc[idx][col], c2.iloc[idx][col]
        assert pd.isna(a) == pd.isna(b), f"NaN parity {col} @ {idx}: {a} vs {b}"


def _row_parity(c1, c2, idx, cols=COLS):
    fails = []
    for col in cols:
        a, b = c1.iloc[idx][col], c2.iloc[idx][col]
        if pd.isna(a) and pd.isna(b):
            continue
        rtol, atol = TOL[col]
        if not np.isclose(a, b, rtol=rtol, atol=atol):
            fails.append((col, float(a), float(b)))
    assert not fails, f"row {idx} tolerance breach (investigate, don't widen): {fails}"


def _assert_warmed(c1, c2, cols=COLS):
    """§13.3 precondition — last row of a normal fixture must be fully warmed (no NaN)."""
    for col in cols:
        assert not pd.isna(c1.iloc[-1][col]), f"engine1 NaN at last row: {col}"
        assert not pd.isna(c2.iloc[-1][col]), f"engine2 NaN at last row: {col}"


def test_cc1_uptrend_last_row_parity():
    c1, c2 = _both(uptrend())
    _assert_warmed(c1, c2)
    _nan_parity(c1, c2, -1)
    _row_parity(c1, c2, -1)


def test_cc2_downtrend_last_row_parity():
    c1, c2 = _both(downtrend())
    _assert_warmed(c1, c2)
    _nan_parity(c1, c2, -1)
    _row_parity(c1, c2, -1)


def test_cc3_volatile_parity_with_calibration(capsys):
    """CC-3 + §13.6 calibration: log max abs/rel diff per field once, then assert tolerance."""
    c1, c2 = _both(volatile())
    _assert_warmed(c1, c2)
    _nan_parity(c1, c2, -1)

    # log over the steady-state window we actually compare (last 20 rows, §13.3) — NOT the
    # full series, whose head still carries the Wilder/EMA seeding transient (not "after warmup").
    print("\n[§13.6 CALIBRATION] max(abs_diff, rel_diff) per field, last 20 rows (steady state):")
    for col in COLS:
        a, b = c1[col].to_numpy(float)[-20:], c2[col].to_numpy(float)[-20:]
        m = ~(np.isnan(a) | np.isnan(b))
        a, b = a[m], b[m]
        abs_d = np.abs(a - b)
        rel_d = abs_d / np.maximum(np.abs(b), 1e-12)
        rtol, atol = TOL[col]
        ok = "OK" if (abs_d.max() <= atol or rel_d.max() <= rtol) else "BREACH"
        print(f"  {col:9s} abs={abs_d.max():.3e} rel={rel_d.max():.3e} "
              f"(tol rtol={rtol:g} atol={atol:g}) {ok}")

    _row_parity(c1, c2, -1)
    for i in range(-20, 0):          # §13.3 robustness: last 20 rows hold too
        _nan_parity(c1, c2, i)
        _row_parity(c1, c2, i)


def test_cc4_const_close_exact_and_nan_parity():
    c1, c2 = _both(flat())
    l1, l2 = c1.iloc[-1], c2.iloc[-1]
    # EXACT-algo: rolling/ewm means identical (const 100 -> 100.0 both)
    for col in ("SMA20", "SMA50", "EMA20", "BB_upper", "BB_mid", "BB_lower"):
        assert np.isclose(l1[col], l2[col], rtol=1e-9, atol=1e-6), f"{col}: {l1[col]} vs {l2[col]}"
    # MACD == 0 both (two equal EMAs)
    assert abs(l1["MACD"]) < 1e-9 and abs(l2["MACD"]) < 1e-9
    # RSI undefined on a flat market -> NaN parity (§13.4)
    assert pd.isna(l1["RSI"]) == pd.isna(l2["RSI"])
    _nan_parity(c1, c2, -1)


def test_cc5_flat_ohlc_atr_zero_bb_collapse_adx_parity():
    c1, c2 = _both(flat())
    l1, l2 = c1.iloc[-1], c2.iloc[-1]
    # ATR ~ 0 (or NaN) on zero range, both engines (pandas-ta lands on float epsilon, not exact 0)
    assert pd.isna(l1["ATR14"]) or abs(l1["ATR14"]) < 1e-6
    assert pd.isna(l2["ATR14"]) or abs(l2["ATR14"]) < 1e-6
    # Bollinger collapses: upper == mid == lower
    for l in (l1, l2):
        assert np.isclose(l["BB_upper"], l["BB_mid"], atol=1e-6)
        assert np.isclose(l["BB_lower"], l["BB_mid"], atol=1e-6)
    # ADX undefined parity: both NaN, or both ~0
    adx_nan = pd.isna(l1["ADX14"]) and pd.isna(l2["ADX14"])
    adx_zero = (not pd.isna(l1["ADX14"]) and not pd.isna(l2["ADX14"])
                and abs(l1["ADX14"]) < 1.0 and abs(l2["ADX14"]) < 1.0)
    assert adx_nan or adx_zero, f"ADX parity: {l1['ADX14']} vs {l2['ADX14']}"


def test_cc6_golden_downstream_parity():
    """summarize each engine -> ta_advisor; entry/RR exact, SL/target within tolerance."""
    df = golden_series()
    s1, s2 = indicators.summarize(df), indicators_ta.summarize(df)
    assert s1["price"] == s2["price"]               # close of last bar, identical input
    lv1 = compute_levels(s1["price"], s1["atr"])
    lv2 = compute_levels(s2["price"], s2["atr"])
    assert lv1.entry == lv2.entry                    # entry == price -> exact
    assert lv1.verdict == lv2.verdict == VERDICT_TRADE
    assert lv1.rr == lv2.rr                           # RR == R, independent of atr -> exact
    atr_atol = TOL["ATR14"][1]
    assert np.isclose(lv1.stop_loss, lv2.stop_loss, rtol=1e-2, atol=2 * atr_atol)
    assert np.isclose(lv1.target, lv2.target, rtol=1e-2, atol=2 * atr_atol)
    for lv in (lv1, lv2):
        assert lv.stop_loss < lv.entry < lv.target   # TA-2 invariant under both engines


def test_cc7_summarize_scalar_parity():
    for fx in (uptrend, downtrend, volatile):
        df = fx()
        s1, s2 = indicators.summarize(df), indicators_ta.summarize(df)
        assert s1["price"] == s2["price"], fx.__name__
        assert s1["bars"] == s2["bars"]
        assert s1["volume_ok"] == s2["volume_ok"]
        assert np.isclose(s1["atr"], s2["atr"], rtol=1e-2, atol=1e-6), fx.__name__
        if s1["rsi"] is None or s2["rsi"] is None:
            assert s1["rsi"] is None and s2["rsi"] is None, f"{fx.__name__} rsi None parity"
        else:
            assert np.isclose(s1["rsi"], s2["rsi"], rtol=1e-2, atol=0.5), fx.__name__


def test_cc8_last20_rows_robustness():
    for fx in (uptrend, downtrend, volatile):
        c1, c2 = _both(fx())
        for i in range(-20, 0):
            _nan_parity(c1, c2, i)
            _row_parity(c1, c2, i)
