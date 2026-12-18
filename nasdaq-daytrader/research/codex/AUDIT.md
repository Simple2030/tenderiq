# Independent NASDAQ audit · 18 December 2026

**No demonstrated incremental edge after costs.** The two QQQ allocation rules have material market exposure. After timing and fee repairs their annual arithmetic alphas are +1.52% and +1.00%, with HAC t of 0.53 and 0.58. Neither excludes zero. Keep all trading simulated. The word LIVE in this code is a paper allocation label.

## Reproduce

Run in a disposable copy of nasdaq-daytrader on Python 3.12. The original lab command rewrites paper/registry.json. Preserve the original ledger. Reference commit f0b28a1cfb17ca67ec936f55244786ee2e9cb42c. Run A first to populate local Yahoo caches. The rebuilt CSV hashes in the JSON are computed after gzip decompression. The tracked 5m snapshot is fixed at the audited commit. Historical daily/hourly inputs were absent from Git and Yahoo history rolls, so exact reproduction later requires matching caches. Compare dates and hashes before comparing scores.

```sh
python -m pip install requests pytest
ref=$(mktemp -d)
git -C .. archive f0b28a1 nasdaq-daytrader/daytrader | tar -xf - -C "$ref"
export OLD="$ref/nasdaq-daytrader"
# A. Original walk-forward statuses and re-fetched inputs, no registry write
PYTHONPATH="$OLD:." python -c 'import sys,os; sys.path.insert(0,os.environ["OLD"]); from daytrader.lab import run_lab; run_lab()'
# B. Legacy engine with instrumented, import-safe ad hoc scripts
PYTHONPATH="$OLD:." python research/codex/replay.py
# C. Revised engine, identical cutoff, same three window parameters
python -m research.codex.replay
python -m research.codex.grid
python -m research.codex.volume
python -m pytest -q
```

[Legacy](legacy.json) and [repaired](replay.json) store daily folds, all four hourly and seven 5m swing variants, detailed symbol results, stress tests and benchmark. Cost keys 0/1/2 and array positions mean gross/net/double. [Grid](grid.csv) contains 198 fixed configurations × three costs. Fixed configurations are diagnostics, not selected annual paths. Replay B and C use [pinned parameters](window_params.json) for the window independently of subsequent registry rewrites.

## Decisions on the claims

1. **Daily labels confirmed, skill not established** (A–C, daily). Jan 2 2014–Dec 17 2026. Refetch has 3,260 sessions vs 3,259 in the registry. Legacy TRENDHOLD net CAGR 11.62%, Sharpe .76, t 2.74, drawdown 22.2%, 2,692 rows. VOLTARGET 12.40%, .86, 3.10, 23.1%, 3,260 rows. These counts were position days including zero weights, not trades. QQQ price benchmark 16.96%, .83, 2.99, 35.6%, one round trip. Legacy betas .552/.612 and alpha t .83/1.03. Compare the revised table below.
2. **OVERNIGHT confirmed as a legacy classification** (A–C). 13,253 round trips, 7.52% net CAGR, t 2.30, stress Sharpe .02. The pre-close regime fix changes the chosen folds. Stress still erases most of the gain.
3. **Six named intraday families retired, confirmed** (A and C grid). GAPFADE, GAPGO, REVERSAL, FIRSTHOUR, ORBH and LASTHALF remain retired. DRIFT is a benchmark. Same-open gap trades are infeasible, so scores are diagnostics only and allocation is blocked. These tests do not cover all possible intraday rules.
4. **Window arithmetic confirmed, forward claim rejected** (B and C, daily.window). Oct 19–Dec 17 2026, 43 sessions. Prior 217 mixed position/trade records, total gross/net/double −6.632/−6.710/−6.788%, t −1.03/−1.04/−1.05. QQQ price move −5.975% (one holding, t −.31). Corrected timing with original parameters and weights gives −5.538/−5.630/−5.722%, t −.80/−.81/−.83, 175 records. The weights use verdicts known at the end. Only Dec 16–17 were logged. A portfolio chosen before the window is unverified.
5. **5m direction confirmed except the denominator** (B, five). Sep 24–Dec 17. Six of seven lose gross. Correlation .0218 pools within-day open-to-close bar pairs. 45,834 pairs, only 10,594 qualifying two-up sequences, 48.2% next positive. Symbols share shocks and runs overlap. Independent Bernoulli standard errors would overstate precision.
6. **Hourly noise exact result not established, single-stock count wrong** (B, hourly). The original [file](../adhoc/noise.json) shows eight of nine negative net, not six. Only AVGO positive at legacy cost. Gross was positive in all three QQQ calendar slices in that file, net negative in two. Rebuilt QQQ has 708 sessions and 427 trades vs 707/422. The old cache is unavailable to isolate the difference. The refetch also has eight negative stocks at legacy cost. At .25 bp the basket earns 2.071% total, 4,288 trades, t .22. Positive point estimates extend beyond QQQ. The simplified study is hourly with approximate VWAP and no volatility targeting. No replication of the original paper is claimed.

