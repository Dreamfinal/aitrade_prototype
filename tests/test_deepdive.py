"""DD-* — deep-dive CoT chain (P3_GATE §2 ก้อน A).

Honest-by-construction (mirror SENT pattern): the LLM only narrates Thai prose;
the facts (news count, sentiment, TA situation, key numbers) are OURS, injected
into the chain and carried through — the LLM can't fabricate them. LLM is always
injected (llm=) so tests never touch real Ollama. Each stage parses JSON, retries
once on bad JSON, and the chain degrades honest ("unavailable") instead of crashing.

This file covers the chain + cache only. The SV-1 AST-scan extension and the
card-render tests live with the wire-up task (they touch server/dashboard).
"""
import json
import urllib.request

import pytest

from deepdive import chain as dd


# --- fakes (no real Ollama) ----------------------------------------------
def llm_const(text):
    return lambda prompt, model=None: text


def seq_llm(*responses):
    """Return responses in order across successive calls (for retry tests)."""
    it = iter(responses)
    return lambda prompt, model=None: next(it)


def boom_net(*a, **k):
    raise AssertionError("real network/Ollama must never be hit (DD-INV)")


CARD = {"coin": "BTC", "state": "ok", "label": "bullish", "reason": "แรงซื้อเข้า",
        "sources": ["https://r/1", "https://hn/2"], "count": 2}
TA = {"situation": "trending-up", "why": "ADX สูง +DI นำ",
      "techniques": [{"name": "RSI", "rank": 1, "note": "n"}],
      "patterns": {"candlestick": {"hammer": True}, "chart": {"breakout": True}}}
IND = {"close": 100.0, "rsi": 65.0, "adx": 30.0}
MODEL = "qwen2.5:7b"

# superset JSON: parses for all three stages (data/concept/thesis pick their fields)
ALL_JSON = json.dumps({"summary": "ภาพรวมข่าวบวก", "drivers": ["ETF inflow"],
                       "narrative": "ข่าวหนุนราคา", "stance": "bull",
                       "reasoning": "แนวโน้มขึ้น", "confidence": "สูง"}, ensure_ascii=False)
INPUTS = {"BTC": {"news": CARD, "ta_full": TA, "indicators": IND}}


# --- DD-1: full chain happy path -> ok card with all sections -------------
def test_dd1_chain_happy_path():
    resp_data = json.dumps({"summary": "ข่าวบวก"}, ensure_ascii=False)
    resp_concept = json.dumps({"drivers": ["ETF inflow"], "narrative": "ข่าวหนุน"}, ensure_ascii=False)
    resp_thesis = json.dumps({"stance": "bull", "reasoning": "แนวโน้มขึ้น", "confidence": "สูง"}, ensure_ascii=False)
    card = dd.chain("BTC", news=CARD, ta_full=TA, indicators=IND,
                    llm=seq_llm(resp_data, resp_concept, resp_thesis), model=MODEL, now=0)
    assert card["state"] == "ok"
    assert card["stance"] == "bull"
    assert card["reasoning_th"].strip()
    assert card["data_section"]["news_count"] == 2
    assert card["concept_section"]["drivers"] == ["ETF inflow"]
    assert card["sources"] == ["https://r/1", "https://hn/2"]
    assert card["ta_refs"]["situation"] == "trending-up"
    assert "ไม่ใช่คำแนะนำการลงทุน" in card["disclaimer"]


# --- DD-2: numbers are OURS, the LLM cannot fabricate them ----------------
def test_dd2_numbers_from_inputs_not_llm():
    lying = json.dumps({"summary": "x", "news_count": 99999, "situation": "trending-down"})
    d = dd.data("BTC", news=CARD, ta_full=TA, indicators=IND, llm=llm_const(lying), model=MODEL)
    assert d["news_count"] == 2                 # ours, not 99999
    assert d["situation"] == "trending-up"      # ours, not the LLM's lie
    assert d["sources"] == ["https://r/1", "https://hn/2"]
    assert d["key_numbers"]["rsi"] == 65.0


# --- DD-3: bad JSON -> retry once -> recovers -----------------------------
def test_dd3_retry_on_bad_json():
    d = dd.data("BTC", news=CARD, ta_full=TA, indicators=IND,
                llm=seq_llm("not json at all", json.dumps({"summary": "ok"})), model=MODEL)
    assert d["summary"] == "ok"                 # recovered on the 2nd attempt


