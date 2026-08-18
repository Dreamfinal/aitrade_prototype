"""Deterministic OHLCV builders for cross-check (§13.5) — >=200 bars, no network.

Not a test module (no test_*/conftest name) so pytest won't collect it; the guarded
test modules importorskip pandas/numpy before importing this. Same data feeds both
engines so any mismatch is a real formula divergence, not input noise (§13).
"""
import numpy as np
import pandas as pd

N = 240  # >= 200: covers SMA50 warmup + Wilder/EMA/ADX double-smoothing convergence (§13.3)


def _frame(close, high, low, volume=None):
    n = len(close)
    volume = [1000.0] * n if volume is None else volume
    return pd.DataFrame({"open": close, "high": high, "low": low,
                         "close": close, "volume": volume})


def uptrend():
    # drift up + small ripple so RSI stays well-defined (not a pinned 100) on both engines
    close = [100.0 + i * 0.5 + np.sin(i / 2.0) for i in range(N)]
    return _frame(close, [c + 1.5 for c in close], [c - 1.5 for c in close])


def downtrend():
    close = [100.0 + (N - i) * 0.5 + np.sin(i / 2.0) for i in range(N)]
    return _frame(close, [c + 1.5 for c in close], [c - 1.5 for c in close])


def volatile():
    # deterministic zigzag + slow drift; real intrabar range so ATR/ADX are non-trivial
    close = [100.0 + 10 * np.sin(i / 3.0) + i * 0.05 for i in range(N)]
    return _frame(close, [c + 2.0 for c in close], [c - 2.0 for c in close])


def flat():
    # high==low==close constant -> zero volatility: ATR=0, BB collapse, RSI/ADX undefined
    # (serves both CC-4 const-close and CC-5 flat-OHLC — same input satisfies both, §13.4)
    close = [100.0] * N
    return _frame(close, close, close)


def golden_series():
    # last close ~100k with mild volatility so atr>0 and volume_ok -> downstream 'trade' (CC-6)
    close = [100_000.0 + 50 * np.sin(i / 4.0) for i in range(N)]
    return _frame(close, [c + 30 for c in close], [c - 30 for c in close])