## Revised annual results and uncertainty

Annual geometric percentages with daily mean t in parentheses. The two allocation counts are rebalance orders. Overnight counts round trips. Drawdown is peak to trough on daily net marks. Zero cash rate and no dividends. Benchmark carries approximate opening and closing charges.

| Rule | Count | Gross | Net | Double | Net DD | Beta | Net alpha t |
|---|---:|---:|---:|---:|---:|---:|---:|
| TRENDHOLD | 58 | 11.06 (2.60) | 10.99 (2.59) | 10.91 (2.58) | 30.1 | .569 | .53 |
| VOLTARGET | 200 | 11.82 (2.94) | 11.76 (2.93) | 11.71 (2.92) | 27.9 | .625 | .58 |
| OVERNIGHT | 13,342 | 17.75 (4.94) | 8.66 (2.62) | .27 (.30) | 20.7 | .273 | 1.51 |
| QQQ | 1 | 16.96 (2.99) | 16.96 (2.99) | 16.95 (2.99) | 35.6 | 1 | — |

Daily OLS on QQQ with intercept, 252 times the intercept, Bartlett Newey-West five lags. Approximate unadjusted 95% alpha intervals are −4.1 to +7.1 and −2.4 to +4.4 percentage points annually. They omit parameter-selection risk. Mean t elsewhere follows the original population-SD formula and can be optimistic. A two-sided 5% Bonferroni normal screen for 243 identified trials gives |t| ≥3.712 (198 grid points, 11 swing, 20 symbol/timeframe noise, two baskets, ten family paths, two new paper rules). Sensitivity prices are stress scenarios. Undocumented earlier searches increase uncertainty. Never use the operational 2.5 cutoff as statistical proof. The historical allocation range was about 11–12% annualized with 28–30% declines. For planning allow zero or negative excess return and losses at least as deep as the 35.6% benchmark episode. No defensible future bound follows from one path.

## QQQ execution and futures · sources checked 18 December 2026

12 Feb 2024–17 Dec 2026. The same 427 round trips produced gross +22.506% (t 1.39). Total returns below in percent. Legacy fee per side is 3 bp plus $0.005 divided by price, distinct from flat 3.2. The four flat scenarios are all-in assumptions.

| Side bp | Net (t) | Double (t) | Net CAGR | Net DD |
|---|---:|---:|---:|---:|
| Legacy | −5.918 (−.32) | −27.763 (−2.02) | −2.15 | 13.3 |
| 3.20 | −6.794 (−.38) | −29.103 (−2.13) | −2.47 | 13.7 |
| 1.50 | 7.777 (.56) | −5.187 (−.27) | 2.70 | 8.9 |
| .75 | 14.906 (.98) | 7.777 (.56) | 5.07 | 7.1 |
| .25 | 19.919 (1.26) | 17.386 (1.12) | 6.68 | 6.0 |

