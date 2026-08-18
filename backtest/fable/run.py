"""backtest/fable/run.py — Fable F2 intraday runner.

    PYTHONUTF8=1 python -m backtest.fable.run --smoke   # scaffold smoke test (stage-2a)
    PYTHONUTF8=1 python -m backtest.fable.run --all      # full F2 pipeline (stage-3, this file)

--all wires strategy A (regime-gated ORB) + B (swing) + C (buy&hold benchmark) + D (ORB-straddle)
into one pipeline per task-2.md §"ลำดับลงมือ ขั้น 2-4": scan A/D's grids, log every combo to
trials_log.jsonl (no exceptions — DSR deflates by all of them), run the Boss-6 ablation (6 arms),
report per-family IC (habit/structure/sentiment/news), and render reports/fable_backtest.html —
4 audit cards + equity curves + the Boss-6 Coverage Matrix, all rendered from one JSON blob
(reports/fable_backtest.json) so no number in the HTML is hand-typed.

COSTS_FINAL=True (D-18): the real NY-window spread was confirmed from 15-day MT5 tick history
($0.24 median == the old placeholder), so every card now carries a GO/NO_GO verdict (_verdict()).
"""
import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from backtest.fable.engine import CostModel, DayPlan, Order, bars_from_df, run_backtest
from backtest.fable.metrics import full_report, load_trial_sharpes
from backtest.fable.regime import daily_regime, regime_on
from backtest.fable.strategy import SmokeStrategy
from backtest.fable.strategy_a import NY_TZ, OrbStrategy, _bias_for
from backtest.fable.strategy_b import SwingStrategy
from backtest.fable.strategy_c import buy_and_hold
from backtest.fable.strategy_d import StraddleStrategy
from backtest.fable import strategy_e
from backtest.fable.strategy_e import TrendHoldStrategy
from backtest.walkforward import walk_forward

HERE = os.path.dirname(os.path.abspath(__file__))
BACKTEST_DIR = os.path.dirname(HERE)
PROJECT_ROOT = os.path.dirname(BACKTEST_DIR)
DATA_DIR = os.path.join(BACKTEST_DIR, "data")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
DATA = os.path.join(DATA_DIR, "xauusd_m15.csv")

A_GRID = [{"range_min": rm, "bias_ema": be} for rm in (15, 30) for be in (20, 50)]
D_GRID = [{"buffer": bf, "max_attempts": at} for bf in (0.0, 0.20) for at in (1, 2)]
E_GRID = [{"ma_n": ml} for ml in (100, 150, 200)]


# ------------------------------------------------------------------ smoke (stage-2a, unchanged)
def _sim_fn(ind_df, **params):
    """Walk-forward adapter: run the smoke strategy over a slice of M15 bars -> {'trades': [...]}"""
    trades, _ = run_backtest(bars_from_df(ind_df), SmokeStrategy(buffer=params.get("buffer", 0.0)))
    return {"trades": trades}


def run_smoke(data=DATA):
    df = pd.read_csv(data)
    strat = SmokeStrategy(buffer=0.0)
    trades, skipped = run_backtest(bars_from_df(df), strat)

    rep = full_report(trades, strategy="smoke", params={"buffer": 0.0}, mode="raw",
                      costs_final=strat.cost.final)
    wf = walk_forward(df, [{"buffer": 0.0}, {"buffer": 0.2}], n_splits=3, simulate_fn=_sim_fn)

    m = rep["metrics"]
    print(f"=== SMOKE: {len(df)} M15 bars, {len(trades)} trades, {len(skipped)} sessions skipped ===")
    print(f"win_rate={m['win_rate']:.3f}  expectancy_R={m['expectancy_R']:+.4f}  "
          f"profit_factor={m['profit_factor']:.3f}")
    print(f"avg_win_R={m['avg_win_R']:+.3f}  avg_loss_R={m['avg_loss_R']:+.3f}  "
          f"maxDD={m['maxdd_R']:.2f}R / {m['maxdd_pct']:.1f}%  "
          f"longest_losing_streak={m['longest_losing_streak']}")
    d = rep["dsr"]
    print(f"sharpe={rep['sharpe']:+.4f}  DSR={d['dsr']:.4f} (n_trials={d['n_trials']}, "
          f"passes={d['passes']})")
    print(f"MC p95_dd={rep['mc']['p95_dd']:.2f}%  "
          f"WF is={wf['is_sharpe']:+.3f} oos={wf['oos_sharpe']:+.3f} eff={wf['wf_efficiency']:.3f} "
          f"overfit={wf['overfit']}")

    try:
        from backtest.fable.regime import daily_regime, tercile_fractions
        fr = tercile_fractions(daily_regime())
        print("regime terciles:", {k: round(v, 3) for k, v in fr.items()})
    except Exception as e:                          # regime csv optional for the smoke chain
        print("regime gauge unavailable:", e)

    if not rep["costs_final"]:
        print("\n[!] costs_final=False — provisional spread. No GO/NO_GO verdict on these numbers.")
    return rep


