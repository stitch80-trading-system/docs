# EMA Wave: go / no-go review

Date: 2026-12-22. Data: run 5 and the enriched klines (bars end 2026-09-06).
Method: three independent reviewers (Claude Opus, Gemini, Grok) each audited the code and
re-simulated the strategy from the raw bars with their own simulator; this document is the
synthesis. How it was put together, and what was left out, is in
`2026-12-22-ema-wave-go-no-go-review.synthesis.md`. Scripts behind every number are in
`~/.arena/TradingSystem-strategy-verdict/` (`candidate-1`, `-3`, `-4`). That is a local review directory which is not published; the deciding experiment (section 5) is published in `backtest-analyzer/research/survivorship_free/`: its primary run and sensitivities can be reproduced from there; its parity gates compare against unpublished reviewer exports, so only their recorded output (`out/`) is available.

This is a research review for the system's owner, not investment advice.

## 1. Verdict: STOP

> **Update, same day:** the one experiment that could have reversed this verdict (section 5)
> was run under a protocol frozen in advance. It failed all three thresholds. **STOP is final.**

**Stop developing EMA Wave and do not put money on it.** All three reviewers reached STOP
independently, each at about 80% confidence. That confidence is in the decision, not in "there
is no edge": the full-sample result is statistically positive. The case for stopping is that
what the strategy has is ordinary crypto trend exposure with a fat right tail, which a one-line
rule delivers about as well, measured on a sample chosen in hindsight.

**The three reasons**

1. **It does not beat trivial alternatives.** Since March 2020 the portfolio as designed
   (10 positions, 2 per cluster, 1% risk) has a Sharpe of 0.7–0.8. Equal-weight buy-and-hold of
   the same coins has 0.87–0.88. "Long if price is above its level 30 days ago, else short" has
   1.08; long-only `close > EMA(34)` has 1.32; a basket of seven naive trend rules has 0.72.
   The standard error on these is about 0.4, so the honest reading is "indistinguishable", not
   "worse". Regressed on the naive-trend basket plus buy-and-hold, the strategy's extra return
   is not significant (t = 1.22) even in its most favourable form (every signal taken). The
   project never ran a benchmark.
2. **The out-of-sample profit is one trade.** In the test window (2025-03-28 onward, 29
   distinct coins, 478 trades) the strategy earned +124R. One ZECUSDT long (2025-08-29 at
   40.12 to 2025-11-22 at 517.69) earned 104R of it. Without it the test profit factor is
   1.07; without the best three trades it is 0.98–0.99. The mean test trade is +0.26R with a
   95% interval of −0.21 to +0.90. A further third of the test profit sits in 14 positions
   still open on the last bar.
3. **Neither tuning nor other markets help.** Across the 270 swept configurations, a better
   training PF went with a *worse* test PF (rank correlation −0.30 to −0.32); the top tenth
   by training PF has a median test PF of 0.7–0.8. The 27 per-instrument winners fell from a
   median PF of 3.41 to 0.98, and 14 of them lose money out of sample. On 33 stock, index, FX
   and commodity series over 2015–2026 the strategy adds nothing over holding them (t = 0.19),
   and its shorts lose heavily (PF 0.63–0.66). At 4h, fees exceed net profit (PF 1.05–1.08).

**The strongest argument against stopping.** Over the full crypto history the edge is visible:
+0.41R per trade, 95% interval +0.10 to +0.78, on 1,575 trades. It beats a time-shifted copy
of its own signals (p = 0.03). All 15 neighbouring EMA settings tried were profitable in both
windows, so it is not a knife-edge fit. Taking every signal at small equal risk gives Sharpe
1.12 with only 0.19 correlation to buy-and-hold. Trend following always depends on a few
outliers, so "remove the best trade" is a harsh test. This is not a broken strategy. It is a
real but generic effect, and the sample flatters it (section 3).

**A correction to the project's own reasoning.** "It failed the PF ≥ 1.5 gate" is a weak
reason to stop. With this many test trades a strategy whose true PF is exactly 1.5 clears
that gate only 45% of the time, and one with no edge clears it 9% of the time. The verdict
rests on benchmarks, concentration and failure to generalise, not on the gate.

