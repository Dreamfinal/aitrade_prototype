"""DSR core — verified against textbook constants & hand-computed PSR, not self-snapshots."""
import math

import numpy as np

from backtest import deflated_sharpe as ds


def test_norm_cdf_against_known_values():
    assert abs(ds._norm_cdf(0.0) - 0.5) < 1e-12
    assert abs(ds._norm_cdf(1.959963985) - 0.975) < 1e-6      # textbook 97.5% quantile
    assert abs(ds._norm_cdf(1.281551566) - 0.90) < 1e-6


def test_norm_ppf_against_known_quantiles():
    assert abs(ds._norm_ppf(0.5) - 0.0) < 1e-9
    assert abs(ds._norm_ppf(0.975) - 1.959963985) < 1e-6      # independent textbook constants
    assert abs(ds._norm_ppf(0.90) - 1.281551566) < 1e-6
    # round-trip: ppf is the inverse of cdf
    for x in (-2.0, -0.5, 0.3, 1.7):
        assert abs(ds._norm_ppf(ds._norm_cdf(x)) - x) < 1e-6


def test_prob_sharpe_ratio_matches_hand_formula():
    # sr=0.5, n=101, skew=0, kurt=3, benchmark=0
    # denom = sqrt(1 - 0 + (3-1)/4 * 0.25) = sqrt(1.125); z = 0.5*sqrt(100)/denom
    sr, n = 0.5, 101
    denom = math.sqrt(1.125)
    z = 0.5 * math.sqrt(100) / denom
    expected = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    assert abs(ds.prob_sharpe_ratio(sr, n, 0.0, 3.0) - expected) < 1e-12


def test_prob_sharpe_drops_with_negative_skew_and_fat_tails():
    base = ds.prob_sharpe_ratio(0.5, 101, 0.0, 3.0)
    neg_skew = ds.prob_sharpe_ratio(0.5, 101, -1.0, 3.0)     # downside skew -> less confidence
    fat_tail = ds.prob_sharpe_ratio(0.5, 101, 0.0, 8.0)      # fat tails -> less confidence
    assert neg_skew < base and fat_tail < base


def test_expected_max_sharpe_rises_with_more_trials():
    var = 1.0
    sr2 = ds.expected_max_sharpe(2, var)
    sr10 = ds.expected_max_sharpe(10, var)
    sr1000 = ds.expected_max_sharpe(1000, var)
    assert ds.expected_max_sharpe(1, var) == 0.0
    assert 0 < sr2 < sr10 < sr1000                            # more combos -> higher luck bar
    # scales with sqrt(variance of the trial sharpes)
    assert abs(ds.expected_max_sharpe(10, 4.0) - 2.0 * sr10) < 1e-9


def test_sharpe_helper_edges():
    assert ds.sharpe([0.1]) == 0.0                            # <2 obs
    assert ds.sharpe([0.05, 0.05, 0.05]) == 0.0              # zero variance
    assert ds.sharpe([0.02, -0.01, 0.03]) > 0               # positive-mean series


def test_deflated_sharpe_single_trial_equals_undeflated_psr():
    r = np.array([0.02, -0.01, 0.03, 0.015, -0.02, 0.025, 0.01, -0.005, 0.02, 0.012])
    out = ds.deflated_sharpe(r, trial_sharpes=[ds.sharpe(r)])
    assert out["sr_star"] == 0.0                              # 1 trial -> no deflation
    psr = ds.prob_sharpe_ratio(out["sharpe"], out["n_trades"], out["skew"], out["kurt"], 0.0)
    assert abs(out["dsr"] - psr) < 1e-12
    assert out["n_trials"] == 1


def test_deflated_sharpe_falls_as_n_trials_rises():
    r = np.array([0.02, -0.01, 0.03, 0.015, -0.02, 0.025, 0.01, -0.005, 0.02, 0.012])
    few = ds.deflated_sharpe(r, trial_sharpes=[0.1, 0.2, 0.15])
    many = ds.deflated_sharpe(r, trial_sharpes=[0.1, 0.2, 0.15] * 40)   # same spread, 120 trials
    assert many["sr_star"] > few["sr_star"]                   # more trials -> higher SR*
    assert many["dsr"] < few["dsr"]                           # -> deflated lower (combo penalty)


def test_deflated_sharpe_zero_variance_returns_no_edge():
    # constant returns, len>=2 -> hits the zero-variance branch (not the n<2 early return):
    # sd<=1e-12 means no edge to deflate, so DSR=0 / never passes, and no division blows up.
    out = ds.deflated_sharpe([0.05, 0.05, 0.05, 0.05], trial_sharpes=[0.05])
    assert out["dsr"] == 0.0
    assert out["passes"] is False
    assert out["n_trades"] == 4                               # distinguishes from the n<2 branch


def test_deflated_sharpe_gate_and_short_series():
    strong = np.array([0.03, 0.028, 0.031, 0.029, 0.030, 0.027, 0.032, 0.029, 0.031, 0.030])
    out = ds.deflated_sharpe(strong, trial_sharpes=[ds.sharpe(strong)])
    assert out["passes"] == (out["dsr"] >= ds.DSR_GATE)
    short = ds.deflated_sharpe([0.01], trial_sharpes=[0.01])
    assert short["dsr"] == 0.0 and short["passes"] is False
