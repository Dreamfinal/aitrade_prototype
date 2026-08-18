"""Wave 4 sizing tests — combined forecast (±20) + OHLCV -> concrete Signal.

Guarded import of pandas/numpy via fixtures; proves to_signal routes through
analysis.risk.vol_target_size (reuse pin) rather than a private reimplementation.
"""
import pytest

pytest.importorskip("pandas")
pytest.importorskip("numpy")

from analysis.indicators import _atr
from analysis.risk import vol_target_size
from smartmoney.sizing import Signal, to_signal
from tests._fixtures_ohlcv import golden_series

EQUITY = 10_000.0
TARGET_VOL = 0.10


def _atr_last(df):
    return float(_atr(df["high"], df["low"], df["close"]).iloc[-1])


def test_zero_forecast_is_flat():
    sig = to_signal(0.0, golden_series())
    assert sig.action == "flat"
    assert sig.size == 0.0


def test_weak_conviction_below_threshold_is_flat():
    sig = to_signal(1.0, golden_series())   # |1| < threshold 2.0
    assert sig.action == "flat"
    assert sig.size == 0.0


def test_long_signal_levels_and_size():
    df = golden_series()
    sig = to_signal(18.0, df)
    assert sig.action == "long"
    assert sig.size > 0
    assert sig.sl < sig.entry < sig.target
    assert sig.rr >= 1.0


def test_short_signal_levels():
    df = golden_series()
    sig = to_signal(-18.0, df)
    assert sig.action == "short"
    assert sig.size > 0
    assert sig.target < sig.entry < sig.sl


def test_conviction_scales_size():
    df = golden_series()
    big = to_signal(20.0, df)
    small = to_signal(12.0, df)
    assert big.size > small.size


def test_empty_dataframe_is_flat_no_crash():
    import pandas as pd
    sig = to_signal(18.0, pd.DataFrame())
    assert sig.action == "flat"
    assert sig.size == 0.0


def test_none_dataframe_is_flat_no_crash():
    sig = to_signal(18.0, None)
    assert sig.action == "flat"


def test_size_routes_through_vol_target_size():
    df = golden_series()
    combined = 12.0
    sig = to_signal(combined, df, equity=EQUITY, target_vol_pct=TARGET_VOL)
    atr = _atr_last(df)
    entry = float(df["close"].iloc[-1])
    scale = min(abs(combined) / 10.0, 2.0)
    expected = vol_target_size(EQUITY, atr, entry, TARGET_VOL) * scale
    assert sig.size == pytest.approx(expected)


def test_zero_volatility_market_is_flat():
    # flat OHLC -> atr == 0 -> can't size -> flat (not a directional zero-size signal)
    from tests._fixtures_ohlcv import flat
    sig = to_signal(18.0, flat())
    assert sig.action == "flat"


def test_unsizable_equity_collapses_to_flat():
    # equity<=0 -> vol_target_size==0 -> action must be flat, not a size-0 'long'
    sig = to_signal(18.0, golden_series(), equity=0.0)
    assert sig.action == "flat"
    assert sig.size == 0.0


def test_conviction_cap_at_2x():
    # scale caps at 2.0: ±20 and beyond give identical size (combine() caps at 20 anyway)
    df = golden_series()
    assert to_signal(20.0, df).size == pytest.approx(to_signal(30.0, df).size)


def test_threshold_boundary_trades():
    # strict '<' gate: combined exactly at threshold is conviction enough to act
    sig = to_signal(2.0, golden_series(), threshold=2.0)
    assert sig.action == "long"


def test_single_row_is_flat():
    # len(df) < 2 boundary
    sig = to_signal(18.0, golden_series().head(1))
    assert sig.action == "flat"
