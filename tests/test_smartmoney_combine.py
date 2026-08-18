"""Tests for Wave 3 Combine engine (Carver forecast weights + FDM + cap).
Guard numpy with importorskip (matches sibling test pattern)."""
import pytest

np = pytest.importorskip("numpy")

from smartmoney.combine import combine, CombineResult  # noqa: E402


def test_empty_forecasts_returns_neutral():
    r = combine({})
    assert isinstance(r, CombineResult)
    assert r.combined == pytest.approx(0.0)
    assert r.breakdown == {}
    assert r.fdm == pytest.approx(1.0)


def test_single_rule_passthrough():
    r = combine({"a": 12.0})
    assert r.combined == pytest.approx(12.0)
    assert r.fdm == pytest.approx(1.0)
    assert r.breakdown == {"a": 12.0}


def test_identical_forecasts_perfect_corr_no_double_count():
    # corr=1 (all-ones), equal weights -> w@C@w = (Σw)^2 = 1 -> FDM=1 -> combined=10 not 20
    r = combine({"a": 10.0, "b": 10.0}, corr=[[1.0, 1.0], [1.0, 1.0]])
    assert r.fdm == pytest.approx(1.0)
    assert r.combined == pytest.approx(10.0)


def test_three_independent_fdm_above_one():
    # identity corr, equal weights -> w@C@w = Σw^2 = 3*(1/3)^2 = 1/3 -> FDM=√3≈1.732
    r = combine({"a": 5.0, "b": 5.0, "c": 5.0})
    assert r.fdm > 1.0
    assert r.fdm == pytest.approx(np.sqrt(3.0))


def test_strong_independent_capped_at_plus_20():
    # weighted_sum=15, FDM=√3 -> 25.98 -> capped 20.0
    r = combine({"a": 15.0, "b": 15.0, "c": 15.0})
    assert r.combined == pytest.approx(20.0)


def test_strong_independent_capped_at_minus_20():
    r = combine({"a": -15.0, "b": -15.0, "c": -15.0})
    assert r.combined == pytest.approx(-20.0)


def test_fdm_never_exceeds_cap():
    # 10 independent rules, identity corr -> raw FDM = 1/sqrt(1/10) = √10≈3.16 > 2.5 -> clamp 2.5
    fc = {f"r{i}": 1.0 for i in range(10)}
    r = combine(fc)
    assert r.fdm == pytest.approx(2.5)


def test_fdm_custom_cap():
    fc = {f"r{i}": 1.0 for i in range(10)}
    r = combine(fc, fdm_cap=2.0)
    assert r.fdm == pytest.approx(2.0)


def test_breakdown_is_raw_unchanged():
    fc = {"a": -3.0, "b": 7.5, "c": 0.0}
    r = combine(fc)
    assert r.breakdown == {"a": -3.0, "b": 7.5, "c": 0.0}


def test_weights_normalized():
    # weights not summing to 1 get normalized: {a:3,b:1} -> 0.75/0.25
    # identity corr, f={a:10,b:0} -> weighted_sum=7.5
    r = combine({"a": 10.0, "b": 0.0}, weights={"a": 3.0, "b": 1.0})
    # w@C@w = 0.75^2 + 0.25^2 = 0.625 -> FDM = 1/sqrt(0.625) = 1.2649
    fdm = 1.0 / np.sqrt(0.625)
    assert r.fdm == pytest.approx(fdm)
    assert r.combined == pytest.approx(7.5 * fdm)


def test_corr_accepts_ndarray():
    r = combine({"a": 10.0, "b": 10.0}, corr=np.ones((2, 2)))
    assert r.fdm == pytest.approx(1.0)
    assert r.combined == pytest.approx(10.0)


# ---------------------------------------------------------------------------
# Degenerate inputs must NOT silently produce a max-conviction ±20 signal.
# Guard: q = w@C@w not finite or <= 0 -> FDM falls back to 1.0 (neutral).
# ---------------------------------------------------------------------------
def test_non_psd_corr_falls_back_to_neutral_fdm():
    # negative eigenvalue -> w@C@w < 0 -> sqrt(neg)=NaN; must NOT clamp to 2.5
    r = combine({"a": 10.0, "b": 10.0}, corr=[[1.0, -2.0], [-2.0, 1.0]])
    assert r.fdm == pytest.approx(1.0)
    assert np.isfinite(r.combined)
    assert r.combined == pytest.approx(10.0)  # weighted_sum still valid


def test_perfectly_anticorrelated_falls_back_to_neutral_fdm():
    # w@C@w = 0 -> 1/sqrt(0)=inf; must NOT clamp to 2.5
    r = combine({"a": 10.0, "b": 10.0}, corr=[[1.0, -1.0], [-1.0, 1.0]])
    assert r.fdm == pytest.approx(1.0)
    assert np.isfinite(r.combined)
    assert r.combined == pytest.approx(10.0)


def test_zero_weights_no_nan():
    # weights sum to 0 -> w/0 = NaN; guard falls back to equal weights.
    # must produce a finite, sane signal (NOT NaN, NOT ±20 garbage).
    r = combine({"a": 10.0, "b": 0.0}, weights={"a": 0.0, "b": 0.0})
    assert np.isfinite(r.combined)
    assert np.isfinite(r.fdm)
    assert 1.0 <= r.fdm <= 2.5
    assert abs(r.combined) < 20.0
    # equal-weights fallback over {a:10,b:0}, identity corr -> 7.07 (sane)
    assert r.combined == pytest.approx((1.0 / np.sqrt(0.5)) * 5.0)
