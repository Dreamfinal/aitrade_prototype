"""smartmoney/evidence.py — Wave 6: gather one live evidence snapshot for Rex to read.

Reuse-only (ponytail): pulls ~300 live XAUUSD bars from the MT5 provider, runs the same
3 rules + combine + sizing as the backtest, and packs the result into a flat dict. NO LLM —
Rex reads this JSON and decides; the numbers all come from formula (data spine, INV-3).

Honest by construction: MT5 down -> {error, flat signal}; COT fetch (live CFTC) failing ->
that rule degrades to 0.0, the rest of the evidence still computes. The `trust` block is the
fixed Wave 5 backtest verdict (engine = weak hint, short side untrustworthy) — not recomputed.
"""
import math
import time

from analysis.indicators import _atr
from data_provider.registry import get_provider
from smartmoney.combine import combine
from smartmoney.rules.cot import CotRule
from smartmoney.rules.volume_profile import VolumeProfileRule
from smartmoney.rules.wyckoff import WyckoffRule
from smartmoney.sizing import Signal, _flat, to_signal

# walk-forward OOS chose COT-weight=2 every split (Wave 5) — not equal-weight.
WEIGHTS = {"cot": 2.0, "wyckoff": 1.0, "volume_profile": 1.0}

# Fixed Wave 5 verdict — the cockpit must frame the engine as a weak hint, not a green light.
TRUST = {
    "headline": "เบาะแสอ่อน — engine ไม่ผ่าน DSR ≥ 0.95 (สูงสุด COT-fade 0.92)",
    "short_side": "ฝั่ง short เชื่อไม่ได้ — backtest ขาดทุน (edge มีแค่ฝั่ง long เกาะเทรนด์)",
    "top_input": "cot (fade commercials)",
}

_DF_RULES = [WyckoffRule(), VolumeProfileRule()]   # df-only; COT fetches its own data


def _sig_dict(s: Signal) -> dict:
    return {"action": s.action, "size": s.size, "entry": s.entry,
            "sl": s.sl, "target": s.target, "rr": s.rr}


def _note(f: float) -> str:
    if f > 1.0:
        return f"เอนขึ้น (+{f:.1f})"
    if f < -1.0:
        return f"เอนลง ({f:.1f})"
    return f"ไม่ชัด ({f:.1f})"


def gather_evidence(symbol: str = "XAUUSD", provider=None, cot_rule=None) -> dict:
    """รวม evidence สด 1 จุดเวลา -> dict ให้ Rex อ่าน+ตัดสิน. provider/cot_rule ฉีดได้ (เทส)."""
    provider = provider or get_provider("metals")
    cot_rule = cot_rule or CotRule()

    df = provider.fetch_ohlcv(symbol, count=300)
    if df is None or len(df) < 2:
        return {"symbol": symbol, "error": "ดึงราคา XAUUSD จาก MT5 ไม่ได้ (terminal ปิดอยู่?)",
                "price": None, "atr": 0.0, "ts": int(time.time()), "rules": [],
                "combined": 0.0, "fdm": 1.0, "weights": dict(WEIGHTS),
                "signal": _sig_dict(_flat()), "trust": dict(TRUST)}

    price = float(df["close"].iloc[-1])
    atr = float(_atr(df["high"], df["low"], df["close"]).iloc[-1])

    # COT is the only rule that hits the network; a CFTC outage degrades it to 0.0, not a crash.
    try:
        cot_f = float(cot_rule.forecast())
        cot_note = _note(cot_f)
    except Exception as e:
        cot_f, cot_note = 0.0, f"ดึง COT ไม่ได้ ({type(e).__name__})"

    forecasts = {"cot": cot_f}
    rules = [{"name": "cot", "forecast": cot_f, "note": cot_note}]
    for r in _DF_RULES:
        f = float(r.forecast(df))
        forecasts[r.name] = f
        rules.append({"name": r.name, "forecast": f, "note": _note(f)})

    res = combine(forecasts, weights=WEIGHTS)
    signal = to_signal(res.combined, df)

    return {
        "symbol": symbol,
        "price": price,
        "atr": atr if math.isfinite(atr) else 0.0,
        "ts": int(time.time()),
        "rules": rules,
        "combined": res.combined,
        "fdm": res.fdm,
        "weights": dict(WEIGHTS),
        "signal": _sig_dict(signal),
        "trust": dict(TRUST),
    }
