"""backtest/deflated_sharpe.py — Deflated Sharpe Ratio (DSR), the main overfit gate.

Bailey & López de Prado, "The Deflated Sharpe Ratio" (SSRN 2460551). Pure numpy+stdlib:
normal CDF via math.erf, inverse-normal via Acklam's rational approximation (no scipy).

Why a *deflated* Sharpe: the more strategy variants you try (n_trials), the higher a Sharpe
you'd expect to find by luck alone. DSR raises the bar with n_trials and punishes negative
skew / fat tails (kurtosis). Gate: DSR ≥ 0.95.

Works on the trade-list that `backtest.engine.simulate()` already emits (each trade carries
`net_ret`). No new dependency, no scipy.
"""
import logging
import math

import numpy as np

logger = logging.getLogger(__name__)

DSR_GATE = 0.95            # starting point — walk-forward/OOS ก่อนเชื่อ (spec §4 กฎกันพลาด #1)
EULER_GAMMA = 0.5772156649015329   # Euler–Mascheroni constant (extreme-value approx of E[max SR])


# --- shared return-stats helpers (reused by walkforward) ---------------------
def trade_returns(trades):
    """Per-trade net returns as a float array (the series MC/WF/DSR all consume)."""
    return np.array([t["net_ret"] for t in trades], dtype=float)


def sharpe(returns):
    """Per-observation Sharpe = mean/std (population std). 0.0 when <2 obs or zero variance
    (an undefined ratio is treated as 'no edge', never an exception)."""
    r = np.asarray(returns, dtype=float)
    if r.size < 2:
        return 0.0
    sd = r.std()                      # ddof=0 — population, matches LdP moment convention
    return 0.0 if sd <= 1e-12 else float(r.mean() / sd)   # near-constant series -> no edge, not ∞


# --- normal CDF / inverse CDF (stdlib only) ----------------------------------
def _norm_cdf(x):
    """Φ(x) via math.erf (spec §3 mandates this over scipy)."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


# Acklam's inverse normal CDF — rational approx, ~1.15e-9 relative error, pure stdlib.
_A = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
      1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
_B = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
      6.680131188771972e+01, -1.328068155288572e+01]
_C = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
      -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
_D = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
      3.754408661907416e+00]
_P_LOW = 0.02425


def _norm_ppf(p):
    """Φ⁻¹(p) for 0<p<1 (Acklam). Clamped just inside the open interval at the extremes."""
    if p <= 0.0:
        p = 1e-16
    elif p >= 1.0:
        p = 1.0 - 1e-16
    if p < _P_LOW:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
               ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)
    if p <= 1.0 - _P_LOW:
        q = p - 0.5
        r = q * q
        return (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q / \
               (((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
            ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)


# --- the formulas ------------------------------------------------------------
def prob_sharpe_ratio(sr, n, skew, kurt, sr_benchmark=0.0):
    """PSR(sr_benchmark): P(true SR > benchmark) given the estimate `sr` from `n` obs.
    `kurt` is RAW kurtosis (normal = 3). Denominator clamped >0 for pathological moments."""
    denom_sq = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    denom = math.sqrt(denom_sq) if denom_sq > 1e-12 else 1e-6
    z = (sr - sr_benchmark) * math.sqrt(max(n - 1, 1)) / denom
    return _norm_cdf(z)


def expected_max_sharpe(n_trials, sr_trials_var):
    """E[max Sharpe] over `n_trials` independent trials whose Sharpe estimates have variance
    `sr_trials_var` — the deflation benchmark SR* (LdP extreme-value approx). 0 for ≤1 trial."""
    if n_trials <= 1 or sr_trials_var <= 0:
        return 0.0
    z1 = _norm_ppf(1.0 - 1.0 / n_trials)
    z2 = _norm_ppf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(sr_trials_var) * ((1.0 - EULER_GAMMA) * z1 + EULER_GAMMA * z2)


def deflated_sharpe(returns, trial_sharpes, *, gate=DSR_GATE):
    """DSR for a strategy's `returns`, deflated by the Sharpe estimates of ALL variants tried.

    trial_sharpes: Sharpe ratios of every variant in the search (this one included). n_trials =
    len(trial_sharpes); the deflation benchmark SR* grows with n_trials and with their spread.
    Returns a dict with `dsr`, the inputs, and `passes` (dsr ≥ gate). Always logs n_trials
    (spec §3 C-B: 'ต้อง log n_trials ทุกครั้ง')."""
    r = np.asarray(returns, dtype=float)
    n = r.size
    trials = np.asarray(trial_sharpes, dtype=float)
    n_trials = int(trials.size)
    if n < 2:
        logger.info("DSR skipped: n_trades=%d (<2), n_trials=%d", n, n_trials)
        return {"dsr": 0.0, "sharpe": 0.0, "sr_star": 0.0, "skew": 0.0, "kurt": 0.0,
                "n_trades": int(n), "n_trials": n_trials, "passes": False}
    sr = sharpe(r)
    sd = r.std()
    if sd <= 1e-12:                                     # constant returns -> no edge to deflate
        logger.info("DSR skipped: zero-variance returns, n_trials=%d", n_trials)
        return {"dsr": 0.0, "sharpe": 0.0, "sr_star": 0.0, "skew": 0.0, "kurt": 0.0,
                "n_trades": int(n), "n_trials": n_trials, "passes": False}
    z = (r - r.mean()) / sd
    skew = float(np.mean(z ** 3))
    kurt = float(np.mean(z ** 4))                       # raw kurtosis (normal = 3)
    sr_star = expected_max_sharpe(n_trials, float(trials.var()) if n_trials > 1 else 0.0)
    dsr = prob_sharpe_ratio(sr, n, skew, kurt, sr_benchmark=sr_star)
    logger.info("DSR=%.4f sharpe=%.4f sr_star=%.4f skew=%.3f kurt=%.3f n_trades=%d n_trials=%d",
                dsr, sr, sr_star, skew, kurt, n, n_trials)
    return {"dsr": dsr, "sharpe": sr, "sr_star": sr_star, "skew": skew, "kurt": kurt,
            "n_trades": int(n), "n_trials": n_trials, "passes": dsr >= gate}
