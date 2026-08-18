# F2 stage-0 — caveat check (Sara/Sol objections vs the IC pre-check)

_generated 2026-07-16 · numbers only, no verdict (Rex interprets — D-01). Companion to `ic_precheck.md`._

## C1 — long/short imbalance: is the ORB IC just gold's drift?

Signal days n=434 (279L / 155S). Unconditional mean forward return on those days: **-0.008%**

### Per-side economics (sig_ret = what the trade earns: +fwd if long, −fwd if short)

| side | n | mean sig_ret | t-stat | hit rate | mean session drift | mean excess vs drift |
|---|---|---|---|---|---|---|
| long | 279 | +0.012% | +0.39 | 51.3% | +0.222% | -0.210% |
| short | 155 | +0.044% | +1.02 | 49.0% | -0.267% | -0.224% |

- **long−short spread of mean forward return:** +0.056%

### Does the drift manufacture the IC? (the actual C1 question)

| version | IC |
|---|---|
| raw (as reported in pre-check) | **+0.047** |
| forward return demeaned by the sample mean | **+0.047** |

> **These are identical, and that is the answer, not a bug.** Spearman IC is rank-based, so subtracting a constant leaves every rank untouched. A drift that lifts *every* day equally therefore **cannot** manufacture IC — the statistic already nets it out. C1 as posed ('gold went up, so the +1/−1 signal earns IC for free') does not hold mathematically. The real exposure is different and is measured below: the D1 bias filter picks days that *differ* in drift (long-bias days average +0.222%, short-bias days -0.267%), so the question becomes whether the ORB breakout adds anything on top of that filter.

- demeaned fold signs: [1, -1, -1, 1, 1, 1] (4+/2−) — promote rule was IC ≥0.05 **and** same sign ≥4/6 folds

### Head-to-head — does the ORB entry earn its keep?

**(a) Tradeable comparison — each rule over its own universe, decidable before the open**

| rule | days traded | mean return/day | t-stat | hit rate |
|---|---|---|---|---|
| **ORB** — wait for a breakout that agrees with the bias | 434 | +0.024% | +0.92 | 50.5% |
| **bias-only** — enter at the 09:30 ET close in the D1-bias direction, every eligible day | 822 | **+0.007%** | **+0.32** | 52.6% |

_bias-only universe: 2022-11-22..2026-07-14, 524L/298S, same news filter as ORB, bias known pre-open. Both exit 16:45 ET. **Neither has a stop-loss** — this compares entry rules, not risk management; the ORB's range-edge stop is a feature this test cannot see and F2's disciplined mode must._

| bias-only, per side | n | mean/day | t-stat | hit |
|---|---|---|---|---|
| long | 524 | +0.010% | +0.37 | 52.7% |
| short | 298 | +0.002% | +0.05 | 52.3% |

| bias-only, per regime | n | mean/day | t-stat |
|---|---|---|---|
| quiet | 227 | +0.040% | +1.56 |
| neutral | 297 | +0.049% | +1.55 |
| volatile | 298 | -0.060% | -1.22 |

**(b) Paired diagnostic — same days, same directions (NOT tradeable, read the warning)**

| | mean return/day | t-stat |
|---|---|---|
| ORB, on its 434 signal days | +0.024% | +0.92 |
| entering 09:30 on those same days instead | +0.238% | +8.81 |
| **difference (ORB − early entry)** | **-0.215%** | **-26.39** |

> ⚠️ **This block is a diagnostic, not a strategy comparison.** ORB's signal days are days on which a breakout happened *and* agreed with the bias — i.e. days the market did trend our way. Entering at 09:30 on that subset uses knowledge of how the day resolved, so its t=+8.81 is inflated by selection and must never be quoted as an achievable return. The tradeable number is in block (a). What (b) legitimately shows is *where ORB's return goes*: waiting for confirmation costs 0.215% of the day's move on the very days the breakout works, because the entry is late by construction.

### Per-regime — including the cell D-06 rests on

Both columns below are **tradeable** rules over their own universes. (The paired early-entry diagnostic is deliberately not repeated per regime — it would invite exactly the misreading block (b) warns about.)

