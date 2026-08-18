"""Thai prompt templates for the deep-dive chain (P3_GATE §2.1).

Hard rule baked into every prompt: the numbers/facts we hand in are FINAL — the
model summarises/reasons in Thai, it never recomputes or invents a number. Each
prompt demands a JSON-only reply so chain._ask_json can parse it.
"""
import json

_JSON_ONLY = "ตอบเป็น JSON ที่ถูกต้องเพียงอย่างเดียว ห้ามมีข้อความอื่นนอก JSON"

# P4: qwen2.5 leaks Chinese — force Thai-only narration in every prompt (belt; the
# _scrub CJK guard is the suspenders).
_THAI_ONLY = "เขียนข้อความเล่าเรื่องเป็นภาษาไทยล้วน ห้ามมีอักษรจีนหรือภาษาต่างประเทศปนในข้อความ"


def data_prompt(facts):
    """Stage 1: organise the given facts into Thai. facts are ground truth."""
    return (
        "คุณเป็นนักวิเคราะห์คริปโต ด้านล่างคือข้อเท็จจริงที่คำนวณมาแล้ว "
        "ห้ามแก้/แต่งตัวเลขใด ๆ ใช้ตามที่ให้เท่านั้น:\n"
        f"{json.dumps(facts, ensure_ascii=False)}\n\n"
        'สรุปภาพรวมข้อเท็จจริงเป็นภาษาไทยสั้น ๆ คืนรูปแบบ {"summary": "<ข้อความไทย>"} — '
        + _THAI_ONLY + " " + _JSON_ONLY
    )


def concept_prompt(data_out):
    """Stage 2: from the facts, name the drivers / market narrative."""
    return (
        "จากข้อเท็จจริงต่อไปนี้ ระบุปัจจัยขับเคลื่อนหลัก (drivers) และเล่าเรื่องตลาด "
        "ว่าข่าว+เทคนิค+อารมณ์ตลาดสอดคล้องหรือขัดกันอย่างไร เป็นภาษาไทย "
        "ห้ามแต่งตัวเลขใหม่:\n"
        f"{json.dumps(data_out, ensure_ascii=False)}\n\n"
        'คืนรูปแบบ {"drivers": ["<สั้น ๆ>"...], "narrative": "<ข้อความไทย>"} — '
        + _THAI_ONLY + " " + _JSON_ONLY
    )


def thesis_prompt(concept_out):
    """Stage 3: a Thai thesis with stance/confidence — never a guarantee."""
    return (
        "จากบทวิเคราะห์ต่อไปนี้ ให้ thesis การลงทุนเป็นภาษาไทย ระบุจุดยืน (stance) "
        "เป็นหนึ่งใน bull/bear/neutral พร้อมเหตุผลและระดับความเชื่อมั่น "
        "(ต่ำ/ปานกลาง/สูง) ห้ามรับประกันกำไรหรือใช้คำการันตี:\n"
        f"{json.dumps(concept_out, ensure_ascii=False)}\n\n"
        'คืนรูปแบบ {"stance": "bull|bear|neutral", "reasoning": "<ไทย>", '
        '"confidence": "ต่ำ|ปานกลาง|สูง"} — '
        + _THAI_ONLY + " " + _JSON_ONLY
    )
