"""Volume Profile / VWAP rule — value/acceptance detector for XAUUSD.

Measures where the market has spent the most time/volume (value area) and
whether the current close has accepted above or below that zone:
  - Above VAH and above VWAP (bullish): smart money has accepted higher prices.
  - Below VAL and below VWAP (bearish): smart money has accepted lower prices.
  - Inside value area (neutral/weak): price within accepted range — no clear edge.

Output is a Carver forecast in [-20, +20]:
  + = follow smart money up (bullish), − = down, ~0 = unclear (stay flat).

# ponytail: single-window fixed-bin histogram, not a full Market Profile session chart;
# upgrade to session-based TPO profile or adaptive bin count if Wave5 backtest shows
# the fixed 24-bin resolution misses key price levels at XAUUSD scale.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from smartmoney.base import cap_forecast, scale_forecast

# ---------------------------------------------------------------------------
# Constants — round, defensible starting points; Wave5 walk-forward will tune.
# LOOKBACK=20: ~1 month of daily bars captures a complete Market Profile cycle.
# VALUE_AREA_PCT=0.70: standard 70% value area (industry convention for MP).
# BINS=24: enough resolution to find POC without over-fitting sparse daily data.
# SCALAR=20.0: raw in [-1,1] -> forecast in [-20,20] at extremes.
# MIN_BARS=LOOKBACK: need at least a full window before the signal is meaningful.
# ---------------------------------------------------------------------------
LOOKBACK = 20
VALUE_AREA_PCT = 0.70
BINS = 24
SCALAR = 20.0
MIN_BARS = LOOKBACK

_OHLCV = ["open", "high", "low", "close", "volume"]


@dataclass
class VolumeProfileRule:
    name: str = "volume_profile"

    def forecast(self, df: pd.DataFrame) -> float:
        """Compute volume profile / VWAP signal; return capped Carver forecast."""
        # Step 1: drop NaN rows; guard minimum length
        data = df[_OHLCV].dropna()
        if len(data) < MIN_BARS:
            return 0.0

        # Step 2: use the last LOOKBACK bars as the analysis window
        window = data.iloc[-LOOKBACK:]

        high = window["high"].to_numpy(dtype=float)
        low = window["low"].to_numpy(dtype=float)
        close = window["close"].to_numpy(dtype=float)
        volume = window["volume"].to_numpy(dtype=float)

        # Step 3: VWAP — typical price weighted by volume
        tp = (high + low + close) / 3.0
        total_vol = float(volume.sum())
        if total_vol <= 0.0:
            # Volume rule: without volume there is no value read
            return 0.0
        vwap = float((tp * volume).sum() / total_vol)

        # Step 4: Volume profile — build histogram of volume by price
        price_min = float(low.min())
        price_max = float(high.max())
        if price_max <= price_min:
            return 0.0

        # Build BINS equal-width bins; each bar's volume goes to bin of its tp
        bin_edges = np.linspace(price_min, price_max, BINS + 1)
        bin_vol = np.zeros(BINS, dtype=float)

        for i in range(len(tp)):
            # Find which bin tp[i] falls into (clip to valid range)
            idx = int(np.searchsorted(bin_edges[1:], tp[i], side="left"))
            idx = min(idx, BINS - 1)
            bin_vol[idx] += volume[i]

        # POC = bin with most volume
        poc_idx = int(np.argmax(bin_vol))

        # Expand value area outward from POC until cumulative vol ≥ 70% of total
        va_indices = {poc_idx}
        cumulative = bin_vol[poc_idx]
        target = VALUE_AREA_PCT * total_vol

        lo_ptr = poc_idx - 1
        hi_ptr = poc_idx + 1

        while cumulative < target:
            lo_vol = bin_vol[lo_ptr] if lo_ptr >= 0 else -1.0
            hi_vol = bin_vol[hi_ptr] if hi_ptr < BINS else -1.0

            if lo_vol < 0 and hi_vol < 0:
                # No more bins to add
                break

            if hi_vol >= lo_vol:  # tie -> extend upward (Market Profile convention)
                va_indices.add(hi_ptr)
                cumulative += hi_vol
                hi_ptr += 1
            else:
                va_indices.add(lo_ptr)
                cumulative += lo_vol
                lo_ptr -= 1

        val_bin = min(va_indices)
        vah_bin = max(va_indices)
        val = float(bin_edges[val_bin])       # lower edge of lowest VA bin
        vah = float(bin_edges[vah_bin + 1])   # upper edge of highest VA bin
        va_width = vah - val

        if va_width <= 0.0:
            return 0.0

        # Step 5: signal from the latest close
        last_close = float(close[-1])

        if last_close > vah and last_close > vwap:
            # Above value (bullish): price accepted above value area
            pen = min(1.0, (last_close - vah) / va_width)
            raw = +pen
        elif last_close < val and last_close < vwap:
            # Below value (bearish): price accepted below value area
            pen = min(1.0, (val - last_close) / va_width)
            raw = -pen
        else:
            # Inside value area (weak): damped VWAP tilt
            raw = 0.25 * (last_close - vwap) / va_width

        # Step 6: scale and cap
        return cap_forecast(scale_forecast(raw, SCALAR))
