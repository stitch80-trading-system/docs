# How a pre-registered experiment stopped the strategy

On 2026-12-22 the EMA Wave strategy was reviewed and stopped. This document summarises what the system reported before the review, what the review found, and the experiment that settled the question.

Main sources for the numbers here (others are linked where they are used):

- [The go / no-go review](reports/2026-12-22-ema-wave-go-no-go-review.md)
- [The synthesis note](reports/2026-12-22-ema-wave-go-no-go-review.synthesis.md), which records how the review was produced
- [The experiment folder](https://github.com/stitch80-trading-system/backtest-analyzer/tree/develop/research/survivorship_free): `PROTOCOL.md`, `RESULTS.md`, `DEVIATIONS.md` and the scripts

## The strategy and the system

EMA Wave is a trend-following rule: an EMA(34) ribbon defines the trend, and entries are taken on pullbacks into it. A Kafka Streams engine generates the signals, and a Python simulator replays them into trades. Figures below are for the shipped configuration on daily bars, after fees and funding, unless stated otherwise. R is the entry-to-stop distance of a trade, so results in R are comparable across instruments.

## What the system reported, and why it looked good

The project's own gate, a test-window profit factor of at least 1.5, was not being passed. The shipped pooled daily result was a test profit factor of 1.305 against 1.763 in training. Two other sets of figures the project had produced still suggested that there was something to build on:

- A ten-name daily portfolio showed +388.5% and a profit factor of 1.53. This is a full-history figure (615 trades, no train and test split) on hand-picked names. It met the earlier, unsplit form of the 1.5 rule, not the gate defined on the test window. See [the Phase 6 regression report](reports/2026-09-06-phase6-regression.md) and [the Phase 6 handoff](plans/2026-09-07-phase6-outcome-handoff.md).
- The stored per-instrument winners, chosen from a sweep of 270 configurations, had a median profit factor of 3.41 in training.

The arithmetic was correct. Three separately written simulators reproduced the project's cells to rounding, and a re-implementation of the signal detector from price data alone reproduced 1,798 of 1,798 eligible signals. The review's summary was that the arithmetic was honest and that the problem was what had not been asked.

## What the review found in the strategy's favour

The review also set out the strongest argument against stopping. These figures come from the review, not from the system:

- Over the full crypto history the mean trade was +0.41R on 1,575 trades, with a 95% interval of +0.10 to +0.78.
- The strategy beat a time-shifted copy of its own signals (p = 0.03).
- All 15 neighbouring EMA settings tried were profitable in both the training and test windows.
- Taking every signal at small equal risk gave a Sharpe ratio of 1.12, with 0.19 correlation to buy-and-hold.

Its reading was that the effect is real but generic, and that the sample flatters it.

## What the independent review found

Three AI reviewers (Claude Opus, Gemini, Grok) each audited the code and re-simulated the strategy from raw bars with their own simulator. A fourth seat was dropped because its model was rejected by the command-line tool. All three reached STOP. The review puts the confidence in that decision at about 80% each; one seat had stated 85 to 90%, which the synthesis rejected as "higher than its evidence supports".

### One trade carried the out-of-sample result

The test window starts on 2025-03-28. Across 29 distinct coins and 478 trades the strategy earned +124R. A single ZECUSDT long, opened on 2025-08-29 at 40.12 and closed on 2025-11-22 at 517.69, earned 104R of that.

| Test window | Profit factor |
|---|---:|
| Without the ZEC trade | 1.07 |
| Without the best three trades | 0.98 to 0.99 |

The ten-name portfolio fell to a profit factor of 1.24 without one trade, and random sets of ten older coins reach 1.5 about half the time.

### Parameter selection did not carry over

- Across the 270 swept configurations, a better training profit factor went with a worse test profit factor (rank correlation -0.30 to -0.32).
- The top tenth by training profit factor had a median test profit factor of 0.7 to 0.8.
- The 27 per-instrument winners fell from a median profit factor of 3.41 to 0.98, and 14 of them lost money out of sample.

### The instruments were chosen with hindsight

The universe screen ran on 2026-09-02, partly on a minimum trend-efficiency ratio, and results were reported back to 2019. No delisted coins were included. Profits came mainly from longs, so this bias points upward.

### There was no benchmark

No simulator or sweep had computed a benchmark or a Sharpe ratio. The review added them. Since March 2020 the portfolio as designed had a Sharpe ratio of 0.7 to 0.8:

| Alternative | Sharpe, full period |
|---|---:|
| Equal-weight buy-and-hold of the same coins | 0.87 to 0.88 |
| 30-day momentum, long or short | 1.08 |
| `close > EMA(34)`, long only | 1.32 |
| Average of seven naive trend rules | 0.72 |

The standard error on these is about 0.4, so the reading is "indistinguishable", not "worse". Regressed on the naive-trend basket plus buy-and-hold, the strategy's extra return was not significant (t = 1.22) even in its most favourable form.

## The deciding experiment

The review left one way back: the frozen shipped rule, tested on a universe free of hindsight. The protocol and its three pass thresholds were written before any result existed, and it stated that any single failure makes STOP final, with no further sweep, filter or re-specification. On the file timestamps of 2026-12-22 the protocol predates the first results by about 25 minutes, but both enter git in one commit, so the repository history cannot prove the ordering.

**Data.** Binance USDT perpetuals in the public archive: 930 symbols, 162 of them delisted, with daily bars from 2020-01 to 2026-11. The protocol excludes `USDCUSDT` and the index products `BTCDOMUSDT`, `DEFIUSDT`, `FOOTBALLUSDT` and `BLUEBIRDUSDT`. Its rule that a symbol ends in `USDT` and contains no underscore also leaves out 18 earlier "SETTLED" contracts.

**Point-in-time admission.** A coin was eligible on a given day only if it then had 120 prior bars and at least 10,000,000 USDT of trailing 30-day mean daily volume. These are the project's own screen thresholds, applied at the time instead of in hindsight.

**Costs.** Fees of 5 bps per side, and the realised historical funding rate instead of a single snapshot.

**Parity gates.** Two checks had to pass before the primary run, so that a failure could not be blamed on a different implementation:

| Gate | Required | Result |
|---|---|---|
| Signal agreement with the engine on the original series | at least 99% of signal bars | 99.24% |
| Trade count on the original 29 coins | within 2% of 1,575 | 1,561 |
| Mean R on the original 29 coins | within 0.03 of +0.407 | +0.418 |
| T1 on the original 29 coins | within 0.2 of 1.22 | 1.22 |

## Result

| Threshold | Needed | Result |
|---|---:|---:|
| T1: t-statistic of extra return over naive trend plus hold | at least 2.0 | -0.49 |
| T2: lower 95% bound of profit factor (R) | above 1.0 | 0.897 |
| T3: profit factor (R) without the best 1% of trades | at least 1.0 | 0.927 |

All three failed. The run produced 10,005 trades on 637 coins, a mean of +0.082R per trade (95% interval -0.064 to +0.256) and a profit factor of 1.14. The Sharpe ratio was 0.42, against 0.55 for the average naive trend rule and 0.41 for equal-weight holding. Longs lost (-0.03R, profit factor 0.95) and shorts made +0.18R.

Decomposing the drop from the earlier +0.42R:

| Step | Mean R | T1 |
|---|---:|---:|
| Original 29 coins, no admission rule, flat funding (new pipeline) | +0.42 | 1.24 |
| Same 29, admitted point-in-time, realised funding | +0.27 | 0.61 |
| Every other coin, same rules (8,460 trades) | +0.05 | -0.88 |
| All coins (primary) | +0.08 | -0.49 |

On their own, under the primary rules, the original 29 coins clear T2 (1.053) and T3 (1.057) but not T1 (0.61).

About half of the drop came from honest costs and admission on the original coins. The other half came from the 29 coins having been the favourable ones.

## How the result was checked

- **Rerun.** The primary run was repeated and gave identical figures.
- **Code review.** A separate review found no look-ahead, funding-sign or R-calculation error.
- **Deviations on record.** Departures and interpretation choices are in `DEVIATIONS.md`. D1 to D7 were written before any result; D8 to D10 were added after results were seen, with no rule, threshold or number changed. The main one, D1, drops zero-volume placeholder bars that the archive keeps writing for dead contracts.
- **Sensitivity variants.** No variant passes. T1 is below 2.0 in every one, and every full-period variant also fails T2 and T3:

| Variant | Trades | T1 | T2 | T3 |
|---|---:|---:|---:|---:|
| Primary (for reference) | 10,005 | -0.49 | 0.897 | 0.927 |
| S1: no volume threshold | 15,675 | -0.44 | 0.904 | 0.886 |
| S2: top 50 by trailing volume | 3,443 | 0.08 | 0.959 | 0.930 |
| S3: flat 7.4% funding | 10,005 | -0.32 | 0.927 | 0.957 |
| S4: extra 5 bps slippage per side | 10,005 | -0.43 | 0.885 | 0.914 |
| S5a: survivors only | 8,321 | -0.34 | 0.907 | 0.938 |
| S5b: delisted only | 1,684 | -0.05 | 0.786 | 0.877 |
| S6: slice after 2026-09-06 | 440 | 0.91 | 1.007 | 1.056 |

S6 clears T2 and T3, on 440 trades from three entry months. `RESULTS.md` notes that this slice is small and that its T2 means little.

With zero fees and funding, T2 was 0.938 and T3 was 0.964, so no cost error could have rescued those two.

## Limits of the conclusion

The conclusion is "no demonstrated edge over a moving-average rule once the coins are not picked in hindsight" (T1 below 2.0 in every variant). It is not "proven to lose": the average trade is still slightly positive.

- The archive starts in 2020-01, so 2019 is missing.
- Eighteen earlier "SETTLED" contracts are not included.
- Unadjusted splits in SNDK and KORU distort the benchmarks for one day each.
- Binance's tokenised stock and commodity perpetuals are included; without tokenised stocks and commodities T1 is -0.55.
- A hole in the archive in early 2022 affects 48 symbols; bridging it gives T1 -0.48.
- The 85 days after 2026-09-06, unseen by earlier work, showed +0.19R on 440 trades and a Sharpe ratio of 1.19 against 1.61 for naive trend. That is too short to mean anything either way.

## Engineering lessons

1. **Run the cheapest decisive test first.** Comparing against buy-and-hold and a moving-average rule was never done, and should have come before the registry, the sweep and the UI. A 52-line Python file reproduced every eligible signal in seconds, while the 89 engine replays took about five hours.
2. **Match the size of the build to the evidence.** The system reached roughly 30 to 35k lines of non-test code, 23k of tests and 13.5k of documentation across 11 repositories, and no signal was ever forwarded.
3. **Check what a gate can detect before relying on it.** With this many test trades, a strategy whose true profit factor is exactly 1.5 passes a 1.5 gate only 45% of the time, and one with no edge passes 9% of the time.
4. **Remove the best trades and see what is left.** A pooled profit factor hid that one trade out of 478 carried most of the test result.
5. **Define the universe as it was known at the time.** Include delisted instruments and apply screens on trailing data only.
6. **Freeze thresholds and parity gates before running.** The thresholds could not move after the result, and the parity gates showed that the new pipeline measured the same strategy.
7. **Invest in the part that can falsify a rule.** The simulator, cost model, data guards and execution specification were what stopped a live launch.
