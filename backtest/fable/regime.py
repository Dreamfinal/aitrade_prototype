"""backtest/fable/regime.py — gold volatility-regime gauge for Fable F2.

Reuses the PRE-DECLARED regime definition from ic_precheck.load_regime (normalised ATR% =
ATR14/close, ranked within a trailing 252-bd window, terciles -> quiet/neutral/volatile, no
lookahead) rather than re-implementing it — one definition, one source of truth. Strategy A is
regime-gated (trade only on quiet days, per the IC pre-check); this is where it reads the gate.
"""
from backtest.ic_precheck import load_regime, regime_at


def daily_regime():
    """DataFrame(time, atrpct, rank, regime) — regime label per daily bar."""
    return load_regime()


def regime_on(reg, when):
    """Regime prevailing on the last daily bar <= `when` (as-of, no lookahead)."""
    return regime_at(reg, when)


def tercile_fractions(reg):
    """Fraction of labelled days in each regime — should sit near 1/3 each (terciles of a
    trailing window). Returns {'quiet':.., 'neutral':.., 'volatile':..}."""
    labelled = reg[reg["regime"] != "n/a"]["regime"]
    n = len(labelled)
    return {r: float((labelled == r).sum()) / n if n else 0.0
            for r in ("quiet", "neutral", "volatile")}
