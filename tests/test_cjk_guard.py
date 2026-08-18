"""P4 — CJK leak guard: qwen2.5 pads Thai narration with Chinese; the rendered
prose must come out Thai-only. Two layers: (a) prompts forbid non-Thai, (b) _scrub
strips any CJK the model leaks anyway. Numbers/facts are NOT touched (INV-3/5).
"""
import json
import re

from analysis import llm
from deepdive import chain as dd
from deepdive import prompts

_CJK = re.compile("[　-〿぀-ヿ㐀-䶿一-鿿豈-﫿＀-￯]")


def _has_cjk(s):
    return bool(_CJK.search(s or ""))


# --- (a) prompts forbid non-Thai in the narrated fields -------------------
def test_prompts_forbid_non_thai():
    facts = {"coin": "BTC", "key_numbers": {"rsi": 65.0}}
    for p in (prompts.data_prompt(facts),
              prompts.concept_prompt({"summary": "x"}),
              prompts.thesis_prompt({"drivers": [], "narrative": "x"})):
        assert "ภาษาไทยล้วน" in p and "อักษรจีน" in p   # the no-CJK rule is present


# --- (b) guard strips CJK from every narrated field, keeps Thai + numbers --
def test_chain_strips_cjk_from_narration():
    # LLM leaks Chinese into summary/drivers/narrative/reasoning; numbers stay ours.
    leak = json.dumps({
        "summary": "ภาพรวม上涨ข่าวบวก",
        "drivers": ["ETF流入 inflow", "需求强劲"],   # 2nd is pure-CJK -> drops out
        "narrative": "ราคา持续上涨เพราะแรงซื้อ",
        "stance": "bull",
        "reasoning": "แนวโน้ม看涨ขึ้นชัดเจน",
        "confidence": "สูง",
    }, ensure_ascii=False)
    card = dd.chain("BTC", news={"label": "bullish", "count": 2, "sources": ["u1"]},
                    ta_full={"situation": "trending-up"}, indicators={"close": 100.0, "rsi": 65.0},
                    llm=lambda p, m=None: leak, model="qwen2.5:7b", now=0)

    assert card["state"] == "ok"
    # no Chinese left anywhere in the narrated prose
    assert not _has_cjk(card["reasoning_th"])
    assert not _has_cjk(card["data_section"]["summary"])
    assert not _has_cjk(card["concept_section"]["narrative"])
    assert all(not _has_cjk(d) for d in card["concept_section"]["drivers"])
    # Thai survived intact
    assert "ข่าวบวก" in card["data_section"]["summary"]
    assert "แรงซื้อ" in card["concept_section"]["narrative"]
    assert "ขึ้นชัดเจน" in card["reasoning_th"]
    # pure-CJK driver scrubbed to empty -> filtered; the mixed one keeps its English
    assert "ETF" in " ".join(card["concept_section"]["drivers"])
    assert "需求强劲" not in card["concept_section"]["drivers"]
    # INV-3/5: data numbers are OURS, never the LLM's, and untouched by the guard
    assert card["data_section"]["news_count"] == 2
    assert card["data_section"]["key_numbers"]["rsi"] == 65.0


def test_strip_cjk_passthrough_when_clean():
    assert llm._strip_cjk("ราคาขึ้นเพราะแรงซื้อ BTC RSI 65") == "ราคาขึ้นเพราะแรงซื้อ BTC RSI 65"
    assert llm._strip_cjk(None) is None   # non-str passthrough (never blanks)
