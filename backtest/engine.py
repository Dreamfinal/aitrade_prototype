"""backtest/engine.py — pure long-only backtest of the system's OWN signal.

No network, no LLM, no pandas-recompute-per-bar: replay compute_levels over a
DataFrame that already carries the indicator columns (indicators.compute output).
Every indicator is backward-looking (ewm/rolling/diff/shift), so the values at row i
equal summarize(df[:i+1]) — reading row i is exact AND O(n). See
docs/superpowers/specs/2026-06-25-aitrade-backtest-design.md.

Rules (owner-approved 2026-06-25): enter at the CLOSE of a 'trade' bar; exit at target
(win) or stop-loss (loss), checked from the NEXT bar (no lookahead); SL-first when one
bar straddles both (conservative); one position at a time; fees folded on both legs.
"""
import pandas as pd

from analysis.ta_advisor import FEE_PCT, VERDICT_TRADE, classify, compute_levels

DEFAULT_STAKE = 1_000.0   # fixed baht per trade — equity is cumulative P&L of equal-sized bets,
                          # so overlapping trades across coins can't distort it (spec §key-5).


def _bar_levels(ind_df, i, k, r):
    """compute_levels for row i, rebuilding the 3 scalars it needs from the precomputed df.
    volume_ok mirrors summarize(): median of the trailing ≤20 bars, current vol ≥ 30% of it."""
    row = ind_df.iloc[i]
    atr = float(row["ATR14"]) if pd.notna(row["ATR14"]) else 0.0
    vol_win = ind_df["volume"].iloc[max(0, i - 19):i + 1]
    med = vol_win.median()
    volume_ok = bool(pd.notna(med) and med > 0 and row["volume"] >= 0.3 * med)
    return compute_levels(float(row["close"]), atr, k=k, r=r, volume_ok=volume_ok)


def _situation(row):
    """classify() the bar from its precomputed indicator columns (breakout not computed in
    backtest -> None, so a 'breakout' state never fires here; trend/range/RSI states do)."""
    def g(key):
        v = row.get(key)
        return None if v is None or pd.isna(v) else float(v)
    return classify({"adx": g("ADX14"), "plus_di": g("PLUS_DI"), "minus_di": g("MINUS_DI"),
                     "rsi": g("RSI"), "stoch_k": g("STOCH_K"), "breakout": None})["situation"]


def _net_return(entry, exit_price, fee):
    """Long net return after paying `fee` on the notional both entering and exiting."""
    return (exit_price * (1 - fee)) / (entry * (1 + fee)) - 1


def _target_exit(ind_df, i, target, sl):
    """Fixed target/stop. Returns (exit_price, exit_j) or (None, None). SL-first on a straddle."""
    for j in range(i + 1, len(ind_df)):
        lo, hi = float(ind_df.iloc[j]["low"]), float(ind_df.iloc[j]["high"])
        if lo <= sl:
            return sl, j
        if hi >= target:
            return target, j
    return None, None


def _trail_exit(ind_df, i, entry, sl, atr_entry, trail_mult):
    """Trailing stop, no profit cap: ratchet the stop up to peak - trail_mult*ATR as price runs;
    exit when a bar's low hits the stop. Conservative: a bar is checked against the stop as it
    stood from PRIOR bars, then this bar's high ratchets the stop for the future (no same-bar peek).
    Returns (exit_price, exit_j) or (None, None)."""
    stop, peak = sl, entry
    for j in range(i + 1, len(ind_df)):
        lo, hi = float(ind_df.iloc[j]["low"]), float(ind_df.iloc[j]["high"])
        if lo <= stop:
            return stop, j
        peak = max(peak, hi)
        stop = max(stop, peak - trail_mult * atr_entry)   # ratchet up only
    return None, None


def simulate(ind_df, *, k=2.0, r=2.0, fee=FEE_PCT, stake=DEFAULT_STAKE,
             allow_situations=None, entry_trigger=None, exit_mode="target", trail_mult=None):
    """Walk the bars, open on 'trade', close on the chosen exit. Returns {trades, stats, equity}.
    A position open when the data ends is dropped (no synthetic exit).
    allow_situations: None -> take every 'trade' bar (raw signal); a set of situation strings ->
      only enter when classify() of that bar is in the set.
    entry_trigger: None -> no extra gate; callable (ind_df, i) -> bool (see backtest.triggers).
    exit_mode: 'target' -> fixed target/stop (2:1); 'trail' -> trailing stop, no profit cap
      (let winners run). trail_mult: ATR multiple for the trailing distance (default = k)."""
    trail_mult = k if trail_mult is None else trail_mult
    trades = []
    n = len(ind_df)
    i = 0
    while i < n:
        lv = _bar_levels(ind_df, i, k, r)
        if lv.verdict != VERDICT_TRADE:
            i += 1
            continue
        if allow_situations is not None and _situation(ind_df.iloc[i]) not in allow_situations:
            i += 1
            continue
        if entry_trigger is not None and not entry_trigger(ind_df, i):
            i += 1
            continue
        entry, target, sl = lv.entry, lv.target, lv.stop_loss
        if exit_mode == "trail":
            atr_entry = (entry - sl) / k                  # recover the ATR behind the initial stop
            exit_price, exit_j = _trail_exit(ind_df, i, entry, sl, atr_entry, trail_mult)
        else:
            exit_price, exit_j = _target_exit(ind_df, i, target, sl)
        if exit_price is None:                            # never exited before data ended -> drop, stop
            break
        net_ret = _net_return(entry, exit_price, fee)
        trades.append({
            "entry_ts": int(ind_df.index[i].timestamp()),
            "exit_ts": int(ind_df.index[exit_j].timestamp()),
            "entry": entry, "exit": exit_price, "target": target, "sl": sl,
            "outcome": "win" if net_ret > 0 else "loss",  # net-of-fee: a fee-eaten 'win' is a loss
            "net_ret": net_ret, "net_pnl": stake * net_ret,
            "rr": lv.rr if exit_mode == "target" else round((exit_price - entry) / (entry - sl), 2),
            "bars_held": exit_j - i,
        })
        i = exit_j + 1                                    # one position at a time: resume after exit
    return {"trades": trades, "stats": stats(trades, stake), "equity": equity_curve(trades, stake)}