# ==================================================================== --all (stage-3)
# ---- scan: every A/D combo runs AND logs (task-2 §A: "ทุก combo ที่รันต้อง append trials_log") ----
def _scan(strategy_cls, grid, bars, label):
    out = []
    for params in grid:
        strat = strategy_cls(**params)
        trades, skipped = run_backtest(bars, strat)
        rep = full_report(trades, strategy=f"{label}{params}", params=params, mode="disciplined",
                          costs_final=strat.cost.final)
        out.append({"params": params, "strat": strat, "rep": rep, "trades": trades,
                    "skipped": skipped})
        print(f"  scan {label}{params}: n_trades={rep['metrics']['n_trades']} "
              f"sharpe={rep['sharpe']:+.3f} expectancy_R={rep['metrics']['expectancy_R']:+.4f}")
    return out


def _rank(scanned):
    """Best-first by raw per-trade Sharpe (expectancy_R tie-break). A combo with 0 trades never
    outranks one that actually traded."""
    def key(r):
        n = r["rep"]["metrics"]["n_trades"]
        return (-1e9, -1e9) if n == 0 else (r["rep"]["sharpe"], r["rep"]["metrics"]["expectancy_R"])
    return sorted(scanned, key=key, reverse=True)


# ---- ablation wiring (Boss-6 §2/§3): external gates only — strategy_a.py/strategy_d.py untouched
def _make_asof(df, col):
    """value from the last row STRICTLY BEFORE `day` (no lookahead) — same convention strategy_a's
    own _bias_for() uses for the pre-open bias filter."""
    d = df.dropna(subset=[col]).sort_values("time").reset_index(drop=True)

    def f(day):
        idx = d["time"].searchsorted(pd.Timestamp(day), side="left") - 1
        return float(d[col].iloc[idx]) if idx >= 0 else 0.0
    return f


def _day_a(bars):
    return bars[0].time.tz_localize("UTC").tz_convert(NY_TZ).date()


def _day_d(bars):
    return bars[0].time.normalize().date()


def _structure_apply(plan, wyckoff_sig):
    """boss6 item 2: 'ไม่เทรดสวนโครงสร้าง' — keep only the order(s) siding with a CLEAR Wyckoff
    read (|fc_wyckoff|>=0.5); no opinion (near 0, the common case) -> plan unchanged."""
    if abs(wyckoff_sig) < 0.5:
        return plan
    side = 1 if wyckoff_sig > 0 else -1
    keep = [o for o in plan.orders if o.side == side]
    if not keep:
        return None
    return DayPlan(orders=keep, active_from=plan.active_from, cancel_after=plan.cancel_after,
                   max_attempts=plan.max_attempts)


def _cot_extreme_apply(plan, cot_sig, threshold=10.0):
    """boss6 item 3: COT literature says it only means something at the extremes — only trade
    when |fc_cot| (±20 scale) is at least half-way to an extreme."""
    return plan if abs(cot_sig) >= threshold else None


class _FilterWrap:
    """Ablation gate wrapping a stage-2b strategy instance without editing its file (boundaries:
    strategy_a.py/strategy_d.py contracts are stable). Implements the same (session_id, plan,
    cost, name) surface engine.run_backtest expects."""

    def __init__(self, inner, day_fn, sig_fn, apply_fn, suffix):
        self.inner, self.day_fn, self.sig_fn, self.apply_fn = inner, day_fn, sig_fn, apply_fn
        self.name = inner.name + suffix
        self.cost = inner.cost

    def session_id(self, t):
        return self.inner.session_id(t)

    def plan(self, bars):
        p = self.inner.plan(bars)
        return None if p is None else self.apply_fn(p, self.sig_fn(self.day_fn(bars)))


class OrbPriorDayRegime(OrbStrategy):
    """Ablation-only arm (mission Context/decisions, Rex): A's spec keeps the SAME-DAY regime
    read by default; this variant reads the regime strictly as of the PRIOR trading day instead,
    to check same-day vs prior-day doesn't flip the verdict. Overrides plan() by copy (only the
    regime line differs) rather than editing strategy_a.py."""

    def plan(self, bars):
        if len(bars) <= self.n_or:
            return None
        d = bars[0].time.tz_localize("UTC").tz_convert(NY_TZ).date()
        if d in self._news:
            return None
        if regime_on(self._reg, d - pd.Timedelta(days=1)) != "quiet":
            return None
        bias = _bias_for(self._bias_df, d)
        if bias == 0:
            return None
        box = bars[:self.n_or]
        rh, rl = max(b.high for b in box), min(b.low for b in box)
        if rh - rl <= 0:
            return None
        order = (Order(+1, "close", rh, rl, "A") if bias > 0 else Order(-1, "close", rl, rh, "A"))
        return DayPlan(orders=[order], active_from=bars[self.n_or].time, max_attempts=1)


def _run_named(name, strat, bars, mode="disciplined"):
    trades, skipped = run_backtest(bars, strat)
    rep = full_report(trades, strategy=name, params={}, mode=mode, costs_final=strat.cost.final)
    print(f"  {mode} {name}: n_trades={rep['metrics']['n_trades']} sharpe={rep['sharpe']:+.3f} "
          f"expectancy_R={rep['metrics']['expectancy_R']:+.4f}")
    return {"name": name, "rep": rep, "trades": trades, "skipped": skipped}


