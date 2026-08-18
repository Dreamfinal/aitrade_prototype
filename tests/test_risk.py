"""Position sizing — vol targeting + half-Kelly cap, hand-checked."""
from analysis import risk


def test_vol_target_size_hand_value():
    # equity 10_000, atr 200, price 100, target 10% -> units = 10_000*0.10/200 = 5.0
    assert abs(risk.vol_target_size(10_000, 200, 100, 0.10) - 5.0) < 1e-12


def test_vol_target_scales_inverse_to_atr_and_with_equity():
    base = risk.vol_target_size(10_000, 200, 100)
    assert abs(risk.vol_target_size(10_000, 400, 100) - base / 2) < 1e-12   # wilder -> smaller
    assert abs(risk.vol_target_size(20_000, 200, 100) - base * 2) < 1e-12   # more equity -> larger


def test_vol_target_guards_bad_input():
    assert risk.vol_target_size(0, 200, 100) == 0.0
    assert risk.vol_target_size(10_000, 0, 100) == 0.0
    assert risk.vol_target_size(10_000, 200, 0) == 0.0


def test_half_kelly_fraction_hand_value():
    # w=0.6, b=2 -> 0.5*(2*0.6 - 0.4)/2 = 0.5*0.8/2 = 0.2
    assert abs(risk.half_kelly_fraction(0.6, 2.0) - 0.2) < 1e-12


def test_half_kelly_clamps_negative_edge_to_zero():
    assert risk.half_kelly_fraction(0.4, 1.0) == 0.0          # losing bet -> no position
    assert risk.half_kelly_fraction(0.5, 0.0) == 0.0          # zero payoff -> no position


def test_position_size_takes_the_min():
    # vol target = 5 units; kelly (w=0.6,b=2): f=0.2 -> 0.2*10_000/100 = 20 units -> vol-bound
    assert abs(risk.position_size(10_000, 200, 100, 0.10, win_rate=0.6, payoff=2.0) - 5.0) < 1e-12
    # kelly-bound: w=0.5,b=1.1 -> f=0.5*(0.55-0.5)/1.1=0.022727 -> *10_000/100 = 2.2727 < 5
    expected_kelly = risk.kelly_cap_size(10_000, 100, 0.5, 1.1)
    assert expected_kelly < 5.0
    assert abs(risk.position_size(10_000, 200, 100, 0.10, win_rate=0.5, payoff=1.1) - expected_kelly) < 1e-12


def test_position_size_vol_only_without_kelly_inputs():
    assert risk.position_size(10_000, 200, 100, 0.10) == risk.vol_target_size(10_000, 200, 100, 0.10)