def stats(trades, stake=DEFAULT_STAKE):
    """Summary over a trade list (reused for per-coin and the merged portfolio view)."""
    n = len(trades)
    if not n:
        return {"n_trades": 0, "n_wins": 0, "win_rate": 0.0, "net_pnl": 0.0,
                "total_return_pct": 0.0, "avg_rr": None, "max_drawdown_pct": 0.0,
                "bars_held_avg": None}
    wins = sum(1 for t in trades if t["outcome"] == "win")
    net_pnl = sum(t["net_pnl"] for t in trades)
    # max drawdown on the fixed-stake cumulative equity (start = stake)
    cum = peak = stake
    max_dd = 0.0
    for t in sorted(trades, key=lambda x: x["exit_ts"]):
        cum += t["net_pnl"]
        peak = max(peak, cum)
        if peak > 0:
            max_dd = max(max_dd, (peak - cum) / peak * 100)
    return {
        "n_trades": n,
        "n_wins": wins,
        "win_rate": round(wins / n * 100, 1),
        "net_pnl": round(net_pnl, 2),
        "total_return_pct": round(sum(t["net_ret"] for t in trades) * 100, 2),  # sum of equal-stake % returns
        "avg_rr": round(sum(t["rr"] for t in trades) / n, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "bars_held_avg": round(sum(t["bars_held"] for t in trades) / n, 1),
    }


def equity_curve(trades, stake=DEFAULT_STAKE):
    """[{ts, equity}] — fixed-stake cumulative equity in exit-time order, seeded at `stake`.
    Empty -> [] (the report shows an honest 'no trades' instead of a flat line)."""
    if not trades:
        return []
    cum = stake
    out = []
    for t in sorted(trades, key=lambda x: x["exit_ts"]):
        cum += t["net_pnl"]
        out.append({"ts": t["exit_ts"], "equity": round(cum, 2)})
    return out


def demo():
    """ponytail self-check: a hand-built df with a known win and a known loss."""
    idx = pd.to_datetime([f"2026-01-{d:02d}" for d in range(1, 6)])
    # bar0 triggers a trade (atr>0, volume_ok); bar1 spikes to target -> win; rest: atr 0 -> no trade
    df = pd.DataFrame({
        "close": [100_000, 109_600, 100_000, 100_000, 100_000],
        "high":  [100_000, 110_000, 100_000, 100_000, 100_000],
        "low":   [100_000,  99_000, 100_000, 100_000, 100_000],
        "volume": [100, 100, 100, 100, 100],
        "ATR14": [2_000, 0, 0, 0, 0],
    }, index=idx)
    res = simulate(df, stake=1_000.0)
    assert len(res["trades"]) == 1, res["trades"]
    t = res["trades"][0]
    assert t["outcome"] == "win" and t["net_pnl"] > 0, t
    assert res["stats"]["win_rate"] == 100.0
    assert len(res["equity"]) == 1

    # loss case: bar1 dives through the SL
    df2 = df.copy()
    df2.loc[:, "low"] = [100_000, 95_000, 100_000, 100_000, 100_000]
    df2.loc[:, "high"] = [100_000, 96_500, 100_000, 100_000, 100_000]
    r2 = simulate(df2, stake=1_000.0)
    assert r2["trades"][0]["outcome"] == "loss" and r2["trades"][0]["net_pnl"] < 0, r2["trades"]

    # straddle: bar1 hits BOTH target and SL -> SL-first (loss)
    df3 = df.copy()
    df3.loc[:, "high"] = [100_000, 110_000, 100_000, 100_000, 100_000]
    df3.loc[:, "low"] = [100_000, 95_000, 100_000, 100_000, 100_000]
    assert simulate(df3)["trades"][0]["outcome"] == "loss"
    print("backtest engine demo OK")


if __name__ == "__main__":
    demo()
