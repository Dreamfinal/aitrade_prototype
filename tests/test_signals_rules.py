"""P5 ก้อน A — signal-trigger logic (pure, LLM-free). SIG-* + SIG-SV-1 (AST scan).

The heart of P5 (P5_GATE §1): evaluate(coin, current, prev, config) -> list[Signal],
deterministic, no I/O/LLM/net. Red until `signals/rules.py` exists (import error at
collection = the intended red, P5_GATE §4).
"""
import ast
from pathlib import Path

import config
from config import DISCLAIMER
from signals.rules import evaluate

from tests._fixtures_signals import (
    ALL_ON, ALL_OFF, TYPES, assert_numbers_traced, cfg, state,
)


def _types(signals):
    return {s["type"] for s in signals}


# ── price_level (level-based: fires with prev=None, no shift needed) ──────────
def test_sig_price_level_target_breach_fires():
    sigs = evaluate("BTC", state(price=110_000), None, cfg())   # > target 108k
    assert "price_level" in _types(sigs)


def test_sig_price_level_stop_breach_fires():
    sigs = evaluate("BTC", state(price=95_000), None, cfg())     # < stop_loss 96k
    assert "price_level" in _types(sigs)


def test_sig_price_level_inside_band_silent():
    sigs = evaluate("BTC", state(price=104_000), None, cfg())    # inside (96k,108k)
    assert "price_level" not in _types(sigs)


def test_sig_price_level_no_levels_no_crash():
    # no-data coin (verdict 'รอ'): entry/target/stop_loss = None -> no fire, no throw
    cur = state(entry=None, target=None, stop_loss=None, price=104_000)
    assert "price_level" not in _types(evaluate("BTC", cur, None, cfg()))


# ── sentiment_flip (shift-based: needs prev) ─────────────────────────────────
def test_sig_sentiment_flip_fires_on_change():
    sigs = evaluate("BTC", state(label="bearish"), state(label="bullish"), cfg())
    assert "sentiment_flip" in _types(sigs)


def test_sig_sentiment_flip_silent_when_unchanged():
    sigs = evaluate("BTC", state(label="bullish"), state(label="bullish"), cfg())
    assert "sentiment_flip" not in _types(sigs)


def test_sig_sentiment_flip_silent_first_round():
    # prev=None -> shift-based triggers must not fire (P5_GATE §1.2)
    sigs = evaluate("BTC", state(label="bearish"), None, cfg())
    assert "sentiment_flip" not in _types(sigs)


# ── ta_situation_change (shift-based) ────────────────────────────────────────
def test_sig_ta_change_fires_on_change():
    sigs = evaluate("BTC", state(situation="breakout"),
                    state(situation="trending-up"), cfg())
    assert "ta_situation_change" in _types(sigs)


def test_sig_ta_change_silent_when_unchanged():
    sigs = evaluate("BTC", state(situation="ranging"),
                    state(situation="ranging"), cfg())
    assert "ta_situation_change" not in _types(sigs)


def test_sig_ta_change_silent_first_round():
    sigs = evaluate("BTC", state(situation="breakout"), None, cfg())
    assert "ta_situation_change" not in _types(sigs)


# ── confidence_threshold (shift-based crossing of confidence_min) ────────────
def test_sig_confidence_cross_up_fires():
    sigs = evaluate("BTC", state(confidence=0.8), state(confidence=0.3),
                    cfg(confidence_min=0.5))                     # 0.3 -> 0.8 crosses 0.5
    assert "confidence_threshold" in _types(sigs)


def test_sig_confidence_cross_down_fires():
    sigs = evaluate("BTC", state(confidence=0.2), state(confidence=0.7),
                    cfg(confidence_min=0.5))
    assert "confidence_threshold" in _types(sigs)


def test_sig_confidence_same_side_silent():
    sigs = evaluate("BTC", state(confidence=0.7), state(confidence=0.6),
                    cfg(confidence_min=0.5))                     # both above 0.5
    assert "confidence_threshold" not in _types(sigs)


