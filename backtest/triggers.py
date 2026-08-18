"""backtest/triggers.py — long-entry triggers (pure functions on the indicator df at bar i).

Each fires True only at the bar where an EVENT happens (a cross), so entries are selective
events — not the raw signal's 'every bar with volume'. i==0 or any NaN (warmup) -> False.
Used as engine.simulate(entry_trigger=...). with_trend() wraps any trigger with an ADX gate.
"""
import pandas as pd


def _ok(*vals):
    return all(v is not None and not pd.isna(v) for v in vals)


def macd_cross_up(df, i):
    """MACD line crosses up through zero — momentum flips positive."""
    if i == 0:
        return False
    a, b = df["MACD"].iloc[i - 1], df["MACD"].iloc[i]
    return _ok(a, b) and a <= 0 < b


def golden_cross(df, i):
    """SMA20 crosses up through SMA50 — classic trend-start."""
    if i == 0:
        return False
    s20p, s50p = df["SMA20"].iloc[i - 1], df["SMA50"].iloc[i - 1]
    s20, s50 = df["SMA20"].iloc[i], df["SMA50"].iloc[i]
    return _ok(s20p, s50p, s20, s50) and s20p <= s50p and s20 > s50


def price_reclaim_ema(df, i):
    """Close reclaims above EMA20 — short-term momentum turns up."""
    if i == 0:
        return False
    cp, ep = df["close"].iloc[i - 1], df["EMA20"].iloc[i - 1]
    c, e = df["close"].iloc[i], df["EMA20"].iloc[i]
    return _ok(cp, ep, c, e) and cp <= ep and c > e


def rsi_cross_50(df, i):
    """RSI crosses up through 50 — momentum midline."""
    if i == 0:
        return False
    a, b = df["RSI"].iloc[i - 1], df["RSI"].iloc[i]
    return _ok(a, b) and a <= 50 < b


def stoch_cross_oversold(df, i):
    """%K crosses up through %D while in the oversold zone (<30) — bounce setup."""
    if i == 0:
        return False
    kp, dp = df["STOCH_K"].iloc[i - 1], df["STOCH_D"].iloc[i - 1]
    k, d = df["STOCH_K"].iloc[i], df["STOCH_D"].iloc[i]
    return _ok(kp, dp, k, d) and kp <= dp and k > d and k < 30


def fng_below(thr=25.0):
    """Contrarian: enter when the Fear & Greed Index is in fear (< thr). Needs FNG column (altdata)."""
    def f(df, i):
        v = df["FNG"].iloc[i] if "FNG" in df.columns else None
        return _ok(v) and v < thr
    return f


def funding_below(thr=0.0):
    """Contrarian: enter when perp funding < thr (shorts crowded -> squeeze-up odds). Needs FUNDING."""
    def f(df, i):
        v = df["FUNDING"].iloc[i] if "FUNDING" in df.columns else None
        return _ok(v) and v < thr
    return f


def both(*triggers):
    """AND-combine triggers (all must fire)."""
    return lambda df, i: all(t(df, i) for t in triggers)


def with_trend(trigger, min_adx=20.0):
    """Wrap a trigger so it only fires when ADX confirms trend strength (ADX >= min_adx)."""
    def f(df, i):
        adx = df["ADX14"].iloc[i]
        return _ok(adx) and adx >= min_adx and trigger(df, i)
    return f
