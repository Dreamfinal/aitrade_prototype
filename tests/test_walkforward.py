"""Walk-forward — anchored IS/OOS split, efficiency, overfit flag."""
import numpy as np
import pandas as pd
import pytest

from backtest import engine, walkforward as wf


def _df(n_bars):
    idx = pd.date_range("2026-01-01", periods=n_bars, freq="D")
    return pd.DataFrame(index=idx)


def test_param_grid_capped_at_three():
    with pytest.raises(ValueError):
        wf.walk_forward(_df(20), [{"k": k} for k in (1, 2, 3, 4)])
    with pytest.raises(ValueError):
        wf.walk_forward(_df(20), [])


def test_overfit_flagged_when_oos_collapses():
    df = _df(20)
    first = df.index[0]

    def sim(d, **p):
        if d.index[0] == first:                              # anchored train window
            rets = [0.05, 0.04, 0.06, 0.05, 0.045]           # tight positive -> high IS sharpe
        else:                                                # untouched OOS window
            rets = [0.05, -0.06, 0.04, -0.05, 0.03]          # noisy -> low/neg OOS sharpe
        return {"trades": [{"net_ret": r} for r in rets]}

    out = wf.walk_forward(df, [{"k": 2.0}], n_splits=3, simulate_fn=sim)
    assert out["is_sharpe"] > out["oos_sharpe"]
    assert out["wf_efficiency"] < wf.WF_OVERFIT_THRESHOLD and out["overfit"] is True
    assert len(out["splits"]) == 3


def test_stable_strategy_passes():
    df = _df(20)

    def sim(d, **p):                                         # same edge in- and out-of-sample
        return {"trades": [{"net_ret": r} for r in (0.05, 0.04, 0.06, 0.05, 0.045)]}

    out = wf.walk_forward(df, [{"k": 2.0}], n_splits=3, simulate_fn=sim)
    assert abs(out["wf_efficiency"] - 1.0) < 1e-9 and out["overfit"] is False


def test_too_few_bars_returns_inert_result():
    out = wf.walk_forward(_df(3), [{"k": 2.0}], n_splits=3)
    assert out["splits"] == [] and out["overfit"] is True


def _trade_df(n_blocks):
    """n_blocks 2-bar blocks: trigger bar (ATR 2000) + outcome bar; alternate win/loss."""
    rows = []
    for b in range(n_blocks):
        rows.append((100_000, 100_000, 100_000, 100, 2_000))          # trigger -> 'trade'
        if b % 2 == 0:
            rows.append((109_600, 110_000, 99_000, 100, 0))          # spike to target -> win
        else:
            rows.append((95_500, 96_500, 95_000, 100, 0))            # dive through SL -> loss
    idx = pd.date_range("2026-01-01", periods=len(rows), freq="D")
    return pd.DataFrame(rows, columns=["close", "high", "low", "volume", "ATR14"], index=idx)


def test_runs_end_to_end_on_real_engine():
    df = _trade_df(12)                                       # 24 bars -> ~12 alternating trades
    out = wf.walk_forward(df, [{"k": 2.0, "r": 2.0}], n_splits=2, simulate_fn=engine.simulate)
    for key in ("is_sharpe", "oos_sharpe", "wf_efficiency", "overfit", "splits"):
        assert key in out
    assert len(out["splits"]) == 2
    assert np.isfinite(out["is_sharpe"]) and np.isfinite(out["oos_sharpe"])