def test_sig_confidence_silent_first_round():
    sigs = evaluate("BTC", state(confidence=0.9), None, cfg(confidence_min=0.5))
    assert "confidence_threshold" not in _types(sigs)


# ── config: per-type enable/disable + "all" + all-off ────────────────────────
def test_sig_config_enables_single_type():
    # everything would fire, but only price_level is enabled
    cur, prev = state(price=110_000, label="bearish", situation="breakout",
                      confidence=0.9), state(label="bullish", situation="ranging",
                                             confidence=0.1)
    only_price = cfg(True, False, False, False)
    assert _types(evaluate("BTC", cur, prev, only_price)) == {"price_level"}


def test_sig_config_all_shorthand_enables_every_type():
    cur, prev = state(price=110_000, label="bearish", situation="breakout",
                      confidence=0.9), state(label="bullish", situation="ranging",
                                             confidence=0.1)
    assert _types(evaluate("BTC", cur, prev, ALL_ON)) == set(TYPES)


def test_sig_config_all_off_silent():
    cur, prev = state(price=110_000, label="bearish", situation="breakout",
                      confidence=0.9), state(label="bullish", situation="ranging",
                                             confidence=0.1)
    assert evaluate("BTC", cur, prev, ALL_OFF) == []


# ── prev=None: only level-based fires; multiple types in one round ───────────
def test_sig_first_round_level_based_only():
    # current would flip sentiment/ta/confidence AND breach price, but prev=None
    cur = state(price=110_000, label="bearish", situation="breakout", confidence=0.9)
    assert _types(evaluate("BTC", cur, None, ALL_ON)) == {"price_level"}


def test_sig_multiple_types_one_round():
    cur = state(price=110_000, label="bearish", situation="breakout", confidence=0.9)
    prev = state(label="bullish", situation="trending-up", confidence=0.3)
    assert _types(evaluate("BTC", cur, prev, ALL_ON)) == set(TYPES)


# ── invariants every Signal must carry (P5_GATE §4) ──────────────────────────
def test_sig_disclaimer_on_every_signal():
    cur = state(price=110_000, label="bearish", situation="breakout", confidence=0.9)
    prev = state(label="bullish", situation="trending-up", confidence=0.3)
    sigs = evaluate("BTC", cur, prev, ALL_ON)
    assert sigs and all(s["disclaimer"] == DISCLAIMER for s in sigs)


def test_sig_confidence_attached_to_every_signal():
    cur = state(price=110_000, confidence=0.77)
    sigs = evaluate("BTC", cur, None, cfg())
    assert sigs and all(s["confidence"] == 0.77 for s in sigs)


def test_sig_message_and_coin_on_every_signal():
    cur = state(price=110_000, label="bearish", situation="breakout", confidence=0.9)
    prev = state(label="bullish", situation="trending-up", confidence=0.3)
    sigs = evaluate("ETH", cur, prev, ALL_ON)
    assert sigs and all(s["coin"] == "ETH" for s in sigs)
    assert all(isinstance(s["message_th"], str) and s["message_th"] for s in sigs)
    assert all(s["type"] in TYPES for s in sigs)


def test_sig_numbers_trace_back_to_data():
    cur = state(price=110_000)
    for s in evaluate("BTC", cur, None, cfg()):
        assert_numbers_traced(s, cur, cfg())


# ── SV-1 extension: signal rules/state proven LLM-free + net-free by AST ──────
ROOT = Path(config.__file__).parent
SIGNAL_PURE_MODULES = [ROOT / "signals" / "rules.py", ROOT / "signals" / "state.py"]
FORBIDDEN_IMPORTS = ("requests", "urllib", "http.client", "socket", "analysis.llm")


def _imports(pyfile):
    tree = ast.parse(pyfile.read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    return mods


def test_sig_sv1_rules_and_state_never_import_net_or_llm():
    for f in SIGNAL_PURE_MODULES:
        mods = _imports(f)
        bad = [m for m in mods for p in FORBIDDEN_IMPORTS
               if m == p or m.startswith(p + ".")]
        assert not bad, f"{f.name} imports {bad} — signal logic must stay pure (SV-1)"
