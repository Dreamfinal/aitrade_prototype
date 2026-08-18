"""indicators.py — P1 catalog: RSI, SMA20/50, EMA20, MACD, Bollinger, ATR14, ADX14.

Implemented in plain pandas (Wilder smoothing for RSI/ATR/ADX). TEST_PLAN §0 asks
for *property* tests precisely so the impl can vary without breaking — plain pandas
is version-proof and avoids an extra dep vs pandas-ta-classic (which P3 will still
want for candlestick/chart patterns). Requires pandas+numpy (owner-gated install).
"""
import numpy as np
import pandas as pd

ATR_LEN = 14
ADX_LEN = 14


def _rsi(close, n=14):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / n, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / n, adjust=False).mean()
    rs = avg_gain / avg_loss
    rsi = 100 - 100 / (1 + rs)
    rsi[(avg_gain == 0) & (avg_loss == 0)] = np.nan   # flat market -> undefined
    return rsi


def _atr(high, low, close, n=14):
    prev = close.shift(1)
    tr = pd.concat([(high - low), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def _adx(high, low, close, n=14):
    """Return (adx, plus_di, minus_di) — P3 exposes the DIs the classifier needs."""
    up = high.diff()
    down = -low.diff()
    plus_dm = ((up > down) & (up > 0)) * up
    minus_dm = ((down > up) & (down > 0)) * down
    atr = _atr(high, low, close, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        plus_di = 100 * plus_dm.ewm(alpha=1 / n, adjust=False).mean() / atr
        minus_di = 100 * minus_dm.ewm(alpha=1 / n, adjust=False).mean() / atr
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return dx.ewm(alpha=1 / n, adjust=False).mean(), plus_di, minus_di


def _stoch(high, low, close, k=14, d=3, smooth_k=3):
    """Slow stochastic %K/%D — mirrors pandas-ta-classic (raw %K -> SMA smooth_k -> SMA d)."""
    ll = low.rolling(k).min()
    hh = high.rolling(k).max()
    rng = (hh - ll).replace(0, np.nan)        # flat window -> undefined, not div-by-zero
    raw_k = 100 * (close - ll) / rng
    sk = raw_k.rolling(smooth_k).mean()
    sd = sk.rolling(d).mean()
    return sk, sd


def _obv(close, volume):
    """On-Balance Volume. Seed first bar = +volume[0] to match the oracle's absolute level
    (level is arbitrary; only the slope carries signal)."""
    direction = np.sign(close.diff())
    direction.iloc[0] = 1.0
    return (direction * volume).cumsum()


def compute(df):
    """Return df with the full P1 indicator catalog appended (IND-7)."""
    out = df.copy()
    close, high, low = out["close"], out["high"], out["low"]
    out["RSI"] = _rsi(close)
    out["SMA20"] = close.rolling(20).mean()
    out["SMA50"] = close.rolling(50).mean()
    out["EMA20"] = close.ewm(span=20, adjust=False).mean()
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    out["MACD"] = ema12 - ema26
    mid = out["SMA20"]
    std = close.rolling(20).std(ddof=0)
    out["BB_mid"] = mid
    out["BB_upper"] = mid + 2 * std
    out["BB_lower"] = mid - 2 * std
    out["ATR14"] = _atr(high, low, close, ATR_LEN)
    adx, plus_di, minus_di = _adx(high, low, close, ADX_LEN)
    out["ADX14"] = adx
    out["PLUS_DI"] = plus_di
    out["MINUS_DI"] = minus_di
    out["STOCH_K"], out["STOCH_D"] = _stoch(high, low, close)
    out["OBV"] = _obv(close, out["volume"])
    return out


def _scalar(v):
    """Last-row indicator -> float or None (NaN/short-history -> None, classifier-safe)."""
    return None if pd.isna(v) else float(v)


def summarize(df):
    """Reduce OHLCV -> the scalars ta_advisor/analyze/classifier need."""
    ind = compute(df)
    last = ind.iloc[-1]
    vol = ind["volume"]
    med = vol.tail(20).median()
    atr = last["ATR14"]
    return {
        "price": float(last["close"]),
        "atr": float(atr) if pd.notna(atr) else 0.0,
        "rsi": _scalar(last["RSI"]),
        "volume_ok": bool(pd.notna(med) and med > 0 and last["volume"] >= 0.3 * med),
        "bars": len(df),
        # P3 classifier inputs
        "adx": _scalar(last["ADX14"]),
        "plus_di": _scalar(last["PLUS_DI"]),
        "minus_di": _scalar(last["MINUS_DI"]),
        "stoch_k": _scalar(last["STOCH_K"]),
        "stoch_d": _scalar(last["STOCH_D"]),
        "obv": _scalar(last["OBV"]),
    }
