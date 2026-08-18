"""caveat_check.py — F2 stage-0: clear the three caveats Sara/Sol raised against the IC pre-check.

The pre-check (reports/ic_precheck.md) produced the headline that F2's whole hypothesis rests on:
ORB-NY blanket IC +0.047 (FAIL) but quiet-regime +0.138 (n=119) -> "regime-gated ORB" (D-06).
Before any strategy code is written against that number, three objections must be answered with
numbers, not assurances:

  C1  long/short imbalance. 279 long signals vs 155 short on a market that roughly doubled.
      A binary +1/-1 signal scored against a drifting series earns IC for free: long days inherit
      the drift, short days fight it. So the reported IC may be measuring "gold went up", not
      "breakouts predict". Fix: decompose per side and re-score against DEMEANED forward returns
      (drift removed), which is the only version that can be called an edge.
      NOTE: IC *within* one side is undefined (sig is constant -> zero variance -> Spearman NaN).
      The right instruments are per-side mean forward return vs the unconditional mean, a
      long-short spread, and demeaned IC. Reporting "IC of the long leg" would be a category error.

  C2  straddle window != Asian session. Strategy D brackets 00:00-05:59 UTC, but the pre-check's
      session table measured Asian as 22:00-07:00 UTC. Different window -> its volatility number
      cannot speak for D's box. Fix: measure 00:00-05:59 UTC directly.

  C3  COT overlapping returns. If forward windows overlap, observations are not independent and the
      effective sample is smaller than n, inflating significance. Fix: measure the actual overlap
      rather than assume it (the code releases weekly and looks forward 5 trading days, which may
      already be contiguous-not-overlapping — but "may be" is not evidence).

Reports numbers only; Rex interprets (Rex-in-the-loop, D-01). Writes reports/caveat_check.md.
Run: PYTHONUTF8=1 python -m backtest.caveat_check
"""
import datetime as dt
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from backtest.ic_precheck import (
    DATA, REPORTS, fold_signs, ic_of, load_gold_daily, load_regime, m15_available,
    regime_at, run_i1, run_i2,
)


# ---------------- C1: long/short decomposition + drift-adjusted IC ----------------
def _tstat(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2 or x.std(ddof=1) == 0:
        return np.nan
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))


def session_frame(m15):
    """Per NY day: the 09:30 ET bar close, the 16:45 ET close, and the D1 bias known pre-open.
    Covers EVERY tradeable day (not just ORB signal days) — the distinction matters, see bias_only()."""
    from backtest.ic_precheck import _bias_for, _d1_bias_series, _news_dates
    bias_df, news = _d1_bias_series(), _news_dates()
    m = m15.sort_values("time").copy()
    tny = m["time"].dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    m["nyd"] = tny.dt.date
    m["mod"] = tny.dt.hour * 60 + tny.dt.minute
    rows = []
    for d, g in m.groupby("nyd"):
        if d in news:
            continue
        bias = _bias_for(bias_df, d)
        if bias == 0:
            continue
        g = g.sort_values("time")
        o = g[g["mod"] == 9 * 60 + 30]
        w = g[(g["mod"] > 9 * 60 + 30) & (g["mod"] <= 16 * 60 + 45)]
        if len(o) == 0 or len(w) == 0:
            continue
        sess = float(w["close"].iloc[-1]) / float(o["close"].iloc[0]) - 1.0
        rows.append((pd.Timestamp(d), bias, sess))
    return pd.DataFrame(rows, columns=["date", "bias", "sess_ret"])


