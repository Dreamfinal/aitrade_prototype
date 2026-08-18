"""backtest/fable/strategy_e.py — Strategy E: MA200 trend-hold on D1 (Fable F2->E, mission
m-20260719-004539-501).

E is the cost-charged version of the zero-cost `_trend_proxy_daily` proxy that beat CFD buy&hold
in F2 (+142% vs +89%, window). Rule: LONG when D1 close > MA(ma_n) [default 200], exit to CASH when
D1 close < MA(ma_n). Enter/exit at the crossing bar's close, one position at a time. Self-contained
D1 runner (D-14: no shared daily engine) mirroring strategy_b.py / strategy_c.py — reuses CostModel
for spread/slippage (charged each entry AND exit) and overnight swap (every night held, Wed x3).

E is a %-return strategy (like C), NOT R-based (unlike A/B/D) — each hold period is one "trade"
carrying a % return, no per-trade stop, no $1/R sizing.

Two deliberate departures from metrics.py/montecarlo.py (flagged to Rey, not silently worked
around — see the mission's implementation notes):
  1. total-return / drawdown use a COMPOUNDING equity curve (running product of (1+ret)), not
     metrics.py's additive $1-stake ledger — that ledger is silently wrong for %-returns held over
     multi-week periods (see `_equity_metrics`).
  2. `montecarlo.monte_carlo_drawdown()` has the SAME additive-ledger assumption (`stake + cum(p)`,
     not compounding) baked into its `_max_drawdown_pct` — reusing it verbatim would reintroduce
     the exact bug bullet 1 warns about, just in the Monte-Carlo tail-risk estimate instead of the
     headline number. So `_mc_drawdown_compounding` below is a compounding-equity twin of the same
     reshuffle-percentile method (kept tiny, not a new module) rather than a reuse of that function.
  `sharpe()` / `deflated_sharpe()` / `log_trial()` / `load_trial_sharpes()` ARE reused verbatim
  (unit-agnostic, per mission note 2).
"""
import numpy as np
import pandas as pd

from backtest.deflated_sharpe import deflated_sharpe, sharpe
from backtest.fable.engine import CostModel
from backtest.fable.metrics import log_trial, load_trial_sharpes

NAME = "E"


def _bars(data):
    """Accept a DataFrame, a CSV path, or a list of (time,open,high,low,close) -> tidy DataFrame."""
    if isinstance(data, str):
        data = pd.read_csv(data)
    df = pd.DataFrame(data) if not isinstance(data, pd.DataFrame) else data.copy()
    df = df.sort_values("time").reset_index(drop=True)
    df["time"] = pd.to_datetime(df["time"])
    return df


def _indicators(df, ma_n):
    df["ma"] = df["close"].rolling(ma_n).mean()
    return df


def _held_nights(dates, entry_i, exit_i):
    """Rollovers a position spans: one per day it is still open (entry_i .. exit_i-1). Wednesday
    rollovers charged x3 by CostModel, so count them separately (same convention as strategy_b)."""
    nights = exit_i - entry_i
    weds = sum(1 for k in range(entry_i, exit_i) if pd.Timestamp(dates[k]).weekday() == 2)
    return nights, weds


class TrendHoldStrategy:
    """Long-only MA trend-hold (long-only). `run(bars_d1)` -> list of hold-trades. Not the intraday
    strategy.py contract — a small self-contained API (D-14): its own loop, reusing CostModel."""
    name = NAME

    def __init__(self, ma_n=200, cost=None):
        self.ma_n = ma_n
        self.cost = cost or CostModel()

    def run(self, bars_d1):
        df = _indicators(_bars(bars_d1), self.ma_n)
        c, ma = df["close"], df["ma"]
        dates = df["time"].tolist()
        n = len(df)
        trades = []
        position, entry_i = False, None
        for i in range(n):
            if pd.isna(ma[i]):
                continue
            if not position:
                if c[i] > ma[i]:
                    position, entry_i = True, i
            elif c[i] < ma[i]:
                trades.append(self._make_trade(dates, c, entry_i, i, "ma_exit"))
                position = False
        if position:                                      # still open at data end -> mark-to-market
            trades.append(self._make_trade(dates, c, entry_i, n - 1, "data_end"))
        return trades

    def _make_trade(self, dates, c, entry_i, exit_i, reason):
        cost = self.cost
        entry_signal, exit_signal = float(c[entry_i]), float(c[exit_i])
        entry_net = cost.entry_fill(entry_signal, +1)
        exit_net = cost.exit_fill(exit_signal, +1)
        nights, weds = _held_nights(dates, entry_i, exit_i)
        swap_usd = cost.overnight_swap_usd(+1, nights, weds)
        price_ret = (exit_net - entry_net) / entry_net
        swap_ret = swap_usd / entry_net
        return {
            "strategy": self.name, "side": 1,
            "entry": entry_net, "exit": exit_net,
            "entry_time": str(dates[entry_i]), "exit_time": str(dates[exit_i]),
            "net_ret": price_ret + swap_ret, "price_ret": price_ret, "swap_ret": swap_ret,
            "nights": nights, "wednesdays": weds, "exit_reason": reason,
            "bars_held": exit_i - entry_i,
        }


