# Project status

Snapshot date: 2026-08-18

## Current position

AITrade has working analysis, backtest, dashboard/API, risk-gate and paper-trading components. It should be treated as a prototype with several research tracks, not as a finished autonomous trader.

The main research direction is to build a library of strategies for distinct market regimes, then design a trigger/router that selects among them. The project deliberately avoids searching for one strategy that is expected to work in every regime.

## Important completed work

- Direction-aware thesis P&L storage supports long and short records.
- Ledger-corruption mitigation separates order fingerprints by trading day and keeps thesis persistence from crashing the runner.
- Backtest tooling includes transaction costs, walk-forward checks, Monte Carlo drawdown and Deflated Sharpe Ratio.
- Paper safeguards and order reconciliation have targeted regression coverage.
- Earlier range-regime trial candidates did not pass the required DSR threshold; do not tune them after seeing the result without pre-registering a new experiment.

## Work still open

1. Independently review the ledger-corruption fix and run the full test suite before reopening the Track A paper runner.
2. Wire trade direction through both the Track A runner and manual paper path, with explicit long/short tests.
3. Rebase the execution experiment onto pending-stop architecture with hard server-side SL before claiming parity with the backtest entry model.
4. Re-test the third strategy's apparent 06:00Z concentration using non-overlapping daily evidence.
5. Define exit semantics before tuning timeframe or take-profit behavior.
6. Build a regime selector only after enough independently validated strategies exist.

## Operational holds

- No real-money trading is authorized by this repository.
- The original workstation scheduler was disabled and is not included in this snapshot.
- Passing tests is necessary but not sufficient to enable continuous or live execution.
- Private runtime state and account-specific evidence were removed; regenerate evidence on a demo account or public data source.

## Suggested resume point

Read `body/paper_risk.py`, `body/paper_runner.py`, `tests/body/test_paper_risk.py`, `tests/body/test_paper_runner.py`, `plan/fable/task-12.md`, and `plan/fable/task-13.md`. Verify deterministic behavior before connecting a terminal.

