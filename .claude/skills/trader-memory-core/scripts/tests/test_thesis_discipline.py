"""F1 discipline block — invalidation + evidence_6 enforced at ingest (task-1.md item 3).

require_discipline=True (AITrade gold flow) must reject a thesis that lacks invalidation
or a well-formed evidence_6; the default stock lane (require_discipline=False) is untouched.
"""

from __future__ import annotations

import copy

import pytest
import yaml
from thesis_store import register, validate_discipline_block


def _evidence_6() -> dict:
    return {
        "1_price_habit": {
            "metric": "orb_breakout_dir_vs_bias",
            "value": "long",
            "source": "backtest/engine.py@run1",
            "asof": "2026-07-16T21:00:00+07:00",
        },
        "2_structure": {"na_reason": "wyckoff module not online yet"},
        "3_sentiment": {
            "metric": "cot_pctile_3y",
            "value": 82,
            "source": "smartmoney/cot.py | CFTC",
            "asof": "2026-07-16T21:00:00+07:00",
        },
        "4_news": {
            "metric": "red_news_window",
            "value": False,
            "source": "backtest/data/red_news.csv",
            "asof": "2026-07-16T21:00:00+07:00",
        },
        "5_fundamentals": {"na_reason": "fundamentals module queued after F2 core"},
        "6_psychology": {
            "metric": "breaker_state+risk_per_trade",
            "value": "armed|$1",
            "source": "circuit_breaker_decision + sizer",
            "asof": "2026-07-16T21:00:00+07:00",
        },
    }


def _thesis_data() -> dict:
    return {
        "ticker": "XAUUSD",
        "thesis_type": "pivot_breakout",
        "thesis_statement": "ORB-NY breakout on a quiet-regime day",
        "origin": {"skill": "fable-pipeline", "output_file": "fable_backtest.json"},
        "invalidation": "rolling-30-trade expectancy < 0.5 × backtest → HALT",
        "evidence_6": _evidence_6(),
    }


def test_valid_discipline_thesis_registers(tmp_path):
    state_dir = tmp_path / "theses"
    tid = register(state_dir, _thesis_data(), require_discipline=True)
    stored = yaml.safe_load((state_dir / f"{tid}.yaml").read_text(encoding="utf-8"))
    assert stored["invalidation"].endswith("HALT")
    assert set(stored["evidence_6"]) == {
        "1_price_habit",
        "2_structure",
        "3_sentiment",
        "4_news",
        "5_fundamentals",
        "6_psychology",
    }
    # a false reading (red_news = False) must survive, not be dropped as "empty"
    assert stored["evidence_6"]["4_news"]["value"] is False


def test_default_lane_does_not_require_discipline(tmp_path):
    data = _thesis_data()
    del data["invalidation"]
    del data["evidence_6"]
    # no require_discipline → stock lane behaviour, registers fine
    tid = register(tmp_path / "theses", data)
    assert tid


def test_missing_invalidation_fails_ingest(tmp_path):
    data = _thesis_data()
    del data["invalidation"]
    with pytest.raises(ValueError, match="invalidation"):
        register(tmp_path / "theses", data, require_discipline=True)


def test_missing_evidence_6_fails_ingest(tmp_path):
    data = _thesis_data()
    del data["evidence_6"]
    with pytest.raises(ValueError, match="evidence_6"):
        register(tmp_path / "theses", data, require_discipline=True)


def test_evidence_6_missing_one_key_fails(tmp_path):
    data = _thesis_data()
    del data["evidence_6"]["3_sentiment"]
    with pytest.raises(ValueError, match="missing keys"):
        register(tmp_path / "theses", data, require_discipline=True)


def test_evidence_6_bad_shape_fails(tmp_path):
    data = _thesis_data()
    # a reading with neither the full {metric,value,source,asof} nor na_reason
    data["evidence_6"]["1_price_habit"] = {"metric": "orb", "value": "long"}
    with pytest.raises(ValueError, match="1_price_habit missing"):
        register(tmp_path / "theses", data, require_discipline=True)


def test_evidence_6_unknown_key_fails(tmp_path):
    data = _thesis_data()
    data["evidence_6"]["7_astrology"] = {"na_reason": "nope"}
    with pytest.raises(ValueError, match="unknown keys"):
        register(tmp_path / "theses", data, require_discipline=True)


def test_empty_na_reason_fails(tmp_path):
    data = _thesis_data()
    data["evidence_6"]["2_structure"] = {"na_reason": "   "}
    with pytest.raises(ValueError, match="na_reason is empty"):
        register(tmp_path / "theses", data, require_discipline=True)


def test_validator_is_pure_structural_check():
    # direct unit call — all-na evidence_6 is allowed (modules not online)
    data = copy.deepcopy(_thesis_data())
    for key in list(data["evidence_6"]):
        data["evidence_6"][key] = {"na_reason": "not online"}
    validate_discipline_block(data)  # must not raise
