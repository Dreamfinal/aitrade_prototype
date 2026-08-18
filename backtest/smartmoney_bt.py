"""backtest/smartmoney_bt.py — Wave 5: backtest the smart-money confluence signal on XAUUSD.

Validates the FORMULA engine (not Rex's judgment — Rex isn't in the past). Walks daily bars;
each bar combines the per-rule forecast columns (fc_*) with given weights -> combined forecast
-> long/short/flat. Long+short (smartmoney shorts; engine.py is long-only), exit from the NEXT
bar (target/SL, SL-first on a straddle), one position at a time. Trades carry `net_ret`, so
engine.stats/equity + deflated_sharpe/montecarlo/walkforward all reuse unchanged.

Forecasts are PRECOMPUTED once into fc_* columns (build_signal_df) so walk-forward's weight
search re-combines cheaply instead of recomputing every rule per grid point.
"""
import pandas as pd

from backtest.engine import DEFAULT_STAKE, equity_curve, stats
from analysis.indicators import _atr
from smartmoney.combine import combine
from smartmoney.rules.cot import CotRule, cot_index
from smartmoney.rules.volume_profile import VolumeProfileRule
from smartmoney.rules.wyckoff import WyckoffRule

_COT = CotRule()
_RULES = [WyckoffRule(), VolumeProfileRule()]   # df-only rules; COT handled as-of by date


def cot_forecast_asof(cot_df, date, *, window=156, lag_days=3):
    """COT forecast usable AT `date`: only reports released by then (report_date + lag_days <= date).
    No reports visible -> 0.0 (neutral). Mirrors CotRule but slices history to avoid lookahead."""
    visible = cot_df[cot_df["date"] + pd.Timedelta(days=lag_days) <= date]
    if visible.empty:
        return 0.0
    return _COT._forecast_from_index(cot_index(visible["net"], window=window))


def build_signal_df(price_df, cot_df, *, window=300, cot_lag_days=3):
    """Precompute per-bar forecasts -> OHLCV + ATR14 + fc_cot/fc_wyckoff/fc_volume_profile.

    Each bar i sees only a trailing `window` of price (matches the live ~300-bar fetch, and keeps
    this O(n·window) not O(n²)) and only COT released by bar i's date (no lookahead). Bars where a
    rule has too little history get that rule's documented 0.0 -> harmless flat."""
    out = price_df.copy()
    out["ATR14"] = _atr(out["high"], out["low"], out["close"])
    fc = {r.name: [] for r in _RULES}
    fc_cot = []
    for i in range(len(out)):
        win = out.iloc[max(0, i - window + 1):i + 1]
        for r in _RULES:
            fc[r.name].append(r.forecast(win))
        fc_cot.append(cot_forecast_asof(cot_df, out.index[i], lag_days=cot_lag_days))
    out["fc_cot"] = fc_cot
    for name, vals in fc.items():
        out[f"fc_{name}"] = vals
    return out


def _fc_cols(df):
    return [c for c in df.columns if c.startswith("fc_")]


def _net_return(action, entry, exit_price, fee):
    """Net return after paying `fee` on the notional of both legs. Short = profit when price falls."""
    if action == "long":
        return (exit_price * (1 - fee)) / (entry * (1 + fee)) - 1
    return (entry * (1 - fee)) / (exit_price * (1 + fee)) - 1


def _exit(high, low, i, action, sl, target):
    """Scan bars AFTER i for target/SL. SL-first on a straddle. (exit_price, exit_j) or (None, None)."""
    for j in range(i + 1, len(high)):
        hi, lo = high[j], low[j]
        if action == "long":
            if lo <= sl:
                return sl, j
            if hi >= target:
                return target, j
        else:
            if hi >= sl:
                return sl, j
            if lo <= target:
                return target, j
    return None, None


def simulate_sm(sig_df, *, weights=None, corr=None, threshold=2.0, atr_k=2.0, rr=2.0,
                fee=0.0, stake=DEFAULT_STAKE):
    """Backtest the combined signal over sig_df (OHLCV + ATR14 + fc_* columns).

    weights/corr: passed to combine() (walk-forward tunes weights on OOS). threshold: |combined|
    below it -> flat (no-trade gate, mirrors sizing.to_signal). Returns {trades, stats, equity}.
    A position still open when the data ends is dropped (no synthetic exit)."""
    fc_cols = _fc_cols(sig_df)
    high = sig_df["high"].to_numpy()
    low = sig_df["low"].to_numpy()
    close = sig_df["close"].to_numpy()
    atr = sig_df["ATR14"].to_numpy()
    idx = sig_df.index
    trades = []
    n = len(sig_df)
    i = 0
    while i < n:
        a = float(atr[i])
        if not (a > 0) or pd.isna(a):
            i += 1
            continue
        forecasts = {c[3:]: float(sig_df[c].iloc[i]) for c in fc_cols}
        combined = combine(forecasts, weights=weights, corr=corr).combined
        if abs(combined) < threshold:
            i += 1
            continue
        action = "long" if combined > 0 else "short"
        entry = float(close[i])
        stop = atr_k * a
        if action == "long":
            sl, target = entry - stop, entry + rr * stop
        else:
            sl, target = entry + stop, entry - rr * stop
        exit_price, exit_j = _exit(high, low, i, action, sl, target)
        if exit_price is None:               # never exited before data ended -> drop, stop
            break
        net_ret = _net_return(action, entry, exit_price, fee)
        trades.append({
            "entry_ts": int(idx[i].timestamp()),
            "exit_ts": int(idx[exit_j].timestamp()),
            "action": action, "entry": entry, "exit": exit_price, "target": target, "sl": sl,
            "combined": round(combined, 2),
            "outcome": "win" if net_ret > 0 else "loss",
            "net_ret": net_ret, "net_pnl": stake * net_ret,
            "rr": round(abs(target - entry) / abs(entry - sl), 2),
            "bars_held": exit_j - i,
        })
        i = exit_j + 1                       # one position at a time: resume after exit
    return {"trades": trades, "stats": stats(trades, stake), "equity": equity_curve(trades, stake)}