def run(bars_d1, **kw):
    """Module-level convenience wrapper."""
    return TrendHoldStrategy(**kw).run(bars_d1)


# ------------------------------------------------------------------ E's own metrics assembly
def _equity_metrics(trades):
    """Compounding-equity metric block (mission bullet 1) — NOT metrics.trade_metrics()'s additive
    $1-stake ledger, which silently mis-states total return/drawdown for multi-week %-returns."""
    rets = [t["net_ret"] for t in trades]
    n = len(rets)
    if n == 0:
        return {"n_trades": 0, "win_rate": 0.0, "avg_win_pct": 0.0, "avg_loss_pct": 0.0,
                "total_return_pct": 0.0, "maxdd_R": None, "maxdd_pct": 0.0,
                "longest_losing_streak": 0}
    wins = [r for r in rets if r > 0]
    losses = [r for r in rets if r < 0]
    equity = peak = 1.0
    maxdd_pct = 0.0
    streak = cur = 0
    for r in rets:
        equity *= (1.0 + r)
        peak = max(peak, equity)
        if peak > 0:
            maxdd_pct = max(maxdd_pct, (peak - equity) / peak * 100.0)
        cur = cur + 1 if r < 0 else 0
        streak = max(streak, cur)
    return {
        "n_trades": n,
        "win_rate": len(wins) / n,
        "avg_win_pct": (sum(wins) / len(wins) * 100.0) if wins else 0.0,
        "avg_loss_pct": (sum(losses) / len(losses) * 100.0) if losses else 0.0,
        "total_return_pct": (equity - 1.0) * 100.0,
        "maxdd_R": None,          # E is %-return, not R-based (mission bullet 1) — honest n/a, not 0
        "maxdd_pct": maxdd_pct,   # compounding drawdown vs the running equity peak
        "longest_losing_streak": streak,
    }


def _mc_drawdown_compounding(trades, *, n_sims=1000, seed=None):
    """Compounding-equity twin of montecarlo.monte_carlo_drawdown() — same reshuffle-percentile
    method, same output keys, but drawdown against a cumulative-PRODUCT equity curve instead of
    that function's additive fixed-stake ledger (see module docstring, departure 2)."""
    rets = np.array([t["net_ret"] for t in trades], dtype=float)
    n = rets.size
    if n == 0:
        return {"p95_dd": 0.0, "p50_dd": 0.0, "mean_dd": 0.0, "max_dd": 0.0,
                "n_sims": n_sims, "n_trades": 0}
    rng = np.random.default_rng(seed)
    dds = np.empty(n_sims)
    for s in range(n_sims):
        r = rets[rng.permutation(n)]
        equity = np.cumprod(1.0 + r)
        peak = np.maximum.accumulate(equity)
        dd = np.where(peak > 0, (peak - equity) / peak * 100.0, 0.0)
        dds[s] = dd.max()
    return {"p95_dd": float(np.percentile(dds, 95)), "p50_dd": float(np.percentile(dds, 50)),
            "mean_dd": float(dds.mean()), "max_dd": float(dds.max()),
            "n_sims": n_sims, "n_trades": int(n)}


def report(trades, *, strategy, params, mode, costs_final, log=True):
    """E's audit-card metrics block — same output shape/keys as metrics.full_report() (strategy,
    sharpe, metrics, dsr, mc, costs_final) so run.py's _card()-style assembly still works, but built
    from E's own compounding metrics instead of full_report()/trade_metrics() (mission bullet 1)."""
    rets = [t["net_ret"] for t in trades]
    sr = sharpe(rets)
    if log:
        log_trial({"strategy": strategy, "params": params, "mode": mode, "sharpe": sr,
                   "n_trades": len(rets), "costs_final": costs_final})
    dsr = deflated_sharpe(rets, load_trial_sharpes())
    mc = _mc_drawdown_compounding(trades, seed=0) if trades else {
        "p95_dd": 0.0, "p50_dd": 0.0, "mean_dd": 0.0, "max_dd": 0.0, "n_sims": 1000, "n_trades": 0}
    return {"strategy": strategy, "params": params, "mode": mode, "costs_final": costs_final,
            "sharpe": sr, "metrics": _equity_metrics(trades), "dsr": dsr, "mc": mc}