def bias_only(sess, reg):
    """The honest bias-only benchmark: enter at the 09:30 ET close in the D1-bias direction EVERY
    eligible day, exit 16:45. Decidable before the open -> actually tradeable.

    WHY THIS IS SEPARATE FROM THE PAIRED TEST: ORB's 434 signal days are days on which a breakout
    happened AND agreed with the bias — i.e. days the market did trend our way. Measuring bias-only
    on that subset would be choosing entries with knowledge of how the day resolved: a lookahead.
    So the tradeable number is computed over the full eligible universe here, and the ORB-vs-bias
    paired test stays clearly labelled as conditional/diagnostic."""
    d = sess.copy()
    d["ret"] = d["bias"] * d["sess_ret"]
    d["regime"] = [regime_at(reg, x) for x in d["date"]]
    out = {"n": len(d), "mean": float(d["ret"].mean()), "t": float(_tstat(d["ret"])),
           "hit": float((d["ret"] > 0).mean()),
           "nlong": int((d["bias"] == 1).sum()), "nshort": int((d["bias"] == -1).sum()),
           "span": f"{d['date'].iloc[0].date()}..{d['date'].iloc[-1].date()}", "by_regime": {}}
    for rg in ("quiet", "neutral", "volatile"):
        s = d[d["regime"] == rg]
        if len(s):
            out["by_regime"][rg] = {"n": len(s), "mean": float(s["ret"].mean()),
                                    "t": float(_tstat(s["ret"]))}
    for side, tag in ((1, "long"), (-1, "short")):
        s = d[d["bias"] == side]
        out[tag] = {"n": len(s), "mean": float(s["ret"].mean()), "t": float(_tstat(s["ret"])),
                    "hit": float((s["ret"] > 0).mean())}
    return out


def run_c1(i1, m15, reg, sess):
    obs = i1["obs"].copy()
    obs = obs.merge(sess[["date", "sess_ret"]], on="date", how="left")

    # signal return = what the trade actually earns: +fwd if long, -fwd if short
    obs["sig_ret"] = obs["sig"] * obs["fwd"]
    # bias-only benchmark: same direction, but enter at the 09:30 ET bar close instead of waiting
    # for a breakout. Isolates what the ORB ENTRY adds (or costs) on top of the D1 bias filter.
    obs["bias_ret"] = obs["sig"] * obs["sess_ret"]
    obs["orb_minus_bias"] = obs["sig_ret"] - obs["bias_ret"]
    # Constant-demeaned IC. NOTE: Spearman is rank-based, so subtracting a constant cannot change
    # it — this is reported precisely BECAUSE it must come out identical, which is the mathematical
    # answer to caveat C1: a drift that lifts every day equally cannot manufacture IC.
    mu = obs["fwd"].mean()
    obs["fwd_dm_const"] = obs["fwd"] - mu
    obs["regime"] = [regime_at(reg, d) for d in obs["date"]]

    out = {"n": len(obs), "mu_fwd_all": mu}
    for side, tag in ((1, "long"), (-1, "short")):
        s = obs[obs["sig"] == side]
        out[tag] = {
            "n": len(s),
            "mean_fwd": float(s["fwd"].mean()),
            "median_fwd": float(s["fwd"].median()),
            "mean_sig_ret": float(s["sig_ret"].mean()),   # what the trade earns
            "t_sig_ret": float(_tstat(s["sig_ret"])),
            "hit": float((s["sig_ret"] > 0).mean()),      # directional accuracy
            "mean_sess_drift": float(s["sess_ret"].mean()),
            # edge over just holding the session in the signal's direction
            "mean_excess": float((s["sig_ret"] - side * s["sess_ret"]).mean()),
        }
    out["ls_spread"] = out["long"]["mean_fwd"] - out["short"]["mean_fwd"]
    out["ic_raw"], _ = ic_of(obs["sig"], obs["fwd"])
    out["ic_dm_const"], _ = ic_of(obs["sig"], obs["fwd_dm_const"])
    sg, npos, nneg = fold_signs(obs["sig"].values, obs["fwd_dm_const"].values)
    out["signs_dm"] = sg
    out["npos_dm"], out["nneg_dm"] = npos, nneg

    # head-to-head: ORB entry vs bias-only entry, over the same days and same directions
    out["bench"] = {
        "orb_mean": float(obs["sig_ret"].mean()), "orb_t": float(_tstat(obs["sig_ret"])),
        "orb_hit": float((obs["sig_ret"] > 0).mean()),
        "bias_mean": float(obs["bias_ret"].mean()), "bias_t": float(_tstat(obs["bias_ret"])),
        "bias_hit": float((obs["bias_ret"] > 0).mean()),
        "delta_mean": float(obs["orb_minus_bias"].mean()),
        "delta_t": float(_tstat(obs["orb_minus_bias"])),   # paired test: same days, same directions
        "n": int(obs["bias_ret"].notna().sum()),
    }

    # the load-bearing cell: quiet regime, which D-06 is built on — does it survive the split?
    out["regimes"] = {}
    for rg in ("quiet", "neutral", "volatile"):
        q = obs[obs["regime"] == rg]
        if not len(q):
            continue
        d = {
            "n": len(q), "nlong": int((q["sig"] == 1).sum()), "nshort": int((q["sig"] == -1).sum()),
            "ic_raw": float(ic_of(q["sig"], q["fwd"])[0]),
            "ic_dm_const": float(ic_of(q["sig"], q["fwd_dm_const"])[0]),
            "mean_sig_ret": float(q["sig_ret"].mean()),
            "t_sig_ret": float(_tstat(q["sig_ret"])),
            "hit": float((q["sig_ret"] > 0).mean()),
            "bias_mean": float(q["bias_ret"].mean()),
            "bias_t": float(_tstat(q["bias_ret"])),
            "delta_mean": float(q["orb_minus_bias"].mean()),
            "delta_t": float(_tstat(q["orb_minus_bias"])),
        }
        for side, tag in ((1, "long"), (-1, "short")):
            s = q[q["sig"] == side]
            d[tag] = {
                "n": len(s),
                "mean_sig_ret": float(s["sig_ret"].mean()) if len(s) else np.nan,
                "t_sig_ret": float(_tstat(s["sig_ret"])) if len(s) else np.nan,
                "hit": float((s["sig_ret"] > 0).mean()) if len(s) else np.nan,
            }
        out["regimes"][rg] = d
    out["quiet"] = out["regimes"].get("quiet")
    out["obs"] = obs
    return out


