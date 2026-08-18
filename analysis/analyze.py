"""analyze.py — analyse one coin -> structured result.

Wires data -> indicators -> ta_advisor (numbers) -> llm (prose only). fetcher and
indicators_fn are injected so this module (and its tests) need no network/pandas.
INV-3/AN-3: entry/target/SL/RR come straight from ta_advisor, never from the LLM.
"""
import time

from config import DEFAULT_ENGINE, DEFAULT_MODEL, DISCLAIMER
from analysis.llm import narrate
from analysis.ta_advisor import VERDICT_TRADE, VERDICT_WAIT, compute_levels, ta_full


def _no_data(coin, now, engine=DEFAULT_ENGINE):
    return {
        "coin": coin,
        "verdict": "ข้อมูลไม่พอ",       # AN-4: analysable-failure, not an exception
        "score": None,
        "entry": None, "target": None, "stop_loss": None, "RR": None,
        "confidence": 0.0,
        "sources": ["Bitkub"],
        "commentary": "ดึงข้อมูลเหรียญนี้ไม่ได้ ข้ามไปก่อน",
        "disclaimer": DISCLAIMER,
        "engine": engine,          # ET-3/ET-7: echo which engine ran (None-data path too)
        "ts": now,
    }


def _empty(df):
    if df is None:
        return True
    if hasattr(df, "empty"):       # pandas DataFrame
        return df.empty
    return len(df) == 0


def analyze_coin(coin, *, fetcher, indicators_fn, model=DEFAULT_MODEL,
                 llm_client=None, k=2.0, r=2.0, now=None, engine=DEFAULT_ENGINE,
                 env_fn=None):
    now = time.time() if now is None else now
    try:
        df = fetcher(coin)
    except Exception:
        df = None
    if _empty(df):
        return _no_data(coin, now, engine)

    ind = indicators_fn(df)        # {price, atr, rsi, volume_ok, ...}
    lv = compute_levels(ind["price"], ind["atr"], k=k, r=r,
                        volume_ok=ind.get("volume_ok", True))

    # Layer B (MT5 pivot §2): wrap a `trade` verdict in the market-environment guards.
    # env_fn(df, levels) -> EnvDecision | None; injected only for MT5 markets (crypto passes
    # None, so this is a pure no-op and the 6 guards never run / never break the crypto path).
    env = env_fn(df, lv) if (env_fn is not None and lv.verdict == VERDICT_TRADE) else None
    verdict = env.verdict_mod if (env is not None and env.verdict_mod == VERDICT_WAIT) else lv.verdict

    # confidence: simple deterministic proxy (RSI distance from 50), honest band only
    rsi = ind.get("rsi")
    confidence = round(min(abs((rsi or 50) - 50) / 50, 1.0), 2)
    score = None if rsi is None else round(rsi, 1)

    structured = {
        "coin": coin, "verdict": verdict, "entry": lv.entry,
        "stop_loss": lv.stop_loss, "target": lv.target, "RR": lv.rr,
        "rsi": rsi,
    }
    commentary = narrate(structured, model, client=llm_client)

    return {
        "coin": coin,
        "verdict": verdict,                # post-env verdict ('รอ' if a guard vetoed)
        "score": score,
        "entry": lv.entry,
        "target": lv.target,
        "stop_loss": lv.stop_loss,
        "RR": lv.rr,
        "confidence": confidence,
        "sources": ["Bitkub", "pandas-ta-classic"],
        "commentary": commentary,          # text only — no numbers trusted from here
        "disclaimer": DISCLAIMER,          # AN-2 / INV-2
        "engine": engine,                  # ET-3/ET-7: which engine produced these numbers
        "is_trade": verdict == VERDICT_TRADE,
        # Layer B trace: None on the crypto path, else {verdict_mod, size_mult, reasons}
        "env": (env.__dict__ if env is not None else None),
        "ta_full": ta_full(ind, df),       # P3 §1.5: pure-compute TA read (situation/techniques/patterns)
        # P3 §4(ก): expose the scalar indicators so deep-dive's _KEY_NUMBERS finds them
        # (otherwise key_numbers is empty on the live path). `close` aliases ind["price"].
        "indicators": {**ind, "close": ind["price"]},
        "ts": now,
    }
