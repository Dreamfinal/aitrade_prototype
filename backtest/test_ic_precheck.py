"""Self-check for the addendum's two branch-heavy helpers (session tagging + regime bucketing).
Run: python -X utf8 test_ic_precheck.py    (asserts; no framework)."""
import pandas as pd

from ic_precheck import session_of, load_regime, regime_at, regime_ic


def test_session_boundaries():
    # server GMT+0 session edges (addendum: Asian 22-07, London 07-12, NY 12-21, 21-22 rollover)
    assert session_of(22) == "Asian" and session_of(6) == "Asian" and session_of(0) == "Asian"
    assert session_of(7) == "London" and session_of(11) == "London"
    assert session_of(12) == "NY" and session_of(20) == "NY"
    assert session_of(21) == "rollover"


def test_regime_labels_and_asof():
    reg = load_regime()
    assert set(reg["regime"].unique()) <= {"quiet", "neutral", "volatile", "n/a"}
    # tercile split: warmed-up rows must land in one of the three real buckets
    warm = reg[reg["rank"].notna()]
    assert (warm["rank"] <= 1 / 3).sum() > 0 and (warm["rank"] >= 2 / 3).sum() > 0
    # as-of lookup returns the last bar <= when, never a future one
    assert regime_at(reg, reg["time"].iloc[100]) == reg["regime"].iloc[100]
    assert regime_at(reg, pd.Timestamp("1990-01-01")) == "n/a"


def test_regime_ic_partitions():
    reg = load_regime()
    obs = pd.DataFrame({"date": reg["time"], "sig": range(len(reg)),
                        "fwd": [0.001 * (i % 7 - 3) for i in range(len(reg))]})
    out = regime_ic(obs, reg)
    assert set(out) == {"quiet", "neutral", "volatile"}
    # buckets partition (no obs double-counted) -> summed n <= total non-"n/a" obs
    tagged = sum(regime_at(reg, d) in ("quiet", "neutral", "volatile") for d in obs["date"])
    assert sum(n for _, n in out.values()) == tagged


if __name__ == "__main__":
    test_session_boundaries()
    test_regime_labels_and_asof()
    test_regime_ic_partitions()
    print("ok — session tagging + regime bucketing self-check passed")