def run_ablation(best_a, best_d, bars, sig_df):
    """Boss-6 §2 6 runs: +structure / +COT-extreme for both A and D, plus ONE prior-day-regime
    arm for A (mission Context/decisions) and ONE -news arm for D (boss6.md default third arm)."""
    wyckoff_asof = _make_asof(sig_df, "fc_wyckoff")
    cot_asof = _make_asof(sig_df, "fc_cot")
    a_strat, d_strat = best_a["strat"], best_d["strat"]

    arms = {}
    arms["A+structure"] = _run_named("A+structure",
        _FilterWrap(a_strat, _day_a, wyckoff_asof, _structure_apply, "+structure"), bars)
    arms["A+cot_extreme"] = _run_named("A+cot_extreme",
        _FilterWrap(a_strat, _day_a, cot_asof, _cot_extreme_apply, "+cot_extreme"), bars)
    arms["A_prior_day_regime"] = _run_named(
        "A_prior_day_regime", OrbPriorDayRegime(**best_a["params"]), bars)

    arms["D+structure"] = _run_named("D+structure",
        _FilterWrap(d_strat, _day_d, wyckoff_asof, _structure_apply, "+structure"), bars)
    arms["D+cot_extreme"] = _run_named("D+cot_extreme",
        _FilterWrap(d_strat, _day_d, cot_asof, _cot_extreme_apply, "+cot_extreme"), bars)
    d_no_news = StraddleStrategy(**best_d["params"])
    d_no_news._news = set()
    d_no_news.name = "D-news_off"
    arms["D-news_off"] = _run_named("D-news_off", d_no_news, bars)
    return arms


def run_raw_vs_disciplined(best_a, best_d, bars):
    """task-2 DoD 'ผลสองชั้น raw vs disciplined': the only discretionary overlay actually
    implemented at F2 scope is the news-day filter (daily -$2 breaker / cent-lot rounding live in
    the F3 sizer/discipline skill chain, D-10, and require touching engine.py sizing — out of
    bounds this mission). raw = same combo, news filter off; disciplined = the scan baseline."""
    a_raw = OrbStrategy(**best_a["params"])
    a_raw._news, a_raw.name = set(), "A_raw(news_off)"
    a_rep = _run_named("A_raw", a_raw, bars, mode="raw")

    d_raw = StraddleStrategy(**best_d["params"])
    d_raw._news, d_raw.name = set(), "D_raw(news_off)"
    d_rep = _run_named("D_raw", d_raw, bars, mode="raw")

    return {
        "note": ("raw/disciplined proxy = news-filter toggle only; daily breaker + cent-lot "
                "rounding are F3 sizer-chain scope (D-10), not implemented in this R-based "
                "engine (boundaries: engine.py internals off-limits) — disclosed, not hidden."),
        "A": {"raw": a_rep, "delta_expectancy_R": (a_rep["rep"]["metrics"]["expectancy_R"] -
                                                    best_a["rep"]["metrics"]["expectancy_R"])},
        "D": {"raw": d_rep, "delta_expectancy_R": (d_rep["rep"]["metrics"]["expectancy_R"] -
                                                    best_d["rep"]["metrics"]["expectancy_R"])},
    }


# ---- B (swing D1) / C (buy&hold + trend-proxy benchmark) --------------------------------------
def run_b(d1_full):
    trades, skipped = SwingStrategy().run(d1_full)
    rep = full_report(trades, strategy="B", params={"pullback_w": 5, "swing_lb": 10, "atr_mult": 2.0},
                      mode="disciplined", costs_final=CostModel().final)
    print(f"  B(swing): n_trades={rep['metrics']['n_trades']} sharpe={rep['sharpe']:+.3f} "
          f"expectancy_R={rep['metrics']['expectancy_R']:+.4f}")
    return {"rep": rep, "trades": trades, "skipped": skipped}


def _window(df, start=None, end=None):
    d = df
    if start is not None:
        d = d[d["time"] >= start]
    if end is not None:
        d = d[d["time"] <= end]
    return d


def run_c(d1_full, m15_start, m15_end):
    return {
        "full": {"cfd": buy_and_hold(d1_full, on_cfd=True), "spot": buy_and_hold(d1_full, on_cfd=False)},
        "window": {"cfd": buy_and_hold(_window(d1_full, m15_start, m15_end), on_cfd=True),
                  "spot": buy_and_hold(_window(d1_full, m15_start, m15_end), on_cfd=False)},
    }


def _trend_proxy_daily(d1_full):
    """boss6 2nd benchmark (task-2): long-only when yesterday's close>MA200, flat otherwise —
    zero-cost, no entry/exit logic. Position decided on the PRIOR close -> no lookahead."""
    d = d1_full.sort_values("time").reset_index(drop=True)
    ma200 = d["close"].rolling(200).mean()
    pos = (d["close"].shift(1) > ma200.shift(1)).astype(float).fillna(0.0)
    ret = d["close"].pct_change().fillna(0.0)
    return pd.DataFrame({"date": d["time"].dt.date, "ret": pos * ret})


def _proxy_total_return_pct(proxy, start=None, end=None):
    s = proxy
    if start is not None:
        s = s[s["date"] >= pd.Timestamp(start).date()]
    if end is not None:
        s = s[s["date"] <= pd.Timestamp(end).date()]
    return float((1.0 + s["ret"]).prod() - 1.0) * 100.0 if len(s) else 0.0


# ---- E (MA trend-hold D1) -----------------------------------------------------------------------
def _scan_e(grid, d1_full, cost):
    """Every E_GRID combo (MA length) run AND logged (same task-2 §A discipline as A/D's scan)."""
    out = []
    for params in grid:
        trades = TrendHoldStrategy(ma_n=params["ma_n"], cost=cost).run(d1_full)
        rep = strategy_e.report(trades, strategy=f"E{params}", params=params, mode="disciplined",
                                costs_final=cost.final)
        out.append({"params": params, "trades": trades, "rep": rep})
        print(f"  scan E{params}: n_trades={rep['metrics']['n_trades']} sharpe={rep['sharpe']:+.3f} "
              f"total_return_pct={rep['metrics']['total_return_pct']:+.2f}")
    return out


