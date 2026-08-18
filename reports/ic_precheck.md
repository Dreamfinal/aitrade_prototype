# IC pre-check — AITrade Fable F2 wave-1 (§11.3)

_generated 2026-07-16 · signal-strength only, NO costs/PnL/verdict (worker reports numbers; Rex interprets)._

## Results

| # | family | horizon | IC (full) | n | fold signs (6) | threshold | extra |
|---|---|---|---|---|---|---|---|
| I1 | 1 habit / breakout | to session close | **+0.054** | 434 | [1, -1, -1, 1, 1, 1] (4+/2-) | ≥0.05 & 4/6 | 279L/155S, 2022-11-23..2026-07-13 |
| I2 | 3 COT sentiment | fwd 1wk | **-0.133** | 348 | [-1, 1, -1, 1, -1, -1] (2+/4-) | \|IC\|≥0.10 | extreme-zone IC -0.170 (n=72) |
| I3 | 5 real-yield | fwd 1wk | **-0.007** | 368 | [1, 1, -1, -1, 1, 1] (4+/2-) | \|IC\|≥0.10 | roll60 corr last -0.32, mean -0.37, inverted 81% |
| I4 | 4 news event-study | CAR +1h/+4h | **DEFERRED** | – | – | none (measure) | needs M15 |

## Method

- **IC** = Spearman rank-corr(signal, forward return), single-asset time-series proxy (not cross-sectional). Horizon fixed in advance per family (§7.3).
- **I2 COT** (2019-10-25..2026-07-10): signal = net-position percentile over rolling 156wk (min 52), evaluated at RELEASE date = report Tuesday **+3d** (Fri 15:30 ET) to avoid the CFTC lookahead trap; forward = 5-trading-day gold return from first gold day ≥ release; weekly cadence ⇒ ~non-overlapping. Extreme zone = pctile ≥90 or ≤10.
- **I3 real-yield** (2003-01-10..2026-07-17): signal = weekly Δ(DFII10) on a W-FRI grid (non-overlapping); forward = 5-bd gold return from that Friday. Rolling-60bd corr(daily gold ret, daily ΔDFII10) is the regime gauge (wuxia §5.4: inverted < −0.2).
- **folds**: sample split into 6 chronological folds; sign of IC per fold = consistency check.
- **sign note**: contrarian priors expect I2 IC < 0 (crowded long → weaker forward) and I3 IC < 0 (real-yield up → gold down). Magnitude vs threshold is what matters here.
- **I1 ORB-NY** (§1.1 ท่า A): per NY day, bias = sign(D1 close − EMA20) from the prior D1 bar; skip NFP/CPI/FOMC days; opening range = the 09:30–09:45 ET bar; enter on the first M15 CLOSE beyond a range edge, only if it matches bias (first breakout against bias = no trade); signal = ±1; forward return = entry close → 16:45 ET session-close close. Close-based ⇒ no intrabar guess; NY session via America/New_York (DST-correct). Momentum prior expects IC > 0.

## Addendum — IC × {session, regime} (strategy-fit map)

_Extra analysis on the SAME data (no new sources, no engine change). Field observation to quantify: calm Asian morning trades easily; violent London/NY afternoon causes losses. Numbers + method only — Rex maps strategy→regime (Rex-in-the-loop)._

### Cut B — IC by volatility regime (daily-data families)

| family | quiet bucket | neutral | volatile bucket | full-sample |
|---|---|---|---|---|
| I1 habit / breakout | +0.138 (n=119) | -0.035 (n=170) | +0.088 (n=145) | +0.054 (n=434) |
| I2 COT sentiment | -0.072 (n=97) | -0.196 (n=123) | -0.108 (n=128) | -0.133 (n=348) |
| I3 real-yield | +0.015 (n=98) | -0.061 (n=125) | +0.037 (n=136) | -0.007 (n=368) |

- **Regime rule (pre-declared, no tuning):** normalised ATR% = ATR14/close (de-trends the 2019→2026 gold price rise); regime = percentile rank of ATR% within its **trailing 252-bd window (min 60)** → bottom tercile (≤1/3)=quiet, top tercile (≥2/3)=volatile, else neutral. Each weekly obs is bucketed by the regime as-of its signal date (last daily bar ≤ signal date — no lookahead). Buckets exclude obs before the regime window warms up.
- **I1 (breakout) regime read is LIVE** (full M15) — compare the quiet vs volatile cells to see which regime the breakout direction actually predicts (strategy-fit map).

### Cut A — volatility by session (server GMT+0 = UTC)

_Full MT5 M15 (2022-11-22..2026-07-16, 1135 trading days). Sessions: Asian 22:00–07:00, London 07:00–12:00, NY+overlap 12:00–21:00 (21:00–22:00 rollover hour excluded)._

| session (GMT+0) | realized vol (bps, σ of 15m log-ret) | mean 15m range (% price) | bars | days |
|---|---|---|---|---|
| Asian | 11.6 | 0.131 | 32355 | 1135 |
| London | 11.0 | 0.139 | 18711 | 940 |
| NY | 14.1 | 0.177 | 33270 | 940 |

- **Per-session ORB IC is not split out in this pre-check** — the headline I1 is the canonical NY ORB; the calm-vs-active question is answered by the regime cut (Cut B: breakout IC is strongest in the quiet bucket) plus the volatility profile above (NY is clearly the most volatile session). A per-session ORB scan can be added in F2.

## Data provenance (sha256 first16)

| file | sha256 | source |
|---|---|---|
| xauusd_d1.csv | e462972b6eed4d2c | pre-existing (repo) — daily gold OHLC |
| cot_gold.csv | 75e3e3f8cb563876 | pre-existing (repo) — CFTC gold net (D4: no release_date col; +3d applied here) |
| DFII10.csv | a18cf85fc6060f05 | FRED fredgraph.csv?id=DFII10 (10y TIPS real yield) |
| DTWEXBGS.csv | dd367a17530f491f | FRED fredgraph.csv?id=DTWEXBGS (broad USD index) |
| red_news.csv | 19f17756a48b68ab | build_red_news.py — NFP(rule)+CPI(BLS hardcode)+FOMC(Fed); bls.gov unreachable |
| cme_half_days.csv | 0eff3d8b346bd233 | build_red_news.py — COMEX early-close list |
| xauusd_m15.csv | 24f932a74f3bcbc1 | fetch_mt5_m15.py — MT5 Exness XAUUSDc M15, server GMT+0=UTC (~2022-11→now) |

## Coverage limits (flagged to Rey)

- **I1 (habit) computed** from MT5 Exness XAUUSDc M15 (primary source, wuxia §1.2): 85000 bars, 2022-11-22..2026-07-16; ORB-NY over 434 signal days.
- **I4** (news event-study) intentionally deferred to F2 — measurement-only (no promote threshold), does not gate go/no-go; the decision-critical reads (I1/I2/I3) are done.
- I2/I3 use pre-existing daily gold + freshly-fetched FRED/COT — no M15 dependency, so these two IC reads are final for this wave.
