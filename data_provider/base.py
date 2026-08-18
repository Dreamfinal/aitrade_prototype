"""Symbol normalisation + a token-bucket rate limiter — both pandas-free so they
stay testable even before the heavy deps land.

Bitkub trap (spike-p0.md §1): market/symbols uses THB_BTC, tradingview/history
wants BTC_THB. Normalise both directions.
"""
from __future__ import annotations   # annotations stay strings -> base.py runtime-pandas-free

import time
from typing import TYPE_CHECKING, Optional, Protocol

if TYPE_CHECKING:                     # type-only; never imported at runtime
    import pandas as pd


class MarketProvider(Protocol):
    """Uniform OHLCV source for analysis/ (MT5 pivot §1). Any provider returns a DataFrame
    shaped exactly like bitkub's — open/high/low/close/volume + DatetimeIndex — so the
    indicators / TA Advisor reuse 0 lines. `count` is the unified bar-count arg (Bitkub
    converts count->days internally)."""
    market: str

    def fetch_ohlcv(self, symbol, resolution: str = "1D",
                    count: int = 300) -> "Optional[pd.DataFrame]": ...

    def get_symbol_info(self, symbol) -> "Optional[dict]": ...


def to_history_symbol(s):
    """Anything ('BTC', 'THB_BTC', 'BTC_THB') -> 'BTC_THB' (tradingview/history)."""
    s = s.upper()
    if "_" not in s:
        return f"{s}_THB"
    a, b = s.split("_", 1)
    return f"{b}_{a}" if a == "THB" else f"{a}_{b}"


def to_market_symbol(s):
    """Anything -> 'THB_BTC' (market/symbols form)."""
    h = to_history_symbol(s)          # COIN_THB
    coin, _ = h.split("_", 1)
    return f"THB_{coin}"


class TokenBucket:
    """Self-throttle below Bitkub's ceiling (Design §4 layer 2). DP-5."""

    def __init__(self, rate=5.0, capacity=5.0, sleep=time.sleep, clock=time.monotonic):
        self.rate = rate
        self.capacity = capacity
        self.tokens = capacity
        self._sleep = sleep
        self._clock = clock
        self._last = clock()

    def take(self, n=1):
        now = self._clock()
        self.tokens = min(self.capacity, self.tokens + (now - self._last) * self.rate)
        self._last = now
        if self.tokens < n:
            wait = (n - self.tokens) / self.rate
            self._sleep(wait)
            self.tokens = 0
            self._last = self._clock()
        else:
            self.tokens -= n