| regime | ORB n (L/S) | ORB IC | ORB mean/day | ORB t | bias-only n | bias-only mean/day | bias-only t |
|---|---|---|---|---|---|---|---|
| quiet ⭐ | 119 (80/39) | +0.138 | +0.059% | +1.92 | 227 | +0.040% | +1.56 |
| neutral | 171 (110/61) | -0.045 | -0.010% | -0.25 | 297 | +0.049% | +1.55 |
| volatile | 144 (89/55) | +0.084 | +0.034% | +0.59 | 298 | -0.060% | -1.22 |

| quiet, per side | n | mean sig_ret | t-stat | hit |
|---|---|---|---|---|
| long | 80 | +0.046% | +1.21 | 51.2% |
| short | 39 | +0.086% | +1.61 | 56.4% |

> **Multiple-testing warning on the quiet cell:** quiet was chosen as the best of three regimes *after* seeing all three. Its t=+1.92 is a selected maximum, not an independent test. A crude Bonferroni across 3 regimes needs |t| ≳ 2.4 to claim the usual 5% significance; the honest read is that this cell is a **hypothesis worth testing out-of-sample**, not a confirmed edge. It must be entered in `trials_log.jsonl` so DSR prices in the search (task-2 rule 3).

> **Method note (why there is no 'IC of the long leg'):** within one side the signal is constant, so Spearman is undefined (zero variance). Per-side edge is therefore measured as mean signal return, its t-stat, and hit rate; the cross-side statistic is the long−short spread; and the entry's own contribution is the paired head-to-head above.

## C2 — strategy D's box window (00:00–05:59 UTC) measured directly

| window (UTC) | realized vol (bps, σ 15m log-ret) | mean 15m range (% price) | bars |
|---|---|---|---|
| D box 00:00-05:59Z | 11.3 | 0.133 | 22479 |
| Asian 22:00-07:00Z (pre-check) | 11.6 | 0.131 | 32355 |
| London 07:00-12:00Z | 11.0 | 0.139 | 18711 |
| NY 12:00-21:00Z | 14.1 | 0.177 | 33270 |

### Box width (high−low of 00:00–05:59Z), 941 days

- median **$13.48** · p10 $5.07 · p90 $52.80
- **fails 'too narrow' (< $3): 0.3% of days** · fails 'too wide' (> $15): 45.2% · **passes both filters: 54.5%**

| year | days | median width | pass-filter frac |
|---|---|---|---|
| 2022 | 28 | $7.30 | 96.4% |
| 2023 | 257 | $7.16 | 94.6% |
| 2024 | 259 | $11.61 | 71.8% |
| 2025 | 258 | $25.08 | 21.7% |
| 2026 | 139 | $50.97 | 0.7% |

> Strategy D's filters (task-2 §D) are `range ≥ max($3, 10×spread)` and `range ≤ $15`, both pre-declared in dollars before anyone measured the box. The by-year column is the finding: the box has widened from a $7 median to a $51 median, so a fixed $15 cap that admitted ~95% of days in 2023 admits **0.7% of 2026**. Strategy D would barely place a trade in the regime we are about to trade in. Gold roughly doubled over this span while the box grew ~7×, so this is not price-scaling alone — realized volatility rose too. Any fix must be relative (% of price, or ATR-normalised like the regime rule already is), and changing a pre-declared filter after seeing the data is itself a trial that belongs in `trials_log.jsonl`. The pre-check's Asian 22:00–07:00 number is a different window and cannot speak for this box — that was the objection, and it is upheld, though the vol difference between the two windows turns out to be small (11.3 vs 11.6 bps).

## C3 — COT forward-window overlap → effective n

- observations: **n=348** · windows that overlap a previous one: **0** (0.0%)
- gap between consecutive windows (trading days, 0 = exactly contiguous): median 1 · min 0 · max 2
- lag-1 autocorrelation of the forward-return series: **-0.003**
- **effective n = 348** (no deflation applied — windows do not overlap by construction)
- for reference, I2 IC = -0.133; extreme-zone IC = -0.170 (n=72)

> The pre-check releases COT weekly (report Tuesday + 3d) and looks forward 5 trading days ≈ one week, so windows are expected to be **contiguous, not overlapping**. The numbers above test that expectation instead of asserting it. Note the extreme-zone sub-sample (n=72) is small regardless of overlap — that is a separate sample-size limitation for audit-card field 6.