## 2. What the evidence says

All figures: shipped configuration (V1-SL, ATR_OFFSET, no filter, triggers E,M,R), 1d, after
fees and funding. The three independent simulators reproduce the project's cells to rounding
(test PF 1.305 on 540 trades over 33 series; train 1.763), and a re-implementation of the
detector from OHLC alone reproduces 1,798 of 1,798 eligible signals. **The project's arithmetic
is honest. The problem is what was not asked.**

### Trade level (29 distinct coins, R = entry-to-stop distance, month-block bootstrap)

| Window | Trades | Mean R | 95% interval | PF (R) |
|---|---:|---:|---|---:|
| Full | 1,575 | +0.41 | +0.10 to +0.78 | 1.67 |
| Train (before 2025-03-28) | 1,097 | +0.47 | +0.10 to +0.96 | 1.79 |
| Test | 478 | +0.26 | −0.21 to +0.90 | 1.41 |
| Test, long | 202 | +0.44 | −0.39 to +1.81 | 1.69 |
| Test, short | 276 | +0.13 | −0.41 to +0.84 | 1.21 |

- **The edge has thinned.** Mean R by entry year: 2020 +2.07, 2021 +0.82, 2022 −0.07,
  2023 +0.46, 2024 +0.11, 2025 +0.60 (the ZEC trade), 2026 −0.09.
- **It needs a rising market.** Longs made the money in training (+0.90R against +0.09R for
  shorts). In the test window, trades taken when Bitcoin's prior 60 days were up have PF 1.84;
  when down, 0.72 (one reviewer; not re-run).
- **Concentration.** 28 of 1,575 trades account for all the profit; in the test window, 3.
  Win rate is 35% and the median trade is a full stop (−0.99R).
- **Costs are not the problem at 1d.** 20 bps of extra slippage per side moves test PF from
  1.41 to 1.33. They are the whole problem at 4h.

### Against benchmarks (same coins, dates, fees, funding; marked to market daily)

| | Sharpe, full | Test |
|---|---:|---:|
| EMA Wave, capped portfolio | 0.7–0.8 | 0.3–0.5 |
| EMA Wave, every signal, equal risk | 1.12 | 0.95 |
| Same, without the ZEC trade | – | 0.29 |
| Equal weight, rebalanced daily ("buy-and-hold") | 0.87–0.88 | −0.1 to 0.0 |
| 30-day momentum, long/short | 1.08 | 0.02 |
| `close > EMA(34)`, long only | 1.32 | 0.09 |
| Average of 7 naive trend rules | 0.72 | 0.08 |

The EMA Wave rows span two runs (33 series including duplicates, and 29 distinct coins); the
29-coin figures are the lower ends. A truly passive hold of the 29 coins through the test
window lost 45% at the median and 36% on average without ZEC (the ZEC coin itself rose 28×).

Standard error is about 0.39 on the full period and 0.83 on the test window: the test window
cannot rank anything. EMA Wave did better than the naive rules in the test window, and that
lead is mostly the ZEC trade. The capped portfolio grew about 24% a year with a 36% drawdown
marked to market (the project reports 31%, counting closed trades only).

### Is it the entry signal?

Keeping the strategy's dates and stops but choosing **direction by coin flip** still earns
+0.30R per trade against the real +0.41R (p ≈ 0.07–0.12 on the full sample, 0.24–0.35 in the
test window). About three quarters of the result is the payoff shape — a tight stop and an
open-ended winner on very volatile assets — whatever the direction.

What is left splits in two. *Waiting for a pullback into the ribbon* beats entering at random
dates in the same trend state (p = 0.03 full sample). The *specific triggers* (reversal
candles, ribbon midpoint, EMA21 confluence) add nothing on top of that: random entries on
in-ribbon, trend-aligned bars give a median test PF of 1.52 against the shipped 1.30, and out
of sample the hammer and midpoint triggers lose money (PF 0.58 and 0.53 on 18 and 17 trades).
That last comparison comes from one reviewer and was re-checked by the cross-judge, not by a
second simulator.

### Portfolio, corrected for duplicates