# ---------------- C2: volatility of D's actual box window (00:00-05:59 UTC) ----------------
def run_c2(m15):
    m = m15.sort_values("time").copy()
    m["ret"] = np.log(m["close"]).diff()
    m["rng"] = (m["high"] - m["low"]) / m["close"]
    m["h"] = m["time"].dt.hour
    windows = {
        "D box 00:00-05:59Z": (m["h"] >= 0) & (m["h"] < 6),
        "Asian 22:00-07:00Z (pre-check)": (m["h"] >= 22) | (m["h"] < 7),
        "London 07:00-12:00Z": (m["h"] >= 7) & (m["h"] < 12),
        "NY 12:00-21:00Z": (m["h"] >= 12) & (m["h"] < 21),
    }
    rows = {}
    for k, mask in windows.items():
        sub = m[mask]
        rows[k] = {"vol_bps": float(sub["ret"].std() * 1e4),
                   "range_pct": float(sub["rng"].mean() * 100),
                   "nbars": int(len(sub))}
    # D's real question: how wide is the 00-06Z box, vs its filters (>= max($3,10*spread), <= $15)?
    m["d"] = m["time"].dt.date
    box = m[(m["h"] >= 0) & (m["h"] < 6)].groupby("d").agg(hi=("high", "max"), lo=("low", "min"))
    box["width"] = box["hi"] - box["lo"]
    w = box["width"]
    return {"rows": rows, "box": {
        "n_days": int(len(w)),
        "median": float(w.median()), "p10": float(w.quantile(0.1)), "p90": float(w.quantile(0.9)),
        "frac_lt_3": float((w < 3).mean()),          # fails the "too narrow" filter
        "frac_gt_15": float((w > 15).mean()),        # fails the "too wide" filter
        "frac_pass": float(((w >= 3) & (w <= 15)).mean()),
        "by_year": w.groupby(pd.to_datetime(box.index).year).agg(
            ["count", "median", lambda x: float(((x >= 3) & (x <= 15)).mean())]).to_dict("index"),
    }}


