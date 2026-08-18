"""chain.py — deep-dive CoT: sequential 3 single-call (Data -> Concept -> Thesis).

P3_GATE §2: reuse analysis/llm.py (no AutoGen, no new dep). Honest by construction
like sentiment.py — the facts (news count, sentiment, TA situation, key numbers)
are OURS and carried through; the LLM only narrates Thai prose. Each stage parses
JSON and retries once on bad JSON; if a stage still fails the chain degrades to an
"unavailable" card (P3_GATE §2.2) instead of raising — render must never crash.

LLM lives on the job side only (compute@refresh -> cache -> read@render, SV-1).
"""
import json
import time
import urllib.request
from pathlib import Path

from config import CACHE_TTL_MIN, DEEPDIVE_CACHE, DEFAULT_MODEL, DISCLAIMER
from analysis.llm import _scrub, _strip_think, endpoint_for   # reuse scrub/think-strip + routing
from output import cache                         # reuse atomic/soft-fail cache (no new cache)
from deepdive import prompts

_STANCES = ("bull", "bear", "neutral")
_CONF = ("ต่ำ", "ปานกลาง", "สูง")
_UNAVAILABLE = "วิเคราะห์เชิงลึกไม่พร้อมในขณะนี้"
# key indicators worth feeding the chain; missing keys just drop out (honest, no crash).
# ponytail: fixed allowlist; add a key here when a new indicator should reach the thesis.
_KEY_NUMBERS = ("close", "rsi", "macd", "macd_signal", "adx", "plus_di",
                "minus_di", "stoch_k", "stoch_d", "obv", "atr")


class _Degrade(Exception):
    """Raised when a stage can't produce valid JSON after one retry."""


def _parse_json(text):
    """Tolerant JSON parse: strip markdown fences, else slice first {...last }."""
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        i, j = text.find("{"), text.rfind("}")
        if 0 <= i < j:
            return json.loads(text[i:j + 1])   # may raise -> caller retries/degrades
        raise


def _ask_json(call, prompt, model):
    """Call the LLM, expect JSON; retry once (firmer prompt) then degrade honest."""
    for attempt in (0, 1):
        p = prompt if attempt == 0 else prompt + "\n\nสำคัญ: ตอบเป็น JSON ที่ถูกต้องเท่านั้น"
        try:
            out = _parse_json(call(p, model))
            if isinstance(out, dict):
                return out
        except Exception:
            pass
    raise _Degrade()