def _rank_e(scanned):
    """Best-first by raw Sharpe (total_return_pct tie-break) — E's tiebreak analog of _rank()'s
    expectancy_R (E has no R unit, mission bullet: report total return %, not R)."""
    def key(r):
        n = r["rep"]["metrics"]["n_trades"]
        return (-1e9, -1e9) if n == 0 else (r["rep"]["sharpe"], r["rep"]["metrics"]["total_return_pct"])
    return sorted(scanned, key=key, reverse=True)


def _card_e(strategy_id, rep, benchmark, provenance, invalidation_rule, swap_included):
    """E's card assembly — mirrors _card()'s shape/fields exactly (reuses _verdict() unchanged,
    per mission note) but built for E's %-return metrics dict instead of A/B/D's R-based one, and
    parameterizes the swap-included flag (A/B/D hardcode this per-strategy; E has two cost
    scenarios of the SAME strategy)."""
    m, d = rep["metrics"], rep["dsr"]
    verdict, reason = _verdict(benchmark, rep)
    return {
        "strategy_id": strategy_id,
        "1_vs_benchmark": benchmark,
        "2_overfitting": {"dsr": d["dsr"], "n_trials": d["n_trials"], "sharpe": rep["sharpe"],
                          "passes_dsr_gate_0.95": d["passes"], "mc_p95_dd_pct": rep["mc"]["p95_dd"]},
        "3_costs_included": {"spread": True, "slippage": True, "swap": swap_included,
                             "source": "config/exness_cent.yml CONFIRMED $0.24/oz (D-18); "
                                       "swap_long=-481.6pts/night (WITH-swap scenario) or 0 "
                                       "(SWAP-FREE scenario, pending owner TH swap-free-account "
                                       "eligibility confirmation)",
                             "costs_final": rep["costs_final"]},
        "4_max_drawdown": {"r_multiple": m["maxdd_R"], "pct": m["maxdd_pct"],
                           "longest_losing_streak": m["longest_losing_streak"]},
        "5_data_provenance": provenance,
        "6_sample_size": {"n_trades": m["n_trades"], "flag_low_sample": m["n_trades"] < 100,
                          "threshold": 100},
        "7_invalidation": {"rule": invalidation_rule},
        "verdict": verdict,
        "verdict_reason": reason,
    }


def run_e(d1_full, c, trend_full_pct):
    """E (MA trend-hold): scan MA length 100/150/200 with the default (WITH-swap) CostModel, pick
    the best by Sharpe, then also report the SAME winning MA length under a SWAP-FREE CostModel
    (no new grid search — a cost-scenario disclosure, not a hyperparameter choice, so it is not
    logged as a second trials_log trial; see strategy_e.py module docstring).

    Benchmark choice (flagged, not silently assumed — mission asks to flag spec/code mismatches):
    the WITH-swap card compares against CFD buy&hold (also swap-charged); the SWAP-FREE card
    compares against SPOT buy&hold (`c['full']['spot']`), which already has zero financing cost in
    strategy_c.py — i.e. the fair swap-free-account baseline, not a mismatched apples-to-oranges
    comparison against a swap-charged benchmark."""
    print("=== scan E (MA length 100/150/200) ===")
    cost_swap = CostModel()
    scan_e = _scan_e(E_GRID, d1_full, cost_swap)
    ranked_e = _rank_e(scan_e)
    best_e = ranked_e[0]
    ma_n = best_e["params"]["ma_n"]
    print(f"  best E = {best_e['params']}")

    trades_free = TrendHoldStrategy(ma_n=ma_n, cost=CostModel(swap_long_pts=0.0)).run(d1_full)
    rep_free = strategy_e.report(trades_free, strategy=f"E{best_e['params']}_swapfree",
                                 params=best_e["params"], mode="disciplined",
                                 costs_final=cost_swap.final, log=False)
    print(f"  E swap-free: n_trades={rep_free['metrics']['n_trades']} "
          f"total_return_pct={rep_free['metrics']['total_return_pct']:+.2f}")

    prov_e = _provenance("xauusd_d1.csv")
    kill_rule = ("HALT if over any trailing 24-month window E underperforms CFD buy&hold, OR if "
                "max drawdown exceeds CFD buy&hold's max drawdown (pre-registered before results, "
                "per mission spec)")
    trend_full = trend_full_pct

    bench_swap = {
        "benchmark": "CFD buy&hold (primary, full-D1, WITH swap) / spot (reference) / naive "
                     "close>MA200 trend-proxy (2nd benchmark, zero-cost)",
        "benchmark_label": "CFD buy&hold",
        "strategy_total_return_pct": best_e["rep"]["metrics"]["total_return_pct"],
        "cfd_buy_and_hold_return_pct": c["full"]["cfd"]["cfd_return_pct"],
        "spot_buy_and_hold_return_pct": c["full"]["spot"]["spot_return_pct"],
        "trend_proxy_return_pct": trend_full,
        "beats_cfd_buy_and_hold": (best_e["rep"]["metrics"]["total_return_pct"] >
                                   c["full"]["cfd"]["cfd_return_pct"]),
    }
    bench_free = {
        "benchmark": "spot buy&hold as the swap-free baseline (full-D1, zero financing on either "
                     "side — the fair comparison for a swap-free account) / naive close>MA200 "
                     "trend-proxy (2nd benchmark, zero-cost)",
        "benchmark_label": "spot buy&hold",
        "strategy_total_return_pct": rep_free["metrics"]["total_return_pct"],
        "spot_buy_and_hold_return_pct": c["full"]["spot"]["spot_return_pct"],
        "trend_proxy_return_pct": trend_full,
        "beats_cfd_buy_and_hold": (rep_free["metrics"]["total_return_pct"] >
                                   c["full"]["spot"]["spot_return_pct"]),
    }

    card_swap = _card_e("E (MA trend-hold, WITH swap)", best_e["rep"], bench_swap, prov_e,
                        kill_rule, True)
    card_free = _card_e("E (MA trend-hold, SWAP-FREE)", rep_free, bench_free, prov_e,
                        kill_rule, False)

    return {
        "scan": [{"params": r["params"], "sharpe": r["rep"]["sharpe"],
                 "n_trades": r["rep"]["metrics"]["n_trades"],
                 "total_return_pct": r["rep"]["metrics"]["total_return_pct"],
                 "dsr": r["rep"]["dsr"]["dsr"]} for r in scan_e],
        "best_params": best_e["params"],
        "with_swap": {"rep": best_e["rep"], "trades": best_e["trades"]},
        "swap_free": {"rep": rep_free, "trades": trades_free},
        "swap_delta_pct": (best_e["rep"]["metrics"]["total_return_pct"] -
                           rep_free["metrics"]["total_return_pct"]),
        "cards": {"E_swap": card_swap, "E_noswap": card_free},
    }


