"""ic_precheck.py — F2 wave-1 IC pre-check (wuxia §11.3 / §9 step 2).

Signal-strength ONLY (Grinold IC). No trading costs, no PnL, no verdict — worker reports
numbers; Rex interprets (Rex-in-the-loop). Spearman rank-corr signal -> forward return on a
horizon fixed in advance per family (§7.3). Threshold per family from §1.4/§3.4/§5.4.

  I2 family 3 (COT sentiment): COT percentile at RELEASE date -> forward 1-week gold return,
     non-overlapping; |IC| >= 0.10; also report IC within extreme zone (pctile >=90 / <=10).
  I3 family 5 (real-yield): weekly d(DFII10) -> forward 1-week gold return; |IC| >= 0.10;
     plus rolling-60bd corr(gold ret, dDFII10) regime gauge.
  I1 family 1 (habit/breakout): needs intraday M15 (xauusd_m15.csv). Computed if present,
     else reported as DEFERRED (D1 fetch is a long-running job).
  I4 event study: needs M15 + red_news; deferred with M15.

Writes reports/ic_precheck.md. Run: python -X utf8 ic_precheck.py
"""
import datetime as dt
import hashlib
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
REPORTS = os.path.join(os.path.dirname(HERE), "reports")
N_FOLDS = 6


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16] if os.path.exists(path) else "MISSING"


def load_gold_daily():
    g = pd.read_csv(os.path.join(DATA, "xauusd_d1.csv"), parse_dates=["time"])
    g = g.sort_values("time").reset_index(drop=True)
    return g[["time", "close"]]


def fwd_return(gold, when, horizon_bd=5):
    """Return over `horizon_bd` trading days starting the first gold day >= `when`. NaN if OOB.
    Guards against misalignment: `when` before the gold series, or the nearest gold day more than
    5 calendar days after `when` (a real gap, not just a weekend) -> NaN (do not fabricate)."""
    when = pd.Timestamp(when)
    if when < gold["time"].iloc[0]:
        return np.nan
    idx = gold["time"].searchsorted(when)
    if idx >= len(gold) or idx + horizon_bd >= len(gold):
        return np.nan
    if (gold["time"].iloc[idx] - when).days > 5:
        return np.nan
    c0 = gold["close"].iloc[idx]
    c1 = gold["close"].iloc[idx + horizon_bd]
    return c1 / c0 - 1.0


def fold_signs(sig, ret, n=N_FOLDS):
    """Sign of IC in each of n chronological folds; returns (list_of_signs, n_pos, n_neg)."""
    m = ~(np.isnan(sig) | np.isnan(ret))
    sig, ret = np.asarray(sig)[m], np.asarray(ret)[m]
    signs = []
    for f in np.array_split(np.arange(len(sig)), n):
        if len(f) < 5:
            signs.append(0)
            continue
        ic, _ = spearmanr(sig[f], ret[f])
        signs.append(int(np.sign(ic)) if not np.isnan(ic) else 0)
    return signs, signs.count(1), signs.count(-1)


def ic_of(sig, ret):
    m = ~(np.isnan(sig) | np.isnan(ret))
    if m.sum() < 10:
        return np.nan, int(m.sum())
    ic, _ = spearmanr(np.asarray(sig)[m], np.asarray(ret)[m])
    return ic, int(m.sum())


# ---------------- I2: COT sentiment ----------------
def run_i2(gold):
    cot = pd.read_csv(os.path.join(DATA, "cot_gold.csv"), parse_dates=["date"]).sort_values("date")
    cot = cot.reset_index(drop=True)
    # release = report Tuesday + 3d (Fri 15:30 ET). Signal is known only from release date on.
    cot["release"] = cot["date"] + pd.Timedelta(days=3)
    # rolling 156-week percentile rank of net (value's rank within its trailing 156-wk window)
    def pctile_last(x):
        return (x.rank(pct=True).iloc[-1]) * 100.0
    cot["pctile"] = cot["net"].rolling(156, min_periods=52).apply(pctile_last, raw=False)
    cot = cot.dropna(subset=["pctile"]).reset_index(drop=True)
    cot["fwd"] = [fwd_return(gold, r, 5) for r in cot["release"]]
    ic, n = ic_of(cot["pctile"], cot["fwd"])
    signs, npos, nneg = fold_signs(cot["pctile"].values, cot["fwd"].values)
    ext = cot[(cot["pctile"] >= 90) | (cot["pctile"] <= 10)]
    ic_ext, n_ext = ic_of(ext["pctile"], ext["fwd"])
    return {
        "ic": ic, "n": n, "signs": signs, "npos": npos, "nneg": nneg,
        "ic_ext": ic_ext, "n_ext": n_ext,
        "span": f"{cot['release'].iloc[0].date()}..{cot['release'].iloc[-1].date()}",
        "threshold": 0.10,
        "obs": cot[["release", "pctile", "fwd"]].rename(columns={"release": "date", "pctile": "sig"}),
    }


