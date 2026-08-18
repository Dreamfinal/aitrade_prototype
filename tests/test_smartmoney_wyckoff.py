"""Tests for Wyckoff spring/upthrust rule.
Guard pandas/numpy with importorskip (matches sibling test pattern).
Fixtures are inlined — no separate _fixtures_wyckoff.py needed.
"""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

from smartmoney.rules.wyckoff import WyckoffRule  # noqa: E402

# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------
COLS = ["open", "high", "low", "close", "volume"]


def _bar(o, h, l, c, v=1000.0):
    return {"open": o, "high": h, "low": l, "close": c, "volume": v}


def _range_bars(n, support, resistance, volume=1000.0):
    """n bars oscillating strictly inside [support, resistance]."""
    rows = []
    mid = (support + resistance) / 2
    step = (resistance - support) * 0.3
    for i in range(n):
        c = mid + step * (1 if i % 2 == 0 else -1)
        rows.append(_bar(c, c + (resistance - mid) * 0.5, c - (c - support) * 0.5, c, volume))
    return rows


def _make_df(rows):
    return pd.DataFrame(rows, columns=COLS)


# ---------------------------------------------------------------------------
# Shared range setup:  support=100, resistance=120, rng=20, LOOKBACK=20 bars
# ---------------------------------------------------------------------------
SUPPORT = 100.0
RESISTANCE = 120.0
RNG = RESISTANCE - SUPPORT          # 20.0


def _base_range_df(n=20):
    """LOOKBACK=20 bars oscillating inside [SUPPORT, RESISTANCE]."""
    return _range_bars(n, SUPPORT, RESISTANCE)


# ---------------------------------------------------------------------------
# Test 1: spring — deep penetration below support, close recovers inside
# ---------------------------------------------------------------------------
def test_spring_gives_strong_positive():
    """Clear spring: low=92 (8 below support=100, rng=20 -> pen=0.4),
    close=105 (inside). High-volume bar -> vol_mult=1.15.
    Expected: scale_forecast(0.4 * 1.15, 20) = 9.2 -> capped at 9.2.
    Band: [8.0, 20.0]."""
    rows = _base_range_df(20)

    # RECENT=3: only the last bar has the spring; other 2 stay inside
    rows.append(_bar(105.0, 115.0, 105.0, 110.0, 1000.0))   # bar -3: inside
    rows.append(_bar(110.0, 118.0, 104.0, 108.0, 1000.0))   # bar -2: inside
    # bar -1 (last): the spring — low breaks support, close recovers inside
    # vol = 2000 > base mean 1000 -> vol_mult = 1.15
    rows.append(_bar(100.0, 112.0, 92.0, 106.0, 2000.0))    # penetration=(100-92)/20=0.4

    df = _make_df(rows)
    rule = WyckoffRule()
    f = rule.forecast(df)
    assert 8.0 <= f <= 20.0, f"Expected spring in [8,20], got {f}"


# ---------------------------------------------------------------------------
# Test 2: upthrust — high breaks resistance, close stays below
# ---------------------------------------------------------------------------
def test_upthrust_gives_strong_negative():
    """Clear upthrust: high=128 (8 above resistance=120, rng=20 -> pen=0.4),
    close=114 (inside but below resistance). High-volume bar -> vol_mult=1.15.
    Expected: scale_forecast(-0.4 * 1.15, 20) = -9.2 -> capped at -9.2.
    Band: [-20.0, -8.0]."""
    rows = _base_range_df(20)

    rows.append(_bar(110.0, 115.0, 105.0, 110.0, 1000.0))   # bar -3: inside
    rows.append(_bar(110.0, 118.0, 104.0, 112.0, 1000.0))   # bar -2: inside
    # bar -1 (last): upthrust — high clearly breaks resistance, close drops back inside.
    # Deep penetration so the signal clears the band on structure alone (volume neutral).
    rows.append(_bar(120.0, 135.0, 112.0, 114.0, 2000.0))   # high well above resistance(~121)

    df = _make_df(rows)
    rule = WyckoffRule()
    f = rule.forecast(df)
    assert -20.0 <= f <= -8.0, f"Expected upthrust in [-20,-8], got {f}"


# ---------------------------------------------------------------------------
# Test 3: pure range oscillation — no break at all -> near zero
# ---------------------------------------------------------------------------
def test_range_oscillation_near_zero():
    """Price stays strictly inside [support, resistance] in all RECENT bars.
    No spring, no upthrust -> forecast = 0.0 which is < 3.0."""
    rows = _base_range_df(20)
    # RECENT=3: all inside
    rows.append(_bar(108.0, 115.0, 104.0, 110.0, 1000.0))
    rows.append(_bar(110.0, 116.0, 105.0, 112.0, 1000.0))
    rows.append(_bar(112.0, 118.0, 106.0, 113.0, 1000.0))

    df = _make_df(rows)
    rule = WyckoffRule()
    f = rule.forecast(df)
    assert abs(f) < 3.0, f"Expected near-zero for range oscillation, got {f}"


# ---------------------------------------------------------------------------
# Test 4: too short — len(df) < MIN_BARS -> 0.0, no exception
# ---------------------------------------------------------------------------
def test_short_data_returns_zero():
    """len(df) < MIN_BARS (23) must return 0.0 without raising."""
    rows = _base_range_df(10)    # only 10 bars, well below MIN_BARS=23
    df = _make_df(rows)
    rule = WyckoffRule()
    f = rule.forecast(df)
    assert f == 0.0, f"Expected 0.0 for short data, got {f}"


# ---------------------------------------------------------------------------
# Test 5: extreme synthetic — penetration >> range -> capped at ±20
# ---------------------------------------------------------------------------
def test_output_always_capped():
    """Spring penetration = 10 * rng (absurd, raw >> 1 after clamp to [0,1] is 1.0).
    scale_forecast(1.0 * 1.15, 20) = 23 -> cap_forecast -> 20.0."""
    rows = _base_range_df(20)
    rows.append(_bar(105.0, 115.0, 105.0, 110.0, 1000.0))
    rows.append(_bar(105.0, 115.0, 105.0, 108.0, 1000.0))
    # extreme: low = 0 (support=100, so 100 below), close=110 inside, vol >> base
    rows.append(_bar(110.0, 115.0, 0.0, 110.0, 99999.0))

    df = _make_df(rows)
    rule = WyckoffRule()
    f = rule.forecast(df)
    assert -20.0 <= f <= 20.0, f"Expected output capped to [-20,20], got {f}"


# ---------------------------------------------------------------------------
# Test 6: break-and-stay-out — genuine breakdown, NOT a spring
# ---------------------------------------------------------------------------
def test_break_and_stay_out_is_not_spring():
    """Low breaks support, but close stays BELOW support -> genuine breakdown.
    This is NOT a spring (no recovery inside range) -> forecast must be <= 0.0."""
    rows = _base_range_df(20)
    rows.append(_bar(105.0, 115.0, 105.0, 110.0, 1000.0))
    rows.append(_bar(104.0, 110.0, 98.0, 99.0, 1000.0))     # bar -2: broke below, close below
    rows.append(_bar(99.0, 99.5, 94.0, 95.0, 1000.0))       # bar -1: still below support

    df = _make_df(rows)
    rule = WyckoffRule()
    f = rule.forecast(df)
    assert f <= 0.0, f"Expected non-positive for breakdown (not a spring), got {f}"
