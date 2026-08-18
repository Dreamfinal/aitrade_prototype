"""indicators_ta.py — engine 2 (oracle): same P1 catalog via pandas-ta-classic.

Drop-in twin of indicators.py — identical column names + summarize() shape — so the
dashboard can A/B "เคี่ยวเอง (plain pandas)" vs "ซุปสำเร็จ (pandas-ta-classic)".
Same column conventions as engine 1: RSI NaN on flat market, ATR 0 on zero vol.
pandas-ta-classic is MIT (attribution: STATUS.md license list).
"""
import numpy as np
import pandas as pd
import pandas_ta_classic as ta

ATR_LEN = 14
ADX_LEN = 14


def _col(frame, prefix):
    """First column starting with prefix; np.nan if pandas-ta returned None (short history)."""
    if frame is not None:
        for c in frame.columns:
            if c.startswith(prefix):
                return frame[c]
    return np.nan


def compute(df):
    """Return df with the full P1 indicator catalog appended — pandas-ta-classic impl."""
    out = df.copy()
    close, high, low = out["close"], out["high"], out["low"]
    out["RSI"] = ta.rsi(close, length=14)
    out["SMA20"] = ta.sma(close, length=20)
    out["SMA50"] = ta.sma(close, length=50)
    out["EMA20"] = ta.ema(close, length=20)
    out["MACD"] = _col(ta.macd(close), "MACD_")
    bb = ta.bbands(close, length=20, std=2)
    out["BB_lower"] = _col(bb, "BBL_")
    out["BB_mid"] = _col(bb, "BBM_")
    out["BB_upper"] = _col(bb, "BBU_")
    out["ATR14"] = ta.atr(high, low, close, length=ATR_LEN)
    adx = ta.adx(high, low, close, length=ADX_LEN)
    out["ADX14"] = _col(adx, "ADX_")
    out["PLUS_DI"] = _col(adx, "DMP_")
    out["MINUS_DI"] = _col(adx, "DMN_")
    stoch = ta.stoch(high, low, close)
    out["STOCH_K"] = _col(stoch, "STOCHk_")
    out["STOCH_D"] = _col(stoch, "STOCHd_")
    out["OBV"] = ta.obv(close, out["volume"])
    return out


def _scalar(v):
    return None if pd.isna(v) else float(v)


def summarize(df):
    """Reduce OHLCV -> the scalars analyze needs — identical shape to indicators.summarize."""
    ind = compute(df)
    last = ind.iloc[-1]
    med = ind["volume"].tail(20).median()
    atr = last["ATR14"]
    return {
        "price": float(last["close"]),
        "atr": float(atr) if pd.notna(atr) else 0.0,
        "rsi": _scalar(last["RSI"]),
        "volume_ok": bool(pd.notna(med) and med > 0 and last["volume"] >= 0.3 * med),
        "bars": len(df),
        "adx": _scalar(last["ADX14"]),
        "plus_di": _scalar(last["PLUS_DI"]),
        "minus_di": _scalar(last["MINUS_DI"]),
        "stoch_k": _scalar(last["STOCH_K"]),
        "stoch_d": _scalar(last["STOCH_D"]),
        "obv": _scalar(last["OBV"]),
    }


if __name__ == "__main__":  # ponytail: smoke — parity with engine 1, not lib value asserts
    from analysis import indicators
    _close = [float(i) for i in range(1, 80)]
    _df = pd.DataFrame({"open": _close, "high": [c + 1 for c in _close],
                        "low": [c - 1 for c in _close], "close": _close,
                        "volume": [1000.0] * 79})
    cols1, cols2 = set(indicators.compute(_df).columns), set(compute(_df).columns)
    assert cols1 == cols2, f"column mismatch: {cols1 ^ cols2}"
    assert set(summarize(_df)) == set(indicators.summarize(_df)), "summarize keys differ"
    print("OK parity:", sorted(cols2 - set(_df.columns)))