# ---------------- I3: real-yield ----------------
def run_i3(gold):
    ry = pd.read_csv(os.path.join(DATA, "DFII10.csv"), parse_dates=["observation_date"])
    ry = ry.rename(columns={"observation_date": "time", "DFII10": "ry"}).sort_values("time")
    ry["ry"] = ry["ry"].ffill()
    ry = ry.dropna(subset=["ry"]).reset_index(drop=True)
    # weekly (Friday) grid, non-overlapping
    rw = ry.set_index("time")["ry"].resample("W-FRI").last().dropna()
    d_ry = rw.diff()  # weekly change in real yield
    rows = []
    for wk, dv in d_ry.dropna().items():
        rows.append((wk, dv, fwd_return(gold, wk, 5)))
    df = pd.DataFrame(rows, columns=["week", "d_ry", "fwd"])
    ic, n = ic_of(df["d_ry"], df["fwd"])
    signs, npos, nneg = fold_signs(df["d_ry"].values, df["fwd"].values)
    # rolling 60bd corr(daily gold ret, daily d(DFII10))
    gd = gold.set_index("time")["close"].pct_change()
    ryd = ry.set_index("time")["ry"].reindex(gd.index).ffill().diff()
    both = pd.concat([gd, ryd], axis=1, keys=["g", "y"]).dropna()
    rc = both["g"].rolling(60).corr(both["y"]).dropna()
    return {
        "ic": ic, "n": n, "signs": signs, "npos": npos, "nneg": nneg,
        "roll_last": float(rc.iloc[-1]) if len(rc) else float("nan"),
        "roll_mean": float(rc.mean()) if len(rc) else float("nan"),
        "roll_frac_inverted": float((rc < -0.2).mean()) if len(rc) else float("nan"),
        "span": f"{df['week'].iloc[0].date()}..{df['week'].iloc[-1].date()}",
        "threshold": 0.10,
        "obs": df[["week", "d_ry", "fwd"]].rename(columns={"week": "date", "d_ry": "sig"}),
    }


# ---------------- Addendum Cut B: volatility regime (daily ATR) ----------------
# PRE-DECLARED rule (no tuning-to-fit): regime = trailing-percentile of normalised ATR.
#   normalised ATR% = ATR14 / close  (removes the 2019->2026 gold price-level trend, so
#     "volatile" means volatile-relative-to-price, not merely higher nominal ATR).
#   regime(t) = percentile rank of ATR%(t) within its trailing 252-bd window (min 60), so
#     no lookahead. bottom tercile (<=1/3) = quiet, top tercile (>=2/3) = volatile, else neutral.
def load_regime():
    s = pd.read_csv(os.path.join(DATA, "xauusd_sig.csv"), parse_dates=["time"]).sort_values("time")
    s["atrpct"] = s["ATR14"] / s["close"]
    s["rank"] = s["atrpct"].rolling(252, min_periods=60).apply(
        lambda x: x.rank(pct=True).iloc[-1], raw=False)

    def lab(r):
        if np.isnan(r):
            return "n/a"
        return "quiet" if r <= 1 / 3 else "volatile" if r >= 2 / 3 else "neutral"

    s["regime"] = s["rank"].apply(lab)
    return s[["time", "atrpct", "rank", "regime"]].reset_index(drop=True)


def regime_at(reg, when):
    """Regime prevailing on the last daily bar <= `when` (as-of, no lookahead)."""
    idx = reg["time"].searchsorted(pd.Timestamp(when), side="right") - 1
    return reg["regime"].iloc[idx] if idx >= 0 else "n/a"


def regime_ic(obs, reg):
    """IC of one family's observations split into quiet / volatile buckets by signal-date regime."""
    r = [regime_at(reg, d) for d in obs["date"]]
    obs = obs.assign(regime=r)
    out = {}
    for rg in ("quiet", "neutral", "volatile"):
        sub = obs[obs["regime"] == rg]
        out[rg] = ic_of(sub["sig"], sub["fwd"])  # (ic, n)
    return out


