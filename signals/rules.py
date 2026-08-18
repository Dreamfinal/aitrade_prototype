"""signals/rules.py — pure signal-trigger logic (P5_GATE §1, SV-1).

evaluate(coin, current, prev, config) -> list[Signal]. Deterministic: no I/O, no LLM,
no net. Reads numbers already computed upstream (price/entry/target/SL/confidence +
sentiment label + TA situation) and only compares them — the LLM never invents a signal.
"""
from config import DISCLAIMER

TYPES = ("price_level", "sentiment_flip", "ta_situation_change", "confidence_threshold")


def _enabled(config, t):
    trig = config.get("triggers", {})
    if trig == "all":
        return True
    return bool(trig.get(t)) if isinstance(trig, dict) else False


def _signal(coin, type, message_th, numbers, confidence):
    return {"coin": coin, "type": type, "message_th": message_th,
            "numbers": numbers, "confidence": confidence, "disclaimer": DISCLAIMER}


def evaluate(coin, current, prev, config):
    """Every enabled trigger that fires for this coin this round.

    Level-based (price_level) fires even with prev=None. Shift-based (sentiment_flip,
    ta_situation_change, confidence_threshold) need prev != None AND a changed value;
    prev=None (first round) silences all of them (P5_GATE §1.2).
    """
    out = []
    conf = current.get("confidence")
    cmin = config.get("confidence_min", 0.5)

    # price_level — level-based: price hits the profit target or the stop-loss boundary.
    # entry is reference only (P5_GATE interface #2), not a fire line; inside band = silent.
    if _enabled(config, "price_level"):
        price, target, stop = current.get("price"), current.get("target"), current.get("stop_loss")
        hit_target = target is not None and price is not None and price >= target
        hit_stop = stop is not None and price is not None and price <= stop
        if hit_target or hit_stop:
            nums = {"price": price, ("target" if hit_target else "stop_loss"):
                    (target if hit_target else stop)}
            msg = (f"{coin} แตะระดับราคาเป้าหมาย {target}" if hit_target
                   else f"{coin} หลุดแนวตัดขาดทุน {stop}")
            out.append(_signal(coin, "price_level", msg, nums, conf))

    # shift-based triggers need a previous round to diff against.
    if prev is not None:
        if _enabled(config, "sentiment_flip") and current.get("label") != prev.get("label"):
            out.append(_signal(
                coin, "sentiment_flip",
                f"{coin} sentiment เปลี่ยนจาก {prev.get('label')} เป็น {current.get('label')}",
                {"confidence": conf}, conf))

        if _enabled(config, "ta_situation_change") and current.get("situation") != prev.get("situation"):
            out.append(_signal(
                coin, "ta_situation_change",
                f"{coin} สภาพ TA เปลี่ยนจาก {prev.get('situation')} เป็น {current.get('situation')}",
                {"confidence": conf}, conf))

        if _enabled(config, "confidence_threshold"):
            prev_conf = prev.get("confidence")
            if (prev_conf is not None and conf is not None
                    and (conf >= cmin) != (prev_conf >= cmin)):   # crossed confidence_min
                out.append(_signal(
                    coin, "confidence_threshold",
                    f"{coin} ความเชื่อมั่นข้ามเกณฑ์ {cmin}",
                    {"confidence": conf, "confidence_min": cmin}, conf))
    return out