# ---------------- C3: COT forward-window overlap -> effective n ----------------
def run_c3(gold, i2):
    """Measure overlap directly: for each release, the [start, end) trading-day index span of its
    5-bd forward window. Overlap = spans sharing days. effective_n via the standard
    Newey-West-style deflation n_eff = n / (1 + 2*sum_{k=1..K}(1-k/(K+1))*rho_k) is overkill here;
    the honest measure for non-overlapping-by-construction windows is simply: how many spans
    intersect, and the lag-1 autocorrelation of the forward series."""
    obs = i2["obs"].dropna(subset=["fwd"]).copy()
    idx = [gold["time"].searchsorted(pd.Timestamp(d)) for d in obs["date"]]
    obs["i0"] = idx
    obs["i1"] = obs["i0"] + 5
    ov = 0
    gaps = []
    prev = None
    for _, r in obs.iterrows():
        if prev is not None:
            gaps.append(int(r["i0"] - prev))          # days between end of previous window and this start
            if r["i0"] < prev:
                ov += 1
        prev = r["i1"]
    rho1 = float(pd.Series(obs["fwd"].values).autocorr(lag=1))
    gaps = np.array(gaps) if gaps else np.array([0])
    # deflation only if windows genuinely overlap
    n = len(obs)
    n_eff = n / (1 + 2 * abs(rho1)) if ov > 0 else n
    return {"n": n, "n_overlapping": ov, "frac_overlap": ov / max(n - 1, 1),
            "gap_median": float(np.median(gaps)), "gap_min": int(gaps.min()), "gap_max": int(gaps.max()),
            "rho1_fwd": rho1, "n_eff": float(n_eff),
            "ic": i2["ic"], "ic_ext": i2["ic_ext"], "n_ext": i2["n_ext"]}


