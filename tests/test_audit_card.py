"""Tests สำหรับ smartmoney/audit_card.py — hard rules ตาม plan/fable/task-1.md.

negative tests = ประตูมีฟันจริง (มาตรฐาน Wave 11.1): ขาด field ละตัวทั้ง 7 ช่อง,
dsr ต่ำ, low sample ติดธง, provenance file หาย.
"""

import json
from pathlib import Path

import pytest

from smartmoney.audit_card import (
    build_card,
    render_card_markdown,
    validate_card,
    write_card,
)

# -- Fixtures -------------------------------------------------------------------


def make_passing_card(tmp_path: Path, **section_overrides) -> dict:
    """Card ที่ผ่านทุก hard rule — ไฟล์อ้างอิง (data + trials log) มีจริงใน tmp."""
    data_file = tmp_path / "xauusd_m15.csv"
    data_file.write_text("time,open,high,low,close\n", encoding="utf-8")
    trials_log = tmp_path / "trials_log.jsonl"
    trials_log.write_text('{"trial": 1}\n{"trial": 2}\n{"trial": 3}\n', encoding="utf-8")

    sections = {
        "vs_benchmark": {
            "benchmark": "buyhold_xauusd_same_window",
            "strategy_total_r": 42.0,
            "strategy_return_pct": 31.5,
            "benchmark_return_pct": 18.0,
            "beats_benchmark_risk_adjusted": True,
        },
        "overfitting": {
            "dsr": 0.97,
            "n_trials_total": 3,
            "trials_log": str(trials_log),
            "oos_method": "walkforward",
            "oos_is_expectancy_ratio": 0.8,
        },
        "costs_included": {
            "spread": True,
            "swap": True,
            "slippage": True,
            "holds_overnight": False,
            "source": "config/exness_cent.yml",
        },
        "max_drawdown": {"r_multiple": -6.0, "pct": -8.2, "longest_losing_streak": 5},
        "data_provenance": [f"{data_file} | sha256:deadbeef1234 | ที่มา: MT5 export"],
        "sample_size": {"n_trades": 150, "threshold": 100},
        "invalidation": {
            "rule": "rolling-30-trade expectancy < 0.5 × backtest expectancy → HALT",
            "review_cadence": "weekly",
        },
    }
    sections.update(section_overrides)
    return build_card(
        "orb_ny15_v1",
        "tests/test_audit_card.py",
        base_dir=tmp_path,
        **{
            k: sections[k]
            for k in (
                "vs_benchmark",
                "overfitting",
                "costs_included",
                "max_drawdown",
                "data_provenance",
                "sample_size",
                "invalidation",
            )
        },
    )


def write_and_validate(tmp_path: Path, card: dict) -> tuple[str, list[str]]:
    path = write_card(card, tmp_path / "audit_card_orb_ny15_v1.json")
    return validate_card(path, base_dir=tmp_path)


# -- GO path --------------------------------------------------------------------


def test_full_card_passes(tmp_path):
    card = make_passing_card(tmp_path)
    assert card["verdict"] == "GO"
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "GO"
    assert reasons == []


# -- ขาดฟิลด์ละ 1 ฟิลด์ ทั้ง 7 ช่อง → NO_GO + reason ระบุช่อง ---------------------

_ONE_FIELD_PER_SECTION = [
    ("1_vs_benchmark", "beats_benchmark_risk_adjusted"),
    ("2_overfitting", "dsr"),
    ("3_costs_included", "slippage"),
    ("4_max_drawdown", "longest_losing_streak"),
    ("5_data_provenance", None),  # list ว่าง = ขาดทั้งช่อง
    ("6_sample_size", "n_trades"),
    ("7_invalidation", "rule"),
]


@pytest.mark.parametrize("section,field", _ONE_FIELD_PER_SECTION)
def test_missing_field_each_section_is_no_go(tmp_path, section, field):
    card = make_passing_card(tmp_path)
    if field is None:
        card[section] = []
    else:
        del card[section][field]
    path = write_card(card, tmp_path / "card.json")
    verdict, reasons = validate_card(path, base_dir=tmp_path)
    assert verdict == "NO_GO"
    assert any(section in r for r in reasons), reasons


@pytest.mark.parametrize("section,field", _ONE_FIELD_PER_SECTION)
def test_missing_whole_section_is_no_go(tmp_path, section, field):
    card = make_passing_card(tmp_path)
    del card[section]
    path = write_card(card, tmp_path / "card.json")
    verdict, reasons = validate_card(path, base_dir=tmp_path)
    assert verdict == "NO_GO"
    assert any(section in r for r in reasons), reasons


# -- Hard rules รายช่อง ----------------------------------------------------------


def test_dsr_092_is_no_go(tmp_path):
    card = make_passing_card(tmp_path)
    card["2_overfitting"]["dsr"] = 0.92
    # เลี่ยง tamper-guard: recompute verdict เหมือน pipeline ที่ซื่อสัตย์
    card = build_card(
        card["strategy_id"],
        card["generated_by"],
        base_dir=tmp_path,
        vs_benchmark=card["1_vs_benchmark"],
        overfitting=card["2_overfitting"],
        costs_included=card["3_costs_included"],
        max_drawdown=card["4_max_drawdown"],
        data_provenance=card["5_data_provenance"],
        sample_size=card["6_sample_size"],
        invalidation=card["7_invalidation"],
    )
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("dsr" in r and "0.92" in r for r in reasons), reasons


