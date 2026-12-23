# EMA Wave — backtest findings

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](reports/2026-12-22-ema-wave-go-no-go-review.md).

> Regenerated 2026-09-10 from Phase 7's full-universe sweep. **Everything this file said before
> this date has been deleted, not annotated** — see §12 for the eight independent reasons none of
> it survived.

**Source of every number below:** `backtest_result`, `run_uid = 'phase7-20260910-d'` (`run_id = 5`),
1,860,822 rows, `registry_store = postgres`, `split_date = 2025-03-28`,
`git_sha = analyzer b0dd8d6 / devops 041659d`. Every row carries `filter_fidelity = 'engine'`: each
of the 90 swept configurations is its own full engine replay, not a signal list filtered after the
fact in Python.

**Scope:** Tier A only — venue-sourced series with enough signals to say anything. Tier B (Yahoo
proxy) and Tier C (too thin) rows exist in the table and are excluded from every figure here.

---

## Contents

1. [The headline: nothing clears the gate](#1-the-headline-nothing-clears-the-gate)
2. [How to read a number in this document](#2-how-to-read-a-number-in-this-document)
3. [The universe, by tier](#3-the-universe-by-tier)
4. [1d Tier A, per instrument, on the shipped configuration](#4-1d-tier-a-per-instrument-on-the-shipped-configuration)
5. [1d against 4h](#5-1d-against-4h)
6. [The regime filter](#6-the-regime-filter)
7. [The entry triggers](#7-the-entry-triggers)
8. [Stop strategies](#8-stop-strategies)
9. [Variants](#9-variants)
10. [Signal-type attribution](#10-signal-type-attribution)
11. [Per-instrument best configurations, and why they do not hold](#11-per-instrument-best-configurations-and-why-they-do-not-hold)
12. [What was deleted, and why](#12-what-was-deleted-and-why)
13. [Reproduction](#13-reproduction)

---

## 1. The headline: nothing clears the gate

The gate, settled in Phase 6, is **after-cost profit factor ≥ 1.5, measured on the portfolio, at the
25th percentile of a distribution of admission orderings** — not on a single run, and not per
instrument.

Measured out of sample across six configuration granularities, 33 capital-eligible series, one
shared equity curve, `Caps(max_concurrent_positions=10, max_positions_per_cluster=2)`, 40 seeded
random admission orderings:

| Granularity | Configs | Test PF p25 | median | p75 | Clears 1.5 | Train→test gap | IQR |
|---|---:|---:|---:|---:|---:|---:|---:|
| **L0 — what ships today** | 1 | **1.066** | 1.084 | 1.147 | 5/40 | 0.300 | 0.081 |
| L1 = L2 = L3 — one global override | 1 | 0.693 | 0.719 | 0.787 | 0/40 | 0.501 | 0.094 |
| L4 — per cluster | 10 | 0.951 | 1.017 | 1.132 | 0/40 | 0.937 | 0.181 |
| L5 — per instrument | 27 | 1.034 | 1.089 | 1.235 | 1/40 | 1.159 | 0.201 |

*Fixed: Tier A · `capital_eligible` (venue, 1d) · V1-SL · per-level stop/filter/entry from
`instrument_best_config` · test window (entry time ≥ 2025-03-28) · portfolio simulation, not
per-instrument.*

**No level clears the gate, including the one running in production.** L5 — 27 bespoke
per-instrument configurations, the most expensive thing this phase could have recommended — ties L0
at the median (1.089 vs 1.084, inside seed noise) and is *less* stable while doing it.

Two signatures beyond the headline, both monotone in granularity:

- **The train→test gap grows with granularity**: 0.300 → 0.501 → 0.937 → 1.159.
- **So does the IQR**: 0.081 → 0.094 → 0.181 → 0.201. Finer configuration is not merely no better;
  it is more sensitive to which admission order happens to run.

And **no admission ordering is a usable proxy for the distribution**: `stop-distance` sits at the
83rd–93rd percentile at L0/L4/L5 and the 13th at L1–L3; `alphabetical` — the historical default and
the ordering behind every previously published portfolio number in this repo — ranges from the 13th
to the 65th percentile on level alone.

Full method, the per-ordering table, the L1 concentration artefact and the sabotage probe that
validated the provenance check: **[`reports/2026-09-10-phase7-granularity-ladder.md`](reports/2026-09-10-phase7-granularity-ladder.md)**.

---

## 2. How to read a number in this document

Every table names the seven dimensions that fix it. A profit factor without them means nothing here,
because the sweep is 222 series × 15 entry subsets × 6 filter configurations × 6 variants × 3 stop
strategies × 3 evaluation windows.

| Dimension | Values |
|---|---|
| **Tier** | A (venue, enough signals) · B (Yahoo proxy, may never gate capital) · C (too thin) |
| **Interval** | `4h` · `1d` |
| **Variant** | `V1-SL` · `V2-NoSL` · `V3-BE1R` · `V4-BE2R` · `V5-Multi` · `V6-MBE1R` — **only V1-SL is engine-expressible** |
| **Stop strategy** | `ATR_OFFSET` (ships) · `RECENT_SWING` · `RIBBON_OFFSET` |
| **Filter** | `NONE` (ships) · `ATR` · `ADX@15/20/25/30` |
| **Entry subset** | any non-empty subset of `E` ema21-confluence, `M` ribbon-midpoint, `R` reversal-candle, `V` volume-confirmation — `E,M,R` ships |
| **Evaluation window** | `full` · `train` (entry < 2025-03-28) · `test` (entry ≥ 2025-03-28) |

**The shipped configuration — "L0" throughout — is `V1-SL · ATR_OFFSET · NONE · E,M,R`.**

Three conventions that will otherwise mislead:

- **Every printed profit factor is after cost.** Fees and funding adjust P&L, never fill prices;
  `compute_stats` classifies wins and losses off the net number.
- **Pooling across series is a ratio of summed gross profit to summed gross loss**, never a mean of
  ratios. A mean of ratios ranks differently and this phase proved it changes which configuration
  wins.
- **A window's `return_pct` and `max_dd_pct` are approximations.** Window statistics rebase equity to
  the initial deposit within the subset, but position sizes inside the window still reflect the
  original equity path. Profit factor, win rate and P&L totals are exact; return and drawdown
  magnitudes inside `train`/`test` are not. Rank on PF.
- **`V` adds signals rather than removing them.** Volume-confirmation is the last branch of the
  engine's entry priority chain, so it catches bars no earlier trigger matched: `E,M,R` = 19,228
  signals across the universe, `E,M,R,V` = 19,863.

---

## 3. The universe, by tier

*Fixed: run 5, all 222 series, distinct symbols per cell.*

| Interval | Tier | Source | Series | `may_gate_capital` | `capital_eligible` |
|---|---|---|---:|---|---|
| 4h | A | venue | 79 | yes | no |
| 4h | C | venue | 15 | no | no |
| 1d | A | venue | **33** | yes | **yes** |
| 1d | B | proxy | 34 | no | no |
| 1d | C | venue | 61 | no | no |

`capital_eligible = may_gate_capital AND interval = '1d'`, which is the Phase 6 decision to drop 4h
expressed in code. **The 33 capital-eligible series are all crypto perpetuals** — there is no other
family or interval anywhere in the eligible population. Their history starts between 2019-09-08 and
2024-04-11 and ends 2026-09-06; the newest of them has under a year of pre-split training data.

Everything in this document therefore answers "does EMA Wave work?" **for crypto perpetuals at 1d.**
The TradFi half of the universe is not rejected — it is unmeasurable at 1d today.

---

## 4. 1d Tier A, per instrument, on the shipped configuration

*Fixed: Tier A · 1d · V1-SL · ATR_OFFSET · NONE · E,M,R · `signal_type` pooled · one $100,000
account per series, no caps, no portfolio.*

| Symbol | Signals | PF (full) | Return % | MaxDD % | Win % | Train trades | PF (train) | Test trades | PF (test) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ZECUSDT | 81 | **2.781** | +103.7 | 10.1 | 35.8 | 63 | 1.136 | 18 | **6.228** |
| SUIUSDT | 31 | 2.559 | +31.5 | 3.5 | 45.2 | 16 | 5.033 | 15 | 1.237 |
| DOGEUSDT | 61 | 2.518 | +97.8 | 15.5 | 39.3 | 49 | 3.063 | 12 | 0.634 |
| BNBUSDT | 75 | 2.245 | +74.6 | 7.5 | 46.7 | 60 | 2.610 | 15 | 1.101 |
| DOTUSDT | 63 | 2.244 | +81.4 | 7.0 | 38.1 | 47 | 2.725 | 16 | 1.003 |
| UNIUSDT | 59 | 2.236 | +53.1 | 10.2 | 47.5 | 45 | 2.324 | 14 | 1.986 |
| SOLUSDT | 67 | 1.963 | +50.2 | 10.6 | 38.8 | 49 | 2.632 | 18 | 0.638 |
| 1000SHIBUSDT | 54 | 1.869 | +30.0 | 6.0 | 40.7 | 36 | 2.460 | 18 | 0.938 |
| PYTHUSDT | 31 | 1.862 | +13.3 | 3.9 | 54.8 | 12 | 2.650 | 19 | 1.463 |
| SOL (HL) | 67 | 1.834 | +43.3 | 10.5 | 37.3 | 49 | 2.384 | 18 | 0.656 |
| BTC (HL) | 61 | 1.806 | +34.3 | 6.9 | 39.3 | 47 | 2.217 | 14 | 0.833 |
| INJUSDT | 48 | 1.789 | +29.4 | 9.7 | 33.3 | 29 | 2.182 | 19 | 1.137 |
| ETHUSDT | 65 | 1.750 | +42.3 | 13.9 | 36.9 | 50 | 1.932 | 15 | 1.208 |
| PENDLEUSDT | 36 | 1.720 | +16.6 | 5.4 | 44.4 | 20 | 2.279 | 16 | 1.211 |
| ETH (HL) | 58 | 1.545 | +26.8 | 16.8 | 34.5 | 43 | 1.652 | 15 | 1.232 |
| ARBUSDT | 36 | 1.528 | +12.3 | 9.7 | 36.1 | 22 | 1.289 | 14 | 1.822 |
| OPUSDT | 45 | 1.458 | +11.7 | 8.5 | 44.4 | 29 | 1.490 | 16 | 1.411 |
| WLDUSDT | 36 | 1.454 | +9.8 | 5.5 | 44.4 | 18 | 2.047 | 18 | 0.984 |
| ARB (HL) | 37 | 1.418 | +10.5 | 9.5 | 32.4 | 22 | 1.205 | 15 | 1.678 |
| BTCUSDT | 73 | 1.405 | +19.0 | 7.1 | 37.0 | 59 | 1.589 | 14 | 0.820 |
| ADAUSDT | 70 | 1.352 | +19.0 | 17.4 | 34.3 | 52 | 1.240 | 18 | 1.894 |
| BCHUSDT | 75 | 1.248 | +11.7 | 7.2 | 37.3 | 62 | 1.218 | 13 | 1.399 |
| APTUSDT | 39 | 1.214 | +5.2 | 7.3 | 38.5 | 24 | 1.561 | 15 | 0.839 |
| ATOMUSDT | 78 | 1.150 | +7.3 | 7.9 | 38.5 | 56 | 1.233 | 22 | 0.968 |
| AAVEUSDT | 65 | 1.138 | +5.2 | 8.8 | 38.5 | 50 | 0.974 | 15 | 1.839 |
| NEARUSDT | 57 | 1.101 | +4.1 | 16.7 | 29.8 | 41 | 1.184 | 16 | 0.893 |
| LINKUSDT | 76 | 1.049 | +2.2 | 15.7 | 35.5 | 58 | 0.712 | 18 | 2.609 |
| TIAUSDT | 32 | 0.842 | −3.2 | 9.2 | 34.4 | 14 | 1.233 | 18 | 0.621 |
| FETUSDT | 38 | 0.784 | −5.1 | 8.4 | 31.6 | 21 | 0.719 | 17 | 0.863 |
| XRPUSDT | 78 | 0.755 | −11.8 | 15.2 | 32.1 | 60 | 0.819 | 18 | 0.516 |
| LDOUSDT | 46 | 0.643 | −11.0 | 12.3 | 21.7 | 30 | 0.651 | 16 | 0.627 |
| JUPUSDT | 30 | 0.492 | −11.6 | 11.8 | 20.0 | 13 | 0.501 | 17 | 0.486 |
| TAOUSDT | 30 | 0.399 | −13.5 | 18.1 | 20.0 | 12 | 0.332 | 18 | 0.452 |

`(HL)` marks the Hyperliquid listing of an underlying that is also listed on Binance; the two are
separate series and count separately, which is how the registry and the result table both treat them.

**Summary of that table:**

| Window | Series | Trades | Profitable (PF ≥ 1.0) | Clear PF ≥ 1.5 | Median PF | Pooled PF |
|---|---:|---:|---:|---:|---:|---:|
| full | 33 | 1,798 | 27 | 16 | 1.458 | 1.617 |
| train | 33 | 1,258 | 26 | 17 | 1.561 | 1.763 |
| test | 33 | 540 | 17 | 7 | 1.003 | 1.305 |

Read across the two halves: **the number of instruments clearing the gate individually falls from
17 to 7, and the median instrument goes from PF 1.56 to break-even.** That degradation is what the
holdout exists to expose, and it is present even for the configuration that is not selected on
anything.

**Cross-validation worth having.** BTCUSDT at 1d, V1-SL/ATR_OFFSET, full window, reads **PF 1.405** —
the figure Phase 6 published for that instrument, variant and interval, reproduced by a pipeline
rebuilt from engine replay upward. Its holdout split reads 1.589 (59 trades) → 0.820 (14 trades).

---

## 5. 1d against 4h

*Fixed: Tier A · V1-SL · ATR_OFFSET · NONE · E,M,R · `signal_type` pooled · one account per series.*

| | 4h (79 series) | 1d (33 series) |
|---|---:|---:|
| trades, full window | 13,955 | 1,798 |
| fees, full window | **$527,110** | $22,680 |
| pooled PF, full | 1.063 | **1.617** |
| pooled PF, train | 1.071 | 1.763 |
| pooled PF, test | 1.051 | 1.305 |
| profitable (PF ≥ 1.0), full | 40 / 79 | 27 / 33 |
| clear PF ≥ 1.5, full | 6 / 79 | 16 / 33 |
| median PF, full | 1.000 | 1.458 |

**Phase 6's interval finding reproduces exactly at whole-universe scale.** Phase 6 reported 40/79
profitable and 6/79 clearing PF 1.5 at 4h from a different code path on a different dataset; run 5
returns the same two counts, and the same six names:

| 4h name | Signals | PF (full) | Return % | Fees |
|---|---:|---:|---:|---:|
| EWYUSDT | 30 | 2.502 | +24.3 | $1,432 |
| XYZ:MU | 44 | 1.916 | +30.8 | $2,968 |
| XYZ:SNDK | 38 | 1.840 | +21.3 | $1,759 |
| LITUSDT | 53 | 1.766 | +21.2 | $849 |
| XYZ:EWY | 35 | 1.546 | +12.0 | $2,635 |
| TRUMP | 100 | 1.528 | +42.7 | $3,369 |

Five of those six are equity or index names that are Tier C at 1d. **4h is not barren — it is
expensive**, and its edge is too thin unfiltered to survive $527,110 of fees across the universe.
§6 shows the regime filter does not change that.

---

## 6. The regime filter

*Fixed: Tier A · 1d · `capital_eligible` · V1-SL · ATR_OFFSET · E,M,R · `signal_type` pooled ·
pooled PF is the ratio of summed gross profit to summed gross loss across the 33 series.*

| Filter | Signals (full) | PF train | PF test | **PF test, ex-ZECUSDT** | Series clearing 1.5 (test) |
|---|---:|---:|---:|---:|---:|
| NONE (ships) | 1,798 | 1.763 | 1.305 | **1.067** | 7 / 33 |
| ATR | 916 | 2.458 | **1.604** | **1.089** | 10 / 33 |
| ADX@15 | 1,632 | 1.854 | 1.151 | 1.144 | 9 / 33 |
| ADX@20 | 1,298 | 1.855 | 1.129 | 1.115 | 10 / 33 |
| ADX@25 | 881 | 1.809 | 1.099 | 1.111 | 12 / 33 |
| ADX@30 | 539 | 1.438 | 1.307 | 1.316 | 16 / 33 |

**The fourth column is the point of this table.** On its face the ATR regime filter looks like the
one lever the sweep found: pooled test PF 1.604 against the shipped 1.305, holding across all three
stop strategies (`RECENT_SWING` 1.591, `RIBBON_OFFSET` 1.635). It is not. **35.3% of that pooled
gross profit is one instrument** — ZECUSDT, 14 test trades, PF 12.244. Remove that single series and
the ATR filter's out-of-sample advantage collapses from +0.30 PF to +0.02: **1.089 against 1.067.**

Nothing in this table clears 1.5 once the concentration is removed. The ADX arms barely move ex-ZEC
because they were never concentrated; they were simply never good.

This is the third time in this phase that a single instrument has been found holding up a pooled
statistic (see §11 and the ladder report §4). **Check the composition of any pooled figure before
quoting it** — the ratio-of-sums rule is the right pooling rule and it is still not immune to one
name carrying it.

### The six per-symbol ADX overrides in `application.conf`

Re-derived at 4h, closing the Phase 4 decision that carried them unverified:

| Override | Verdict | PF NONE → ADX@25 (4h, full) |
|---|---|---|
| `XYZ:GOLD:1d` | keep — positive at all four thresholds | 0.947 → 1.292 |
| `XYZ:SILVER:1d` | keep — monotone across all four | 1.345 → 2.018 |
| `XYZ:CL:1d` | drop — both still net losers | 0.685 → 0.857 |
| `XYZ:COPPER:1d` | drop — breakeven, not profit | 0.308 → 0.995 |
| `XYZ:NVDA:1d` | drop — still a loser, non-monotone | 0.711 → 0.952 |
| `XYZ:BRENTOIL:1d` | insufficient — Tier C at both intervals | 0.975 → 1.059 |

*Fixed: Tier A at 4h (BRENTOIL Tier C) · V1-SL · ATR_OFFSET · E,M,R · full window ≡ test window,
because every one of these six starts after the split date and has no training history at all.*

**None of the three profit-factor jumps quoted in `application.conf`'s own comments survives.**
GOLD's "1.02 → 2.01" is directionally right and wrong in magnitude; CL's "1.68 → 2.43" and NVDA's
"1.95 → 3.69" fail on the *baseline* — measured 0.685 and 0.711, not 1.68 and 1.95. The
discriminator was threshold stability: GOLD and SILVER hold across all four swept thresholds, while
CL, COPPER and NVDA show an edge only at ADX@30 on 10–13 signals.

The overrides live at `:1d` and this evidence is at 4h, because at 1d the six carry **12 signals
between them**. `capital_eligible` requires `interval == '1d'`, so no 4h result can ever gate
capital — **a 4h "keep" is a hypothesis check, not a verification.** `application.conf` has not been
changed. Full working: **[`reports/2026-09-10-phase7-adx-override-verdicts.md`](reports/2026-09-10-phase7-adx-override-verdicts.md)**.

### Post-hoc Python filtering is a lower bound, not a substitute

Filtering an already-computed signal list in Python instead of replaying the engine undercounts by
**3.03%** across the universe (engine 8,942 vs Python 8,671 at ADX@25) with aggregate Jaccard
**0.946**, because the engine returns before updating its cooldown clock when the regime check
fails. Direction held on 215 of 216 series. Overlap falls to 50–80% on the smallest series, and 14
series matched on count with materially different membership. **Usable as a whole-universe ballpark;
never as a per-instrument substitute.** Full measurement:
**[`reports/2026-09-10-phase7-filter-calibration.md`](reports/2026-09-10-phase7-filter-calibration.md)**.

---

## 7. The entry triggers

*Fixed: Tier A · 1d · `capital_eligible` · V1-SL · ATR_OFFSET · NONE · `signal_type` pooled ·
pooled PF across the 33 series.*

| Entry subset | Signals (full) | PF full | PF train | PF test |
|---|---:|---:|---:|---:|
| M | 192 | 3.465 | **4.518** | **0.720** |
| M,R | 529 | 2.401 | 3.040 | 0.924 |
| R | 407 | 2.564 | 3.152 | 1.132 |
| R,V | 1,404 | 1.914 | 2.123 | **1.456** |
| M,R,V | 1,440 | 1.911 | 2.162 | 1.377 |
| E,V | 1,859 | 1.651 | 1.779 | 1.373 |
| M,V | 1,353 | 1.745 | 1.927 | 1.364 |
| E,M,V | 1,861 | 1.647 | 1.777 | 1.364 |
| E,R,V | 1,865 | 1.643 | 1.772 | 1.361 |
| E,M,R,V | 1,867 | 1.640 | 1.771 | 1.356 |
| V | 1,304 | 1.621 | 1.752 | 1.344 |
| E | 1,779 | 1.629 | 1.764 | 1.336 |
| E,M | 1,781 | 1.624 | 1.763 | 1.325 |
| E,R | 1,796 | 1.621 | 1.765 | 1.312 |
| **E,M,R (ships)** | **1,798** | **1.617** | **1.763** | **1.305** |

**Sorted by test PF, the table is almost exactly sorted by signal count in reverse.** The three
narrowest subsets carry the three highest training profit factors in the sweep and three of the four
worst out of sample; `M` alone runs 4.518 → 0.720. Every subset with more than ~1,300 signals lands
in a 1.30–1.46 band out of sample, and the shipped `E,M,R` sits at the bottom of that band — behind
the leader by 0.15 PF, on a spread narrower than the seed-to-seed noise the portfolio simulation
shows for a single configuration.

This is the clearest single picture of why the ladder is flat: **narrowing the configuration buys
training profit factor and sells it back out of sample.**

---

## 8. Stop strategies

*Fixed: Tier A · 1d · `capital_eligible` · V1-SL · E,M,R · `signal_type` pooled · pooled PF.*

| Stop strategy | Filter | PF full | PF train | PF test | PF test, ex-ZECUSDT |
|---|---|---:|---:|---:|---:|
| **ATR_OFFSET (ships)** | NONE | 1.617 | 1.763 | 1.305 | 1.067 |
| RECENT_SWING | NONE | **1.795** | 1.872 | **1.635** | 1.093 |
| RIBBON_OFFSET | NONE | 1.648 | 1.803 | 1.323 | 1.082 |
| ATR_OFFSET | ATR | 2.179 | 2.458 | 1.604 | 1.089 |
| RECENT_SWING | ATR | 2.134 | 2.426 | 1.591 | **0.875** |
| RIBBON_OFFSET | ATR | 2.144 | 2.393 | 1.635 | 1.111 |

`RECENT_SWING` is the best stop strategy on the shipped filter, on both windows, and it is what 22 of
the 27 per-instrument winners in §11 independently selected. **Most of that edge over the shipped
`ATR_OFFSET` is one instrument, though** — the last column above is the point of this table, the same
way it is §6's (ZECUSDT again). Pooled, `RECENT_SWING`/NONE beats `ATR_OFFSET`/NONE by +0.330 PF out
of sample (1.635 vs 1.305); ex-ZECUSDT that collapses to +0.026 (1.093 vs 1.067) — ZECUSDT alone is
35.9% of `RECENT_SWING`'s pooled test gross profit against 22.0% of the shipped stop's. `RECENT_SWING`
paired with the `ATR` filter is worse: ex-ZECUSDT it is a net loser out of sample (0.875) despite a
pooled headline of 1.591. It costs nothing to test — the engine already emits all three stop prices on
every signal bar, so a stop sweep is post-processing, not a replay — but **it has not been run through
the portfolio simulation or the seeded-ordering distribution, which is where the gate lives**, and what
survives ex-ZEC is a much weaker hypothesis than the pooled headline number suggests.

---

## 9. Variants

*Fixed: Tier A · 1d · `capital_eligible` · ATR_OFFSET · NONE · E,M,R · `signal_type` pooled ·
1,798 trades in every row.*

| Variant | PF full | PF train | PF test | Series clearing 1.5 (full) | Engine-expressible |
|---|---:|---:|---:|---:|---|
| V6-MBE1R | **2.368** | **2.921** | 1.067 | 15 | no |
| V5-Multi | 1.875 | 2.267 | 0.924 | 14 | no |
| V3-BE1R | 1.739 | 1.886 | **1.428** | 18 | no |
| V4-BE2R | 1.641 | 1.803 | 1.305 | 18 | no |
| **V1-SL (ships)** | 1.617 | 1.763 | 1.305 | 16 | **yes** |
| V2-NoSL | 1.276 | 1.270 | 1.296 | 15 | no |

The two multi-position variants have the best full-window figures in the sweep and the worst
out-of-sample ones — the same overfitting signature as the narrow entry subsets, on a different axis.
V3-BE1R has the best test figure, which is consistent with the July 2026 decision that named it the
go-live policy, and **it remains unimplementable**: the engine has no breakeven logic. Any comparison
that ranks on a non-V1 variant is research, not a deployment option.

---

## 10. Signal-type attribution

*Fixed: Tier A · V1-SL · ATR_OFFSET · NONE · E,M,R · full window · attributed to the signal type that
opened each trade.*

| Signal type | 1d signals | 1d pooled PF | 4h signals | 4h pooled PF |
|---|---:|---:|---:|---:|
| EMA21_CONFLUENCE | 1,649 | 1.609 | 11,565 | 1.058 |
| RIBBON_MIDPOINT | 63 | **3.702** | 1,574 | 1.110 |
| BULLISH_HAMMER | 34 | 0.457 | 334 | 1.142 |
| BEARISH_HAMMER | 28 | 0.410 | 346 | 0.900 |
| BEARISH_ENGULFING | 9 | 2.232 | 53 | 1.011 |
| INSIDE_BAR_BREAKOUT | 8 | 1.194 | 39 | 1.075 |
| BULLISH_ENGULFING | 7 | 0.961 | 44 | 1.015 |

At 1d, **EMA21_CONFLUENCE is 92% of the signal set** and carries essentially the whole result. The
two hammer types are net losers on 62 combined signals — too few to act on, and the direction is
consistent across both. RIBBON_MIDPOINT's 3.70 rests on 63 signals; treat it as an observation, not
a finding.

At 4h every signal type sits within 0.1 of break-even. **No entry type rescues 4h** — the interval
result is not a signal-quality problem that better trigger selection could fix.

---

## 11. Per-instrument best configurations, and why they do not hold

> **Superseded in part, 2026-12-22.** Run 5 was re-selected under the concentration guard, and
> `overrides_verified` now also needs 20 independent test trades. The configurations and figures below are
> unchanged, but **no row is verified any more**: every ✅ in this table is now —. L1–L3 and L4
> `crypto-complex` have new winners. See
> [`plans/2026-12-22-phase8-selection-guard-outcome.md`](plans/2026-12-22-phase8-selection-guard-outcome.md).

`instrument_best_config` holds 41 rows for run 5: one each at L0–L3, ten at L4, 27 at L5. Selection
ranks pooled after-cost PF on the **training window only**, under six guards including a 20-trade
minimum per series, with a deterministic tie-break cascade — 29 of 41 published rows sat on exact
numerical ties before that cascade existed.

*Fixed: Tier A · 1d · `capital_eligible` · V1-SL · train window for selection · test window reported ·
`overrides_verified` = test PF ≥ 1.5 on that scope's own pooled figure.*

| Symbol | Stop | Filter | Entry | Train trades | PF train | Test trades | PF test | Verified |
|---|---|---|---|---:|---:|---:|---:|---|
| ARBUSDT | RECENT_SWING | NONE | E | 22 | 1.482 | 13 | 4.583 | ✅ |
| ARB (HL) | RECENT_SWING | NONE | E | 22 | 1.489 | 14 | 4.358 | ✅ |
| BTCUSDT | RIBBON_OFFSET | ADX@25 | E | 28 | 2.717 | 5 | 3.054 | ✅ |
| PENDLEUSDT | RECENT_SWING | NONE | E,V | 21 | 3.410 | 17 | 2.308 | ✅ |
| ETHUSDT | RECENT_SWING | NONE | M,R | 21 | 6.211 | 5 | 2.098 | ✅ |
| BCHUSDT | RECENT_SWING | NONE | V | 43 | 3.693 | 9 | 1.930 | ✅ |
| ETH (HL) | RECENT_SWING | NONE | M,V | 23 | 7.371 | 12 | 1.903 | ✅ |
| OPUSDT | RECENT_SWING | ADX@20 | E,V | 22 | 5.694 | 13 | 1.822 | ✅ |
| AAVEUSDT | RECENT_SWING | ADX@15 | E | 46 | 1.173 | 13 | 1.744 | ✅ |
| ATOMUSDT | RECENT_SWING | ADX@20 | R,V | 33 | 5.054 | 6 | 1.721 | ✅ |
| FETUSDT | RECENT_SWING | ADX@15 | E,V | 20 | 2.606 | 15 | 1.691 | ✅ |
| BNBUSDT | RIBBON_OFFSET | ATR | E,V | 32 | 6.747 | 6 | 1.323 | — |
| LDOUSDT | RECENT_SWING | NONE | E | 28 | 1.856 | 16 | 1.113 | — |
| APTUSDT | RECENT_SWING | NONE | E,R | 24 | 1.872 | 15 | 0.982 | — |
| UNIUSDT | ATR_OFFSET | ATR | E,M | 24 | 4.944 | 7 | 0.974 | — |
| 1000SHIBUSDT | RECENT_SWING | ADX@15 | E,R | 33 | 3.188 | 18 | 0.924 | — |
| BTC (HL) | ATR_OFFSET | ADX@20 | R,V | 22 | 3.695 | 8 | 0.895 | — |
| ADAUSDT | RECENT_SWING | ADX@25 | E | 31 | 2.924 | 7 | 0.854 | — |
| INJUSDT | RECENT_SWING | NONE | E | 29 | 3.265 | 19 | 0.686 | — |
| NEARUSDT | RECENT_SWING | ATR | E | 23 | 1.719 | 7 | 0.520 | — |
| DOTUSDT | RECENT_SWING | ADX@20 | R,V | 26 | 5.527 | 13 | 0.432 | — |
| SOLUSDT | RECENT_SWING | ADX@20 | E,V | 36 | 4.562 | 13 | 0.409 | — |
| SOL (HL) | RECENT_SWING | ADX@15 | R,V | 24 | 4.788 | 12 | 0.364 | — |
| LINKUSDT | RECENT_SWING | ADX@25 | E,V | 26 | 1.373 | 6 | 0.342 | — |
| XRPUSDT | RECENT_SWING | ATR | M,R,V | 28 | 4.157 | 8 | 0.306 | — |
| DOGEUSDT | RECENT_SWING | ADX@25 | R,V | 21 | **12.863** | 7 | **0.068** | — |
| ZECUSDT | RIBBON_OFFSET | ADX@25 | M,V | 24 | 1.332 | 5 | **0.000** | — |

**11 of 27 carry `overrides_verified = true`.** Mean train PF across the 27 is **3.915**; mean test PF
is **1.385** — selecting the argmax of ~270 candidates per instrument loses about 64% of its apparent
edge out of sample. **That 1.385 is not the same statistic as L0's stored 1.404, and comparing them
directly reverses the answer.** §2's own rule — pooling is a ratio of summed gross profit to summed
gross loss, never a mean of ratios, because the two can rank configurations differently — is exactly
what is at stake here, applied to this document's own headline numbers. `instrument_best_config`
stores L0's 1.404 pooled across its 27 series (one ratio of sums); it stores L5's 1.385 as the mean of
27 separate single-series ratios (L5 is one series per scope by construction, so each "pooled" figure
is really just that one instrument's own PF). Read consistently, over the identical 27 symbols:

| | L0 (shipped) | L5 (27 bespoke) |
|---|---:|---:|
| pooled test PF (ratio of sums) | **1.4044** | **0.9751** |
| mean of per-series test PFs | 1.3697 | 1.3854 |

On the pooled reading L5 is worse than L0 by 0.43 PF; on the mean-of-ratios reading L5 is fractionally
*ahead*. Neither reading is the "right" one in isolation — pooling is the rule this repo uses for
ranking (§2), and by that rule L5 loses. At the portfolio level (§1, which uses neither of these two
per-instrument statistics and instead runs one shared account through `Caps(10, 2)`) the two are a
dead heat.

**Read DOGEUSDT and ZECUSDT as the shape of the whole table.** Training PF 12.863 inverts to 0.068;
1.332 inverts to 0.000. The same DOGEUSDT row is what crowned the global L1 winner: its stored train
PF of 5.887 is **78% one instrument** contributing +501.8% from 21 trades, clearing the 20-trade guard
by exactly one trade. **At `min_trades = 22` the L1 winner changes entirely and 5.887 does not
exist.** Out of sample that configuration lands at portfolio PF 0.719 — a book that loses money on
the typical admission draw.

### The publication chain works, which is a separate result

All 27 L5 rows were published to `universe_member.strategy_overrides`, and a verification replay
matched **27 of 27** instruments on signal set, timing and stop price against the sweep's own export
for each resolved configuration. That is the first end-to-end proof that
`selection → jsonb → kebab-case → RegistryConfigResolver → engine` works. It says the machinery is
correct; it does not say the configurations are worth enabling, and §1 says they are not.

`registry.enabled`, `enforce-membership` and `forward-signals` all remain `false`. Nothing published
is live.

---

## 12. What was deleted, and why

This file previously carried a per-instrument table for NVDA, AAPL, TSLA, XYZ100, CL, EUR, SP500 and
GOLD, an ADX impact table, tuning recommendations, a variant guide and a BTCUSDT reference. **All of
it is gone.** Annotating it would have left a reader working out which numbers still stood; none did.

Eight independent reasons, any one of which is sufficient:

1. **Wrong instrument.** Figures were computed on Binance **spot**; the instrument that would trade
   is the USDT-M perpetual, which did not exist before 2019-09-08.
2. **Wrong data source.** The traditional-asset daily numbers came from Yahoo Finance, a Tier B proxy
   that may never gate capital at any signal count.
3. **No cost model.** Fees and funding were not modelled at all. At 4h they exceed the gross edge.
4. **Wrong ATR.** The Phase 3 True Range fix changed every ATR, and therefore every stop price in
   every table.
5. **Four simulator defects**, all fixed in Phase 6, all of which moved reported results.
6. **No data guards.** Non-positive prices, series gaps and OHLC inconsistencies were unhandled.
7. **In-sample only.** Every figure was a full-window fit with no holdout. §4 and §7 show what that
   is worth.
8. **A single admission ordering.** Portfolio figures used `alphabetical` alone; Phase 6 measured a
   7.5× spread in headline return across information-free orderings, and §1 shows `alphabetical` is
   anywhere from the 13th to the 65th percentile depending on nothing but the level.

The old "per-instrument tuning recommendations" section named V3-BE1R as the default for every
instrument. V3-BE1R **cannot be implemented by the engine** (§9). The old configuration-management
section proposed a database-backed config store as a future option; the registry built in Phase 4 is
that store, and `universe_member.strategy_overrides` is the column.

**Superseded by this document:** every figure in its own previous revision. **Not superseded:** the
strategy reference in [`ema-wave-strategy.md`](ema-wave-strategy.md), which describes mechanics
rather than results, and the binding execution semantics in
`backtest-analyzer/ema_wave/EXECUTION_MODEL.md`.

---

## 13. Reproduction

Every number above is a query against `backtest_result` for `run_id = 5`, except §1, which comes from
`devops/scripts/granularity_ladder.py`.

```bash
cd ~/TradingSystem
export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
export REGISTRY_ADMIN_DSN="$REGISTRY_DSN"
```

The shape of every table here — pooled profit factor as a ratio of sums, over a fixed slice:

```sql
SELECT filter_mode, entry_toggles, eval_window,
       sum(signals)                                                  AS signals,
       sum((metrics->>'gross_profit')::numeric)
         / NULLIF(sum((metrics->>'gross_loss')::numeric), 0)         AS pooled_pf
FROM backtest_result
WHERE run_id = 5
  AND capital_eligible                     -- Tier A, venue, 1d
  AND variant = 'V1-SL'
  AND stop_strategy = 'ATR_OFFSET'
  AND signal_type IS NULL                  -- pooled across signal types
GROUP BY 1, 2, 3;
```

`signal_type IS NULL` is not optional: the table holds both pooled rows and per-signal-type
attribution rows, and omitting the predicate double-counts every trade.

The 90 engine-replay exports the analyzer sweep consumed live in `/tmp/p7-exports/` — 178 MB, one
directory per configuration plus `candles/`. **`/tmp` is not durable.** Rebuilding the exports is
about five hours of engine replay; re-running the analyzer sweep over existing exports is about
eleven minutes.

**Related documents**

- [`reports/2026-09-10-phase7-granularity-ladder.md`](reports/2026-09-10-phase7-granularity-ladder.md) — §1's full method and per-ordering results
- [`reports/2026-09-10-phase7-filter-calibration.md`](reports/2026-09-10-phase7-filter-calibration.md) — engine replay vs Python post-hoc filtering
- [`reports/2026-09-10-phase7-adx-override-verdicts.md`](reports/2026-09-10-phase7-adx-override-verdicts.md) — the six `:1d` ADX overrides
- [`plans/2026-09-10-phase7-outcome-handoff.md`](plans/2026-09-10-phase7-outcome-handoff.md) — what to know before touching any of this
- `backtest-analyzer/ema_wave/EXECUTION_MODEL.md` — binding execution semantics; where code and that document disagree, the code is wrong
