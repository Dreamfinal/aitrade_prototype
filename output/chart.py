"""P7 chart overlay assembler — turn an analyze result (BTC.json shape) into the
flat overlay contract the frontend (lightweight-charts) draws on top of the candles.

Pure function, no network/pandas: levels + situation + top-3 techniques + the markers
that actually fired. Honest-empty everywhere — verdict 'รอ' (target/stop_loss/RR = null)
and missing/empty ta_full must yield empties, never raise (Design §10 DoD, SV honest).
"""


def chart_overlay(payload):
    """result payload -> {levels, situation, techniques[:3], patterns:{candlestick[], chart{}}}."""
    payload = payload or {}
    ta = payload.get("ta_full") or {}

    # top-3 techniques by rank (1 = best); tolerate missing ranks -> sink to the end
    techniques = sorted(ta.get("techniques") or [],
                        key=lambda t: t.get("rank", 999))[:3]

    patterns = ta.get("patterns") or {}
    # candlestick: keep only the names that fired (truthy)
    candles = [name for name, hit in (patterns.get("candlestick") or {}).items() if hit]
    # chart S/R/breakout: keep only non-null numeric levels (drop null breakout, bool flags)
    chart = {k: v for k, v in (patterns.get("chart") or {}).items()
             if k in ("support", "resistance", "breakout") and v is not None}

    return {
        "levels": {k: payload.get(k) for k in ("entry", "target", "stop_loss", "RR")},
        "situation": ta.get("situation"),
        "techniques": techniques,
        "patterns": {"candlestick": candles, "chart": chart},
    }
