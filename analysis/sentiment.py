"""sentiment.py — read the central news cache -> one honest sentiment card per coin.

Honest by construction (P2_GATE §1/§4.4): reads ONLY through news.store (never
imports news.sources, never hits the net), and the LLM only *narrates* a feeling
(label + reason). The news count + source urls are ours, taken from the cached
items — the LLM can't inflate engagement. Empty cache -> "no_news", no LLM call.
"""
import json
import time
import urllib.request
from pathlib import Path

from config import CACHE_TTL_MIN, DEFAULT_MODEL, DISCLAIMER, SENTIMENT_CACHE
from analysis.llm import _scrub, endpoint_for   # reuse honest-scrub + free-first routing
from news.store import read_news
from output import cache                         # reuse atomic/soft-fail cache (no new cache — §7)

LABELS = ("bullish", "bearish", "neutral")
_NO_NEWS = "ยังไม่มีข่าวสำหรับเหรียญนี้"
_FALLBACK = "สรุปอัตโนมัติไม่สำเร็จ (ดูข่าวต้นทางจากลิงก์)"
_MAX_SOURCES = 5                                    # P2_GATE §6 frozen: cap N=5


def _top_sources(items):
    """url list: sort by engagement_score desc, dedupe (first wins), cap N=5 (P2_GATE §6).
    sorted(reverse=True) is stable -> ties keep cache order; items w/o score sort as 0."""
    ordered = sorted(items, key=lambda it: it.get("engagement_score", 0), reverse=True)
    seen, urls = set(), []
    for it in ordered:
        u = it.get("url")
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
            if len(urls) >= _MAX_SOURCES:
                break
    return urls


def _no_news_card(coin, now):
    """Honest empty card — no LLM was asked, so we don't pretend a feeling (SENT-1)."""
    return {"coin": coin, "state": "no_news", "label": None, "reason": _NO_NEWS,
            "sources": [], "count": 0, "disclaimer": DISCLAIMER, "ts": now}


def _build_prompt(coin, items):
    lines = "\n".join(f"- {it.get('title','')} :: {it.get('snippet','')}" for it in items)
    return (
        f"จากพาดหัวข่าวคริปโตเรื่อง {coin} ด้านล่าง บอกอารมณ์ตลาดเป็นคำเดียว "
        f"(bullish / bearish / neutral) แล้วตามด้วยเหตุผลสั้น ๆ ภาษาไทย "
        f"ห้ามแต่งตัวเลข ใช้แค่ข้อความที่ให้:\n{lines}"
    )


def _label_of(text):
    """First recognised label word wins; nothing recognised -> neutral (safe)."""
    low = (text or "").lower()
    best, at = "neutral", len(low) + 1
    for lab in LABELS:
        i = low.find(lab)
        if 0 <= i < at:
            best, at = lab, i
    return best


def _ollama_call(prompt, model):
    # ponytail: mirrors analysis/llm._ollama_call (local Ollama, free-first); not
    # shared because that one hard-codes the trade prompt. Tests inject llm= instead.
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request(
        f"{endpoint_for(model)}/api/generate", data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())["response"]


def summarize(coin, *, read=read_news, llm=None, model=DEFAULT_MODEL, now=None):
    now = time.time() if now is None else now
    items = read(coin)

    if not items:                                  # SENT-1: honest empty, no LLM
        return _no_news_card(coin, now)

    call = llm or _ollama_call
    try:
        text = call(_build_prompt(coin, items), model)
    except Exception:
        text = ""
    reason = _scrub(text).strip() or _FALLBACK     # honest reason, guarantee-claims scrubbed
    return {
        "coin": coin,
        "state": "ok",
        "label": _label_of(text),                  # LLM narrates feeling only
        "reason": reason,
        "sources": _top_sources(items),            # ours, not the LLM's (dedupe/sort/cap §6)
        "count": len(items),                       # §4.4: count is ours, never fabricated
        "disclaimer": DISCLAIMER,
        "ts": now,
    }


# --- cache wire (P2_GATE §7): LLM computes at job time, render reads LLM-free ---

def _sentiment_path(cache_dir=None):
    return SENTIMENT_CACHE if cache_dir is None else Path(cache_dir) / "sentiment.json"


def refresh(coins, *, read=read_news, llm=None, model=None, now=None, cache_dir=None):
    """Compute step (mirror scout): narrate every coin -> write the sentiment cache.
    The ONLY LLM caller on the sentiment side — render never reaches here (SV-1)."""
    now = time.time() if now is None else now
    model = model or DEFAULT_MODEL
    by_coin = {c: summarize(c, read=read, llm=llm, model=model, now=now) for c in coins}
    payload = {"by_coin": by_coin, "model": model}
    cache.write(_sentiment_path(cache_dir), payload, now=now)        # atomic, soft-fail
    return payload


def read_cached(coin=None, *, cache_dir=None, now=None, ttl_min=CACHE_TTL_MIN):
    """Read step: cache-only, never LLM/fetch (SV-1). Soft-fail like cache.read.
    coin=None -> {coin: card} map ({} if missing/stale/corrupt);
    coin set   -> that card, or a no_news card if absent/stale (honest, never throws)."""
    now = time.time() if now is None else now
    entry = cache.read(_sentiment_path(cache_dir))
    stale = entry is not None and ttl_min is not None and cache.is_stale(entry, ttl_min, now=now)
    by_coin = {} if (entry is None or stale) else (entry.get("payload") or {}).get("by_coin") or {}
    if coin is None:
        return by_coin
    return by_coin.get(coin) or _no_news_card(coin, now)


def demo():
    bull = summarize("BTC", read=lambda c, **k: [{"title": "x", "url": "u", "snippet": "s"}],
                     llm=lambda p, m=None: "bullish ขึ้นแรง", now=0)
    assert bull["label"] == "bullish" and bull["count"] == 1 and bull["sources"] == ["u"]
    empty = summarize("BTC", read=lambda c, **k: [], llm=None, now=0)
    assert empty["state"] == "no_news" and empty["label"] is None
    junk = summarize("BTC", read=lambda c, **k: [{"title": "x", "url": "u"}],
                     llm=lambda p, m=None: "การันตีกำไร", now=0)
    assert junk["label"] == "neutral" and "การันตี" not in junk["reason"]

    import tempfile
    d = tempfile.mkdtemp()
    refresh(["BTC"], read=lambda c, **k: [{"title": "x", "url": "u", "snippet": "s"}],
            llm=lambda p, m=None: "bullish ขึ้นแรง", now=0, cache_dir=d)
    assert read_cached("BTC", cache_dir=d, now=0)["label"] == "bullish"   # roundtrip
    assert read_cached("ETH", cache_dir=d, now=0)["state"] == "no_news"   # absent -> honest
    assert read_cached("BTC", cache_dir=d, now=10**9, ttl_min=30)["state"] == "no_news"  # stale
    print("sentiment demo OK")


if __name__ == "__main__":
    demo()
