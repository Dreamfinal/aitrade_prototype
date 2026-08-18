"""Tests for Volume Profile / VWAP rule.
Guard pandas/numpy with importorskip (matches sibling test pattern).
Fixtures are inlined — no separate file needed.
"""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

from smartmoney.rules.volume_profile import VolumeProfileRule  # noqa: E402

# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------
COLS = ["open", "high", "low", "close", "volume"]

# Value area is built on "typical price" tp=(H+L+C)/3.
# Strategy: concentrate most bars tightly in a cluster around 100–105 (high volume)
# so POC/VA are well-defined there, then set final close outside for signal tests.

def _bar(o, h, l, c, v=1000.0):
    return {"open": o, "high": h, "low": l, "close": c, "volume": v}


def _make_df(rows):
    return pd.DataFrame(rows, columns=COLS)


def _cluster_bars(n, center=102.5, spread=2.5, vol=2000.0):
    """n bars clustered tightly around `center` ± `spread`.
    tp ≈ center → these bars dominate the value area."""
    rows = []
    for i in range(n):
        c = center + spread * (0.5 if i % 2 == 0 else -0.5)
        h = c + spread * 0.4
        l = c - spread * 0.4
        rows.append(_bar(c, h, l, c, vol))
    return rows


# ---------------------------------------------------------------------------
# Test 1: close clearly ABOVE value area and ABOVE VWAP → positive forecast > 3
# ---------------------------------------------------------------------------
def test_above_value_gives_positive():
    """
    18 clustered bars around 100–105 (VAL≈100, VAH≈105, vwap≈102.5).
    Final close = 115 (well above VAH=105 AND above vwap≈102.5).
    pen = min(1, (115-105)/va_width) → raw positive; scaled forecast > 3.
    """
    rows = _cluster_bars(19, center=102.5, spread=2.5, vol=2000.0)
    # Final bar: close well above VAH, above VWAP
    rows.append(_bar(115.0, 117.0, 113.0, 115.0, 500.0))
    assert len(rows) == 20

    df = _make_df(rows)
    rule = VolumeProfileRule()
    f = rule.forecast(df)
    assert f > 3.0 and f <= 20.0, f"Expected above-value positive in (3, 20], got {f}"


# ---------------------------------------------------------------------------
# Test 2: close clearly BELOW value area and BELOW VWAP → negative forecast < -3
# ---------------------------------------------------------------------------
def test_below_value_gives_negative():
    """
    18 clustered bars around 100–105 (VAL≈100, VAH≈105, vwap≈102.5).
    Final close = 90 (well below VAL=100 AND below vwap≈102.5).
    pen = min(1, (100-90)/va_width) → raw negative; scaled forecast < -3.
    """
    rows = _cluster_bars(19, center=102.5, spread=2.5, vol=2000.0)
    # Final bar: close well below VAL, below VWAP
    rows.append(_bar(90.0, 92.0, 88.0, 90.0, 500.0))
    assert len(rows) == 20

    df = _make_df(rows)
    rule = VolumeProfileRule()
    f = rule.forecast(df)
    assert f < -3.0 and f >= -20.0, f"Expected below-value negative in [-20, -3), got {f}"


# ---------------------------------------------------------------------------
# Test 3: close INSIDE value area near VWAP → weak signal |forecast| < 3
# ---------------------------------------------------------------------------
def test_inside_value_is_weak():
    """
    Final close = 102.5 (right at VWAP, inside VA).
    Inside-VA branch: raw = 0.25 * (close - vwap) / va_width ≈ 0 → |forecast| ≈ 0 < 3.
    """
    rows = _cluster_bars(19, center=102.5, spread=2.5, vol=2000.0)
    # Final bar: close at VWAP inside VA
    rows.append(_bar(102.5, 104.0, 101.0, 102.5, 1000.0))
    assert len(rows) == 20

    df = _make_df(rows)
    rule = VolumeProfileRule()
    f = rule.forecast(df)
    assert abs(f) < 3.0, f"Expected weak inside-value signal |f| < 3, got {f}"


# ---------------------------------------------------------------------------
# Test 4: too few bars → 0.0, no exception
# ---------------------------------------------------------------------------
def test_short_data_returns_zero():
    """len(df) < MIN_BARS (20) → must return 0.0 without raising."""
    rows = _cluster_bars(10)   # only 10 bars, well below MIN_BARS=20
    df = _make_df(rows)
    rule = VolumeProfileRule()
    f = rule.forecast(df)
    assert f == 0.0, f"Expected 0.0 for short data, got {f}"


# ---------------------------------------------------------------------------
# Test 5: all volume == 0 → 0.0, no exception
# ---------------------------------------------------------------------------
def test_zero_volume_returns_zero():
    """Enough bars but volume is all zero → VWAP sum is 0 → return 0.0."""
    rows = [_bar(102.5, 105.0, 100.0, 102.5, 0.0) for _ in range(20)]
    df = _make_df(rows)
    rule = VolumeProfileRule()
    f = rule.forecast(df)
    assert f == 0.0, f"Expected 0.0 for zero-volume data, got {f}"


# ---------------------------------------------------------------------------
# Test 6: extreme close far beyond value area → result within [-20, 20]
# ---------------------------------------------------------------------------
def test_output_always_capped():
    """Close = 10_000 (absurd, far above any VA upper edge) → pen=1.0 → raw=1.0
    → scale_forecast(1.0, 20.0) = 20.0 → cap_forecast → 20.0 (within bounds)."""
    rows = _cluster_bars(19, center=102.5, spread=2.5, vol=2000.0)
    rows.append(_bar(10000.0, 10001.0, 9999.0, 10000.0, 500.0))
    assert len(rows) == 20

    df = _make_df(rows)
    rule = VolumeProfileRule()
    f = rule.forecast(df)
    assert f == 20.0, f"Expected exactly 20.0 at the cap, got {f}"
