"""analysis/risk.py — volatility-targeting + half-Kelly position sizing (the edge expander).

Replaces the backtest's fixed DEFAULT_STAKE with size that scales to *risk*: bigger when the
instrument is calm, smaller when it's wild (vol targeting), and never above a half-Kelly cap.

Pure: no net, no clock, no config (same as autotrade.sizing — limits are injected, not imported).
All numbers come from a formula, never an LLM. `size = min(vol_target, half_Kelly_cap)`.
"""
DEFAULT_TARGET_VOL_PCT = 0.10   # 10% — starting point — walk-forward/OOS ก่อนเชื่อ (spec §4 กฎกันพลาด #1)
KELLY_FRACTION = 0.5            # half-Kelly — starting point — walk-forward/OOS ก่อนเชื่อ (full Kelly = ruin risk)


def vol_target_size(equity, atr, price, target_vol_pct=DEFAULT_TARGET_VOL_PCT):
    """Units to hold so the position's volatility ≈ target_vol_pct of equity.
    Asset vol/unit ≈ atr/price, so notional = equity·target/(atr/price) and units = notional/price
    = equity·target/atr. Returns 0.0 on any non-positive input (can't size safely)."""
    if equity <= 0 or atr <= 0 or price <= 0:
        return 0.0
    return equity * target_vol_pct / atr


def half_kelly_fraction(win_rate, payoff):
    """f* = KELLY_FRACTION·(b·w − (1−w))/b, clamped ≥0. b = payoff (avg win / avg loss), w = win_rate.
    A non-positive edge -> 0.0 (don't size a losing bet). win_rate/payoff MUST come from OOS /
    walk-forward, never in-sample (spec §3 C-C)."""
    if payoff <= 0:
        return 0.0
    f = KELLY_FRACTION * (payoff * win_rate - (1.0 - win_rate)) / payoff
    return max(0.0, f)


def kelly_cap_size(equity, price, win_rate, payoff):
    """Half-Kelly cap expressed in units: fraction·equity/price."""
    if equity <= 0 or price <= 0:
        return 0.0
    return half_kelly_fraction(win_rate, payoff) * equity / price


def position_size(equity, atr, price, target_vol_pct=DEFAULT_TARGET_VOL_PCT, *,
                  win_rate=None, payoff=None):
    """Position size in units. Vol-target alone when win_rate/payoff are absent; otherwise the
    smaller of vol-target and the half-Kelly cap (so neither path can over-size)."""
    vt = vol_target_size(equity, atr, price, target_vol_pct)
    if win_rate is None or payoff is None:
        return vt
    return min(vt, kelly_cap_size(equity, price, win_rate, payoff))
