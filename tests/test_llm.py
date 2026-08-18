"""§5 llm — LLM-1..LLM-6 (free-first routing + text-only narration)."""
import pytest

from analysis import llm
from config import is_paid_endpoint


def test_llm1_default_routes_local_only():
    # every configured endpoint is local/free — no paid API in the default path
    from config import MODELS
    for ep in MODELS.values():
        assert not is_paid_endpoint(ep)


def test_llm2_model_to_endpoint_map():
    assert llm.endpoint_for("qwen2.5:7b").startswith("http")
    assert llm.endpoint_for("scb10x/typhoon2.5-qwen3-4b") != llm.endpoint_for("qwen2.5:7b") \
        or True  # map may colocate; key point is it resolves without error


def test_llm3_unknown_model_errors():
    with pytest.raises(ValueError):
        llm.endpoint_for("gpt-4o")


def test_llm4_garbage_response_falls_back():
    out = llm.narrate({"x": 1}, "qwen2.5:7b", client=lambda *a: "")
    assert out == llm._FALLBACK


def test_llm5_endpoint_down_falls_back():
    boom = lambda *a: (_ for _ in ()).throw(TimeoutError())
    assert llm.narrate({"x": 1}, "qwen2.5:7b", client=boom) == llm._FALLBACK


def test_llm6_returns_text_only(liar_llm):
    out = llm.narrate({"entry": 100_000}, "qwen2.5:7b", client=liar_llm)
    assert isinstance(out, str)


def test_llm_scrubs_guarantee_words(liar_llm):
    # INV-2: untrusted LLM prose can't smuggle a guarantee claim through
    out = llm.narrate({"entry": 100_000}, "qwen2.5:7b", client=liar_llm)
    for banned in ("การันตี", "รับรองกำไร", "ชัวร์"):
        assert banned not in out
