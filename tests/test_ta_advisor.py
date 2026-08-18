"""§4 ta_advisor — the heart. TA-1..TA-8."""
from analysis.ta_advisor import (FEE_PCT, RR_MIN, VERDICT_TRADE, VERDICT_WAIT,
                                 clamp_k, compute_levels)


def test_ta1_golden_fixture(golden):
    lv = compute_levels(golden["entry"], golden["atr"], k=golden["k"], r=golden["r"])
    assert lv.stop_loss == golden["expected_sl"]
    assert lv.target == golden["expected_target"]
    assert lv.rr == golden["expected_rr"]
    assert lv.verdict == VERDICT_TRADE


def test_ta2_sl_lt_entry_lt_target(golden):
    lv = compute_levels(golden["entry"], golden["atr"])
    assert lv.stop_loss < lv.entry < lv.target


def test_ta3_rr_at_least_2():
    lv = compute_levels(50_000, 1_000, k=2.0, r=2.0)
    assert lv.rr >= RR_MIN


def test_ta3_rr_below_2_degrades_to_wait():
    lv = compute_levels(100_000, 2_000, k=2.0, r=1.0)   # R<2 -> rr 1.0
    assert lv.verdict == VERDICT_WAIT


def test_ta4_k_clamped_outside_band():
    assert clamp_k(5.0) == 2.0
    assert clamp_k(0.1) == 1.5
    # k=5 would push SL to 90,000; clamp keeps it at 96,000
    assert compute_levels(100_000, 2_000, k=5.0).stop_loss == 96_000


def test_ta5_atr_zero_no_div_no_inf():
    lv = compute_levels(100_000, 0)
    assert lv.verdict == VERDICT_WAIT
    assert lv.rr is None and lv.target is None


def test_ta6_rr_field_always_present(golden):
    assert hasattr(compute_levels(golden["entry"], golden["atr"]), "rr")


def test_ta7_low_volume_waits():
    lv = compute_levels(100_000, 2_000, volume_ok=False)
    assert lv.verdict == VERDICT_WAIT


def test_fee_pushes_target_out_and_holds_net_2to1():
    no_fee = compute_levels(100_000, 2_000, fee=0.0)
    with_fee = compute_levels(100_000, 2_000)            # default FEE_PCT
    assert no_fee.target == 108_000                      # raw price-only target
    assert with_fee.target > no_fee.target               # pushed out to cover the round-trip fee
    assert with_fee.stop_loss == no_fee.stop_loss        # stop is a market level, fee doesn't move it
    # net reward after the round-trip fee still equals 2× net risk
    f = FEE_PCT
    net_reward = (with_fee.target - 100_000) - f * (100_000 + with_fee.target)
    net_risk = (100_000 - with_fee.stop_loss) + f * (100_000 + with_fee.stop_loss)
    assert abs(net_reward / net_risk - 2.0) < 0.01
    assert with_fee.rr == 2.0                            # reported RR is the net figure
