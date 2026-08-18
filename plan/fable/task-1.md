# F1 — Audit card 7 ช่อง เข้า discipline-gate

> เจ้าของ: Rex/worker · ไม่ขึ้นกับ F0 (ทำขนานได้)
> ที่มา: owner สั่ง 2026-07-12 — *"7 ข้อฉันไม่ควรต้องถาม นายควรตรวจตัวเองได้ มันควรอยู่ในโปรเซสการตรวจ"* — เดิม Rex ทำ checklist ให้ owner ถามเอง = กลับหัว; ต้องฝังให้ระบบ**บังคับตอบครบก่อนถึงมือ owner**

## หลักการ

- ช่องที่**คำนวณได้** → pipeline ต้องพ่นออกมาเสมอ ขาด = fail ไม่ใช่ warning
- ช่องที่**คำนวณไม่ได้** (provenance, invalidation) → บังคับเป็นฟิลด์ กรอกไม่ครบ = ยังไม่เรียกว่าเสร็จ
- จุดฝัง: **`.claude/skills/pre-trade-discipline-gate/`** — skill นี้อ่าน checklist + `exposure_decision` + `circuit_breaker_decision` + thesis แล้วผลิต `pre_trade_discipline_decision` (GO/NO_GO) อยู่แล้ว → **เพิ่ม required artifact ตัวใหม่: `audit_card`** เข้าเงื่อนไขเดิม อย่าสร้างประตูที่สอง

## Schema — `reports/audit_card_<strategy_id>.json`

```json
{
  "schema_version": 1,
  "strategy_id": "orb_ny15_v1",
  "generated_at": "2026-07-15T21:00:00+07:00",
  "generated_by": "backtest/run.py",

  "1_vs_benchmark": {
    "benchmark": "buyhold_xauusd_same_window",
    "strategy_total_r": 0.0,
    "strategy_return_pct": 0.0,
    "benchmark_return_pct": 0.0,
    "beats_benchmark_risk_adjusted": false
  },
  "2_overfitting": {
    "dsr": 0.0,
    "n_trials_total": 0,
    "trials_log": "backtest/trials_log.jsonl",
    "oos_method": "walkforward",
    "oos_is_expectancy_ratio": 0.0
  },
  "3_costs_included": {
    "spread": false, "swap": false, "slippage": false,
    "source": "config/exness_cent.yml"
  },
  "4_max_drawdown": { "r_multiple": 0.0, "pct": 0.0, "longest_losing_streak": 0 },
  "5_data_provenance": [
    "backtest/data/xauusd_m15.csv | sha256:<hash> | ที่มา: <MT5 export / dukascopy>"
  ],
  "6_sample_size": { "n_trades": 0, "flag_low_sample": true, "threshold": 100 },
  "7_invalidation": {
    "rule": "rolling-30-trade expectancy < 0.5 × backtest expectancy → HALT",
    "review_cadence": "weekly"
  },
  "verdict": "NO_GO",
  "verdict_reasons": []
}
```

## กติกา verdict (hard rules — เขียนเป็นโค้ด ไม่ใช่ดุลยพินิจ)

| ช่อง | เงื่อนไขผ่าน |
|---|---|
| 1 | `beats_benchmark_risk_adjusted == true` |
| 2 | `dsr >= 0.95` **และ** `n_trials_total` ตรงกับ trials_log จริง (นับทุก combo ที่เคยรัน ไม่ใช่เฉพาะตัวที่ชนะ) **และ** `oos_is_expectancy_ratio >= 0.5` |
| 3 | spread & slippage = true เสมอ; swap = true ถ้ากลยุทธ์ถือข้ามคืน |
| 4 | มีค่าครบ (ไม่มีเกณฑ์ตก — เป็นข้อมูลให้ owner เห็น) |
| 5 | ทุกไฟล์ข้อมูลมี hash + ที่มา; ไฟล์ต้องมีอยู่จริง (ตรวจ path) |
| 6 | `n_trades >= 100` → flag_low_sample=false; ต่ำกว่า = ติดธง (ไม่ fail แต่ verdict ต้องระบุ) |
| 7 | rule ไม่ว่าง + parse ได้ (มีตัวเลขเทียบ + เงื่อนไข halt ชัด) |

`verdict = GO` เมื่อ 1,2,3,5,7 ผ่านครบ · ช่อง 4,6 เป็น disclosure (โชว์เสมอ) · ขาดฟิลด์ใด ๆ / ไฟล์ไม่ครบ = **NO_GO ทันที**

## งานที่ต้องทำ

1. เขียน `smartmoney/audit_card.py` (หรือโมดูลกลางที่ `backtest/` import ได้) — ฟังก์ชัน `build_card(...)` + `validate_card(path) -> (verdict, reasons)`
2. แก้ pre-trade-discipline-gate: รับ path `audit_card` เพิ่ม; ไม่มีไฟล์/validate ไม่ผ่าน/verdict=NO_GO → gate ตอบ NO_GO พร้อม reason
3. เพิ่มฟิลด์ `invalidation` + บล็อก `evidence_6` (6 ครอบครัวหลักฐานจากคำแนะนำบอส — สเปค+รูปทรง: `boss6.md`) เข้า thesis flow (`trader-memory-core` — เรียก `thesis_store.py` ตรง อย่าใช้ CLI) — thesis ที่ไม่มี invalidation หรือ evidence_6 ไม่ครบ 6 คีย์ = ingest ไม่ผ่าน · F1 บังคับเชิงโครง (6 คีย์ + รูปทรงถูก; na_reason อนุญาตเมื่อโมดูลยังไม่มา)
4. เทมเพลตรายงานถึง owner: ทุกREPORTที่แนะนำ action เทรดต้องมีบล็อก AUDIT CARD (render จาก JSON — เลขทุกตัวมาจากไฟล์ ห้ามพิมพ์มือ)

## Tests (pytest — เข้า suite เดิม, อย่าลืม `PYTHONUTF8=1`)

- card ครบ + เกณฑ์ผ่าน → GO
- ขาดฟิลด์ละ 1 ฟิลด์ (loop ทั้ง 7 ช่อง) → NO_GO พร้อม reason ระบุช่อง
- `dsr=0.92` → NO_GO · `n_trades=34` → GO ได้แต่ flag_low_sample=true โผล่ใน verdict_reasons
- ไฟล์ใน provenance ไม่มีจริง → NO_GO
- thesis ไม่มี invalidation → ingest fail
- thesis ที่ `evidence_6` ขาดคีย์ / คีย์รูปทรงผิด (ไม่มีทั้งชุด metric-value-source-asof และไม่มี na_reason) → ingest fail

## Done เมื่อ

- [ ] negative tests ข้างบนผ่านครบ (ประตูมีฟันจริง — มาตรฐานเดียวกับ Wave 11.1)
- [ ] รันสายจบ demo: card ปลอม 1 ใบ → gate → GO/NO_GO ตรง spec
- [ ] เอกสารสั้น 10 บรรทัดใน `docs/STOCKS_LANE.md` style (คำสั่งคัดลอกได้) ต่อท้าย `docs/HOW_TO_USE.md`