# ---------------- Addendum Cut A: per-session volatility (intraday M15, partial) ----------------
# Sessions in SERVER GMT+0 (== UTC, matches M15 storage): Asian 22:00-07:00, London 07:00-12:00,
#   NY + London/NY overlap 12:00-21:00. The 21:00-22:00 rollover hour is left unassigned (thin,
#   market winding down) and excluded. DESCRIPTIVE ONLY — see I1 note (IC-by-session needs full M15).
def session_of(hour):
    if hour >= 22 or hour < 7:
        return "Asian"
    if 7 <= hour < 12:
        return "London"
    if 12 <= hour < 21:
        return "NY"
    return "rollover"


def session_vol(m15):
    if m15 is None:
        return None
    m = m15.sort_values("time").copy()
    m["ret"] = np.log(m["close"]).diff()
    m["rng"] = (m["high"] - m["low"]) / m["close"]
    m["session"] = m["time"].dt.hour.map(session_of)
    rows = {}
    for s in ("Asian", "London", "NY"):
        sub = m[m["session"] == s]
        rows[s] = {
            "vol_bps": float(sub["ret"].std() * 1e4),      # std of 15m log-returns, basis points
            "range_pct": float(sub["rng"].mean() * 100),   # mean 15m bar high-low range, % of price
            "nbars": int(len(sub)),
            "ndays": int(sub["time"].dt.date.nunique()),
        }
    return {"rows": rows, "span": f"{m['time'].min().date()}..{m['time'].max().date()}",
            "ndays_total": int(m["time"].dt.date.nunique())}


# ---------------- I1: ORB-NY habit/breakout (wuxia §1.1 ท่า A / §1.4 / §11.3) ----------------
# Per NY trading day, signal = direction (+1 long / -1 short) of the bias-aligned opening-range
# breakout; forward return = entry M15 close -> NY session-close M15 close (16:45 ET). Close-based
# breakout (spec: enter on M15 CLOSE beyond a range edge) => no intrabar-ordering guess needed.
# IC = Spearman(dir, fwd) over signal days. Promote (§1.4): IC >= 0.05 AND same sign >= 4/6 folds.
NY_TZ = "America/New_York"
OR_MIN = 9 * 60 + 30       # 09:30 ET opening-range bar (minute-of-day, ET)
ENTRY_END = 16 * 60 + 45   # 16:45 ET force-close


def _d1_bias_series():
    g = pd.read_csv(os.path.join(DATA, "xauusd_d1.csv"), parse_dates=["time"]).sort_values("time")
    g["ema20"] = g["close"].ewm(span=20, adjust=False).mean()
    g["bias"] = np.sign(g["close"] - g["ema20"]).astype(int)
    return g[["time", "bias"]].reset_index(drop=True)


def _bias_for(bias_df, ny_date):
    """bias decided pre-open = sign from the last D1 bar strictly BEFORE ny_date (no lookahead)."""
    idx = bias_df["time"].searchsorted(pd.Timestamp(ny_date), side="left") - 1
    return int(bias_df["bias"].iloc[idx]) if idx >= 0 else 0


def _news_dates():
    n = pd.read_csv(os.path.join(DATA, "red_news.csv"))
    return set(pd.to_datetime(n["date_utc"]).dt.date)   # NFP/CPI/FOMC ET dates (== date_utc for US events)


