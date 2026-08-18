"""Monte Carlo drawdown — reshuffle + slippage stress over the trade-list."""
from backtest import montecarlo as mc


def _trades(rets):
    return [{"net_ret": r} for r in rets]


def test_empty_trades_zero_drawdown():
    out = mc.monte_carlo_drawdown([], n_sims=100)
    assert out["p95_dd"] == 0.0 and out["max_dd"] == 0.0 and out["n_trades"] == 0


def test_all_wins_never_draw_down():
    # every ordering is monotonically rising equity -> drawdown 0 regardless of shuffle
    out = mc.monte_carlo_drawdown(_trades([0.05, 0.03, 0.08, 0.02]), n_sims=200, seed=1)
    assert out["p95_dd"] == 0.0 and out["max_dd"] == 0.0


def test_losses_produce_positive_bounded_drawdown():
    out = mc.monte_carlo_drawdown(_trades([0.10, -0.08, 0.05, -0.12, 0.04, -0.06]),
                                  n_sims=500, seed=7)
    assert 0.0 < out["p95_dd"] <= 100.0
    assert out["p95_dd"] >= out["p50_dd"]                     # p95 is a worse case than the median
    assert out["max_dd"] >= out["p95_dd"]
    assert out["n_trades"] == 6 and out["n_sims"] == 500


def test_seed_makes_it_reproducible():
    t = _trades([0.06, -0.05, 0.03, -0.07, 0.04])
    a = mc.monte_carlo_drawdown(t, n_sims=300, seed=42)
    b = mc.monte_carlo_drawdown(t, n_sims=300, seed=42)
    assert a == b
    c = mc.monte_carlo_drawdown(t, n_sims=300, seed=99)
    assert c["p95_dd"] != a["p95_dd"] or c["mean_dd"] != a["mean_dd"]   # different seed -> different draw


def test_slippage_worsens_drawdown():
    t = _trades([0.05, -0.04, 0.06, -0.03, 0.04, -0.05])
    clean = mc.monte_carlo_drawdown(t, n_sims=400, seed=3)
    slipped = mc.monte_carlo_drawdown(t, n_sims=400, seed=3, slippage_pct=0.02)
    assert slipped["mean_dd"] > clean["mean_dd"]              # execution jitter only adds pain
