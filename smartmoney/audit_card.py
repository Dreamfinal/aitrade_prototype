"""Audit card 7 ช่อง (F1) — build / validate / render.

owner rule (2026-07-12): "7 ข้อฉันไม่ควรต้องถาม ระบบควรตรวจตัวเองได้" —
ทุกรายงานที่แนะนำ action เทรดต้องพก audit card ที่ตรวจด้วยโค้ด (hard rules
ตามตาราง `plan/fable/task-1.md`) ไม่ใช่ดุลยพินิจ. ประตูที่บังคับใช้ =
pre-trade-discipline-gate (required artifact) — โมดูลนี้เป็นแค่กติกา ไม่ใช่ประตูที่สอง.

Card file: ``reports/audit_card_<strategy_id>.json`` (schema_version 1).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1

# ทุก field ต้องมีครบ — ขาด field ใด ๆ = NO_GO ทันที (หลัก F1: ขาด = fail ไม่ใช่ warning)
_TOP_FIELDS = (
    "schema_version",
    "strategy_id",
    "generated_at",
    "generated_by",
    "verdict",
    "verdict_reasons",
)
_SECTION_FIELDS: dict[str, tuple[str, ...]] = {
    "1_vs_benchmark": (
        "benchmark",
        "strategy_total_r",
        "strategy_return_pct",
        "benchmark_return_pct",
        "beats_benchmark_risk_adjusted",
    ),
    "2_overfitting": (
        "dsr",
        "n_trials_total",
        "trials_log",
        "oos_method",
        "oos_is_expectancy_ratio",
    ),
    # holds_overnight เป็น field เสริม (ไม่บังคับ): true = กลยุทธ์ถือข้ามคืน → swap ต้อง true
    "3_costs_included": ("spread", "swap", "slippage", "source"),
    "4_max_drawdown": ("r_multiple", "pct", "longest_losing_streak"),
    # 5_data_provenance เป็น list ของ "path | sha256:<hash> | ที่มา: <source>"
    "6_sample_size": ("n_trades", "flag_low_sample", "threshold"),
    "7_invalidation": ("rule", "review_cadence"),
}

_DSR_MIN = 0.95
_OOS_RATIO_MIN = 0.5
_PROVENANCE_HASH_RE = re.compile(r"sha256:\s*[0-9a-fA-F]{8,64}")
# กติกาช่อง 7: rule ต้อง parse ได้ = มีตัวเลขเทียบ + เครื่องหมายเปรียบเทียบ + เงื่อนไข HALT ชัด
_RULE_NUMBER_RE = re.compile(r"\d")
_RULE_COMPARE_RE = re.compile(r"<=|>=|[<>≤≥]")
_RULE_HALT_RE = re.compile(r"halt|หยุด", re.IGNORECASE)


def _missing_fields(card: dict) -> list[str]:
    missing = [f"missing field: {key}" for key in _TOP_FIELDS if key not in card]
    for section, fields in _SECTION_FIELDS.items():
        block = card.get(section)
        if not isinstance(block, dict):
            missing.append(f"missing field: {section}")
            continue
        missing.extend(
            f"missing field: {section}.{field}" for field in fields if field not in block
        )
    prov = card.get("5_data_provenance")
    if not isinstance(prov, list) or not prov:
        missing.append("missing field: 5_data_provenance (non-empty list required)")
    return missing


def _resolve(path_str: str, base_dir: Path) -> Path:
    p = Path(path_str)
    return p if p.is_absolute() else base_dir / p


def _count_trials(trials_log: Path) -> int | None:
    """นับทุก combo ที่เคยรันจาก trials log (JSONL: 1 บรรทัด = 1 trial)."""
    if not trials_log.exists():
        return None
    with open(trials_log, encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def _evaluate(card: dict, base_dir: Path) -> tuple[str, list[str]]:
    """Hard rules ตามตาราง task-1.md — คืน (verdict, verdict_reasons).

    verdict = GO เมื่อช่อง 1,2,3,5,7 ผ่านครบ · ช่อง 4,6 = disclosure
    (6 ติดธง low sample = ไม่ fail แต่ verdict_reasons ต้องระบุ) ·
    ขาด field ใด ๆ / ไฟล์อ้างอิงไม่มีจริง = NO_GO ทันที.
    """
    failures = _missing_fields(card)
    notes: list[str] = []
    if failures:
        return "NO_GO", failures

    # ช่อง 1 — ต้องชนะ benchmark แบบ risk-adjusted
    if card["1_vs_benchmark"]["beats_benchmark_risk_adjusted"] is not True:
        failures.append("1_vs_benchmark: beats_benchmark_risk_adjusted is not true")

    # ช่อง 2 — DSR + trials log จริง + OOS/IS ratio
    over = card["2_overfitting"]
    if not isinstance(over["dsr"], (int, float)) or over["dsr"] < _DSR_MIN:
        failures.append(f"2_overfitting: dsr {over['dsr']} < {_DSR_MIN}")
    trials_path = _resolve(str(over["trials_log"]), base_dir)
    actual_trials = _count_trials(trials_path)
    if actual_trials is None:
        failures.append(f"2_overfitting: trials_log not found: {over['trials_log']}")
    elif actual_trials != over["n_trials_total"]:
        failures.append(
            f"2_overfitting: n_trials_total {over['n_trials_total']} "
            f"does not match trials_log ({actual_trials} trials)"
        )
    ratio = over["oos_is_expectancy_ratio"]
    if not isinstance(ratio, (int, float)) or ratio < _OOS_RATIO_MIN:
        failures.append(f"2_overfitting: oos_is_expectancy_ratio {ratio} < {_OOS_RATIO_MIN}")

    # ช่อง 3 — spread & slippage ต้อง true เสมอ; swap ต้อง true ถ้าถือข้ามคืน
    costs = card["3_costs_included"]
    for cost_key in ("spread", "slippage"):
        if costs[cost_key] is not True:
            failures.append(f"3_costs_included: {cost_key} is not true")
    if costs.get("holds_overnight") is True and costs["swap"] is not True:
        failures.append("3_costs_included: swap is not true (strategy holds overnight)")

    # ช่อง 5 — ทุกไฟล์ข้อมูลมี hash + ที่มา + ไฟล์ต้องมีอยู่จริง
    for i, entry in enumerate(card["5_data_provenance"]):
        parts = [p.strip() for p in str(entry).split("|")]
        if len(parts) < 3:
            failures.append(
                f"5_data_provenance[{i}]: expected 'path | sha256:<hash> | ที่มา: <source>'"
            )
            continue
        if not _PROVENANCE_HASH_RE.search(parts[1]):
            failures.append(f"5_data_provenance[{i}]: missing sha256 hash")
        if not parts[2]:
            failures.append(f"5_data_provenance[{i}]: missing source (ที่มา)")
        if not _resolve(parts[0], base_dir).exists():
            failures.append(f"5_data_provenance[{i}]: file not found: {parts[0]}")

    # ช่อง 6 — disclosure: recompute ธง กัน card โกหก; ติดธง = ระบุใน reasons (ไม่ fail)
    sample = card["6_sample_size"]
    expected_flag = sample["n_trades"] < sample["threshold"]
    if bool(sample["flag_low_sample"]) != expected_flag:
        failures.append(
            f"6_sample_size: flag_low_sample={sample['flag_low_sample']} inconsistent "
            f"with n_trades={sample['n_trades']} threshold={sample['threshold']}"
        )
    elif expected_flag:
        notes.append(
            f"flag_low_sample: n_trades={sample['n_trades']} < threshold={sample['threshold']}"
        )

    # ช่อง 7 — invalidation rule ต้องไม่ว่าง + parse ได้
    rule = str(card["7_invalidation"]["rule"] or "")
    if not rule.strip():
        failures.append("7_invalidation: rule is empty")
    elif not (
        _RULE_NUMBER_RE.search(rule)
        and _RULE_COMPARE_RE.search(rule)
        and _RULE_HALT_RE.search(rule)
    ):
        failures.append(
            "7_invalidation: rule not parseable "
            "(need a number, a comparison, and an explicit HALT condition)"
        )

    verdict = "GO" if not failures else "NO_GO"
    return verdict, failures + notes


def build_card(
    strategy_id: str,
    generated_by: str,
    *,
    vs_benchmark: dict,
    overfitting: dict,
    costs_included: dict,
    max_drawdown: dict,
    data_provenance: list[str],
    sample_size: dict,
    invalidation: dict,
    generated_at: str | None = None,
    base_dir: Path | None = None,
) -> dict:
    """สร้าง card + คำนวณ verdict ด้วย rule engine เดียวกับ validate_card.

    flag_low_sample คำนวณจาก n_trades/threshold เสมอ (pipeline ห้ามกรอกธงเอง).
    """
    sample = dict(sample_size)
    sample.setdefault("threshold", 100)
    sample["flag_low_sample"] = sample["n_trades"] < sample["threshold"]

    card = {
        "schema_version": SCHEMA_VERSION,
        "strategy_id": strategy_id,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generated_by": generated_by,
        "1_vs_benchmark": dict(vs_benchmark),
        "2_overfitting": dict(overfitting),
        "3_costs_included": dict(costs_included),
        "4_max_drawdown": dict(max_drawdown),
        "5_data_provenance": list(data_provenance),
        "6_sample_size": sample,
        "7_invalidation": dict(invalidation),
        "verdict": "NO_GO",
        "verdict_reasons": [],
    }
    verdict, reasons = _evaluate(card, base_dir or Path.cwd())
    card["verdict"] = verdict
    card["verdict_reasons"] = reasons
    return card


def write_card(card: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def validate_card(path: str | Path, base_dir: Path | None = None) -> tuple[str, list[str]]:
    """ตรวจ card จากไฟล์ — คืน (verdict, reasons). ไฟล์หาย/พัง = NO_GO ไม่ใช่ exception.

    base_dir ใช้ resolve path อ้างอิงใน card (trials_log / provenance);
    ponytail: default = cwd — card จริงเขียน path แบบ repo-relative และ gate รันจาก repo root
    """
    card_path = Path(path)
    if not card_path.exists():
        return "NO_GO", [f"audit card file not found: {path}"]
    try:
        card = json.loads(card_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return "NO_GO", [f"audit card unreadable: {exc}"]
    if not isinstance(card, dict):
        return "NO_GO", ["audit card must be a JSON object"]

    verdict, reasons = _evaluate(card, base_dir or Path.cwd())
    stored = card.get("verdict")
    if stored != verdict:
        # กัน card ถูกแก้มือหลัง build (เลขทุกตัวต้องมาจาก pipeline)
        reasons = reasons + [f"stored verdict {stored!r} != computed {verdict!r}"]
        verdict = "NO_GO"
    return verdict, reasons


_RENDER_ROWS = (
    ("1 vs benchmark", "1_vs_benchmark"),
    ("2 overfitting", "2_overfitting"),
    ("3 costs included", "3_costs_included"),
    ("4 max drawdown", "4_max_drawdown"),
    ("6 sample size", "6_sample_size"),
    ("7 invalidation", "7_invalidation"),
)


def render_card_markdown(card: dict) -> str:
    """Render บล็อก AUDIT CARD สำหรับ REPORT ถึง owner — เลขทุกตัวมาจาก card JSON."""

    def fmt(block: dict) -> str:
        return " · ".join(f"{k}={v}" for k, v in block.items())

    lines = [
        f"### AUDIT CARD — {card.get('strategy_id', '?')}",
        "",
        f"- generated_by: `{card.get('generated_by', '?')}` @ {card.get('generated_at', '?')}",
        f"- **verdict: {card.get('verdict', '?')}**",
        "",
        "| ช่อง | ค่า (จากไฟล์) |",
        "|---|---|",
    ]
    for label, key in _RENDER_ROWS:
        block = card.get(key)
        lines.append(f"| {label} | {fmt(block) if isinstance(block, dict) else block} |")
    prov = card.get("5_data_provenance") or []
    lines.append(f"| 5 data provenance | {'<br>'.join(str(p) for p in prov)} |")
    reasons = card.get("verdict_reasons") or []
    lines.append(f"| verdict_reasons | {'<br>'.join(reasons) if reasons else 'none'} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit card 7 ช่อง — validate / render")
    sub = parser.add_subparsers(dest="command", required=True)
    v_p = sub.add_parser("validate", help="ตรวจ card → verdict + reasons (exit 2 เมื่อ NO_GO)")
    v_p.add_argument("card", help="path ไป audit_card JSON")
    v_p.add_argument("--base-dir", default=None, help="ฐาน resolve path อ้างอิง (default: cwd)")
    r_p = sub.add_parser("render", help="พิมพ์บล็อก AUDIT CARD (markdown) จากไฟล์")
    r_p.add_argument("card", help="path ไป audit_card JSON")
    args = parser.parse_args(argv)

    if args.command == "validate":
        base = Path(args.base_dir) if args.base_dir else None
        verdict, reasons = validate_card(args.card, base_dir=base)
        print(f"verdict: {verdict}")
        for reason in reasons:
            print(f"- {reason}")
        return 0 if verdict == "GO" else 2

    card_path = Path(args.card)
    if not card_path.exists():
        print(f"ERROR: audit card file not found: {args.card}", file=sys.stderr)
        return 1
    card = json.loads(card_path.read_text(encoding="utf-8"))
    print(render_card_markdown(card))
    return 0


if __name__ == "__main__":
    sys.exit(main())