def _daily_pnl(trades):
    if not trades:
        return pd.DataFrame(columns=["date", "ret"])
    df = pd.DataFrame(trades)
    df["date"] = pd.to_datetime(df["entry_time"]).dt.date
    return df.groupby("date")["net_ret"].sum().reset_index().rename(columns={"net_ret": "ret"})


def _corr_to_proxy(trades, proxy):
    daily = _daily_pnl(trades)
    m = pd.merge(daily, proxy, on="date", suffixes=("_strat", "_proxy"))
    if len(m) < 10:
        return {"corr": None, "n": len(m)}
    c = m["ret_strat"].corr(m["ret_proxy"])
    return {"corr": None if pd.isna(c) else float(c), "n": len(m)}


# ---- per-family IC (habit / structure / sentiment / news) ---------------------------------------
def run_ic_family(gold, sig_df, m15_df):
    from backtest.ic_precheck import ic_of, run_i1, run_i2

    i1 = run_i1(m15_df)
    habit = ({"ic": i1["ic"], "n": i1["n"], "signal": "ORB breakout direction (A), Spearman vs "
             "session-close forward return"} if i1 and not i1.get("insufficient") else
             {"ic": None, "n": 0, "signal": "insufficient signal days"})

    i2 = run_i2(gold)
    sentiment = {"ic": i2["ic"], "n": i2["n"], "ic_extreme": i2["ic_ext"], "n_extreme": i2["n_ext"],
                "signal": "COT net-position percentile (156wk), Spearman vs fwd-5bd gold return"}

    s = sig_df.dropna(subset=["fc_wyckoff"]).sort_values("time").reset_index(drop=True)
    from backtest.ic_precheck import fwd_return
    fwd_s = pd.Series([fwd_return(gold, t, 5) for t in s["time"]])
    ic_s, n_s = ic_of(s["fc_wyckoff"], fwd_s)
    structure = {"ic": None if pd.isna(ic_s) else float(ic_s), "n": n_s,
                "signal": "fc_wyckoff (smartmoney/rules/wyckoff.py, precomputed xauusd_sig.csv), "
                          "Spearman vs fwd-5bd gold return"}

    news_dates = set(pd.to_datetime(pd.read_csv(os.path.join(DATA_DIR, "red_news.csv"))
                                    ["date_utc"]).dt.date)
    flag = gold["time"].dt.date.isin(news_dates).astype(int)
    fwd_n = pd.Series([fwd_return(gold, t, 5) for t in gold["time"]])
    ic_n, n_n = ic_of(flag, fwd_n)
    news = {"ic": None if pd.isna(ic_n) else float(ic_n), "n": n_n, "n_news_days": int(flag.sum()),
           "signal": "is_NFP/CPI/FOMC-day flag, Spearman vs fwd-5bd gold return"}

    return {"habit": habit, "structure": structure, "sentiment": sentiment, "news": news}


# ---- walk-forward per strategy ------------------------------------------------------------------
def _wf_sim_a(ind_df, **params):
    trades, _ = run_backtest(bars_from_df(ind_df), OrbStrategy(**params))
    return {"trades": trades}


def _wf_sim_d(ind_df, **params):
    trades, _ = run_backtest(bars_from_df(ind_df), StraddleStrategy(**params))
    return {"trades": trades}


def _wf_sim_b(ind_df, **params):
    trades, _ = SwingStrategy(**params).run(ind_df)
    return {"trades": trades}


# ---- audit cards (mission: "NO GO/NO_GO verdict" while costs_final=False) -----------------------
def _sha(path):
    import hashlib
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16] if os.path.exists(path) else "MISSING"


