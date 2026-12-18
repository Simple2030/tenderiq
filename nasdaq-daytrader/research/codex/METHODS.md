# Research controls · qqq-intraday-v1

## Repositories studied, 2026-12-18

Independent Python implementation using existing project dependencies. No third-party source, assets, brokerage adapters or weights were copied. These are design references, not performance endorsements.

| Reference | Applied concept | Deliberate constraint |
|---|---|---|
| [River progressive validation](https://github.com/online-ml/river/blob/main/river/evaluate/progressive_validation.py) | Score a frozen prediction before updating | Daily delayed feedback, audit trail per trial |
| [Microsoft Qlib online strategy](https://github.com/microsoft/qlib/blob/main/qlib/workflow/online/strategy.py) | Separate model state and selection schedule | Fixed version, reviews every 63 sessions |
| [LEAN portfolio drawdown](https://github.com/QuantConnect/Lean/blob/master/Algorithm.Framework/Risk/MaximumDrawdownPercentPortfolio.cs) | Independent high-water veto | A drawdown stop never automatically resets |
| [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib/blob/master/riskfolio/src/Portfolio.py) | Tail-sensitive budgets | Mean of three largest absolute close moves in 60 observations, a two-sided stress proxy |
| [TradingAgents](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/agents/managers/portfolio_manager.py) | Explicit decision roles | Structured deterministic vetoes, no free-form trade instructions |
| [FinRL](https://github.com/AI4Finance-Foundation/FinRL/blob/master/docs/source/finrl_meta/overview.rst) | Separate offline experiments and paper execution | Historical replay has no access to the production ledger |

## Estimation and inference

The label is QQQ close above open. Each of eight feature vectors has three predeclared learners. Logistic SGD uses the rolling base log odds as an offset. The challenger adds interactions with trailing 20-session return scaled by 5%. Features and coefficients are bounded, gradients shrink with sample size, and old weights decay. A second challenger pools binary outcomes by the first feature's signed bucket and the sign of the second, with a ten-observation empirical prior and discounted counts. No automatic search over the acceptance parameters. All 24 paths, including failed, inactive and reset paths, stay in ledger.learning. Event inputs are collected prospectively. VOLUME9 uses the previous opening under the archive's assumed bar availability. Publication delays, revised prices and feed outages remain risks.

[Squared probability error](https://scikit-learn.org/stable/modules/calibration) is scored only when the domain issued a forecast. The baseline is (up + 5)/(n + 10) over up to 63 prior sessions. A reset clears parameters, recent error window and voting rights while retaining the entire trial history. Total sample counts include pre-reset observations because the reset rule is part of the strategy.

Each shadow trial uses an unlevered quarter of a fixed $100k reference, integer shares, round trips at opening and closing auction proxies, fixed-plan fees and auction friction from CostConfig. Direction and dollar budget precede the open. Quantity is a notional-order approximation. Reported scenario curves compound daily returns on identical positions. Short borrow, taxes, dividends, liquidity and actual execution are unobserved. The committee sizes on its own evolving net equity. It cannot route orders, affect the old reference portfolio, change leverage or alter its own code. Research risk limits apply only to the new managed account.

The existing verdict receives net, doubled-cost and median within-domain Sharpe. Alpha is the daily OLS intercept on same-window QQQ open-to-close returns with zero cash rate. [Bartlett HAC](https://www.statsmodels.org/0.9.0/generated/statsmodels.stats.sandwich_covariance.cov_hac.html) standard error uses five lags. Degenerate regressions abstain. The two-sided normal approximation is multiplied by 275 (250 prior plus 24 models and one combined rule) and by k(k+1) at look k. The reciprocal spending factors sum to one. This is an approximate screen and cannot account for unknown historical experimentation. No promotion claim follows from offline results. Models need positive cumulative and recent forecast improvement, positive last-block net growth and positive compounded doubled-cost growth. The committee requires at least two distinct economic groups with absolute cosine similarity of their daily signed exposures below .85 over the latest 252 sessions. This controls duplication without proving independence.

## Reproduction

From nasdaq-daytrader use Python 3.12 and run `python -m pytest -q`. For the isolated diagnostic prepare an ignored data/diagnostic directory with QQQ.csv.gz from the project's Yahoo daily cache, [rates.sample](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10) and [vxn.sample](https://cdn.cboe.com/api/global/us_indices/daily_prices/VXN_History.csv). Run `python -m research.codex.learning_replay data/diagnostic`. The output includes hashes and all model scores. Refreshes may differ. Historical release times are constructed as 19:00 ET one trading day after each observation for the following open. Only RATES and VXN are available in the offline diagnostic. Never load those estimates into paper state.

Production runs through the unchanged weekday workflow. Inspect paper/committee.md, paper/desk.md and the learning section of paper/ledger.json. After a halt investigate data and assumptions before any new, separately versioned experiment. No silent state migration. Accuracy, profitability and institutional expertise are unverified.
