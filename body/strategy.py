"""🧠 STRATEGY — DISARMED (Track A, 2026-07-21, task-6.md #3: "ปลดชนวนก่อนอย่างอื่นทั้งหมด").

was: "ตามเจ้า" (smart-money confluence) EXPERIMENT, long-only, fired a REAL order every
scheduler tick via run_once.py -> body.execution.place() -> broker.send() the moment the
engine's combined forecast gated long. Wave 5 already called the underlying engine "เบาะแสอ่อน"
(weak evidence) and Track B (D-26) found no structural edge in this family either on 12/13
other instruments — no reason left to keep it live-firing.

decide() now always returns None (flat), so run_once.py's loop stays wired (senses -> decide ->
no-signal -> log) but inert: nothing reaches execution.place()/broker.send() through this path
ever again. The market logic that replaces it for Track A lives in body/paper_strategy.py +
body/paper_engine.py (D's ORB-straddle, paper-only, off the live feed) — a different file, so
this disarm cannot be quietly re-armed by a future edit to the D-strategy path.
"""


def decide(packet):
    """DISARMED — always flat regardless of packet contents. See module docstring."""
    return None
