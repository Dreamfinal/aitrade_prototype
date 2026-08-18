"""Shared fixtures/helpers for the P5 signal suite (SIG-* / SIG-ST-* / SIG-PUSH- / SIG-RUN-).

LLM-free, net-free: every builder is plain data. `signals/` is NOT imported here so
this module stays loadable even while the impl is still red (collection of the test
files themselves errors on the missing `signals/` package — that is the intended red).
"""
from config import DISCLAIMER

TYPES = ("price_level", "sentiment_flip", "ta_situation_change", "confidence_threshold")


def state(price=104_000, entry=100_000, target=108_000, stop_loss=96_000,
          confidence=0.8, label="bullish", situation="trending-up"):
    """One coin's analysis snapshot (the flat dict `evaluate` consumes).

    Defaults sit *inside* the (stop_loss, target) band with price=104k, so the baseline
    fires nothing on its own — each test nudges exactly the field it is probing.
    `price` is the assumed field name for current market price (orchestration maps it
    from analyze_coin's indicators["price"]/["close"] — see the reply to Rey).
    """
    return {"price": price, "entry": entry, "target": target, "stop_loss": stop_loss,
            "confidence": confidence, "label": label, "situation": situation}


def cfg(price_level=True, sentiment_flip=True, ta_situation_change=True,
        confidence_threshold=True, confidence_min=0.5):
    """Explicit per-type trigger config."""
    return {"triggers": {"price_level": price_level, "sentiment_flip": sentiment_flip,
                         "ta_situation_change": ta_situation_change,
                         "confidence_threshold": confidence_threshold},
            "confidence_min": confidence_min}


ALL_ON = {"triggers": "all", "confidence_min": 0.5}     # default-all-on shorthand
ALL_OFF = cfg(False, False, False, False)


def signal(coin="BTC", type="price_level", confidence=0.8):
    """A ready-made Signal dict (for the push/run suites that don't call evaluate)."""
    return {"coin": coin, "type": type, "message_th": f"{coin} แตะระดับราคาเป้าหมาย",
            "numbers": {"price": 110_000, "target": 108_000},
            "confidence": confidence, "disclaimer": DISCLAIMER}


def assert_numbers_traced(sig, current, config=None):
    """INV-3: every number shown in a Signal must trace back to input data (or the
    configured threshold) — nothing fabricated. Mirrors the news/deepdive trace tests."""
    nums = sig["numbers"]
    assert isinstance(nums, dict) and nums, f"numbers must be a non-empty dict: {sig}"
    allowed = {v for v in current.values()
               if isinstance(v, (int, float)) and not isinstance(v, bool)}
    if config and isinstance(config.get("confidence_min"), (int, float)):
        allowed.add(config["confidence_min"])
    for v in nums.values():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            assert v in allowed, f"fabricated number {v!r} not traceable to {allowed}"
