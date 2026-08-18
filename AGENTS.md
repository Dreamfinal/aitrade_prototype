# AGENTS.md

This repository is a sanitized educational snapshot of AITrade. Read `README.md`, `PROJECT_STATUS.md`, `Design.md`, and the relevant tests before changing behavior.

## Mission

Improve the prototype as a research and paper-trading system. Do not infer authorization for live trading, broker deployment, scheduled execution, or use of real funds.

## Non-negotiable safety rules

1. Never commit credentials, MT5 account IDs, passwords, broker tokens, API keys, personal file paths, trade journals, or account screenshots.
2. Keep secrets in local environment variables only. `config/.env.example` must contain blanks or placeholders.
3. Preserve `AITRADE_MODE=demo` as the default and keep safeguards fail-closed.
4. Do not weaken the kill switch, lot cap, daily-loss cap, price-deviation checks, SL/TP-side checks, idempotency, or reconciliation without explicit human review.
5. Treat backtest output as research evidence, not permission to trade.
6. Numbers in reports must come from reproducible artifacts. Do not copy performance figures from prose or memory.

## Working map

- Market access: `data_provider/`
- Analysis and advisory: `analysis/`
- Strategy research: `backtest/`, especially `backtest/fable/`
- Evidence and risk: `smartmoney/`
- Trading path: `body/`
- API and dashboard: `server.py`, `output/`
- Tests: `tests/`

The live-shaped path is `body.senses` → `body.strategy.decide` → `body.safeguards` → `body.execution`. Paper workflows are in `body.paper_*`.

## Before submitting a change

Run the narrowest relevant tests first, then:

```powershell
$env:PYTHONUTF8='1'
python -m pytest -q
```

If a test needs MT5, separate terminal-dependent verification from deterministic tests and document what could not run. Never insert a real login or password to make CI pass.

## Recommended next work

Start from `PROJECT_STATUS.md`. The safest useful tasks are deterministic tests, documentation cleanup, decoupling broker-specific configuration, and completing paper-only direction wiring before any execution-architecture claim.

