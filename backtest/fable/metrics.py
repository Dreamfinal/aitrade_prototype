"""backtest/fable/metrics.py — trade metrics + trials_log + reuse of DSR / MC / walk-forward.

Every parameter combo a strategy runs is appended to backtest/trials_log.jsonl (no exceptions —
DSR deflates by the Sharpe of ALL trials in the file, so leaving winners out would cheat the
overfit gate). The audit-card metric block (task-2 §Metrics) is computed here from the trade list
the engine emits; DSR / Monte-Carlo / walk-forward are reused verbatim from the F0/F1 utilities.
"""
import json
import os

from backtest.deflated_sharpe import deflated_sharpe, sharpe, trade_returns
from backtest.montecarlo import monte_carlo_drawdown

TRIALS_LOG = os.path.join(os.path.dirname(os.path.dirname(__file__)), "trials_log.jsonl")

FABLE_STAKE = 100.0   # $100 port (rule #7: $1 fixed risk/trade == 1R) — same baseline _max_drawdown() below uses


def log_trial(record):
    """Append one parameter-combo record (must carry `sharpe`, `n_trades`) to trials_log.jsonl."""
    with open(TRIALS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_trial_sharpes():
    """Sharpe of every DISTINCT (strategy, params, mode) trial logged so far — the n_trials the DSR
    deflates against. Deduped by key (keeps the latest record per key) so a rerun of an unchanged
    trial set via --all doesn't inflate n_trials (bug: reruns went 17->34, D-20) — the file itself
    stays append-only for audit; only the read side collapses duplicates."""
    if not os.path.exists(TRIALS_LOG):
        return []
    seen = {}
    with open(TRIALS_LOG, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            key = (rec.get("strategy"), json.dumps(rec.get("params"), sort_keys=True), rec.get("mode"))
            seen[key] = rec["sharpe"]
    return list(seen.values())


def _max_drawdown(rets):
    """Max drawdown of the cumulative-R equity: (R units, % of the running peak of stake+cumR)."""
    stake, cum, peak, dd_r, dd_pct = 100.0, 0.0, 0.0, 0.0, 0.0
    for r in rets:
        cum += r
        peak = max(peak, cum)
        dd_r = max(dd_r, peak - cum)
        eq_peak = stake + peak
        if eq_peak > 0:
            dd_pct = max(dd_pct, (peak - cum) / eq_peak * 100.0)
    return dd_r, dd_pct


def _longest_losing_streak(rets):
    longest = cur = 0
    for r in rets:
        cur = cur + 1 if r < 0 else 0
        longest = max(longest, cur)
    return longest


def trade_metrics(trades):
    """The audit-card metric block (all R-based). Empty trade list -> honest zeros."""
    rets = trade_returns(trades) if trades else []
    n = len(rets)
    if n == 0:
        return {"n_trades": 0, "win_rate": 0.0, "avg_win_R": 0.0, "avg_loss_R": 0.0,
                "expectancy_R": 0.0, "profit_factor": 0.0, "maxdd_R": 0.0, "maxdd_pct": 0.0,
                "longest_losing_streak": 0}
    wins = [r for r in rets if r > 0]
    losses = [r for r in rets if r < 0]
    gross_win, gross_loss = sum(wins), -sum(losses)
    dd_r, dd_pct = _max_drawdown(rets)
    return {
        "n_trades": n,
        "win_rate": len(wins) / n,
        "avg_win_R": (gross_win / len(wins)) if wins else 0.0,
        "avg_loss_R": (sum(losses) / len(losses)) if losses else 0.0,
        "expectancy_R": float(sum(rets)) / n,
        "profit_factor": (gross_win / gross_loss) if gross_loss > 0 else float("inf"),
        "maxdd_R": dd_r,
        "maxdd_pct": dd_pct,
        "longest_losing_streak": _longest_losing_streak(rets),
    }


def full_report(trades, *, strategy, params, mode, costs_final, log=True):
    """Metrics + DSR (deflated by all logged trials) + Monte-Carlo drawdown. Logs this run's trial
    FIRST so its own Sharpe is included in the DSR deflation. Returns one dict for the audit card."""
    rets = trade_returns(trades) if trades else []
    sr = sharpe(rets)
    if log:
        log_trial({"strategy": strategy, "params": params, "mode": mode,
                   "sharpe": sr, "n_trades": len(rets), "costs_final": costs_final})
    dsr = deflated_sharpe(rets, load_trial_sharpes())
    if trades:
        # BUG (task-11 item 3, D-36): monte_carlo_drawdown()'s `stake * r` model assumes r is a
        # FRACTION of stake (backtest/engine.py's stock-lane contract, DEFAULT_STAKE=1000 baht).
        # fable's net_ret is an R-multiple where 1R == $1 in dollars (rule #7: fixed $1 risk/trade),
        # not a fraction of anything — feeding it raw scales by stake=1000 on top of that, producing
        # p95_dd like 660%/876% (impossible, >100%). trade_metrics()/_max_drawdown() above already
        # get this right (stake=100.0, cum is R added directly as dollars, since 1R==$1) — reuse that
        # same $100 baseline here: pre-divide net_ret by it so monte_carlo_drawdown's stake*r
        # recovers the true dollar P&L (R multiple) instead of stake dollars * R.
        mc_trades = [{**t, "net_ret": t["net_ret"] / FABLE_STAKE} for t in trades]
        mc = monte_carlo_drawdown(mc_trades, seed=0, stake=FABLE_STAKE)
    else:
        mc = {"p95_dd": 0.0, "n_trades": 0}
    return {"strategy": strategy, "params": params, "mode": mode, "costs_final": costs_final,
            "sharpe": sr, "metrics": trade_metrics(trades), "dsr": dsr, "mc": mc}