def write_report(c1, c2, c3, bo):
    os.makedirs(REPORTS, exist_ok=True)
    L = []
    L.append("# F2 stage-0 — caveat check (Sara/Sol objections vs the IC pre-check)\n")
    L.append(f"_generated {dt.date.today().isoformat()} · numbers only, no verdict "
             "(Rex interprets — D-01). Companion to `ic_precheck.md`._\n")

    # ---- C1
    L.append("## C1 — long/short imbalance: is the ORB IC just gold's drift?\n")
    L.append(f"Signal days n={c1['n']} ({c1['long']['n']}L / {c1['short']['n']}S). "
             f"Unconditional mean forward return on those days: **{c1['mu_fwd_all']*100:+.3f}%**\n")
    L.append("### Per-side economics (sig_ret = what the trade earns: +fwd if long, −fwd if short)\n")
    L.append("| side | n | mean sig_ret | t-stat | hit rate | mean session drift | mean excess vs drift |")
    L.append("|---|---|---|---|---|---|---|")
    for tag in ("long", "short"):
        s = c1[tag]
        L.append(f"| {tag} | {s['n']} | {s['mean_sig_ret']*100:+.3f}% | {s['t_sig_ret']:+.2f} | "
                 f"{s['hit']*100:.1f}% | {s['mean_sess_drift']*100:+.3f}% | {s['mean_excess']*100:+.3f}% |")
    L.append("")
    L.append(f"- **long−short spread of mean forward return:** {c1['ls_spread']*100:+.3f}%")
    L.append("")
    L.append("### Does the drift manufacture the IC? (the actual C1 question)\n")
    L.append("| version | IC |")
    L.append("|---|---|")
    L.append(f"| raw (as reported in pre-check) | **{c1['ic_raw']:+.3f}** |")
    L.append(f"| forward return demeaned by the sample mean | **{c1['ic_dm_const']:+.3f}** |")
    L.append("")
    L.append("> **These are identical, and that is the answer, not a bug.** Spearman IC is rank-based, "
             "so subtracting a constant leaves every rank untouched. A drift that lifts *every* day "
             "equally therefore **cannot** manufacture IC — the statistic already nets it out. C1 as "
             "posed ('gold went up, so the +1/−1 signal earns IC for free') does not hold mathematically. "
             "The real exposure is different and is measured below: the D1 bias filter picks days that "
             "*differ* in drift (long-bias days average "
             f"{c1['long']['mean_sess_drift']*100:+.3f}%, short-bias days "
             f"{c1['short']['mean_sess_drift']*100:+.3f}%), so the question becomes whether the ORB "
             "breakout adds anything on top of that filter.\n")
    L.append(f"- demeaned fold signs: {c1['signs_dm']} ({c1['npos_dm']}+/{c1['nneg_dm']}−) "
             "— promote rule was IC ≥0.05 **and** same sign ≥4/6 folds")
    L.append("")
    b = c1["bench"]
    L.append("### Head-to-head — does the ORB entry earn its keep?\n")
    L.append("**(a) Tradeable comparison — each rule over its own universe, decidable before the open**\n")
    L.append("| rule | days traded | mean return/day | t-stat | hit rate |")
    L.append("|---|---|---|---|---|")
    L.append(f"| **ORB** — wait for a breakout that agrees with the bias | {b['n']} | "
             f"{b['orb_mean']*100:+.3f}% | {b['orb_t']:+.2f} | {b['orb_hit']*100:.1f}% |")
    L.append(f"| **bias-only** — enter at the 09:30 ET close in the D1-bias direction, every "
             f"eligible day | {bo['n']} | **{bo['mean']*100:+.3f}%** | **{bo['t']:+.2f}** | "
             f"{bo['hit']*100:.1f}% |")
    L.append("")
    L.append(f"_bias-only universe: {bo['span']}, {bo['nlong']}L/{bo['nshort']}S, same news filter as "
             "ORB, bias known pre-open. Both exit 16:45 ET. **Neither has a stop-loss** — this compares "
             "entry rules, not risk management; the ORB's range-edge stop is a feature this test cannot "
             "see and F2's disciplined mode must._\n")
    L.append("| bias-only, per side | n | mean/day | t-stat | hit |")
    L.append("|---|---|---|---|---|")
    for tag in ("long", "short"):
        s = bo[tag]
        L.append(f"| {tag} | {s['n']} | {s['mean']*100:+.3f}% | {s['t']:+.2f} | {s['hit']*100:.1f}% |")
    L.append("")
    L.append("| bias-only, per regime | n | mean/day | t-stat |")
    L.append("|---|---|---|---|")
    for rg, s in bo["by_regime"].items():
        L.append(f"| {rg} | {s['n']} | {s['mean']*100:+.3f}% | {s['t']:+.2f} |")
    L.append("")
    L.append("**(b) Paired diagnostic — same days, same directions (NOT tradeable, read the warning)**\n")
    L.append("| | mean return/day | t-stat |")
    L.append("|---|---|---|")
    L.append(f"| ORB, on its {b['n']} signal days | {b['orb_mean']*100:+.3f}% | {b['orb_t']:+.2f} |")
    L.append(f"| entering 09:30 on those same days instead | {b['bias_mean']*100:+.3f}% | "
             f"{b['bias_t']:+.2f} |")
    L.append(f"| **difference (ORB − early entry)** | **{b['delta_mean']*100:+.3f}%** | "
             f"**{b['delta_t']:+.2f}** |")
    L.append("")
    L.append("> ⚠️ **This block is a diagnostic, not a strategy comparison.** ORB's signal days are days "
             "on which a breakout happened *and* agreed with the bias — i.e. days the market did trend "
             "our way. Entering at 09:30 on that subset uses knowledge of how the day resolved, so its "
             f"t={b['bias_t']:+.2f} is inflated by selection and must never be quoted as an achievable "
             "return. The tradeable number is in block (a). What (b) legitimately shows is *where ORB's "
             f"return goes*: waiting for confirmation costs {abs(b['delta_mean'])*100:.3f}% of the "
             "day's move on the very days the breakout works, because the entry is late by "
             "construction.\n")

    L.append("### Per-regime — including the cell D-06 rests on\n")
    L.append("Both columns below are **tradeable** rules over their own universes. (The paired "
             "early-entry diagnostic is deliberately not repeated per regime — it would invite exactly "
             "the misreading block (b) warns about.)\n")
    L.append("| regime | ORB n (L/S) | ORB IC | ORB mean/day | ORB t | bias-only n | bias-only mean/day | bias-only t |")
    L.append("|---|---|---|---|---|---|---|---|")
    for rg in ("quiet", "neutral", "volatile"):
        d = c1["regimes"].get(rg)
        if not d:
            continue
        s = bo["by_regime"].get(rg, {})
        star = " ⭐" if rg == "quiet" else ""
        L.append(f"| {rg}{star} | {d['n']} ({d['nlong']}/{d['nshort']}) | {d['ic_raw']:+.3f} | "
                 f"{d['mean_sig_ret']*100:+.3f}% | {d['t_sig_ret']:+.2f} | {s.get('n', 0)} | "
                 f"{s.get('mean', float('nan'))*100:+.3f}% | {s.get('t', float('nan')):+.2f} |")
    L.append("")
    q = c1["quiet"]
    L.append("| quiet, per side | n | mean sig_ret | t-stat | hit |")
    L.append("|---|---|---|---|---|")
    for tag in ("long", "short"):
        s = q[tag]
        L.append(f"| {tag} | {s['n']} | {s['mean_sig_ret']*100:+.3f}% | {s['t_sig_ret']:+.2f} | "
                 f"{s['hit']*100:.1f}% |")
    L.append("")
    L.append("> **Multiple-testing warning on the quiet cell:** quiet was chosen as the best of three "
             f"regimes *after* seeing all three. Its t={q['t_sig_ret']:+.2f} is a selected maximum, not "
             "an independent test. A crude Bonferroni across 3 regimes needs |t| ≳ 2.4 to claim the "
             "usual 5% significance; the honest read is that this cell is a **hypothesis worth testing "
             "out-of-sample**, not a confirmed edge. It must be entered in `trials_log.jsonl` so DSR "
             "prices in the search (task-2 rule 3).\n")
    L.append("> **Method note (why there is no 'IC of the long leg'):** within one side the signal is "
             "constant, so Spearman is undefined (zero variance). Per-side edge is therefore measured "
             "as mean signal return, its t-stat, and hit rate; the cross-side statistic is the "
             "long−short spread; and the entry's own contribution is the paired head-to-head above.\n")

    # ---- C2
    L.append("## C2 — strategy D's box window (00:00–05:59 UTC) measured directly\n")
    L.append("| window (UTC) | realized vol (bps, σ 15m log-ret) | mean 15m range (% price) | bars |")
    L.append("|---|---|---|---|")
    for k, r in c2["rows"].items():
        L.append(f"| {k} | {r['vol_bps']:.1f} | {r['range_pct']:.3f} | {r['nbars']} |")
    L.append("")
    b = c2["box"]
    L.append(f"### Box width (high−low of 00:00–05:59Z), {b['n_days']} days\n")
    L.append(f"- median **${b['median']:.2f}** · p10 ${b['p10']:.2f} · p90 ${b['p90']:.2f}")
    L.append(f"- **fails 'too narrow' (< $3): {b['frac_lt_3']*100:.1f}% of days** · "
             f"fails 'too wide' (> $15): {b['frac_gt_15']*100:.1f}% · "
             f"**passes both filters: {b['frac_pass']*100:.1f}%**")
    L.append("")
    L.append("| year | days | median width | pass-filter frac |")
    L.append("|---|---|---|---|")
    for y, r in b["by_year"].items():
        vals = list(r.values())
        L.append(f"| {y} | {int(vals[0])} | ${vals[1]:.2f} | {vals[2]*100:.1f}% |")
    L.append("")
    L.append("> Strategy D's filters (task-2 §D) are `range ≥ max($3, 10×spread)` and `range ≤ $15`, "
             "both pre-declared in dollars before anyone measured the box. The by-year column is the "
             "finding: the box has widened from a $7 median to a $51 median, so a fixed $15 cap that "
             "admitted ~95% of days in 2023 admits **0.7% of 2026**. Strategy D would barely place a "
             "trade in the regime we are about to trade in. Gold roughly doubled over this span while "
             "the box grew ~7×, so this is not price-scaling alone — realized volatility rose too. Any "
             "fix must be relative (% of price, or ATR-normalised like the regime rule already is), and "
             "changing a pre-declared filter after seeing the data is itself a trial that belongs in "
             "`trials_log.jsonl`. The pre-check's Asian 22:00–07:00 number is a different window and "
             "cannot speak for this box — that was the objection, and it is upheld, though the vol "
             "difference between the two windows turns out to be small (11.3 vs 11.6 bps).\n")

    # ---- C3
    L.append("## C3 — COT forward-window overlap → effective n\n")
    L.append(f"- observations: **n={c3['n']}** · windows that overlap a previous one: "
             f"**{c3['n_overlapping']}** ({c3['frac_overlap']*100:.1f}%)")
    L.append(f"- gap between consecutive windows (trading days, 0 = exactly contiguous): "
             f"median {c3['gap_median']:.0f} · min {c3['gap_min']} · max {c3['gap_max']}")
    L.append(f"- lag-1 autocorrelation of the forward-return series: **{c3['rho1_fwd']:+.3f}**")
    L.append(f"- **effective n = {c3['n_eff']:.0f}** " +
             ("(no deflation applied — windows do not overlap by construction)"
              if c3["n_overlapping"] == 0 else
              f"(deflated from {c3['n']} for overlap + autocorrelation)"))
    L.append(f"- for reference, I2 IC = {c3['ic']:+.3f}; extreme-zone IC = {c3['ic_ext']:+.3f} "
             f"(n={c3['n_ext']})")
    L.append("")
    L.append("> The pre-check releases COT weekly (report Tuesday + 3d) and looks forward 5 trading "
             "days ≈ one week, so windows are expected to be **contiguous, not overlapping**. The "
             "numbers above test that expectation instead of asserting it. Note the extreme-zone "
             "sub-sample (n=%d) is small regardless of overlap — that is a separate sample-size "
             "limitation for audit-card field 6.\n" % c3["n_ext"])

    out = os.path.join(REPORTS, "caveat_check.md")
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("WROTE", out)
    return out