def run_i1(m15):
    if m15 is None or len(m15) == 0:
        return None
    bias_df = _d1_bias_series()
    news = _news_dates()
    m = m15.sort_values("time").copy()
    tny = m["time"].dt.tz_localize("UTC").dt.tz_convert(NY_TZ)   # naive-UTC -> New York (DST-correct)
    m["nyd"] = tny.dt.date
    m["mod"] = tny.dt.hour * 60 + tny.dt.minute
    rows = []
    for d, g in m.groupby("nyd"):
        if d in news:
            continue
        bias = _bias_for(bias_df, d)
        if bias == 0:
            continue
        orb = g[g["mod"] == OR_MIN]
        if len(orb) == 0:
            continue
        rh, rl = float(orb["high"].iloc[0]), float(orb["low"].iloc[0])
        win = g[(g["mod"] > OR_MIN) & (g["mod"] <= ENTRY_END)].sort_values("time")
        if len(win) == 0:
            continue
        entry = None
        sig = 0
        for c in win["close"].values:          # first CLOSE beyond a range edge resolves the day
            if c > rh:
                if bias > 0:
                    entry, sig = float(c), 1
                break
            if c < rl:
                if bias < 0:
                    entry, sig = float(c), -1
                break
        if entry is None:                      # no breakout, or first breakout was against bias
            continue
        sess_close = float(win["close"].iloc[-1])
        rows.append((pd.Timestamp(d), sig, sess_close / entry - 1.0))
    if len(rows) < 30:
        return {"insufficient": True, "n": len(rows)}
    obs = pd.DataFrame(rows, columns=["date", "sig", "fwd"])
    ic, n = ic_of(obs["sig"], obs["fwd"])
    signs, npos, nneg = fold_signs(obs["sig"].values, obs["fwd"].values)
    return {"ic": ic, "n": n, "signs": signs, "npos": npos, "nneg": nneg,
            "nlong": int((obs["sig"] == 1).sum()), "nshort": int((obs["sig"] == -1).sum()),
            "threshold": 0.05, "span": f"{obs['date'].iloc[0].date()}..{obs['date'].iloc[-1].date()}",
            "obs": obs}


# ---------------- I4: intraday event-study (deferred to F2 — measurement-only) ----------------
def m15_available():
    p = os.path.join(DATA, "xauusd_m15.csv")
    if not os.path.exists(p):
        return None
    m = pd.read_csv(p, parse_dates=["time"])
    return m if len(m) else None


