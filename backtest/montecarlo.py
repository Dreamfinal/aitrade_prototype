"""backtest/montecarlo.py — Monte Carlo drawdown stress on the trade-list.

Reshuffle the order of the trades (and optionally jitter each return with execution-slippage
noise), rebuild the fixed-stake equity curve, take its max drawdown — repeat n_sims times to
get a *distribution* of drawdowns. The headline `p95_dd` is "the drawdown to brace for": a
sequence-of-returns risk the single historical ordering hides.

Pure numpy. Same `net_ret` series `engine.simulate()` emits; same fixed-stake equity model as
`engine.stats` (start = stake, cumulative net P&L).
"""
import numpy as np

from backtest.engine import DEFAULT_STAKE


def _max_drawdown_pct(pnls, stake):
    """Max drawdown (%) of the fixed-stake cumulative equity, seeded at `stake`."""
    cum = peak = stake
    max_dd = 0.0
    for p in pnls:
        cum += p
        if cum > peak:
            peak = cum
        elif peak > 0:
            max_dd = max(max_dd, (peak - cum) / peak * 100.0)
    return max_dd


def monte_carlo_drawdown(trades, *, n_sims=1000, slippage_pct=0.0, stake=DEFAULT_STAKE, seed=None):
    """Distribution of max-drawdown over reshuffled (+ slippage-jittered) trade orderings.

    slippage_pct: std of a per-trade gaussian drag on net_ret (0 = pure reshuffle). seed: pass
    an int for reproducible runs (tests/report). Returns p95/p50/mean/max drawdown %.
    Empty trade-list -> all zeros (honest 'no trades', not a crash)."""
    returns = np.array([t["net_ret"] for t in trades], dtype=float)
    n = returns.size
    if n == 0:
        return {"p95_dd": 0.0, "p50_dd": 0.0, "mean_dd": 0.0, "max_dd": 0.0,
                "n_sims": n_sims, "n_trades": 0}
    rng = np.random.default_rng(seed)
    dds = np.empty(n_sims)
    # ponytail: O(n_sims·n) python loop — clear and fast enough for n_sims~1e3, n~few-hundred.
    # Vectorize (argsort a random matrix + cumulative-max) only if this becomes a hot path.
    for s in range(n_sims):
        r = returns[rng.permutation(n)]
        if slippage_pct > 0:
            r = r - rng.normal(0.0, slippage_pct, n)   # symmetric fill-uncertainty jitter
        dds[s] = _max_drawdown_pct(stake * r, stake)
    return {"p95_dd": float(np.percentile(dds, 95)), "p50_dd": float(np.percentile(dds, 50)),
            "mean_dd": float(dds.mean()), "max_dd": float(dds.max()),
            "n_sims": n_sims, "n_trades": int(n)}
