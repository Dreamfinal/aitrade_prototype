"""backtest/walkforward.py — anchored walk-forward overfit check.

Tune params on an expanding in-sample window, score the *next* (out-of-sample) window, repeat.
wf_efficiency = mean(oos_sharpe) / mean(is_sharpe): a strategy that only works because it was
fitted to its own data collapses out-of-sample, so efficiency < 0.5 flags overfit.

param_grid stays tiny (≤3) on purpose — a big grid is exactly the combo-hunting DSR punishes.
Runs on `engine.simulate` (or any sim_fn with the same (ind_df, **params)->{"trades":[...]} shape).
"""
import numpy as np

from backtest import engine
from backtest.deflated_sharpe import sharpe, trade_returns

WF_OVERFIT_THRESHOLD = 0.5   # starting point — walk-forward/OOS ก่อนเชื่อ (spec §4 กฎกันพลาด #1)
MAX_GRID = 3                 # ≤3 — keep the search small (spec §3 C-B, anti-overfit)


def _run_sharpe(ind_df, params, simulate_fn):
    return sharpe(trade_returns(simulate_fn(ind_df, **params)["trades"]))


def walk_forward(ind_df, param_grid, *, n_splits=3, simulate_fn=engine.simulate):
    """Anchored walk-forward over `ind_df`. Returns is/oos sharpe, wf_efficiency, overfit flag,
    and per-split detail. Raises if param_grid > MAX_GRID (guard against overfitting via search)."""
    if len(param_grid) > MAX_GRID:
        raise ValueError(f"param_grid must be ≤{MAX_GRID} (anti-overfit, spec §3 C-B); got {len(param_grid)}")
    if not param_grid:
        raise ValueError("param_grid is empty")
    n = len(ind_df)
    fold = n // (n_splits + 1)
    if fold < 2:
        return {"is_sharpe": 0.0, "oos_sharpe": 0.0, "wf_efficiency": 0.0, "overfit": True,
                "n_splits": n_splits, "splits": [], "note": "not enough bars for walk-forward"}
    is_sharpes, oos_sharpes, splits = [], [], []
    for j in range(1, n_splits + 1):
        train = ind_df.iloc[:j * fold]                              # expanding in-sample
        test = ind_df.iloc[j * fold:] if j == n_splits else ind_df.iloc[j * fold:(j + 1) * fold]
        best_p, best_is = max(((p, _run_sharpe(train, p, simulate_fn)) for p in param_grid),
                              key=lambda x: x[1])                   # tune in-sample only
        oos = _run_sharpe(test, best_p, simulate_fn)               # score untouched OOS window
        is_sharpes.append(best_is)
        oos_sharpes.append(oos)
        splits.append({"params": best_p, "is_sharpe": best_is, "oos_sharpe": oos})
    is_s = float(np.mean(is_sharpes))
    oos_s = float(np.mean(oos_sharpes))
    eff = oos_s / is_s if is_s > 0 else 0.0                        # no in-sample edge -> 0, flagged
    return {"is_sharpe": is_s, "oos_sharpe": oos_s, "wf_efficiency": eff,
            "overfit": eff < WF_OVERFIT_THRESHOLD, "n_splits": n_splits, "splits": splits}