if __name__ == "__main__":
    gold = load_gold_daily()
    reg = load_regime()
    m15 = m15_available()
    i1 = run_i1(m15)
    i2 = run_i2(gold)
    sess = session_frame(m15)
    bo = bias_only(sess, reg)
    c1 = run_c1(i1, m15, reg, sess)
    c2 = run_c2(m15)
    c3 = run_c3(gold, i2)
    write_report(c1, c2, c3, bo)

    b = c1["bench"]
    print(f"\nC1 IC raw {c1['ic_raw']:+.3f} == demeaned {c1['ic_dm_const']:+.3f} "
          "(rank-based: constant drift cannot manufacture IC -> caveat as posed does not hold)")
    print(f"   long  n={c1['long']['n']:3d} sig_ret {c1['long']['mean_sig_ret']*100:+.3f}% "
          f"t={c1['long']['t_sig_ret']:+.2f} hit {c1['long']['hit']*100:.1f}%")
    print(f"   short n={c1['short']['n']:3d} sig_ret {c1['short']['mean_sig_ret']*100:+.3f}% "
          f"t={c1['short']['t_sig_ret']:+.2f} hit {c1['short']['hit']*100:.1f}%")
    print(f"   TRADEABLE     ORB {b['orb_mean']*100:+.3f}%/day t={b['orb_t']:+.2f} (n={b['n']})  vs  "
          f"bias-only {bo['mean']*100:+.3f}%/day t={bo['t']:+.2f} (n={bo['n']}, full universe)")
    print(f"   diagnostic    early entry on ORB's own days {b['bias_mean']*100:+.3f}% "
          f"t={b['bias_t']:+.2f} -> NOT tradeable (selection); ORB-early {b['delta_mean']*100:+.3f}% "
          f"paired t={b['delta_t']:+.2f}")
    for rg, d in c1["regimes"].items():
        print(f"   {rg:8s} n={d['n']:3d} ({d['nlong']}L/{d['nshort']}S) IC {d['ic_raw']:+.3f} "
              f"ORB {d['mean_sig_ret']*100:+.3f}% t={d['t_sig_ret']:+.2f} | "
              f"bias-only {d['bias_mean']*100:+.3f}% t={d['bias_t']:+.2f} | dif t={d['delta_t']:+.2f}")
    print(f"C2 D-box median ${c2['box']['median']:.2f}, passes filters {c2['box']['frac_pass']*100:.1f}% "
          f"of {c2['box']['n_days']} days")
    print(f"C3 overlap {c3['n_overlapping']}/{c3['n']} -> n_eff {c3['n_eff']:.0f}, rho1 {c3['rho1_fwd']:+.3f}")
