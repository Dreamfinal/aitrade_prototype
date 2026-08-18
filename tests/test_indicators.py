"""§3 indicators — IND-1..IND-8 (property-based). Needs pandas/numpy (owner-gated)
-> importorskip until granted."""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

from analysis import indicators
from analysis.ta_advisor import compute_levels


def _df(close, high=None, low=None, volume=None):
    n = len(close)
    high = close if high is None else high
    low = close if low is None else low
    volume = [1000] * n if volume is None else volume
    return pd.DataFrame({"open": close, "high": high, "low": low,
                         "close": close, "volume": volume})


def test_ind1_constant_series():
    df = indicators.compute(_df([100.0] * 60))
    last = df.iloc[-1]
    assert last["SMA20"] == 100 and last["EMA20"] == 100
    assert abs(last["MACD"]) < 1e-9
    assert pd.isna(last["RSI"]) or abs(last["RSI"] - 50) < 1e-6


def test_ind2_uptrend_rsi_high_macd_positive():
    df = indicators.compute(_df([float(i) for i in range(1, 80)]))
    last = df.iloc[-1]
    assert last["RSI"] > 90
    assert last["MACD"] > 0


def test_ind3_downtrend_rsi_low_macd_negative():
    df = indicators.compute(_df([float(i) for i in range(80, 1, -1)]))
    last = df.iloc[-1]
    assert last["RSI"] < 10
    assert last["MACD"] < 0


def test_ind4_zero_volatility():
    df = indicators.compute(_df([100.0] * 60))
    last = df.iloc[-1]
    assert last["ATR14"] == 0
    assert last["BB_upper"] == last["BB_mid"] == last["BB_lower"]
    assert pd.isna(last["ADX14"]) or last["ADX14"] == 0


def test_ind5_volatile_series():
    close = [100 + (5 if i % 2 else -5) for i in range(60)]
    high = [c + 3 for c in close]
    low = [c - 3 for c in close]
    df = indicators.compute(_df(close, high, low))
    last = df.iloc[-1]
    assert last["ATR14"] > 0
    assert last["BB_upper"] > last["BB_mid"] > last["BB_lower"]
    assert abs(last["BB_mid"] - last["SMA20"]) < 1e-9


def test_ind6_short_history_no_throw():
    df = indicators.compute(_df([100.0] * 13))   # < ATR14/ADX14 window
    assert pd.isna(df.iloc[-1]["SMA50"])          # not enough -> NaN, not a crash


def test_ind7_full_catalog_columns():
    df = indicators.compute(_df([float(i) for i in range(1, 80)]))
    for col in ("RSI", "SMA20", "SMA50", "EMA20", "MACD", "volume",
                "BB_upper", "BB_mid", "BB_lower", "ATR14", "ADX14"):
        assert col in df.columns


def test_ind8_atr_feeds_golden_levels():
    # IND -> TA bridge: entry 100000 (price) + ATR pinned to 2000 -> golden levels §1
    df = indicators.compute(_df([100_000.0] * 60))
    summ = indicators.summarize(df)
    lv = compute_levels(summ["price"], 2_000.0, k=2.0, r=2.0)   # ATR pinned to fixture
    assert (lv.stop_loss, lv.target, lv.rr) == (96_000, 109_503.76, 2.0)   # target net of round-trip fee
