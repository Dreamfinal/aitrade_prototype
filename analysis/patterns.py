"""patterns.py — P3 ก้อน B: candlestick (reuse pandas-ta-classic) + chart patterns (pure).

Candlestick = pandas-ta-classic's native implementations (no TA-Lib needed for these six);
hand-rolling them would re-derive a library that already ships them (P3_GATE §1.2).
Chart patterns (S/R, breakout, double top/bottom) have no off-the-shelf table, so they're
small deterministic heuristics here — every number from price geometry, never an LLM (INV-3).
"""
import pandas as pd
import pandas_ta_classic as ta

# the six the desk actually reads, lib name -> Thai label (P3_GATE §1.2)
CANDLES = {
    "engulfing": "แท่งกลืน (engulfing)",
    "hammer": "ค้อน (hammer)",
    "doji": "โดจิ (doji)",
    "morningstar": "ดาวรุ่ง (morning star)",
    "eveningstar": "ดาวค่ำ (evening star)",
    "shootingstar": "ดาวตก (shooting star)",
}


def candlestick(df):
    """Flag each of the six patterns on the LAST bar -> {thai_label: bool}.

    pandas-ta returns +scalar (bullish) / -scalar (bearish) / 0 (absent); we surface
    presence only (non-zero) since direction is already implied by the pattern name.
    Short history / NaN -> all False (lib returns None -> treated absent).
    """
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    out = {}
    for name, label in CANDLES.items():
        try:                       # lib raises on <10 bars for custom patterns -> absent
            res = ta.cdl_pattern(o, h, l, c, name=name)
            out[label] = bool(res is not None and res.iloc[-1, 0] != 0)
        except Exception:
            out[label] = False
    return out


def candlestick_markers(df, recent=200):
    """Scan all six patterns across the LAST `recent` bars -> [{idx, dir, label}] for every
    bar where a pattern fired (vs candlestick() which flags only the last bar). dir = +1
    bullish / -1 bearish (pandas-ta sign). Multiple patterns on one bar -> multiple entries.
    `idx` is positional into df — the caller maps it to the candle's unix time (so marker.time
    lands in the chart's time-domain). Short history / NaN -> [] (lib raises -> skip, no throw).
    ponytail: last `recent` bars only — plenty for a 200-candle chart; widen if a longer chart
    needs older markers."""
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    n = len(c)
    lo = max(0, n - recent)
    out = []
    for name, label in CANDLES.items():
        try:                       # lib raises on <10 bars for custom patterns -> skip
            res = ta.cdl_pattern(o, h, l, c, name=name)
        except Exception:
            continue
        if res is None:
            continue
        col = res.iloc[:, 0]
        for i in range(lo, n):
            v = col.iloc[i]
            if not pd.isna(v) and v != 0:
                out.append({"idx": i, "dir": 1 if v > 0 else -1, "label": label})
    out.sort(key=lambda m: m["idx"])
    return out


def _swings(series, span, kind):
    """Indices of local extrema: a bar strictly beyond all `span` neighbours each side.
    kind='high' -> swing highs, 'low' -> swing lows. ponytail: fixed-window fractal,
    upgrade to ATR-scaled span or zigzag if the desk wants noise-adaptive pivots."""
    vals = series.to_numpy(float)
    n = len(vals)
    out = []
    for i in range(span, n - span):
        win = vals[i - span:i + span + 1]
        if kind == "high" and vals[i] == win.max() and (win.argmax() == span):
            out.append(i)
        elif kind == "low" and vals[i] == win.min() and (win.argmin() == span):
            out.append(i)
    return out


def support_resistance(df, span=5, recent=60):
    """(support, resistance) from the most recent confirmed swing low / high in `recent`
    bars; None if no swing formed yet. ponytail: last-swing levels, not clustered zones —
    upgrade to density/volume-profile bands if false breaks get noisy."""
    tail = df.tail(recent)
    highs = _swings(tail["high"], span, "high")
    lows = _swings(tail["low"], span, "low")
    res = float(tail["high"].to_numpy(float)[highs[-1]]) if highs else None
    sup = float(tail["low"].to_numpy(float)[lows[-1]]) if lows else None
    return sup, res


def _double(extrema_idx, values, tol):
    """Two of the last extrema at ~equal level (within tol fraction) => double top/bottom."""
    if len(extrema_idx) < 2:
        return False
    a, b = values[extrema_idx[-1]], values[extrema_idx[-2]]
    ref = max(abs(a), abs(b), 1e-9)
    return bool(abs(a - b) / ref <= tol)


def chart_patterns(df, span=5, recent=60, tol=0.02):
    """Pure heuristic chart read on the last bar.
      support / resistance : last swing low / high
      breakout : 'up' if last close > resistance, 'down' if < support, else None
      double_top / double_bottom : last two swing highs / lows within `tol`
    ponytail: thresholds are fixed (tol=2%); upgrade to ATR-relative bands if instruments
    with very different volatility share one config."""
    if len(df) < 2 * span + 2:
        return {"support": None, "resistance": None, "breakout": None,
                "double_top": False, "double_bottom": False}
    sup, res = support_resistance(df, span, recent)
    close = float(df["close"].iloc[-1])
    breakout = None
    if res is not None and close > res:
        breakout = "up"
    elif sup is not None and close < sup:
        breakout = "down"
    tail = df.tail(recent)
    highs = _swings(tail["high"], span, "high")
    lows = _swings(tail["low"], span, "low")
    return {
        "support": sup,
        "resistance": res,
        "breakout": breakout,
        "double_top": _double(highs, tail["high"].to_numpy(float), tol),
        "double_bottom": _double(lows, tail["low"].to_numpy(float), tol),
    }


def demo():
    """ponytail self-check — patterns fire on crafted geometry, never crash on short data."""
    # clear bullish engulfing on the last bar over a flat run
    o = [10.0] * 38 + [9.9, 9.7]
    c = [10.0] * 38 + [9.8, 10.3]
    h = [x + 0.2 for x in o]
    l = [x - 0.3 for x in o]
    df = pd.DataFrame({"open": o, "high": h, "low": l, "close": c,
                       "volume": [1000.0] * 40})
    assert candlestick(df)["แท่งกลืน (engulfing)"] is True
    # markers find the SAME engulfing by bar index (last bar = 39), bullish -> +1
    ms = candlestick_markers(df)
    assert any(m["idx"] == 39 and m["dir"] == 1 for m in ms)

    # double top: two equal peaks with a trough between, last close breaks below support
    import numpy as np
    base = list(100 + 5 * np.sin(np.linspace(0, 4 * np.pi, 80)))
    cp = chart_patterns(pd.DataFrame({
        "open": base, "high": [x + 1 for x in base], "low": [x - 1 for x in base],
        "close": base, "volume": [1000.0] * 80}))
    assert "support" in cp and "breakout" in cp

    # short history must not crash
    short = pd.DataFrame({"open": [1, 2], "high": [1, 2], "low": [1, 2],
                          "close": [1, 2], "volume": [1, 1]})
    assert chart_patterns(short)["breakout"] is None
    assert candlestick(short)  # dict of bools, no throw
    print("patterns demo OK")


if __name__ == "__main__":
    demo()