def _provenance(*files):
    return [f"backtest/data/{f} | sha256:{_sha(os.path.join(DATA_DIR, f))} | see reports/ic_precheck.md"
            for f in files]


def _verdict(benchmark, rep):
    """GO/NO_GO once costs are final. Rule #8 is absolute: lose to CFD buy&hold -> dead, no appeal.
    A GO additionally requires clearing the DSR trial-deflation gate (not luck)."""
    if not rep["costs_final"]:
        return "WITHHELD", "costs_final=False — provisional spread; no GO/NO_GO."
    label = benchmark.get("benchmark_label", "CFD buy&hold")
    bench_val = benchmark.get("cfd_buy_and_hold_return_pct", benchmark.get("spot_buy_and_hold_return_pct"))
    if not benchmark.get("beats_cfd_buy_and_hold", False):
        return "NO_GO", (f"loses to {label} — strat {benchmark['strategy_total_return_pct']:+.1f}% "
                         f"vs {label.split()[0]} {bench_val:+.1f}% "
                         "(กฎเหล็ก #8: แพ้ buy&hold = ทางนั้นตาย)")
    if not rep["dsr"]["passes"]:
        return "NO_GO", (f"beats buy&hold but DSR={rep['dsr']['dsr']:.3f} < 0.95 over "
                         f"{rep['dsr']['n_trials']} trials — indistinguishable from luck")
    return "GO", f"beats {label} AND clears DSR gate"


def _card(strategy_id, rep, benchmark, provenance, invalidation_rule):
    m, d = rep["metrics"], rep["dsr"]
    verdict, reason = _verdict(benchmark, rep)
    return {
        "strategy_id": strategy_id,
        "1_vs_benchmark": benchmark,
        "2_overfitting": {"dsr": d["dsr"], "n_trials": d["n_trials"], "sharpe": rep["sharpe"],
                          "passes_dsr_gate_0.95": d["passes"], "mc_p95_dd_pct": rep["mc"]["p95_dd"]},
        "3_costs_included": {"spread": True, "slippage": True,
                             "swap": strategy_id == "B",
                             "source": "config/exness_cent.yml CONFIRMED $0.24/oz (D-18) — real "
                                       "13:30-14:00Z spread, 15-day MT5 tick history "
                                       "(backtest/data/spread_ny_history.csv)",
                             "costs_final": rep["costs_final"]},
        "4_max_drawdown": {"r_multiple": m["maxdd_R"], "pct": m["maxdd_pct"],
                           "longest_losing_streak": m["longest_losing_streak"]},
        "5_data_provenance": provenance,
        "6_sample_size": {"n_trades": m["n_trades"], "flag_low_sample": m["n_trades"] < 100,
                          "threshold": 100},
        "7_invalidation": {"rule": invalidation_rule},
        "verdict": verdict,
        "verdict_reason": reason,
    }