# ------------------------------------------------------------------ self-check
def _synth():
    """Deterministic D1 path: 220 flat bars (MA200 warmup, close hovers at the MA -> no entry),
    a clean breakout above MA200 (entry), a multi-week hold, then a crash back under MA200 (exit)
    -> exactly one E hold, with the entry->exit gap spanning several nights including a Wednesday."""
    rows, price = [], 1000.0
    day = pd.Timestamp("2020-01-06")                        # a Monday
    for _ in range(220):
        rows.append([day, price, price, price, price])      # flat -> close == MA200, no entry
        day += pd.Timedelta(days=1)
    breakout = price + 60.0
    rows.append([day, price, breakout, price, breakout]); day += pd.Timedelta(days=1)
    for _ in range(9):                                       # hold ~1.5 weeks (spans a Wednesday)
        top = rows[-1][4]
        rows.append([day, top, top + 1, top - 1, top + 0.5]); day += pd.Timedelta(days=1)
    top = rows[-1][4]
    rows.append([day, top, top, top - 90, top - 85])         # crash well under MA200 -> exit
    return pd.DataFrame(rows, columns=["time", "open", "high", "low", "close"])


def _demo():
    df = _synth()
    trades = TrendHoldStrategy().run(df)
    assert len(trades) == 1, f"expected exactly one hold on the synthetic breakout, got {len(trades)}"
    t = trades[0]
    assert isinstance(t["net_ret"], float) and t["net_ret"] == t["net_ret"], "net_ret must be finite"
    assert t["side"] == 1, "E is long-only"
    assert t["nights"] >= 9, "the hold must span the full breakout->crash gap"
    assert t["wednesdays"] >= 1, "a >1-week hold must cross at least one Wednesday rollover"
    assert t["swap_ret"] < 0, "long overnight swap is a cost with the default (with-swap) CostModel"
    assert abs(t["net_ret"] - (t["price_ret"] + t["swap_ret"])) < 1e-9, "net_ret = price_ret+swap_ret"

    # swap-free scenario: same signal/entry/exit, zero swap cost -> net_ret == price_ret exactly.
    free_trades = TrendHoldStrategy(cost=CostModel(swap_long_pts=0.0)).run(df)
    ft = free_trades[0]
    assert ft["swap_ret"] == 0.0, "swap-free CostModel must charge no swap"
    assert abs(ft["net_ret"] - ft["price_ret"]) < 1e-12, "swap-free net_ret must equal price_ret"
    assert ft["net_ret"] > t["net_ret"], "swap-free must beat the with-swap net_ret (swap is a cost)"

    # compounding equity metrics: manual product-of-(1+r) must match _equity_metrics exactly.
    two_holds = [{"net_ret": 0.10}, {"net_ret": -0.05}]
    m = _equity_metrics(two_holds)
    expected_total = ((1.10) * (0.95) - 1.0) * 100.0
    assert abs(m["total_return_pct"] - expected_total) < 1e-9, (m["total_return_pct"], expected_total)
    assert m["maxdd_R"] is None, "E is %-return, not R-based -> maxdd_R must be honestly n/a"
    assert m["maxdd_pct"] > 0.0, "the -5% hold after +10% must show up as a drawdown off the peak"

    # a strictly-additive reading of the same two holds would UNDER-count the +10%/-5% combo
    # (+5.0% additive vs the true +4.5% compounding) -> the two must differ, proving compounding
    # is actually in effect, not silently falling back to metrics.py's linear-R math (bullet 1).
    additive_total = sum(r["net_ret"] for r in two_holds) * 100.0
    assert abs(m["total_return_pct"] - additive_total) > 0.01, "must NOT match the additive total"

    rep = report(trades, strategy="E{'ma_n': 200}_demo", params={"ma_n": 200}, mode="disciplined",
                costs_final=CostModel().final, log=False)
    assert rep["mc"]["p95_dd"] >= rep["mc"]["p50_dd"] >= 0.0, "MC drawdown percentiles must be ordered"
    assert set(rep) == {"strategy", "params", "mode", "costs_final", "sharpe", "metrics", "dsr", "mc"}

    print(f"strategy_e self-check OK: {len(trades)} hold(s), net_ret={t['net_ret']:+.4f} "
          f"(price={t['price_ret']:+.4f} swap={t['swap_ret']:+.4f}, {t['nights']}n/{t['wednesdays']}wed) "
          f"| swap-free net_ret={ft['net_ret']:+.4f} | total_return_pct(2 synth holds)={m['total_return_pct']:+.2f}%")


if __name__ == "__main__":
    _demo()
