"""P3 ก้อน B — SIT-*: situation classifier (6 states) + technique ranker map lock.
Pure rules on an indicator dict -> no pandas needed (fast, deterministic)."""
from analysis import ta_advisor as ta
from analysis.ta_advisor import (BREAKOUT, OVERBOUGHT, OVERSOLD, RANGING,
                                 TRENDING_DOWN, TRENDING_UP, UNKNOWN,
                                 avoid_techniques, classify, rank_techniques,
                                 ta_full)

SIX = {TRENDING_UP, TRENDING_DOWN, RANGING, BREAKOUT, OVERBOUGHT, OVERSOLD}


# ── classifier: each of the 6 states reachable from a clean golden rule ──────
def test_sit_trending_up():
    out = classify({"adx": 30, "plus_di": 28, "minus_di": 10})
    assert out["situation"] == TRENDING_UP and out["why"]


def test_sit_trending_down():
    assert classify({"adx": 30, "plus_di": 10, "minus_di": 28})["situation"] == TRENDING_DOWN


def test_sit_ranging_low_adx():
    assert classify({"adx": 12, "plus_di": 15, "minus_di": 14})["situation"] == RANGING


def test_sit_breakout_overrides_trend():
    # breakout has top priority even if ADX would say trend
    out = classify({"adx": 40, "plus_di": 30, "minus_di": 5, "breakout": "up"})
    assert out["situation"] == BREAKOUT


def test_sit_overbought_rsi():
    assert classify({"rsi": 82, "stoch_k": 85})["situation"] == OVERBOUGHT


def test_sit_oversold_stoch():
    assert classify({"rsi": 28, "stoch_k": 12})["situation"] == OVERSOLD


def test_sit_unknown_on_empty():
    assert classify({})["situation"] == UNKNOWN


def test_sit_all_six_states_covered():
    seen = {
        classify({"adx": 30, "plus_di": 28, "minus_di": 10})["situation"],
        classify({"adx": 30, "plus_di": 10, "minus_di": 28})["situation"],
        classify({"adx": 12, "plus_di": 15, "minus_di": 14})["situation"],
        classify({"breakout": "up"})["situation"],
        classify({"rsi": 82})["situation"],
        classify({"rsi": 18})["situation"],
    }
    assert seen == SIX


# ── technique ranker: map lock (the contract Veda/dashboard depend on) ───────
def test_sit_every_state_has_techniques():
    for s in SIX:
        techs = rank_techniques(s)
        assert techs, s
        assert techs[0]["rank"] == 1                       # rank-1 first
        ranks = [t["rank"] for t in techs]
        assert ranks == sorted(ranks)                      # ascending by rank


def test_sit_technique_fields_complete():
    t = rank_techniques(TRENDING_UP)[0]
    assert set(t) == {"name", "rank", "note", "indicators_used"}


def test_sit_no_technique_guarantees_profit():
    # risk #2/#3: suggestion + confidence band only, never a guarantee
    for s in SIX | {UNKNOWN}:
        for t in rank_techniques(s):
            assert "ไม่การันตี" in t["note"]
            for banned in ("การันตีกำไร", "รับรองกำไร", "ชัวร์", "100%"):
                assert banned not in t["note"]


def test_sit_map_locked_situation_to_top_technique():
    # lock the table to owner-approved canon (P7.3) so an accidental reshuffle is caught
    expected_top = {
        TRENDING_UP: "EMA/SMA ตัดขึ้น",
        TRENDING_DOWN: "EMA/SMA ตัดลง",
        RANGING: "แนวรับ-แนวต้าน",
        BREAKOUT: "volume ยืนยัน",
        OVERBOUGHT: "รอ/ระวังกลับตัว",
        OVERSOLD: "หาจังหวะรีบาวด์",
    }
    for s, name in expected_top.items():
        assert rank_techniques(s)[0]["name"] == name


# ── avoid list: every canon state names what NOT to do (P7.3 §2 'x ห้ามใช้') ──
def test_sit_every_state_has_nonempty_avoid():
    for s in SIX | {UNKNOWN}:
        avoid = avoid_techniques(s)
        assert avoid, s                                    # canon gives every state an x-list
        assert all(isinstance(a, str) and a for a in avoid)


def test_sit_avoid_canon_locked():
    # spot-lock a couple so a content reshuffle is caught
    assert "FOMO" in avoid_techniques(OVERBOUGHT)
    assert any("mean-reversion" in a for a in avoid_techniques(TRENDING_UP))


def test_sit_ta_full_carries_avoid():
    out = ta_full({"adx": 30, "plus_di": 28, "minus_di": 10}, None)
    assert out["avoid"] == avoid_techniques(TRENDING_UP)
    assert out["avoid"]


# ── ta_full integration (situation + techniques + patterns, LLM-free) ────────
def test_sit_ta_full_shape_without_pandas():
    # df=None -> patterns degrade, classify still runs on the scalar dict (robustness)
    ind = {"adx": 30, "plus_di": 28, "minus_di": 10, "rsi": 60}
    out = ta_full(ind, None)
    assert out["situation"] == TRENDING_UP
    assert set(out) == {"situation", "why", "techniques", "avoid", "patterns", "disclaimer"}
    assert out["patterns"]["candlestick"] == {}            # degraded, not crashed
    assert "ไม่ใช่คำแนะนำ" in out["disclaimer"]


def test_sit_demo_self_check():
    ta.demo()       # classifier + ranker asserts inside must hold