Four coins are listed on two venues (BTC, ETH, SOL, ARB), and the cluster cap lets both
copies trade. On 29 distinct coins the portfolio's test PF falls from a median of 1.084 to
**1.033 (p25 0.991)** before any slippage is added. The December `RECENT_SWING` result
(4 of 40 orderings clearing the gate without ZEC) drops to 0 of 40.

## 3. Can the measurement be trusted?

**Mechanics: yes. Sample: no.** No look-ahead in signals or swing stops; fills, gap handling
and same-bar ordering are conservative (`execution.py:29-66`).

| Defect | Where | Moves the verdict? |
|---|---|---|
| **Universe chosen after the test window, partly for trending.** The screen ran on 2026-09-02 with a minimum *trend-efficiency ratio*, and results are reported back to 2019. | `devops/scripts/registry_seed.py:31-39` | **Yes** — measured in section 5: outside the 29 chosen coins the rule earns +0.05R a trade |
| **No delisted coins.** None of the series ends early; LUNA, FTT and the like are absent. Longs made the profit, so the bias is upward. | same | **Yes** — measured in section 5: +0.02R a trade on delisted coins |
| **No benchmark or Sharpe anywhere** in docs, simulators or sweeps. | – | **Yes** |
| **The holdout is used up.** The test window was read in Phase 6, Phase 7 and both December follow-ups; the 0.20 concentration limit was set with test results in view. | `docs/plans/2026-12-18-phase7-followups-outcome.md` §1 | Weakens the test evidence |
| **Duplicate listings counted as independent.** Hyperliquid BTC/ETH/SOL daily bars start in 2020, before the venue existed, and match Binance closes to a median 0.00%. The guard counts series, not coins. | `selection.py:132-141`; klines | Lowers portfolio PF to ~1.03 |
| **End-of-sample marks.** 14 positions open on 2026-09-06 hold about a third of test profit; closed test trades without ZEC have PF 0.91–0.94. (Read that as a lower bound: dropping open trades biases the other way, because a trend follower's open trades are mostly winners at any date.) | `EXECUTION_MODEL.md` §1 rule 4 | Widens the uncertainty |
| **Stored L0 test PF 1.404 is a screened subset** (27 series with ≥ 20 training trades). The book that ships is all 33: 1.305, and 1.067 without ZEC. | `instrument_best_config`, L0 row | Corrects a headline number |
| **Position caps discard 56% of signals** and leave the ZEC trade to admission order: 9.5% of orderings held it; 89% of those cleared the gate and none of the others did. | `portfolio.py:624-627` | Explains the gate result |
| **Funding is one 2026 snapshot** applied to all history, and slippage is not modelled. Bull-market funding was far higher and would hurt longs. | `EXECUTION_MODEL.md:119-124` | Measured in section 5: realised funding costs longs 0.05R a trade against 0.03R under the snapshot |
| **Drawdown counts closed trades only.** | `analyze.py:786-799` | Understates risk by ~5 points |
| **The sweep bypasses the project's data guards**, trading across 2,000-bar gaps and through CL's negative prices. HL BTC 4h shows −72.6%; on the unbroken segment −16.1%. | `sweep.py:65` against `EXECUTION_MODEL.md` §4 | No — none capital-eligible |
| **"Carryover does not affect profit factor"** is false for PF pooled across series: a series that compounded in training carries more dollar weight in the pooled test PF. | `windows.py:66`, `selection.py:238-241` | No (1.305 → 1.344 fresh-equity) |
| **`RECENT_SWING` is the most extreme of the last 10 pivots**, not the nearest: median stop distance 37.7% against 10.5% for ATR. Its higher PF is small positions, not a better stop. | `EmaWaveStopLossCalculator.kt:50-66` | Explains away the swing-stop result |
| **The engine cannot run the strategy that was tested.** It emits entries only; a new signal overwrites the open position with no exit; two documented exits are parsed and never used; the volume trigger checks only `volume > SMA(20)`. | `IndicatorProcessor.kt:480-489`; `AppConfig.kt:447-450`; `docs/ema-wave-strategy.md:123-129` | No for the edge; blocks live use |

Every unmeasured bias on the 1d crypto result (hindsight universe, no delistings, flat
funding, no slippage, duplicates) points the same way: up.

## 4. Is the system useful as built?

**The engineering is good and far out of proportion to the evidence.** Roughly 30–35k lines
of non-test code, 23k of tests and 13.5k of documentation across 11 repos, a three-broker
Kafka cluster, a registry control plane and a research UI — and no signal has ever been
forwarded. The strategy's own Kotlin is about 750 lines; a 52-line Python file reproduces
every eligible signal in seconds, while the 89 engine replays took about five hours. The
cheapest test — does it beat buy-and-hold and a moving-average rule — was never run, and it
should have come before the registry, the sweep and the UI. The part that paid for itself is
the part that can falsify a rule (Phases 6–8), and it did its job: it stopped a live launch.

**Keep**
- `execution.py`, `costs.py`, `dataguards.py`, `EXECUTION_MODEL.md` and their tests.
- The historical loaders and the TimescaleDB bar store. Add delisted contracts and historical
  funding before the next strategy, and tag or drop the pre-2024 Hyperliquid duplicates.
- The chart and backtest pages, as a research viewer.
- The habit of publishing negative results.

**Treat as sunk cost**
- The Kafka Streams engine as a *research loop*, and the registry-over-Kafka control plane.
  Daily bars on a few dozen coins need a scheduled script.
- Per-instrument overrides, the L0–L5 ladder, `overrides_verified`, trailing-stop / F12 work,
  the 8.1 admin CRUD, and any production rebuild.
- Live producers and Telegram delivery, until something has earned them.

**Leave switched off.** `ema-wave.forward-signals`, `registry.enabled` and
`enforce-membership` stay `false`; nothing here justifies turning them on.

**What to do instead.** Turn it into a small research bench with one rule for any new idea:
a vectorised test on a point-in-time universe, against buy-and-hold and naive trend, *before*
any service code. Port to the engine only what survives that.

## 5. The deciding experiment: run, and failed

The review's one way back was the **frozen** shipped rule on a universe free of hindsight.
The protocol and its three pass thresholds were written before any result existed
(`backtest-analyzer/research/survivorship_free/PROTOCOL.md`).

**Setup.** Every Binance USDT perpetual in the public archive: 930 symbols, 162 of them
delisted, daily bars 2020-01 to 2026-11. A coin is admitted on a day only if it then had 120
prior bars and 10M USDT of trailing 30-day daily volume (the project's own screen thresholds,
applied at the time). Fees 5 bps per side; funding is the realised historical rate, not a
snapshot. Same benchmarks and statistics as section 2.

| Threshold | Needed | Result |
|---|---:|---:|
| T1: t-statistic of extra return over naive trend plus hold | ≥ 2.0 | **−0.49** |
| T2: lower 95% bound of profit factor (R) | > 1.0 | **0.897** |
| T3: profit factor (R) without the best 1% of trades | ≥ 1.0 | **0.927** |

10,005 trades on 637 coins. Mean +0.082R a trade (95% interval −0.064 to +0.256), profit
factor 1.14. Sharpe 0.42, against 0.55 for the average naive trend rule and 0.41 for
equal-weight holding. Longs lose (−0.03R, PF 0.95); shorts make +0.18R. No single year's
interval excludes zero.

**Where the drop from +0.42R came from**

| Step | Mean R | T1 |
|---|---:|---:|
| Original 29 coins, no admission rule, flat funding (new pipeline) | +0.42 | 1.24 |
| Same 29, admitted point-in-time, realised funding | +0.27 | 0.61 |
| Every other coin, same rules (8,460 trades) | +0.05 | −0.88 |
| All coins (primary) | +0.08 | −0.49 |

About half the drop is honest costs and admission on the original coins; the other half is
that the 29 coins were the favourable ones. Outside them the rule's Sharpe is 0.18 against
0.44 for naive trend. Even the original 29 fail T1 under honest rules, though on their own
they clear T2 (1.053) and T3 (1.057).

**Things that do not change it.** No variant passes. T1, the edge over naive trend, is below
2.0 in every one, and every full-period variant also fails T2 and T3:

- No volume floor (15,675 trades): T1 −0.44. This variant *includes* the ZEC trade (+112R) and
  a 443R trade on LABUSDT. The primary run excludes ZEC, correctly: its trailing volume was
  8.3M at entry. Forcing it in gives T1 −0.37.
- Top 50 by trailing volume: T1 0.08. Flat funding: −0.32. Extra slippage: −0.43.
- Survivors only: −0.34. Delisted only: −0.05, at +0.02R a trade.
- Zero fees and funding: T2 0.938, T3 0.964 — no cost error could rescue those two.
- Holding the delisted coins lost 99%; holding the survivors made 23%.

The 85 days after 2026-09-06, which no earlier work had seen, show +0.19R on 440 trades and
a Sharpe of 1.19 against 1.61 for naive trend. On that slice T2 (1.007) and T3 (1.056) are
above the line and T1 (0.91) is not; with three entry months the bootstrap behind T2 means
little. Too short to mean anything either way.

**Checks.** The pipeline first had to reproduce the reviewed numbers on the original coins,
and did (1,561 trades, +0.418R, T1 1.22; signals agree with the engine on 99.24% of bars).
I re-ran the primary result and got identical figures. A separate code review found no
look-ahead, funding-sign or R-calculation error, and tested further variants of its own; in
those that report T1 (ZEC forced in −0.37, no tokenised stocks −0.55, aligned sample sizes
−0.52) it stayed negative.

**Limits.** The archive starts in 2020-01, so 2019 is missing. Eighteen earlier "SETTLED"
contracts are not included. Binance's tokenised stock perpetuals are (without them T1 is
−0.55). A hole in the archive in early 2022 affects 48 symbols; bridging it gives T1 −0.48.

