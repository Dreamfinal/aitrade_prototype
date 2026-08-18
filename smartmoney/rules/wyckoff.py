"""Wyckoff spring/upthrust rule — shakeout/recovery detector for XAUUSD.

Detects a 2-state shakeout/recovery sequence relative to a recent trading range:
  - Spring (bullish): price briefly breaks below support, then closes back inside.
  - Upthrust (bearish): price briefly breaks above resistance, then closes back inside.

Output is a Carver forecast in [-20, +20]:
  + = smart money accumulating (bullish), − = distributing (bearish), ~0 = unclear.

# ponytail: 2-state shakeout/recovery, not full Wyckoff phase machine;
# upgrade to multi-phase SC/AR/ST/SOS if Wave5 backtest shows it underperforms cot-only
"""
from dataclasses import dataclass

import pandas as pd

from smartmoney.base import cap_forecast, scale_forecast

# ---------------------------------------------------------------------------
# Constants — round, defensible starting points; Wave5 walk-forward will tune.
# LOOKBACK=20: ~1 month of daily bars captures a meaningful trading range.
# RECENT=3: spring/upthrust must complete within 3 bars (shakeout, not trend).
# SCALAR=20.0: raw penetration in [0,1] -> forecast in [0,20] at extremes.
# ---------------------------------------------------------------------------
LOOKBACK = 20
RECENT = 3
MIN_BARS = LOOKBACK + RECENT   # 23
SCALAR = 20.0

_OHLCV = ["open", "high", "low", "close", "volume"]


@dataclass
class WyckoffRule:
    name: str = "wyckoff"

    def forecast(self, df: pd.DataFrame) -> float:
        """Detect spring or upthrust in df; return capped Carver forecast."""
        # Step 1: drop NaN rows; guard minimum length
        data = df[_OHLCV].dropna()
        if len(data) < MIN_BARS:
            return 0.0

        # Step 2: establish the base range from LOOKBACK bars ending RECENT bars before now
        base = data.iloc[-MIN_BARS:-RECENT]
        support = float(base["low"].min())
        resistance = float(base["high"].max())
        rng = resistance - support
        if rng <= 0.0:
            return 0.0

        # Step 3: examine the RECENT bars
        recent = data.iloc[-RECENT:]
        last_close = float(recent["close"].iloc[-1])

        # Step 4: Spring — broke below support, closed back inside
        recent_low = float(recent["low"].min())
        if recent_low < support and last_close > support:
            penetration = min(1.0, (support - recent_low) / rng)
            raw = +penetration
            vol_mult = _vol_multiplier(recent, base)
            f = scale_forecast(raw * vol_mult, SCALAR)
            return cap_forecast(f)

        # Step 5: Upthrust — broke above resistance, closed back inside
        recent_high = float(recent["high"].max())
        if recent_high > resistance and last_close < resistance:
            penetration = min(1.0, (recent_high - resistance) / rng)
            raw = -penetration
            vol_mult = _vol_multiplier(recent, base)
            f = scale_forecast(raw * vol_mult, SCALAR)
            return cap_forecast(f)

        # Step 6: neither spring nor upthrust (inside or broke-and-stayed-out)
        return 0.0


def _vol_multiplier(recent: pd.DataFrame, base: pd.DataFrame) -> float:
    """Return 1.15 if penetrating bar's volume > base mean; 0.9 otherwise.
    Falls back to 1.0 if volume column is missing, all-NaN, or constant."""
    try:
        base_vols = base["volume"].dropna()
        if base_vols.empty or base_vols.nunique() <= 1:   # missing / constant -> neutral
            return 1.0
        base_mean = float(base_vols.mean())
        # Use the bar with the extreme (lowest low for spring, highest high for upthrust)
        # but volume confirmation is checked on the whole recent window for simplicity.
        recent_vols = recent["volume"].dropna()
        if recent_vols.empty:
            return 1.0
        # Use the bar that set the extreme (max vol in recent as proxy for the shakeout bar)
        peak_vol = float(recent_vols.max())
        return 1.15 if peak_vol > base_mean else 0.9
    except Exception:
        return 1.0
