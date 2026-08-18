"""LLM wrapper — Ollama (local) via model->endpoint routing. Free-first (INV-1).

The LLM only *narrates* (Thai prose). It never produces the trade numbers — those
come from ta_advisor (INV-3 / LLM-6). narrate() takes already-computed structured
input and returns text only.
"""
import json
import re
import urllib.request

from config import MODELS, is_paid_endpoint

_FALLBACK = "ไม่สามารถสร้างคำอธิบายได้ในขณะนี้ (ดูตัวเลขจากตารางด้านบน)"

# INV-2 honest: the LLM is untrusted prose — never let a guarantee-claim through.
_BANNED = ("การันตี", "รับรองกำไร", "ชัวร์", "การันตีกำไร")

# P4: qwen2.5 leaks Chinese (CJK) into the Thai narration. Strip CJK runs from the
# narrated prose ONLY (never the data numbers). Covers CJK punctuation, kana, CJK
# Ext-A, Unified Ideographs (一-鿿), compatibility ideographs, fullwidth forms.
# Thai (฀-๿) is a separate block — untouched.
_CJK = re.compile(
    "[　-〿぀-ヿ㐀-䶿一-鿿豈-﫿＀-￯]+"
)


def _strip_cjk(text):
    """Drop CJK runs and tidy the gap they leave. Non-str -> passthrough (mirror
    _strip_think — never blank the answer)."""
    if not isinstance(text, str):
        return text
    return re.sub(r" {2,}", " ", _CJK.sub(" ", text)).strip()


def _scrub(text):
    for b in _BANNED:
        text = text.replace(b, "แนะนำ")
    return _strip_cjk(text)   # P4: every narration caller inherits the CJK guard


def _strip_think(text):
    """Reasoning models (qwen3 etc.) prefix a <think>...</think> block — keep only
    the answer after the last </think> so it can't leak into Thai prose / JSON parse.
    ponytail: no </think> (rare truncation) -> return as-is, never blank the answer."""
    if not isinstance(text, str):
        return text
    end = text.rfind("</think>")
    return text[end + len("</think>"):].strip() if end != -1 else text


def endpoint_for(model):
    """LLM-2: route to the machine hosting the model. LLM-3: unknown -> loud error."""
    if model not in MODELS:
        raise ValueError(f"unknown model: {model!r} (not in 5-model A/B set)")
    ep = MODELS[model]
    if is_paid_endpoint(ep):  # INV-1 defence in depth
        raise ValueError(f"refusing paid endpoint for {model!r}: {ep}")
    return ep


def _ollama_call(structured, model, endpoint):
    prompt = (
        "เรียบเรียงบทวิเคราะห์คริปโตเป็นภาษาไทยอ่านง่ายจากข้อมูลนี้ "
        "ห้ามแก้ตัวเลข ใช้ตัวเลขตามที่ให้มาเท่านั้น:\n"
        + json.dumps(structured, ensure_ascii=False)
    )
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request(
        f"{endpoint}/api/generate", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return _strip_think(json.loads(r.read().decode())["response"])


def narrate(structured, model, client=None):
    """Return Thai commentary string. LLM-4/LLM-5: on any failure return a safe
    fallback string (never crash the analyze, never fabricate numbers)."""
    endpoint = endpoint_for(model)
    call = client or _ollama_call
    try:
        text = call(structured, model, endpoint)
        if not isinstance(text, str) or not text.strip():
            return _FALLBACK
        return _scrub(text)
    except Exception:
        return _FALLBACK


def demo():
    assert endpoint_for("qwen2.5:7b").startswith("http")
    try:
        endpoint_for("gpt-4o")
        assert False, "should reject unknown model"
    except ValueError:
        pass
    assert _strip_think("<think>reasoning {x:1}</think>\nคำตอบ") == "คำตอบ"   # think dropped
    assert _strip_think("ไม่มี think") == "ไม่มี think"                        # passthrough
    assert _strip_cjk("ราคา上涨ขึ้น") == "ราคา ขึ้น"                            # CJK dropped
    assert "中" not in _scrub("แนวโน้ม中国上涨ดี") and "ดี" in _scrub("แนวโน้ม中ดี")  # P4 guard
    assert narrate({"a": 1}, "qwen2.5:7b", client=lambda *a: "สวัสดี") == "สวัสดี"
    boom = lambda *a: (_ for _ in ()).throw(RuntimeError("down"))
    assert narrate({"a": 1}, "qwen2.5:7b", client=boom) == _FALLBACK   # LLM-5
    assert narrate({"a": 1}, "qwen2.5:7b", client=lambda *a: "") == _FALLBACK  # LLM-4
    print("llm demo OK")


if __name__ == "__main__":
    demo()