**What it means.** Not "proven to lose": the average trade is still slightly positive. It
means no demonstrated edge over a moving-average rule (T1 below 2.0 on every slice) once the coins are not
picked in hindsight. Under the protocol STOP is final, and a failure is not to be answered
with another sweep of stops, filters, triggers or admission rules.

## 6. The project's headline claims

| Claim | Status | Finding |
|---|---|---|
| Shipped pooled 1d: test PF 1.305, train 1.763, ex-ZEC 1.067 | **Verified** | Three simulators and the cells agree |
| Nothing clears the PF ≥ 1.5 gate; L0 median test PF 1.084 | **Verified, optimistic** | 1.033 on 29 distinct coins. L1–L5 portfolios not rerun (exports gone) |
| The seeds that clear are the ones holding the ZEC trade | **Verified** | 89% with it clear, 0% without |
| Finer configuration does not help out of sample | **Verified, understated** | Training rank is negatively related to test rank |
| 4h edge is too thin after costs | **Verified** | PF 1.05–1.08; fees exceed net |
| No look-ahead in signals | **Verified** | Exact causal replication |
| 0 of 41 best-config rows verified | **Verified** | |
| Ten-name 1d portfolio: +388.5%, PF 1.53, "passes" | **Number verified, conclusion wrong** | 1.24 without one trade; random sets of ten older coins reach 1.5 about half the time |
| Stored L0 test PF 1.404 is what ships | **Wrong** | Screened 27-series subset; the book is 1.305 |
| Test PF ≥ 1.5 is a meaningful go-live gate | **Wrong** | 45% power at a true PF of 1.5 |
| A selection rule is the way forward (Phase 6) | **Wrong** | Selection had negative predictive value |
| Execution spec is binding on every simulator | **Wrong** | `sweep.py:65` bypasses the guards |
| Carryover does not affect profit factor | **Wrong for pooled PF** | `windows.py:66` |
| The TradFi half is "unmeasurable, not rejected" | **Misleading** | 11 years of proxy bars already show no edge over holding |
| Exits include EMA-cross and ribbon-close | **Wrong** | Dead config; `docs/ema-wave-strategy.md` still lists them |
| V3-BE1R is the best out-of-sample variant | **Not decisive** | Isolated test PF 1.43, 1.14 without ZEC; engine cannot run it |
| Registry-to-engine publication works end to end | **Not verified** | Needs Kafka |