# --- DD-4: still bad after retry -> degrade honest, no crash --------------
def test_dd4_degrade_returns_unavailable():
    card = dd.chain("BTC", news=CARD, ta_full=TA, indicators=IND,
                    llm=llm_const("garbage forever"), model=MODEL, now=0)
    assert card["state"] == "unavailable"
    assert "ไม่พร้อม" in card["reasoning_th"]
    assert card["disclaimer"]                   # disclaimer even when degraded
    assert card["stance"] is None


# --- DD-5: LLM that throws -> degrade, never propagates --------------------
def test_dd5_llm_exception_degrades():
    def boom(*a, **k):
        raise RuntimeError("ollama down")
    card = dd.chain("BTC", news=CARD, ta_full=TA, indicators=IND, llm=boom, model=MODEL, now=0)
    assert card["state"] == "unavailable"


# --- DD-6: guarantee-claims scrubbed (honest, INV-2 kin) ------------------
def test_dd6_scrub_guarantee():
    t = dd.thesis({"drivers": [], "narrative": "x"},
                  llm=llm_const(json.dumps({"stance": "bull", "reasoning": "การันตีกำไรแน่นอน",
                                            "confidence": "สูง"}, ensure_ascii=False)), model=MODEL)
    assert "การันตี" not in t["reasoning"]


# --- DD-7: unknown stance -> neutral (safe default) -----------------------
def test_dd7_unknown_stance_defaults_neutral():
    t = dd.thesis({"drivers": [], "narrative": ""},
                  llm=llm_const(json.dumps({"stance": "moon", "reasoning": "r"})), model=MODEL)
    assert t["stance"] == "neutral"


# --- DD-8: JSON wrapped in prose / markdown fence still parses -------------
def test_dd8_parses_json_in_prose_wrapper():
    wrapped = "นี่คือผลลัพธ์:\n```json\n{\"summary\": \"ok\"}\n```\nจบ"
    d = dd.data("BTC", news=CARD, ta_full=TA, indicators=IND, llm=llm_const(wrapped), model=MODEL)
    assert d["summary"] == "ok"


# --- DD-9: every output carries the disclaimer ----------------------------
def test_dd9_disclaimer_always_present():
    ok = dd.chain("BTC", news=CARD, ta_full=TA, indicators=IND, llm=llm_const(ALL_JSON), model=MODEL, now=0)
    bad = dd.chain("BTC", news=CARD, ta_full=TA, indicators=IND, llm=llm_const("x"), model=MODEL, now=0)
    assert ok["disclaimer"] and bad["disclaimer"]


# =========================================================================
# Cache wire (P3_GATE §3): compute@job -> cache -> render LLM-free
# =========================================================================

def test_dd_refresh_roundtrip(tmp_path):
    payload = dd.refresh(INPUTS, llm=llm_const(ALL_JSON), now=0, cache_dir=tmp_path)
    assert set(payload["by_coin"]) == {"BTC"}
    assert payload["model"]
    card = dd.read_cached_deepdive("BTC", cache_dir=tmp_path, now=0)
    assert card["state"] == "ok" and card["stance"] == "bull"
    assert card["sources"] == ["https://r/1", "https://hn/2"]
    assert set(dd.read_cached_deepdive(cache_dir=tmp_path, now=0)) == {"BTC"}  # map form


def test_dd_read_cached_absent_soft_fail(tmp_path):
    card = dd.read_cached_deepdive("BTC", cache_dir=tmp_path, now=0)  # nothing written
    assert card["state"] == "unavailable" and card["stance"] is None
    assert dd.read_cached_deepdive(cache_dir=tmp_path, now=0) == {}   # map form -> {}


def test_dd_read_cached_corrupt_soft_fail(tmp_path):
    (tmp_path / "deepdive.json").write_text("{bad json", encoding="utf-8")
    assert dd.read_cached_deepdive("BTC", cache_dir=tmp_path, now=0)["state"] == "unavailable"


def test_dd_read_cached_stale(tmp_path):
    dd.refresh(INPUTS, llm=llm_const(ALL_JSON), now=0, cache_dir=tmp_path)
    assert dd.read_cached_deepdive("BTC", cache_dir=tmp_path, now=60, ttl_min=30)["state"] == "ok"
    stale = dd.read_cached_deepdive("BTC", cache_dir=tmp_path, now=31 * 60, ttl_min=30)
    assert stale["state"] == "unavailable"                           # >30 min = stale


# --- DD-INV: real net is boobytrapped; every path injects the LLM ---------
def test_dd_inv_net_boobytrap(tmp_path, monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", boom_net)
    dd.refresh(INPUTS, llm=llm_const(ALL_JSON), now=0, cache_dir=tmp_path)  # injected, no net
    assert dd.read_cached_deepdive("BTC", cache_dir=tmp_path, now=0)["stance"] == "bull"