def _ollama_call(prompt, model):
    # ponytail: mirrors sentiment._ollama_call (local Ollama, free-first). Tests inject llm=.
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request(
        f"{endpoint_for(model)}/api/generate", data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return _strip_think(json.loads(r.read().decode())["response"])


# --- the three stages -----------------------------------------------------

def data(coin, *, news, ta_full, indicators, llm, model):
    """Stage 1: assemble OUR facts, let the LLM only summarise them in Thai.
    Numbers come from `news`/`ta_full`/`indicators` — never from the LLM reply."""
    news = news or {}
    ta_full = ta_full or {}
    indicators = indicators or {}
    facts = {
        "coin": coin,
        "news_count": news.get("count", 0),
        "sentiment": news.get("label"),
        "situation": ta_full.get("situation"),
        "key_numbers": {k: indicators[k] for k in _KEY_NUMBERS if k in indicators},
    }
    ta_refs = {
        "situation": ta_full.get("situation"),
        "why": ta_full.get("why"),
        "techniques": [t.get("name") for t in ta_full.get("techniques", []) if t.get("name")],
        "patterns": ta_full.get("patterns", {}),
    }
    out = _ask_json(llm, prompts.data_prompt(facts), model)
    return {
        **facts,                                  # ours wins
        "sources": list(news.get("sources", []) or []),
        "ta_refs": ta_refs,
        "summary": _scrub(str(out.get("summary", ""))).strip(),
    }


def concept(data_out, *, llm, model):
    """Stage 2: drivers + market narrative from the facts."""
    out = _ask_json(llm, prompts.concept_prompt(data_out), model)
    drivers = out.get("drivers", [])
    return {
        "drivers": [_scrub(str(d)) for d in drivers if _scrub(str(d))] if isinstance(drivers, list) else [],
        "narrative": _scrub(str(out.get("narrative", ""))).strip(),
        "_data": data_out,                        # carry facts forward for the card
    }


def thesis(concept_out, *, llm, model):
    """Stage 3: Thai thesis — stance/reasoning/confidence, guarantees scrubbed."""
    out = _ask_json(llm, prompts.thesis_prompt(concept_out), model)
    stance = out.get("stance")
    if stance not in _STANCES:
        stance = "neutral"                        # safe default (mirror sentiment _label_of)
    conf = _scrub(str(out.get("confidence", ""))).strip()
    if conf not in _CONF:
        conf = "ปานกลาง"
    return {
        "stance": stance,
        "reasoning": _scrub(str(out.get("reasoning", ""))).strip(),
        "confidence": conf,
        "disclaimer": DISCLAIMER,
    }


def _unavailable_card(coin, now):
    return {"coin": coin, "state": "unavailable", "stance": None,
            "reasoning_th": _UNAVAILABLE, "confidence": None,
            "data_section": None, "concept_section": None,
            "sources": [], "ta_refs": {}, "disclaimer": DISCLAIMER, "ts": now}


def chain(coin, *, news, ta_full, indicators, llm=None, model=DEFAULT_MODEL, now=None):
    """Orchestrate the 3 stages. Any stage failing -> honest unavailable card."""
    now = time.time() if now is None else now
    call = llm or _ollama_call
    try:
        d = data(coin, news=news, ta_full=ta_full, indicators=indicators, llm=call, model=model)
        c = concept(d, llm=call, model=model)
        t = thesis(c, llm=call, model=model)
    except _Degrade:
        return _unavailable_card(coin, now)
    return {
        "coin": coin,
        "state": "ok",
        "stance": t["stance"],
        "reasoning_th": t["reasoning"],
        "confidence": t["confidence"],
        "data_section": d,
        "concept_section": {"drivers": c["drivers"], "narrative": c["narrative"]},
        "sources": d["sources"],
        "ta_refs": d["ta_refs"],
        "disclaimer": DISCLAIMER,
        "ts": now,
    }


# --- cache wire (P3_GATE §3): LLM computes at job time, render reads LLM-free ---

def _deepdive_path(cache_dir=None):
    # default = config.DEEPDIVE_CACHE (P3_GATE §3); cache_dir overrides it (tests/job).
    return DEEPDIVE_CACHE if cache_dir is None else Path(cache_dir) / "deepdive.json"


def refresh(inputs, *, llm=None, model=None, now=None, cache_dir=None):
    """Compute step (mirror sentiment.refresh): run the chain per coin -> write cache.
    inputs: {coin: {"news": card, "ta_full": dict, "indicators": dict}}. The ONLY
    LLM caller on the deep-dive side — render never reaches here (SV-1)."""
    now = time.time() if now is None else now
    model = model or DEFAULT_MODEL
    by_coin = {coin: chain(coin, llm=llm, model=model, now=now, **kw)
               for coin, kw in inputs.items()}
    payload = {"by_coin": by_coin, "model": model}
    cache.write(_deepdive_path(cache_dir), payload, now=now)        # atomic, soft-fail
    return payload


def read_cached_deepdive(coin=None, *, cache_dir=None, now=None, ttl_min=CACHE_TTL_MIN):
    """Read step: cache-only, never LLM (SV-1). Soft-fail like cache.read.
    coin=None -> {coin: card} map ({} if missing/stale/corrupt);
    coin set   -> that card, or an unavailable card if absent/stale (never throws)."""
    now = time.time() if now is None else now
    entry = cache.read(_deepdive_path(cache_dir))
    stale = entry is not None and ttl_min is not None and cache.is_stale(entry, ttl_min, now=now)
    by_coin = {} if (entry is None or stale) else (entry.get("payload") or {}).get("by_coin") or {}
    if coin is None:
        return by_coin
    return by_coin.get(coin) or _unavailable_card(coin, now)


def demo():
    card = {"coin": "BTC", "label": "bullish", "count": 2, "sources": ["u1", "u2"]}
    ta = {"situation": "trending-up", "why": "ADX สูง", "techniques": [{"name": "RSI"}],
          "patterns": {}}
    ind = {"close": 100.0, "rsi": 65.0}
    good = json.dumps({"summary": "s", "drivers": ["d"], "narrative": "n",
                       "stance": "bull", "reasoning": "r", "confidence": "สูง"}, ensure_ascii=False)
    ok = chain("BTC", news=card, ta_full=ta, indicators=ind, llm=lambda p, m=None: good, now=0)
    assert ok["state"] == "ok" and ok["stance"] == "bull"
    assert ok["data_section"]["news_count"] == 2          # ours, not the LLM's
    assert ok["sources"] == ["u1", "u2"] and ok["ta_refs"]["situation"] == "trending-up"

    lying = json.dumps({"summary": "x", "news_count": 999})
    assert data("BTC", news=card, ta_full=ta, indicators=ind,
                llm=lambda p, m=None: lying, model=DEFAULT_MODEL)["news_count"] == 2

    bad = chain("BTC", news=card, ta_full=ta, indicators=ind, llm=lambda p, m=None: "junk", now=0)
    assert bad["state"] == "unavailable" and bad["disclaimer"]   # degrade, no crash

    import tempfile
    d = tempfile.mkdtemp()
    refresh({"BTC": {"news": card, "ta_full": ta, "indicators": ind}},
            llm=lambda p, m=None: good, now=0, cache_dir=d)
    assert read_cached_deepdive("BTC", cache_dir=d, now=0)["stance"] == "bull"       # roundtrip
    assert read_cached_deepdive("ETH", cache_dir=d, now=0)["state"] == "unavailable"  # absent
    assert read_cached_deepdive("BTC", cache_dir=d, now=10 ** 9, ttl_min=30)["state"] == "unavailable"  # stale
    print("deepdive chain demo OK")


if __name__ == "__main__":
    demo()
