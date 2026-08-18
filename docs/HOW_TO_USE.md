# AITrade usage guide

## 1. Start safely

Install dependencies, copy `config/.env.example` to a local `.env`, and leave credential fields blank unless terminal auto-login is genuinely required. The recommended MT5 setup is to open and authenticate the terminal yourself, then let Python attach by terminal path.

Always begin with:

```powershell
$env:AITRADE_MODE='demo'
$env:PYTHONUTF8='1'
python -m pytest -q
```

## 2. Understand the trading path

The body pipeline is:

1. `body.senses.sense()` gathers numeric evidence and chart images.
2. `body.strategy.decide()` returns a `Signal` or `None`.
3. `body.safeguards.check()` applies kill-switch, mode, size, loss and price checks.
4. `body.execution.place()` submits and reconciles an order.

The strategy entry point is `body/strategy.py`. Do not change execution logic merely to fit a strategy experiment.

## 3. Run one demo cycle

With a demo terminal connected:

```powershell
python -m body.run_once
```

Generated logs and runtime state are intentionally ignored by git. Inspect them locally and never publish account metadata.

## 4. Paper research

Read `plan/fable/overview.md` and the task documents before running research. New trials must be pre-registered before results are observed. Use transaction costs and preserve DSR/trial-count accounting.

## 5. Dashboard/API

```powershell
python -m uvicorn server:app --reload
```

Useful endpoints include `/report`, `/account`, `/positions`, `/smartmoney`, `/cockpit`, `/analyze/{coin}` and `/ohlcv/{coin}`.

## 6. Before any real-money discussion

Require an independent code review, full deterministic test pass, broker-specific contract verification, execution-realism evidence, a risk budget and explicit human approval. Repository access alone is never approval to trade.

