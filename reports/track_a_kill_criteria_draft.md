# Track A — kill-criteria draft + timeline (for Rex to bless before any live run)

> Mission: `plan/fable/task-6.md` (mission_id `m-20260721-090002-trka`) · Dex, 2026-07-21
> **Scope of this document:** propose numbers only. **No live run has started or will start
> until Rex signs off on this page** (D-25: "ยังไม่เริ่มรันจริงจนกว่า Rex เคาะเลข").
> Source of truth for the numbers = `body/kill_criteria.py` (this file mirrors it in prose).

## Why Track A exists (read before the numbers, so they aren't misread as an edge test)

D-22's math: D's per-trade Sharpe is 0.0808 → separating that edge from zero at t≈2 needs
n≈610 trades. D fires ~177 trades/year → ~3.5 years. A 4–6 week paper run gives n≈15–25 trades —
enough to see the **machine** work, nowhere near enough to say anything about **edge**. Any
profit/loss number Track A produces over 4–6 weeks is not a verdict on D. The verdict Track A
produces is: did the signal fire correctly, was sizing correct, did the discipline caps hold,
did the observed cost match the model.

## Kill criteria (draft numbers)

| # | Trigger | Threshold | Source | Status |
|---|---|---|---|---|
| 1 | Observed spread persistently over p99 | > $0.26/oz on **3 consecutive fills** | p99 = D-18 (238k real MT5 ticks) · **the "3 consecutive" window is NOT measured — it's this draft's proposal for what "ต่อเนื่อง" (persistent) means. Please confirm or change.** | draft |
| 2 | Drawdown | > 22.9% of paper account | backtest maxDD, `reports/fable_backtest.json` (D-22) | measured |
| 3 | Losing streak | > 9 consecutive losing trades | backtest longest losing streak (D-22) | measured |
| 4 | Pipe breaks | ≥ 3 (fill/symbol/sizing/discipline-layer failures) | task-6.md #8's own number — operational, not a backtest stat | draft |

A trigger here means **the system is working as designed** (task-6.md #8) — it is not a failure
report. `body/kill_criteria.py:evaluate()` computes all four every cycle from the paper ledger
and returns every breach found (not just the first); `body/paper_runner.py` logs the result each
cycle but does not auto-halt anything yet (nothing is live).

## What's built (code, not yet run against the live feed)

- **EXPERIMENT disarmed** — `body/strategy.py: decide()` now always returns `None` (was:
  long-only smart-money EXPERIMENT that fired a real order every scheduler tick via
  `run_once.py → execution.place() → broker.send()`). Verified by `tests/body/test_strategy.py`.
- **`XAUUSDc` fixed** — `body/senses.py`'s default symbol. (`body/run_once.py`/`execution.py`
  keep `XAUUSDm` on purpose — that's the boss's separate Standard account, unrelated to Cent.)
- **`body/paper_engine.py`** — reuses `backtest/fable/engine.py`'s own `_try_fill`/`_manage`
  fill functions (imported, not duplicated) so a paper fill is provably identical to what the
  backtest would compute on the same bars — this is the "the machine is correct" proof itself.
- **`body/paper_strategy.py`** — feeds live box bars into the *unmodified*
  `backtest.fable.strategy_d.StraddleStrategy.plan()`.
- **`body/paper_broker.py`** — read-only tick/symbol_info off the real MT5 feed + its own
  append-only JSONL ledger. Has no `send()`/`positions()` method at all — cannot place a real
  order regardless of caller behavior (D-03).
- **`body/paper_risk.py`** — discipline layer:
  - **circuit-breaker** and **position-sizer**: called as subprocesses against the real scripts
    under `.claude/skills/*/scripts/` (D-04 — nothing under `.claude/skills/` was edited).
  - **trader-memory-core**: imported directly (it has no CLI `register` subcommand, so this is
    the only way — task-6.md #5 explicitly allows import or subprocess). Every paper signal
    becomes a thesis in **`state/paper/theses/`** — a directory dedicated to Track A, kept
    separate from the shared `state/theses/` the stock lane and any real-gold thesis already
    use. Sharing that directory would let this paper ledger's P&L leak into the real stock
    lane's circuit-breaker drawdown math (or vice versa).
  - **3%/day total risk cap + max 3 concurrent positions across clusters** (Rex 2026-07-20,
    task-6.md #6) — encoded in `can_open_new_position()`. Track A trades gold only, so the
    cross-cluster cap can't bind yet; it's there ready for a Phase 2 multi-instrument expansion.
- **`body/kill_criteria.py`** — the table above, as a pure function over the ledger.
- **107 tests** in `tests/body/` (engine identity, strategy adapter, broker, risk caps + real
  skill-script calls, kill criteria, and the full runner orchestration including the re-arm
  case) — all pass. Full suite (`tests/`, excluding `network`): 693/694 pass, 1 unrelated
  pre-existing flaky test (passes in isolation; unrelated to this change).

## Spec gaps found — flagged, not silently decided

1. **position-sizer's headline number doesn't fit gold.** The skill's `final_recommended_shares`
   is `int(dollar_risk / risk_per_share)` — correct for whole stock shares, but a $1 gold risk
   budget divided by a $20+ stop distance floors to 0 almost every day. `body/paper_runner.py`
   re-derives the fractional oz from the skill's own raw `dollar_risk`/`risk_per_share` numbers
   and rounds to the broker's real 0.01 lot step instead of trusting the integer headline field.
   The skill script itself is untouched; only how its output is *read* changed.
2. **audit-card / pre-trade-discipline-gate were not wired into paper entries.** Both are
   edge-quality gates (audit-card's hard rule is DSR ≥ 0.95; D's real DSR is 0.0174). Gating
   every paper fill on them would make Track A structurally unable to run at all — the opposite
   of D-22's reframe (paper is explicitly not how edge gets proven here, the math doesn't
   support it in this time-box). The real-money gate (F5) is untouched by this decision. Flag if
   you want it wired differently — I did not build a fabricated audit card to force a GO.
3. **trader-memory-core's `thesis_type` enum has no FX/straddle option.** Used the closest fit,
   `pivot_breakout`, with `require_discipline=False` (D is deliberately indicator-free by
   design — no boss6 evidence to attach). Flag if this should be reclassified.

## Timeline (4–6 weeks, task-6.md)

| Week | Checkpoint |
|---|---|
| 0 | **This document approved by Rex** — numbers in the table above confirmed or changed. Nothing runs before this. |
| 1 | First live cycles start (paper only). Expect ~0–2 fills/week at D's ~177/yr rate on gold alone. Watch: does the box plan build correctly every day, does the discipline gate log sane decisions, does spread tracking work. |
| 2–3 | Mid-point check: read the ledger + kill_criteria output. No PASS/FAIL judgment on P&L (D-22) — only "did anything trip a kill criterion." |
| 4 | Decision point: extend to week 6 or stop at 4, depending on trade count so far (D-22: expect ~15–25 trades total over 4–6 weeks). |
| 5–6 | Close out. Report to Rex+owner: signal-correct?, sizing-correct?, caps held?, cost matched model? — the actual Track A pass condition (task-6.md), independent of the paper P&L sign. |

## Definition of done for THIS mission (met)

EXPERIMENT disarmed (code+test) · `XAUUSDc` fixed · discipline layer wired without touching
`.claude/skills/` · 3%/day + ~3-concurrent-cross-cluster caps encoded in code · kill-criteria
draft (this document) · `PYTHONUTF8=1` used for every skill-script subprocess call · report
sent to Rey (project: aitrade, mission_id `m-20260721-090002-trka`).