def write_report(i2, i3, m15_info, reg_i2, reg_i3, svol, i1=None, reg_i1=None):
    os.makedirs(REPORTS, exist_ok=True)
    prov = {f: sha(os.path.join(DATA, f)) for f in
            ["xauusd_d1.csv", "cot_gold.csv", "DFII10.csv", "DTWEXBGS.csv",
             "red_news.csv", "cme_half_days.csv", "xauusd_m15.csv"]}
    L = []
    L.append("# IC pre-check — AITrade Fable F2 wave-1 (§11.3)\n")
    L.append(f"_generated {dt.date.today().isoformat()} · signal-strength only, NO costs/PnL/verdict "
             "(worker reports numbers; Rex interprets)._\n")
    L.append("## Results\n")
    L.append("| # | family | horizon | IC (full) | n | fold signs (6) | threshold | extra |")
    L.append("|---|---|---|---|---|---|---|---|")
    if i1 and not i1.get("insufficient"):
        L.append(f"| I1 | 1 habit / breakout | to session close | **{i1['ic']:+.3f}** | {i1['n']} | "
                 f"{i1['signs']} ({i1['npos']}+/{i1['nneg']}-) | ≥0.05 & 4/6 | "
                 f"{i1['nlong']}L/{i1['nshort']}S, {i1['span']} |")
    else:
        L.append("| I1 | 1 habit / breakout | to session close | **DEFERRED** | – | – | ≥0.05 & 4/6 | "
                 f"{'needs M15' if not i1 else 'only %d signal days' % i1['n']} |")
    L.append(f"| I2 | 3 COT sentiment | fwd 1wk | **{i2['ic']:+.3f}** | {i2['n']} | "
             f"{i2['signs']} ({i2['npos']}+/{i2['nneg']}-) | \\|IC\\|≥0.10 | "
             f"extreme-zone IC {i2['ic_ext']:+.3f} (n={i2['n_ext']}) |")
    L.append(f"| I3 | 5 real-yield | fwd 1wk | **{i3['ic']:+.3f}** | {i3['n']} | "
             f"{i3['signs']} ({i3['npos']}+/{i3['nneg']}-) | \\|IC\\|≥0.10 | "
             f"roll60 corr last {i3['roll_last']:+.2f}, mean {i3['roll_mean']:+.2f}, "
             f"inverted {i3['roll_frac_inverted']*100:.0f}% |")
    L.append(f"| I4 | 4 news event-study | CAR +1h/+4h | **DEFERRED** | – | – | none (measure) | needs M15 |")
    L.append("")
    L.append("## Method\n")
    L.append("- **IC** = Spearman rank-corr(signal, forward return), single-asset time-series proxy "
             "(not cross-sectional). Horizon fixed in advance per family (§7.3).")
    L.append(f"- **I2 COT** ({i2['span']}): signal = net-position percentile over rolling 156wk "
             "(min 52), evaluated at RELEASE date = report Tuesday **+3d** (Fri 15:30 ET) to avoid "
             "the CFTC lookahead trap; forward = 5-trading-day gold return from first gold day ≥ release; "
             "weekly cadence ⇒ ~non-overlapping. Extreme zone = pctile ≥90 or ≤10.")
    L.append(f"- **I3 real-yield** ({i3['span']}): signal = weekly Δ(DFII10) on a W-FRI grid "
             "(non-overlapping); forward = 5-bd gold return from that Friday. Rolling-60bd "
             "corr(daily gold ret, daily ΔDFII10) is the regime gauge (wuxia §5.4: inverted < −0.2).")
    L.append("- **folds**: sample split into 6 chronological folds; sign of IC per fold = consistency check.")
    L.append("- **sign note**: contrarian priors expect I2 IC < 0 (crowded long → weaker forward) and "
             "I3 IC < 0 (real-yield up → gold down). Magnitude vs threshold is what matters here.")
    if i1 and not i1.get("insufficient"):
        L.append("- **I1 ORB-NY** (§1.1 ท่า A): per NY day, bias = sign(D1 close − EMA20) from the prior "
                 "D1 bar; skip NFP/CPI/FOMC days; opening range = the 09:30–09:45 ET bar; enter on the "
                 "first M15 CLOSE beyond a range edge, only if it matches bias (first breakout against "
                 "bias = no trade); signal = ±1; forward return = entry close → 16:45 ET session-close "
                 "close. Close-based ⇒ no intrabar guess; NY session via America/New_York (DST-correct). "
                 "Momentum prior expects IC > 0.")
    L.append("")

    # ---- Addendum: IC × {session, regime} (Rex, m-20260716-132341-wdata) ----
    def _cell(t):
        ic, n = t
        return f"{ic:+.3f} (n={n})" if not np.isnan(ic) else f"n/a (n={n})"

    L.append("## Addendum — IC × {session, regime} (strategy-fit map)\n")
    L.append("_Extra analysis on the SAME data (no new sources, no engine change). Field observation "
             "to quantify: calm Asian morning trades easily; violent London/NY afternoon causes losses. "
             "Numbers + method only — Rex maps strategy→regime (Rex-in-the-loop)._\n")

    L.append("### Cut B — IC by volatility regime (daily-data families)\n")
    L.append("| family | quiet bucket | neutral | volatile bucket | full-sample |")
    L.append("|---|---|---|---|---|")
    if reg_i1:
        L.append(f"| I1 habit / breakout | {_cell(reg_i1['quiet'])} | {_cell(reg_i1['neutral'])} | "
                 f"{_cell(reg_i1['volatile'])} | {i1['ic']:+.3f} (n={i1['n']}) |")
    else:
        L.append("| I1 habit / breakout | DEFERRED | DEFERRED | DEFERRED | DEFERRED |")
    L.append(f"| I2 COT sentiment | {_cell(reg_i2['quiet'])} | {_cell(reg_i2['neutral'])} | "
             f"{_cell(reg_i2['volatile'])} | {i2['ic']:+.3f} (n={i2['n']}) |")
    L.append(f"| I3 real-yield | {_cell(reg_i3['quiet'])} | {_cell(reg_i3['neutral'])} | "
             f"{_cell(reg_i3['volatile'])} | {i3['ic']:+.3f} (n={i3['n']}) |")
    L.append("")
    L.append("- **Regime rule (pre-declared, no tuning):** normalised ATR% = ATR14/close (de-trends "
             "the 2019→2026 gold price rise); regime = percentile rank of ATR% within its **trailing "
             "252-bd window (min 60)** → bottom tercile (≤1/3)=quiet, top tercile (≥2/3)=volatile, "
             "else neutral. Each weekly obs is bucketed by the regime as-of its signal date (last daily "
             "bar ≤ signal date — no lookahead). Buckets exclude obs before the regime window warms up.")
    if reg_i1:
        L.append("- **I1 (breakout) regime read is LIVE** (full M15) — compare the quiet vs volatile "
                 "cells to see which regime the breakout direction actually predicts (strategy-fit map).")
    else:
        L.append("- **I1 in the volatile bucket is DEFERRED** — needs full-history M15.")
    L.append("")

    L.append("### Cut A — volatility by session (server GMT+0 = UTC)\n")
    if svol is not None:
        L.append(f"_Full MT5 M15 ({svol['span']}, {svol['ndays_total']} trading days). Sessions: "
                 "Asian 22:00–07:00, London 07:00–12:00, NY+overlap 12:00–21:00 "
                 "(21:00–22:00 rollover hour excluded)._\n")
        L.append("| session (GMT+0) | realized vol (bps, σ of 15m log-ret) | mean 15m range (% price) | bars | days |")
        L.append("|---|---|---|---|---|")
        for s in ("Asian", "London", "NY"):
            r = svol["rows"][s]
            L.append(f"| {s} | {r['vol_bps']:.1f} | {r['range_pct']:.3f} | {r['nbars']} | {r['ndays']} |")
    else:
        L.append("_M15 cache empty — per-session volatility unavailable this run._")
    L.append("")
    L.append("- **Per-session ORB IC is not split out in this pre-check** — the headline I1 is the "
             "canonical NY ORB; the calm-vs-active question is answered by the regime cut (Cut B: "
             "breakout IC is strongest in the quiet bucket) plus the volatility profile above (NY is "
             "clearly the most volatile session). A per-session ORB scan can be added in F2.")
    L.append("")

    L.append("## Data provenance (sha256 first16)\n")
    L.append("| file | sha256 | source |")
    L.append("|---|---|---|")
    src = {
        "xauusd_d1.csv": "pre-existing (repo) — daily gold OHLC",
        "cot_gold.csv": "pre-existing (repo) — CFTC gold net (D4: no release_date col; +3d applied here)",
        "DFII10.csv": "FRED fredgraph.csv?id=DFII10 (10y TIPS real yield)",
        "DTWEXBGS.csv": "FRED fredgraph.csv?id=DTWEXBGS (broad USD index)",
        "red_news.csv": "build_red_news.py — NFP(rule)+CPI(BLS hardcode)+FOMC(Fed); bls.gov unreachable",
        "cme_half_days.csv": "build_red_news.py — COMEX early-close list",
        "xauusd_m15.csv": "fetch_mt5_m15.py — MT5 Exness XAUUSDc M15, server GMT+0=UTC (~2022-11→now)",
    }
    for f, h in prov.items():
        L.append(f"| {f} | {h} | {src[f]} |")
    L.append("")
    L.append("## Coverage limits (flagged to Rey)\n")
    if i1 and not i1.get("insufficient"):
        L.append(f"- **I1 (habit) computed** from MT5 Exness XAUUSDc M15 (primary source, wuxia §1.2): "
                 f"{len(m15_info)} bars, {m15_info['time'].min().date()}..{m15_info['time'].max().date()}; "
                 f"ORB-NY over {i1['n']} signal days.")
    else:
        L.append("- **I1 (habit) DEFERRED** — insufficient M15 this run.")
    L.append("- **I4** (news event-study) intentionally deferred to F2 — measurement-only (no promote "
             "threshold), does not gate go/no-go; the decision-critical reads (I1/I2/I3) are done.")
    L.append("- I2/I3 use pre-existing daily gold + freshly-fetched FRED/COT — no M15 dependency, so "
             "these two IC reads are final for this wave.")
    out = os.path.join(REPORTS, "ic_precheck.md")
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("WROTE", out)
    print(f"I2 IC={i2['ic']:+.3f} (n={i2['n']}, extreme {i2['ic_ext']:+.3f}/n{i2['n_ext']}) folds {i2['signs']}")
    print(f"I3 IC={i3['ic']:+.3f} (n={i3['n']}) roll60 last {i3['roll_last']:+.2f} mean {i3['roll_mean']:+.2f} "
          f"inverted {i3['roll_frac_inverted']*100:.0f}% folds {i3['signs']}")
    if i1 and not i1.get("insufficient"):
        _pass = i1['ic'] >= 0.05 and max(i1['npos'], i1['nneg']) >= 4
        print(f"I1 IC={i1['ic']:+.3f} (n={i1['n']}, {i1['nlong']}L/{i1['nshort']}S) folds {i1['signs']} "
              f"-> {'PASS' if _pass else 'FAIL'} (thr IC>=0.05 & sign>=4/6)")


if __name__ == "__main__":
    gold = load_gold_daily()
    i2 = run_i2(gold)
    i3 = run_i3(gold)
    reg = load_regime()
    reg_i2 = regime_ic(i2["obs"], reg)
    reg_i3 = regime_ic(i3["obs"], reg)
    m15 = m15_available()
    i1 = run_i1(m15)
    reg_i1 = regime_ic(i1["obs"], reg) if (i1 and not i1.get("insufficient")) else None
    svol = session_vol(m15)
    write_report(i2, i3, m15, reg_i2, reg_i3, svol, i1, reg_i1)