# ==================================================================== orchestration
def run_all(data=DATA):
    print(f"=== F2 --all: loading data ===")
    m15_df = pd.read_csv(data, parse_dates=["time"])
    bars = bars_from_df(m15_df)
    d1_full = pd.read_csv(os.path.join(DATA_DIR, "xauusd_d1.csv"), parse_dates=["time"]).sort_values("time")
    gold = d1_full[["time", "close"]].reset_index(drop=True)
    sig_df = pd.read_csv(os.path.join(DATA_DIR, "xauusd_sig.csv"), parse_dates=["time"])
    m15_start, m15_end = m15_df["time"].min(), m15_df["time"].max()
    print(f"  M15 {len(m15_df)} bars {m15_start}..{m15_end} | D1 {len(d1_full)} bars")

    print("=== scan A (range_min x bias_ema, 4 combos) ===")
    scan_a = _scan(OrbStrategy, A_GRID, bars, "A")
    print("=== scan D (buffer x attempts, 4 combos) ===")
    scan_d = _scan(StraddleStrategy, D_GRID, bars, "D")
    ranked_a, ranked_d = _rank(scan_a), _rank(scan_d)
    best_a, best_d = ranked_a[0], ranked_d[0]
    print(f"  best A = {best_a['params']}  best D = {best_d['params']}")

    print("=== Boss-6 ablation (6 arms) ===")
    ablation = run_ablation(best_a, best_d, bars, sig_df)

    print("=== raw vs disciplined (news-filter toggle) ===")
    raw_vs_disc = run_raw_vs_disciplined(best_a, best_d, bars)

    print("=== B (swing D1) ===")
    b = run_b(d1_full)

    print("=== C (buy&hold benchmark + naive trend-proxy) ===")
    c = run_c(d1_full, m15_start, m15_end)
    trend_proxy = _trend_proxy_daily(d1_full)
    trend = {
        "window_return_pct": _proxy_total_return_pct(trend_proxy, m15_start, m15_end),
        "full_return_pct": _proxy_total_return_pct(trend_proxy),
        "corr_A": _corr_to_proxy(best_a["trades"], trend_proxy),
        "corr_D": _corr_to_proxy(best_d["trades"], trend_proxy),
    }

    print("=== E (MA trend-hold, WITH-swap + SWAP-FREE) ===")
    e = run_e(d1_full, c, trend["full_return_pct"])

    print("=== per-family IC (habit/structure/sentiment/news) ===")
    ic_family = run_ic_family(gold, sig_df, m15_df)

    print("=== walk-forward (A/D top-2 combos, B single config) ===")
    wf_a = walk_forward(m15_df, [r["params"] for r in ranked_a[:2]], n_splits=3, simulate_fn=_wf_sim_a)
    wf_d = walk_forward(m15_df, [r["params"] for r in ranked_d[:2]], n_splits=3, simulate_fn=_wf_sim_d)
    wf_b = walk_forward(d1_full, [{}], n_splits=3, simulate_fn=_wf_sim_b)

    # ---- audit cards -----------------------------------------------------------------------
    a_ret = float(np.sum([t["net_ret"] for t in best_a["trades"]])) if best_a["trades"] else 0.0
    d_ret = float(np.sum([t["net_ret"] for t in best_d["trades"]])) if best_d["trades"] else 0.0
    b_ret = float(np.sum([t["net_ret"] for t in b["trades"]])) if b["trades"] else 0.0
    prov_m15 = _provenance("xauusd_m15.csv", "red_news.csv", "xauusd_sig.csv")
    prov_d1 = _provenance("xauusd_d1.csv", "cot_gold.csv")
    bench_ad = lambda strat_ret: {  # noqa: E731 — tiny, used twice, a def buys nothing here
        "benchmark": "CFD buy&hold (primary, window-matched) / spot (reference) / naive "
                     "close>MA200 trend-proxy (2nd benchmark)",
        "strategy_total_return_pct": strat_ret,
        "cfd_buy_and_hold_return_pct": c["window"]["cfd"]["cfd_return_pct"],
        "spot_buy_and_hold_return_pct": c["window"]["spot"]["spot_return_pct"],
        "trend_proxy_return_pct": trend["window_return_pct"],
        "beats_cfd_buy_and_hold": strat_ret > c["window"]["cfd"]["cfd_return_pct"],
    }
    cards = {
        "A": _card("A (regime-gated ORB)", best_a["rep"], bench_ad(a_ret), prov_m15,
                   "HALT if trailing 90-day expectancy_R <= -0.10R OR DSR < 0.95 over >=30 live trades"),
        "D": _card("D (ORB-straddle)", best_d["rep"], bench_ad(d_ret), prov_m15,
                   "HALT if trailing 90-day expectancy_R <= -0.10R OR DSR < 0.95 over >=30 live trades"),
        "B": _card("B (swing D1)", b["rep"], {
            "benchmark": "CFD buy&hold (primary, full-D1) / spot (reference)",
            "strategy_total_return_pct": b_ret,
            "cfd_buy_and_hold_return_pct": c["full"]["cfd"]["cfd_return_pct"],
            "spot_buy_and_hold_return_pct": c["full"]["spot"]["spot_return_pct"],
            "beats_cfd_buy_and_hold": b_ret > c["full"]["cfd"]["cfd_return_pct"],
        }, prov_d1, "HALT if trailing 12-month expectancy_R <= -0.20R OR DSR < 0.95 over >=20 live trades"),
        "C": {"strategy_id": "C (buy&hold benchmark — not DSR-tested, D-14)",
             "full_window": c["full"], "matched_window": c["window"],
             "5_data_provenance": prov_d1, "verdict": "n/a (benchmark, no GO/NO_GO)"},
    }
    cards.update(e["cards"])

    # ---- Boss-6 Coverage Matrix (6 rows, every number above pulled by reference, none re-typed)
    boss6_matrix = [
        {"family": "1 นิสัยของราคา (habit)",
         "we_use": "ORB breakout direction (A, regime-gated) + Asian-box straddle (D)",
         "where": "backtest/fable/strategy_a.py, strategy_d.py",
         "ic": ic_family["habit"],
         "ablation_dR": {"A_prior_day_regime_vs_same_day":
                         (ablation["A_prior_day_regime"]["rep"]["metrics"]["expectancy_R"] -
                          best_a["rep"]["metrics"]["expectancy_R"])},
         "verdict": "signal-strength only (Rex interprets, D-01) — see IC + regime-arm ΔR"},
        {"family": "2 โครงสร้างของราคา (structure)",
         "we_use": "Wyckoff spring/upthrust forecast as a not-trade-against-structure veto",
         "where": "smartmoney/rules/wyckoff.py (fc_wyckoff, precomputed in xauusd_sig.csv)",
         "ic": ic_family["structure"],
         "ablation_dR": {"A": ablation["A+structure"]["rep"]["metrics"]["expectancy_R"] -
                              best_a["rep"]["metrics"]["expectancy_R"],
                        "D": ablation["D+structure"]["rep"]["metrics"]["expectancy_R"] -
                              best_d["rep"]["metrics"]["expectancy_R"]},
         "verdict": "signal-strength only (Rex interprets, D-01)"},
        {"family": "3 อารมณ์ของตลาด (sentiment)",
         "we_use": "COT net-position percentile extreme veto",
         "where": "smartmoney/rules/cot.py (fc_cot, precomputed in xauusd_sig.csv)",
         "ic": ic_family["sentiment"],
         "ablation_dR": {"A": ablation["A+cot_extreme"]["rep"]["metrics"]["expectancy_R"] -
                              best_a["rep"]["metrics"]["expectancy_R"],
                        "D": ablation["D+cot_extreme"]["rep"]["metrics"]["expectancy_R"] -
                              best_d["rep"]["metrics"]["expectancy_R"]},
         "verdict": "signal-strength only (Rex interprets, D-01)"},
        {"family": "4 ข่าวที่เกี่ยวข้อง (news)",
         "we_use": "NFP/CPI/FOMC day avoidance (no new entries, no overnight hold)",
         "where": "backtest/data/red_news.csv; strategy_a.py/strategy_d.py _news gate",
         "ic": ic_family["news"],
         "ablation_dR": {"D_news_off_vs_on": ablation["D-news_off"]["rep"]["metrics"]["expectancy_R"] -
                                             best_d["rep"]["metrics"]["expectancy_R"]},
         "verdict": "protective by design (defense, not directional edge) — see boss6.md §4"},
        {"family": "5 ปัจจัยพื้นฐาน (fundamentals)",
         "na_reason": "queued after F2 core (boss6.md status table) — no module yet this wave",
         "verdict": "na"},
        {"family": "6 ปัจจัยจิตวิทยา (psychology)",
         "we_use": "circuit-breaker / position-sizer / trader-memory / discipline-gate + "
                  "audit-card 7-field gate",
         "where": ".claude/skills/ discipline chain",
         "proof": "617 tests + 4 negative-test cases + gate log (F1) — proven outside F2 backtest "
                 "scope, see boss6.md §6",
         "verdict": "proven (non-backtest)"},
    ]

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "costs_final": CostModel().final,
        "note": "COSTS_FINAL=True (D-18) — real $0.24/oz spread (15-day MT5 tick history, "
               "spread_ny_history.csv). GO/NO_GO verdicts issued on every card.",
        "data": {"m15_bars": len(m15_df), "m15_span": [str(m15_start), str(m15_end)],
                 "d1_bars": len(d1_full)},
        "scan": {"A": [{"params": r["params"], "sharpe": r["rep"]["sharpe"],
                       "n_trades": r["rep"]["metrics"]["n_trades"],
                       "expectancy_R": r["rep"]["metrics"]["expectancy_R"],
                       "dsr": r["rep"]["dsr"]["dsr"]} for r in scan_a],
                "D": [{"params": r["params"], "sharpe": r["rep"]["sharpe"],
                       "n_trades": r["rep"]["metrics"]["n_trades"],
                       "expectancy_R": r["rep"]["metrics"]["expectancy_R"],
                       "dsr": r["rep"]["dsr"]["dsr"]} for r in scan_d]},
        "best": {"A": {"params": best_a["params"], "rep": best_a["rep"], "wf": wf_a,
                      "skipped": len(best_a["skipped"])},
                "D": {"params": best_d["params"], "rep": best_d["rep"], "wf": wf_d,
                      "skipped": len(best_d["skipped"])}},
        "B": {"rep": b["rep"], "wf": wf_b, "skipped": len(b["skipped"])},
        "C": c,
        "trend_proxy": trend,
        "ablation": {k: {"rep": v["rep"]} for k, v in ablation.items()},
        "raw_vs_disciplined": {"note": raw_vs_disc["note"],
                               "A": {"delta_expectancy_R": raw_vs_disc["A"]["delta_expectancy_R"],
                                     "raw_rep": raw_vs_disc["A"]["raw"]["rep"]},
                               "D": {"delta_expectancy_R": raw_vs_disc["D"]["delta_expectancy_R"],
                                     "raw_rep": raw_vs_disc["D"]["raw"]["rep"]}},
        "ic_family": ic_family,
        "cards": cards,
        "boss6_matrix": boss6_matrix,
        "E": {"scan": e["scan"], "best_params": e["best_params"],
             "with_swap": {"rep": e["with_swap"]["rep"]}, "swap_free": {"rep": e["swap_free"]["rep"]},
             "swap_delta_pct": e["swap_delta_pct"]},
        "equity_curves": {
            "A": np.cumsum([t["net_ret"] for t in best_a["trades"]]).tolist(),
            "D": np.cumsum([t["net_ret"] for t in best_d["trades"]]).tolist(),
            "B": np.cumsum([t["net_ret"] for t in b["trades"]]).tolist(),
            "E_swap": ((np.cumprod([1.0 + t["net_ret"] for t in e["with_swap"]["trades"]]) - 1.0)
                      * 100.0).tolist(),
            "E_noswap": ((np.cumprod([1.0 + t["net_ret"] for t in e["swap_free"]["trades"]]) - 1.0)
                        * 100.0).tolist(),
        },
        "n_trials_total": len(load_trial_sharpes()),
    }

    os.makedirs(REPORTS_DIR, exist_ok=True)
    json_path = os.path.join(REPORTS_DIR, "fable_backtest.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print(f"WROTE {json_path}")

    from backtest.fable.report_html import write as write_html
    html_path = write_html(report, os.path.join(REPORTS_DIR, "fable_backtest.html"))
    print(f"WROTE {html_path}")

    verdicts = {k: cards[k].get("verdict") for k in ("A", "B", "D", "E_swap", "E_noswap")}
    print(f"\n=== F2 --all done: n_trials_total={report['n_trials_total']} "
          f"(need >=14) | costs_final={report['costs_final']} | verdicts={verdicts} ===")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true", help="run the end-to-end scaffold smoke test")
    ap.add_argument("--all", action="store_true", help="run the full F2 pipeline (A/B/C/D + Boss-6)")
    ap.add_argument("--data", default=DATA)
    args = ap.parse_args()
    if args.all:
        run_all(args.data)
    elif args.smoke:
        run_smoke(args.data)
    else:
        ap.print_help()
