# Phase 7 — full-universe backtest: design

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](../reports/2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-09-08
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md` § Phase 7
Predecessor handoffs: `docs/plans/2026-09-08-phase4-outcome-handoff.md`,
`docs/plans/2026-09-07-phase6-outcome-handoff.md` — both still binding.
Status: **design, awaiting review.** No implementation plan exists yet.

Revision 2 (2026-09-08): signal type promoted from an attribution breakdown to a **selection
dimension**, per-instrument configuration added as a second deliverable published to the registry,
and a holdout split added. §12 records what changed and why.

---

## 1. Why this document exists

The parent plan's Phase 7 names one deliverable: a report saying which instruments pass the
PF ≥ 1.5 gate. This design adds two more, and makes them the foundation:

1. **A per-instrument result table** covering every swept combination, queryable one instrument at
   a time.
2. **A per-instrument best-configuration table**, published to `universe_member.strategy_overrides` so the
   engine reads live configuration from the registry rather than from `application.conf`, and
   Phase 8's admin UI can edit it.

Deliverable 2 is not new architecture. It is what ADR 0002 built the registry *for*:
`universe_member.strategy_overrides` is a jsonb column, `RegistryConfigResolver` already reads it with
generation-based cache invalidation, and `registry.enabled` ships `false` waiting for something
worth putting in it. Phase 7 produces that something.

---

## 2. Deliverables

| # | Deliverable | Consumer |
|---|---|---|
| D1 | `backtest_result` — the full swept matrix, per instrument | you, ad hoc; Phase 8 task 8.2 |
| D2 | `instrument_best_config` — per-instrument winning config + holdout validation | the engine, via `universe_member.strategy_overrides`; Phase 8 task 8.1 |
| D3 | Replay-cost measurement, and the sweep-width decision it gates | this design's own Stage A gate |
| D3b | **The granularity ladder** — out-of-sample portfolio at six selection granularities | the answer to "how bespoke should configuration be" |
| D3c | Verification replay result — engine output vs merged per-instrument portfolio | proof the registry publication chain works |
| D4 | Selection rule + live-set recommendation (plan tasks 7.5–7.6) | go-live |
| D5 | Verdict on the six unverified ADX overrides (Phase 4 decision 1) | `application.conf` / registry |
| D6 | Regenerated `ema-wave-backtest-findings.md` (plan task 7.7) | docs |

---

## 3. The universe, and why the interval counts differ

Verified against `docs/reports/2026-09-06-phase5-coverage.csv`:

```
distinct symbols : 128
both intervals   : 94
1d only          : 34     <- every one is data_source = proxy
4h only          : 0
```

| | count | note |
|---|---|---|
| instruments | 83 | the underlying assets |
| listings | 128 | asset × venue |
| **members** | **222** | listing × interval — **128 @ 1d + 94 @ 4h** |

The asymmetry is not a data gap to fix. The 34 proxy listings are Yahoo Finance, which serves
**daily bars only**; there is no 4h series for them to have. The 94 venue-sourced listings
(Binance, Hyperliquid) carry both intervals.

### Evidence actually available

| | Tier A series | signals | median signals/series | families |
|---|---|---|---|---|
| 1d | 33 | 1,798 | 57 (range 30–81) | crypto only |
| 4h | 79 | 13,955 | 118 (range 30–466) | crypto 52, equity 16, commodity 7, index 4 |

Tier A @ 1d spans **2019-09-08 → 2026-09-06**, median 2,151 days per series.

The 222 table rows break down as:

| rows | class | status |
|---|---|---|
| 33 | Tier A @ 1d | **may gate capital — the only rows that can** |
| 79 | Tier A @ 4h | real evidence, structurally non-gating |
| 61 | Tier C @ 1d | present but thin — 495 signals *between them*, ~8 each |
| 34 | Tier B @ 1d (proxy) | inspectable, never tradeable at any signal count |
| 15 | Tier C @ 4h | thin and non-gating |
| **222** | | |

The proxy set and the 1d Tier B set are the same 34 listings: Tier B is by definition
proxy-sourced, and every proxy listing is 1d-only.

---

## 4. The matrix

| dimension | values | count | swept by |
|---|---|---|---|
| listing-interval | as above | 222 | — |
| exit variant | V1-SL … V6-MBE1R | 6 | analyzer |
| stop strategy | ATR_OFFSET, RECENT_SWING, RIBBON_OFFSET | 3 | analyzer (post-processed) |
| filter config | NONE, ADX@15/20/25/30, ATR | 6 | **engine replay** |
| signal-type subset | non-empty subsets of 4 entry toggles | 15 | **engine replay** |
| window | train, test, full | 3 | analyzer (split of one trade list) |

**Engine datasets required: 6 × 15 = 90 replays**, plus **one verification replay** (Stage G2) for
91 total. Everything else rides inside them.
**Analyzer runs: 90 × 222 × 6 × 3 ≈ 360,000.** Table rows ≈ 2.5M including attribution. Postgres
is untroubled by that; the engine time is the constraint, which is why Stage A exists.

### Terminology, fixed

The parent plan's 2026-09-05 amendment stands and is restated because it keeps recurring:

- **Stop strategy** — `ATR_OFFSET` / `RECENT_SWING` / `RIBBON_OFFSET`. Where the *initial* stop
  goes. Engine-owned under ADR 0001, but all three prices are emitted on every signal bar, so the
  analyzer can post-process them from a single dataset. **Free dimension.**
- **Exit variant (V1–V6)** — what happens to the stop *after* entry. Analyzer-owned. **Free.**
- **Signal-type subset** — which of the four `entry.*` triggers are enabled. **Costs a replay
  each**, for the reason in §4.1.
- **There is no entry-strategy dimension** in the sense of alternative entry *rules*. EMA Wave has
  one rule with four toggleable triggers.

### 4.1 Why signal type costs a replay — the priority chain

`EmaWaveSignalDetector.kt:267-290` (BUY; SELL at 295-318 is symmetric):

```kotlin
if (config.entry.reversalCandle)     { … return "BULLISH_ENGULFING" / "BULLISH_HAMMER" / "INSIDE_BAR_BREAKOUT" }
if (config.entry.ribbonMidpoint)     { … return "RIBBON_MIDPOINT" }
if (config.entry.ema21Confluence)    { … return "EMA21_CONFLUENCE" }
if (config.entry.volumeConfirmation) { … return "VOLUME_CONFIRMED" }
```

All four toggles are verified **live** — read and gating. This mattered to check: two other
toggles in the same config file (`ema-crossover-exit`, `ribbon-close-exit`) are dead config.

The toggles sit **inside** the chain, so the effect of disabling one is order-dependent:

- Disable **`ema21-confluence`** (3rd) → those bars reach a disabled 4th branch and produce
  nothing. Post-hoc row removal is equivalent, modulo cooldown.
- Disable **`ribbon-midpoint`** or **`reversal-candle`** (earlier) → those bars **fall through and
  can re-fire as a later type**. A bar that was `BULLISH_ENGULFING` becomes `EMA21_CONFLUENCE` and
  still trades.

**The dimension is therefore order-dependent and non-decomposable.** The 15 subsets cannot be
derived from one run by filtering rows. Each needs its own engine dataset.

### 4.2 The eight signal types, and the three that can be acted on

| type | produced by toggle |
|---|---|
| `EMA21_CONFLUENCE` | `ema21-confluence` — ~83% of all signals today |
| `RIBBON_MIDPOINT` | `ribbon-midpoint` |
| `BULLISH_ENGULFING`, `BEARISH_ENGULFING`, `BULLISH_HAMMER`, `BEARISH_HAMMER`, `INSIDE_BAR_BREAKOUT` | `reversal-candle` — all five, all-or-nothing |
| `VOLUME_CONFIRMED` | `volume-confirmation` — ships `false`, **has never appeared in any backtest** |

**Analysis granularity is finer than action granularity.** Results can be attributed to all eight
types, but the engine can only be configured at four toggles. A finding like "engulfing pays,
hammer does not" is not actionable without new Kotlin, and must be reported as such rather than as
a config recommendation.

`volume-confirmation` is the last branch, so enabling it **adds** signals (bars matching no earlier
trigger that pass a volume-spike check). It does not suppress the other types. Sweeping it is what
takes the subset count from 7 to 15, and it is the only dimension in this design with **zero prior
evidence in either direction**.

---

## 5. Pipeline

### Stage A — the cost gate — ✅ **DONE 2026-09-09**

**Result: one full replay takes 69 seconds. The full cross is viable; the multi-config pass is not
needed.**

| | |
|---|---|
| input workload | 719,510 messages across 222 partitions |
| replay wall-clock | **69 s** (lag hit zero between t=63 s and t=70 s) |
| output | 642,217 enriched records |
| 90 replays @ ~95 s incl. JVM start and a safe flush tail | **≈ 2.4 hours**, sequential |

Against the thresholds this stage was created to test — ≤20 min/replay meant "run the full cross"
— 69 seconds is an order of magnitude inside the cheapest bracket.

**Task 7.1 was already done.** `enriched_klines_backtest` holds 640,826 rows with **19,228 signal
bars, and `ew_sl_price` / `ew_sl_atr_price` / `ew_sl_swing_price` / `ew_sl_ribbon_price` populated
on every one of them — zero NULLs.** That cross-checks exactly against the Phase 5 coverage report
(4,913 signals at 1d + 14,315 at 4h = 19,228). The existing dataset is the `NONE · {R,M,E}` cell,
and all three stop strategies come free from it. 89 replays remain, not 90.

All four handoff numbers re-verified before anything was trusted: registry 83/128/222/**112** with
one active version, `enriched_klines_backtest` 640,826, `enriched_klines` 0, `config.instruments`
offset 222.

#### How a replay is invoked

Every relevant setting is env-overridable, so a replay needs no config edit and cannot collide with
the live path:

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21)     # default java is 25 and crashes the daemon
KAFKA_APP_ID=<fresh-per-replay>          \
KAFKA_STATE_DIR=<fresh-per-replay>       \
KAFKA_BACKTEST_OUTPUT_TOPIC=<throwaway>  \
HEALTH_PORT=8181 METRICS_PORT=9191       \
  ./build/install/trading-data-processing-core/bin/trading-data-processing-core
```

A fresh app-id makes the run start from earliest. **Both sink connectors bind exact topic names**
(`enriched.klines` and `enriched.klines.backtest`), not regexes — verified — so a throwaway output
topic is never consumed and the real table cannot be polluted. It was not: the table read 640,826
before and after both timing runs.

#### Two findings that will otherwise cost the sweep

**Zero consumer lag is not a sufficient completion criterion.** Two runs over identical input
produced **642,217** and **642,199** records. The short one was stopped 15 s after lag hit zero, with
`kill -9` five seconds behind a SIGTERM; 18 records were still in the producer pipeline. Lag reaching
zero means *input consumed*, not *output flushed*. The sweep's criterion must be **lag zero AND the
output offset stable across N consecutive polls AND a graceful shutdown that is allowed to finish**.
Silent loss of a handful of records on each of 89 replays is exactly the class of defect this
project keeps meeting.

**`kafka-consumer-groups --describe` puts LAG in column 6, not 5.** Column 5 is LOG-END-OFFSET. An
awk summing `$5` reports the total log size as the lag — a number that never falls, looks
catastrophic, and would have run the harness to its two-hour ceiling on a replay that had actually
finished in 69 seconds.

#### Disk

67 GB free. 89 output topics at ~642 k records each would be tens of GB, so **export each replay's
19,228 signal rows and delete its topic before starting the next**. Candles are identical across
replays — the input never changes — so they are exported **once**, not 90 times. That bounds the
sweep to ~1.7 M signal rows total.

**The multi-config pass is dropped from the plan.** It was the escape hatch for a replay cost that
did not materialise, and building backtest-only Kotlin to save two hours would be work for its own
sake.

### Stage B — analyzer extensions

Three changes in `backtest-analyzer/ema_wave`, all buildable while Stage A runs:

- **B1 `--stop-column`.** `analyze.py:97` reads `sl_price` and nothing else; grep for
  `sl_atr|sl_swing|sl_ribbon` across the repo returns zero hits. The engine emits all three; no
  consumer exists.
- **B2 window split.** Compute metrics over `train`, `test` and `full` from one trade list rather
  than re-running. This is what keeps the holdout free.
- **B3 signal-type attribution.** Today a stdout histogram (`analyze.py:1292`); becomes a reported
  dimension. Secondary to the subset sweep, but it answers a different question — how a type
  performs while *competing* with the others, rather than alone.

### Stage C — filter-fidelity calibration

`EmaWaveSignalDetector.kt:189` returns null when the regime filter rejects a bar; lines 199–200 —
which set `emaWaveLastBuyBar` and `emaWaveLastSignalBar` — are never reached. **A suppressed signal
leaves the cooldown window open**, so a later signal can fire that the unfiltered run never
produced.

With the full cross this is no longer load-bearing for correctness — every filter config gets its
own replay, so every number is engine-truth. It is still worth measuring once, because it tells
future sessions whether a cheap post-hoc filter sweep is ever a legitimate shortcut. **Downgraded
from a blocking gate to a reported finding.**

### Stage D — the replay sweep

90 engine datasets. Every run records `run.registry` (`store`, `csv_path`, `universe_version_id`)
per the Phase 4 handoff §7 — **checked every time**, because without `REGISTRY_DSN` exported a run
silently reads the seed CSV and the numbers are indistinguishable from registry-backed ones.

### Stage E — the analyzer sweep

~360,000 runs into `backtest_result`.

### Stage F — selection, on train only, at six granularities

Rank on **V1-SL**: the engine has no breakeven logic, so V3-BE1R is not expressible (Phase 6
decision 3), and recommending a config the engine cannot run is worthless. The split is a
**time-based holdout**, not random: ~70/30 by date across the common span.

The full matrix holds 6 × 3 × 6 × 15 = **1,620** cells per instrument; fixing the variant to V1-SL
leaves **270** genuinely selectable configurations.

**"Global config" is not one thing.** Selection can be done at any granularity, and which one is
right is an empirical question rather than a matter of taste. So Stage F selects at **six levels**,
each on the training window alone:

| level | configs published | selected using |
|---|---|---|
| L0 — shipped baseline | 1 | nothing — it is what `application.conf` ships today |
| L1 — global | 1 of 270 | every series |
| L2 — per interval | 2 | series at that interval |
| L3 — per family | 5 | crypto, equity, commodity, index, forex |
| L4 — per cluster | 51 | series in that cluster (registry clusters) |
| L5 — per instrument | 222 | that one series alone |

L0 matters. Without it, "our best config beat our second-best config" can be mistaken for a result.
The shipped config is the thing any change actually has to beat.

**This is the step that requires discipline.** L5 means choosing among 270 candidates using a
median of 57 signals — ~40 after the split. That is the exact method that produced the six ADX
overrides now flagged unverified, whose `application.conf` comments claim "PF 1.02 → 2.01" on 1–3
signals. The holdout is what separates this from repeating that mistake, so it is not optional and
**the test window is not consulted during selection at any level**.

### Stage G — out-of-sample portfolio, and the granularity ladder

Report the portfolio on the **test** window using train-selected configs, gated on a
**distribution** across N seeded admission orderings — Phase 6 §4c found an information-free
tie-break moved headline return 7.5× (+130% to +981%) and only 2 of 40 orderings cleared PF 1.5.
A single portfolio number is one draw from something very wide.

Run it **once per granularity level**, all six on the same test window and the same seeds. The
resulting curve is the deliverable:

- Rising through L5 → configuration genuinely varies by instrument, and per-instrument overrides
  earn their complexity.
- Peaking at L2–L4 and falling at L5 → the finer levels are fitting noise, and the peak names the
  right granularity.
- Flat, or below L0 throughout → the sweep found nothing the shipped config does not already have.
  **That is a real and useful outcome**, and far cheaper to discover here than after deployment.

Publish the **train-test gap at every level**. That gap is the overfitting measurement, and its
growth as granularity increases is the clearest available statement of how much the sweep is
fitting noise.

Per the 2026-09-08 decision, **L5 is what gets published to the registry** — every instrument gets
its own config. The ladder does not override that choice; it records whether the choice is paying,
so the question is settled by measurement rather than left open.

**This needs one code change.** `portfolio.py:882` passes a single `VARIANTS[args.variant]` for the
whole run and loads one signal set for every symbol. Heterogeneous configs require `run_portfolio`
to accept a per-symbol config map, and the loader to pull each symbol's signals from *its own*
dataset among the 90.

### Stage G2 — the verification replay

A heterogeneous portfolio is not an analyst's construct. `AppConfig.emaWaveConfigFor` resolves as
`emaWaveOverrides["$symbol:$interval"] ?: emaWaveOverrides[interval] ?: emaWave`, so
per-instrument configuration **is** the deployable system.

That makes it verifiable. Load the L5 selections into `universe_member.strategy_overrides`, run **one more
engine replay** — the 91st — and check its trade set matches the portfolio assembled by merging
per-instrument picks from 90 separate datasets.

- Match → the whole chain is validated end to end: sweep, selection, kebab-case publication,
  registry resolution, engine.
- Mismatch → something in the merge or the publication is wrong, found **before** anything is
  switched on rather than after.

This is also the cheapest available test of the Phase 4 kebab-case trap, which by construction
fails silently: the engine logs its records loaded and its generation counter climbs while every
override quietly no-ops.

### Stage H — publish to the registry

Write D2 to `instrument_best_config`, then to `universe_member.strategy_overrides` as kebab-case jsonb.
`overrides_verified` is set **true only where the config cleared the gate out-of-sample**;
everything else publishes with `false`, exactly as the six ADX overrides do today.

Two traps from Phase 4, both already paid for once:
- **The registry publishes snake_case; HOCON is kebab-case.** `withFallback` does not override
  `regime-filter` with `regime_filter` — it adds an unused key, and every override no-ops while the
  engine logs success. `kebabizeKeys()` exists for this; use it.
- **Typo'd jsonb override keys still merge silently.** `OverrideKeyValidator` covers HOCON keys
  only. Validate what is written.

`registry.enabled`, `enforce-membership` and `forward-signals` all stay `false`. Phase 7 produces
configuration; it does not switch anything on.

### Stage I — the six ADX overrides

Phase 4 decision 1 assigns Phase 7 to re-derive or drop them. At 1d they carry **12 signals between
all six**:

| symbol | 1d signals | 4h signals | 4h tier |
|---|---|---|---|
| XYZ:GOLD | 3 | 43 | A |
| XYZ:SILVER | 3 | 40 | A |
| XYZ:CL | 1 | 34 | A |
| XYZ:BRENTOIL | 2 | 28 | **C** |
| XYZ:COPPER | 1 | 46 | A |
| XYZ:NVDA | 2 | 53 | A |
| **total** | **12** | **244** | |

Re-derived at **4h**, where five of six are Tier A. Report whether the `application.conf` claims
survive the post-Phase-6 cost model — those figures predate both the Phase 3 True Range fix and any
cost model at all.

The five dead override keys (`XYZ:NATGAS/EUR/GBP/JPY/DXY:1d`) are confirmed absent from the
coverage report at **both** intervals — independent corroboration of Phase 4 decision 2. They stay
in `application.conf`; removing them was never authorised.

---

## 6. The two tables

New migration `devops/docker/init-scripts/007-backtest-results.sql` — additive and idempotent like
006, applied by hand. `docker compose down -v` destroys the 640,826-row backfill and is never the
right command here.

### D1 — `backtest_result`

```
backtest_result (
  run_id, symbol, interval,
  -- dimensions
  variant, stop_strategy, filter_mode, filter_threshold,
  entry_toggles,                  -- the subset, e.g. {reversal,ribbon,ema21}
  window,                         -- train | test | full
  signal_type,                    -- NULL = all types aggregated
  -- provenance
  tier, data_source, may_gate_capital, filter_fidelity, costs_modelled,
  -- results
  signals, <the metric set compute_stats() already produces>
)
```

Primary key: `(run_id, symbol, interval, variant, stop_strategy, filter_mode, filter_threshold,
entry_toggles, window, signal_type)`.

The result columns are **`compute_stats()`'s existing output, verbatim** —
`report_json.build_variant_entry:227` embeds that dict unchanged as `metrics`, and the table should
too, so the schema cannot drift from what the analyzer computes. `signals` is added alongside it:
`compute_stats` counts *trades*, and a filter's or toggle's effect shows in the signal count first.

Provenance columns carry decisions rather than describing them:

- **`capital_eligible`** — a **distinct column, not the registry's field**. Verified 2026-09-09:
  `active_universe.may_gate_capital` is derived as `um.tier = 'A' AND l.costs_modelled`, with **no
  interval condition**, so it is `true` for 79 rows at 4h (33 at 1d, 112 total — matching the
  Phase 4 handoff exactly). The registry therefore does **not** encode the Phase 6 decision to drop
  4h, and mirroring its column would have silently admitted every 4h row. `capital_eligible` is
  `may_gate_capital AND interval = '1d'`, giving 33 rows. Both columns are carried so the
  divergence stays visible rather than being quietly reconciled.
- **`filter_fidelity`** ∈ `engine` | `python-posthoc`. Under the full cross every row is `engine`;
  the column exists so that if a later session takes the cheap path, its rows are distinguishable.
- **`signal_type IS NULL`** yields the aggregate; non-null yields attribution within that run.
- **`window`** lets one query ask for in-sample, out-of-sample, or whole-history figures without
  three tables.

### D2 — `instrument_best_config`

```
instrument_best_config (
  run_id, symbol, interval,
  -- the winning configuration
  variant, stop_strategy, filter_mode, filter_threshold, entry_toggles,
  -- the evidence for it
  train_signals, train_profit_factor, train_return_pct,
  test_signals,  test_profit_factor,  test_return_pct,
  train_test_gap,
  granularity_level,              -- L0..L5; L5 rows are what publish to the registry
  rank_within_instrument, candidates_considered,
  -- the gate
  overrides_verified,             -- true ONLY if it cleared the gate out-of-sample
  published_at, universe_version_id
)
```

`candidates_considered` is recorded deliberately: a reader must be able to see that a row is the
best of ~270, which is what makes the holdout necessary rather than pedantic.

`granularity_level` holds all six rungs of the Stage F ladder, so the same table answers both
"what config does this instrument use" (L5) and "was choosing per-instrument the right call"
(compare L0–L5 on the test window). Only L5 rows publish to `universe_member.strategy_overrides`.

This is the table Phase 8 task 8.1 edits and Stage H publishes to
`universe_member.strategy_overrides`.

---

## 7. Explicitly out of scope

**No trailing-SL sweep.** Phase 6 §5 defers engine defects F12 and the gap fill on one non-optional
condition: both are latent only while `trailing-sl.strategy = "NONE"`. Sweeping *initial* stop
strategies is safe — all three are post-processable from columns the engine already emits, with no
engine change. Sweeping trailing modes would require fixing F12 first, and any trailing-SL number
produced before that fix is not measuring the system that would be deployed.

**No live-path engine changes.** `EmaWaveGoldenFileTest` must stay green and the golden CSVs
byte-identical throughout. If the multi-config pass is built, it is a backtest-only path and this
constraint is how it is verified. If the golden file goes red, that is a defect in this phase, not
a stale fixture.

**Nothing gets switched on.** `registry.enabled`, `enforce-membership` and `forward-signals` all
remain `false` at the end of Phase 7.

**No relaxation of `screener.py --write`.** It refuses today because 19 `XYZ:*` HIP-3 sub-dex
listings would go unevaluated. The fix is enumerating sub-dexes, not loosening the guard. Phase 7
does not need `--write`.

---

## 8. Acceptance

1. ~~Replay wall-clock is **measured**~~ — **done 2026-09-09: 69 s/replay, full cross ≈2.4 h.**
2. `backtest_result` holds the swept matrix, every row carrying tier, data source,
   `may_gate_capital`, `filter_fidelity` and `window`.
3. Any single instrument can be inspected across all its swept combinations in one query.
4. `instrument_best_config` holds a per-instrument winning configuration with **train and test
   figures and their gap**, and `overrides_verified` true only where it survived out-of-sample.
5. The train-test gap is published as a headline number **at every granularity level**, whichever
   way it lands. A ladder that peaks below L5, or below L0, is a valid and reportable outcome.
6. The **verification replay** (Stage G2) is run and its result stated: either the engine reproduces
   the merged per-instrument portfolio, or it does not and the discrepancy is explained.
7. The live set is recommended from `may_gate_capital` rows only, ranked on V1-SL, gated on a
   distribution across seeded admission orderings rather than a point estimate.
8. The six ADX overrides are re-derived at 4h. Five are Tier A there and get a measured verdict.
   `XYZ:BRENTOIL` is Tier C at both intervals (28 signals at 4h, 2 at 1d) and may legitimately end
   as "insufficient evidence" — but that must be **stated with its signal count**, not silently
   inherited.
9. `ema-wave-backtest-findings.md` is regenerated from Tier A results only, every number tagged
   with tier, interval, variant, stop strategy, filter, entry subset, window and granularity level.
10. `EmaWaveGoldenFileTest` is green and the golden CSVs are byte-identical.

---

## 9. Decisions settled in session, 2026-09-08

1. **Signal type is a selection dimension, not only an attribution breakdown.** "Entry strategy"
   resolved to the four `entry.*` toggles. Because they sit inside a priority chain (§4.1), the 15
   subsets are not derivable from one run.
2. **`volume-confirmation` is swept**, taking subsets from 7 to 15 and replays from 42 to 90. It
   ships `false` and `VOLUME_CONFIRMED` has never appeared in any backtest, so this is the one
   dimension with no prior evidence in either direction.
3. **Both intervals, 4h tagged evidence-only.** 1d alone measures 33 instruments, all crypto, and
   makes the six ADX overrides unanswerable (12 signals). 4h carries 79 Tier A series and 13,955
   signals across all four families. 4h is swept for evidence and structurally barred from gating
   capital.
4. **Filter dimension is NONE + ADX@15/20/25/30 + ATR.** ATR was verified live, not dead config:
   `EmaWaveSignalDetector.kt:430-434` branches all three modes and `isAtrAboveSma` computes exactly
   what `application.conf:165` claims. `atr` is already stored on both tables.
5. **Per-instrument configuration lives in the database, not config files** — published to
   `universe_member.strategy_overrides`, editable in Phase 8's admin UI. This is ADR 0002's existing design,
   not a new one.
6. **Selection is validated out-of-sample**, and `overrides_verified` gates publication. The
   registry already carries that field for exactly this reason.
7. **Replay cost is measured before the sweep width is committed** (Stage A).
8. **Selection runs at six granularities, not one** (L0 shipped baseline → L5 per instrument).
   "Global config" is not a single thing; which granularity is right is measurable, so it gets
   measured rather than argued. L0 is included so a result cannot be "our best config beat our
   second-best".
9. **Every instrument gets its own config at L5**, published to the registry. The ladder records
   whether that is paying rather than gating whether it happens.
10. **A 91st verification replay** confirms the engine reproduces the merged per-instrument
    portfolio — the cheapest test of the silently-failing kebab-case publication trap.

---

## 10. Risks

| risk | handling |
|---|---|
| ~~90 replays turn out to cost a week~~ | **Retired 2026-09-09.** Measured at 69 s/replay — the full cross is ≈2.4 h |
| A replay is stopped before its output flushes | Completion = lag zero **and** stable output offset **and** graceful shutdown; measured cost of getting this wrong is 18 lost records per replay |
| Per-instrument selection fits noise — ~270 configs against a median 57 signals | Time-based holdout; `overrides_verified` false unless it survives; train-test gap published |
| 95 of 128 1d rows are statistically empty | Tagged by tier; the selection rule reads `may_gate_capital` only |
| A 4h row is later read as tradeable | Enforced false in the schema, not documented in prose |
| A sweep silently reads the seed CSV | `run.registry` checked on every run |
| Registry overrides silently no-op | snake_case vs kebab-case — `kebabizeKeys()`, and validate written keys |
| A multi-config pass changes live behaviour | Backtest-only path; golden file green and byte-identical is the test |
| An agent reports a plausible but wrong finding | Verify every load-bearing claim in the main loop. This session already caught two — a scout reported the analyzer had no ADX logic (`indicators.py` holds a validated port), and an earlier reading of the priority chain was corrected by checking the source |

---

## 11. Open questions

- ~~Replay wall-clock~~ — **answered 2026-09-09: 69 s.** Full cross ≈2.4 h.
- **The train/test split point.** ~70/30 by date is the intent; the exact date and whether it is a
  single holdout or walk-forward is unfixed. Walk-forward is more honest and more expensive.
- **The ranking metric for Stage F selection.** PF is more stable than return (Phase 6 §4c: PF
  spread 1.16–1.57 against a 7.5× return spread), which argues for PF — but a minimum trade count
  is needed alongside it or thin cells win by luck. The same metric must be used at all six
  granularity levels or the ladder compares nothing.
- **What to do if the ladder peaks below L5.** The decision is to publish L5 regardless; if the
  measurement contradicts it, that is a decision to revisit with evidence in hand, not a licence
  to silently publish a different level.
- **Whether the ADX ladder's four thresholds are the right four.** Inherited from Phase 6's
  portfolio sweep; no per-instrument evidence exists yet.

---

## 12. What changed in revision 2

| was | now | why |
|---|---|---|
| signal type = attribution breakdown | signal type = **selection dimension**, 15 subsets | attribution answers "which types were profitable in the mixed run"; it cannot answer "should I turn this one off", because in single-position variants removing a type changes which trades open at all |
| 6 engine datasets | **90** | the priority chain (§4.1) makes subsets non-decomposable |
| calibration was a blocking gate | **replay cost** is the blocking gate; calibration is a reported finding | with a full cross every row is engine-truth, so post-hoc fidelity stops being load-bearing |
| one results table | **two** — results, and per-instrument best config | per-instrument configuration moves out of `application.conf` into the registry |
| no holdout | **time-based train/test split**, `overrides_verified` gates publication | per-instrument selection over ~270 configs on ~57 signals is how the six unverified ADX overrides were produced |
| — | multi-config engine pass named as a conditional option | 90 sequential replays may not be viable; this is the escape hatch, gated on measurement |
| selection at one granularity | **six-level granularity ladder**, L0 shipped baseline → L5 per instrument | "global config" is not one thing; the right granularity is an empirical question and the ladder answers it out-of-sample at no extra sweep cost |
| portfolio assumed homogeneous | **per-symbol config map**, plus a 91st verification replay | `portfolio.py:882` passes one variant for every symbol; and since `emaWaveConfigFor` resolves per symbol:interval, the heterogeneous portfolio is the deployable system and can be checked against the engine directly |