def test_low_sample_is_go_with_flag_in_reasons(tmp_path):
    card = make_passing_card(tmp_path, sample_size={"n_trades": 34, "threshold": 100})
    assert card["verdict"] == "GO"
    assert card["6_sample_size"]["flag_low_sample"] is True
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "GO"
    assert any("flag_low_sample" in r for r in reasons), reasons


def test_flag_low_sample_lie_is_no_go(tmp_path):
    """card ที่กรอกธงเองไม่ตรง n_trades = card โกหก → NO_GO."""
    card = make_passing_card(tmp_path)
    card["6_sample_size"] = {"n_trades": 34, "threshold": 100, "flag_low_sample": False}
    path = write_card(card, tmp_path / "card.json")
    verdict, reasons = validate_card(path, base_dir=tmp_path)
    assert verdict == "NO_GO"
    assert any("flag_low_sample" in r and "inconsistent" in r for r in reasons), reasons


def test_provenance_file_missing_is_no_go(tmp_path):
    card = make_passing_card(
        tmp_path,
        data_provenance=["backtest/data/ghost.csv | sha256:deadbeef1234 | ที่มา: MT5 export"],
    )
    assert card["verdict"] == "NO_GO"
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("file not found" in r for r in reasons), reasons


def test_provenance_missing_hash_is_no_go(tmp_path):
    data_file = tmp_path / "xauusd_m15.csv"
    card = make_passing_card(
        tmp_path, data_provenance=[f"{data_file} | ไม่มีแฮช | ที่มา: MT5 export"]
    )
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("sha256" in r for r in reasons), reasons


def test_trials_log_count_mismatch_is_no_go(tmp_path):
    card = make_passing_card(tmp_path)
    over = dict(card["2_overfitting"], n_trials_total=99)
    card = make_passing_card(tmp_path, overfitting=over)
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("n_trials_total" in r for r in reasons), reasons


def test_costs_placeholder_false_is_no_go(tmp_path):
    """กับดัก STATUS: ช่อง 3 ต้องเป็น false ได้จนกว่า F0 ให้เลขจริง → card นั้น NO_GO ตรง ๆ."""
    card = make_passing_card(
        tmp_path,
        costs_included={
            "spread": False,
            "swap": False,
            "slippage": False,
            "source": "config/exness_cent.yml",
        },
    )
    assert card["verdict"] == "NO_GO"
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("spread" in r for r in reasons) and any("slippage" in r for r in reasons)


def test_swap_required_when_holding_overnight(tmp_path):
    card = make_passing_card(
        tmp_path,
        costs_included={
            "spread": True,
            "swap": False,
            "slippage": True,
            "holds_overnight": True,
            "source": "config/exness_cent.yml",
        },
    )
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("swap" in r for r in reasons), reasons


def test_unparseable_invalidation_rule_is_no_go(tmp_path):
    card = make_passing_card(
        tmp_path, invalidation={"rule": "จะดูไปเรื่อย ๆ", "review_cadence": "weekly"}
    )
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("7_invalidation" in r for r in reasons), reasons


def test_benchmark_loss_is_no_go(tmp_path):
    vs = {
        "benchmark": "buyhold_xauusd_same_window",
        "strategy_total_r": -3.0,
        "strategy_return_pct": 2.0,
        "benchmark_return_pct": 18.0,
        "beats_benchmark_risk_adjusted": False,
    }
    card = make_passing_card(tmp_path, vs_benchmark=vs)
    verdict, reasons = write_and_validate(tmp_path, card)
    assert verdict == "NO_GO"
    assert any("beats_benchmark" in r for r in reasons), reasons


# -- ไฟล์ card เอง ---------------------------------------------------------------


def test_card_file_missing_is_no_go(tmp_path):
    verdict, reasons = validate_card(tmp_path / "ghost.json")
    assert verdict == "NO_GO"
    assert any("not found" in r for r in reasons)


def test_card_file_corrupt_is_no_go(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    verdict, reasons = validate_card(bad)
    assert verdict == "NO_GO"
    assert any("unreadable" in r for r in reasons)


def test_hand_edited_verdict_is_no_go(tmp_path):
    """แก้ verdict มือหลัง build (เนื้อ fail แต่เขียน GO) → tamper guard จับ."""
    card = make_passing_card(tmp_path)
    card["2_overfitting"]["dsr"] = 0.5
    card["verdict"] = "GO"  # โกหก
    path = write_card(card, tmp_path / "card.json")
    verdict, reasons = validate_card(path, base_dir=tmp_path)
    assert verdict == "NO_GO"


# -- Render ----------------------------------------------------------------------


def test_render_uses_numbers_from_json_only(tmp_path):
    card = make_passing_card(tmp_path)
    block = render_card_markdown(card)
    assert "AUDIT CARD — orb_ny15_v1" in block
    assert "dsr=0.97" in block
    assert "n_trades=150" in block
    assert "verdict: GO" in block
    # ทุก provenance entry โผล่ในบล็อก
    assert "sha256:deadbeef1234" in block


def test_cli_validate_exit_codes(tmp_path, capsys):
    from smartmoney.audit_card import main

    card = make_passing_card(tmp_path)
    path = write_card(card, tmp_path / "card.json")
    assert main(["validate", str(path), "--base-dir", str(tmp_path)]) == 0
    bad = make_passing_card(tmp_path)
    bad["verdict"] = "GO"
    bad["2_overfitting"]["dsr"] = 0.1
    bad_path = write_card(bad, tmp_path / "bad.json")
    assert main(["validate", str(bad_path), "--base-dir", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "NO_GO" in out


def test_build_card_json_roundtrip(tmp_path):
    card = make_passing_card(tmp_path)
    path = write_card(card, tmp_path / "card.json")
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded == card