- [IBKR US shares](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php) first tier $0.0035/share, $0.35 minimum, excluding pass-through costs. At the Dec 17 daily close $667.39, 149 shares cost $99,441.11 and $0.5215 commission per order (.052 bp). [SEC](https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2) effective April 4 2026 adds $20.60/million sold (.206 bp on sale). [Nasdaq](https://www.nasdaq.com/articles/options-spreads-explained) describes a historical two-cent average full spread. At this price crossing half that spread is .150 bp per side. The resulting .305 bp average already exceeds .25 before venue fees, activity fees and adverse movement. The historical quote is not a contemporary NBBO measurement. Legacy fixed fees keep the original $27.80/million stress assumption across history. No cheaper default was substituted.
- [IBKR futures](https://www.interactivebrokers.com/en/pricing/commissions-futures.php) and [electronic CME fees](https://cdcdyn.interactivebrokers.com/en/accounts/fees/CME.php) imply standard low-volume per contract per side MNQ $0.25 + $0.35 + $0.01 = $0.61 and NQ $0.85 + $1.38 + $0.01 = $2.24, subject to account and rate eligibility. [MNQ](https://www.cmegroup.com/markets/equities/nasdaq/micro-e-mini-nasdaq-100/specs) and [NQ](https://www.cmegroup.com/markets/equities/nasdaq/e-mini-nasdaq-100/specs) multiply the index by $2 and $20. Tick values $0.50/$5. Assuming a single tick spread, round trip including one spread costs $1.72/$9.48 before extra slippage. Each additional tick per fill adds $1/$10 round trip. A tick is not a quote. At an illustrative 25,000 index, two MNQ give $100k exposure and one NQ gives $500k. Recompute integer contracts at each price. NQ cannot fit unlevered above 5,000. Roll, basis and dividends prevent transferring QQQ performance.
- Actual half-hour slippage for all three is unknown. Log decision timestamp, bid, ask, depth, arrival and delayed executable VWAP, direction, quantity, fills and fees at each half hour. Measure signed shortfall from decision midpoint in bp, separate the spread, report median and 95th percentile by slot, volatility and instrument, include misses. Passive orders may save spread but have queue and adverse-selection risk. [Nasdaq MOC](https://nasdaqtrader.com/content/ProductsServices/Trading/Crosses/openclose_faqs.pdf) must arrive before 15:55 ET on normal days. Only predetermined closes qualify. [IBKR simulated fills](https://www.interactivebrokers.com/support/faq/content/limitations-paper-trading-account-35807733) cannot establish real execution. No live orders or subscriptions.

## Changes, residual risks and new evidence

- Prior-close signals now change exposure at the next open. Only previous holdings earn the gap. Charge both directions, carry drifted weights across folds and persist end weight. Costs use a fixed $100k fee proxy for daily rules. Fractional weights, sample-end marks and sleeve aggregation still approximate execution. Actual composite turnover and short borrow are unmodelled. Overnight uses the earlier regime. Forward applies the saved registry before weekly refresh and preserves the prior overnight selection. Legacy books without weights restart from cash. Existing historical ledger and registry were not rewritten.
- Daily timestamps now use New York DST. Validate all seven hourly slots. Fix double-cost quarter alignment when a training fold is skipped. Yahoo unadjusted-for-dividends OHLC and potentially split-restated prices/volume do not supply corporate-action vintages. Symbol selection is retrospective. Missing VIX defaults, stale closes across half-days, optimistic touched limits, stop gaps, within-bar ordering and old IMOM clock rounding remain risks. The event engine can flatten on a last seen mark after a halt. Do not treat replay fills as executable. Weekly registry dates cannot recover historical selections after a missing snapshot.
- New NOISE_QQQ shadow (C, shadow_noise) uses 14 valid hourly sessions, previous daily close, next-open fills, unlevered whole shares, fixed fees and precommitted daily close. Of 716 dates, 30 are unavailable or incomplete, including shortened days. Conditioning on complete sessions may bias results. For 418 round trips on 686 dates gross/net/double totals +26.265/+0.364/−20.238%, t 1.59/.10/−1.37. This changes both sample and execution, so differences cannot be attributed to cost alone.
- VOLUME9 (C, volume) has 13 trades on 32 evaluable days, Oct 28–Dec 17 2026. Gross/net/double totals −12.01/−12.52/−13.03%, t −1.68/−1.75/−1.81. Negative result retained. The exploratory first attempt requiring 20 consecutive complete openings yielded zero signals with data coverage. The test uses 20 prior valid openings instead. No return was available to optimize in that first attempt. Both books remain isolated. More fresh observations and timestamped quotes are the next priority.
