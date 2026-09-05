# Phase 3 test plan — Signal Engine strategy maths

Date: 2026-09-04
Task 3.1 of `2026-09-02-universe-scale-up-plan.md`.
Scope: `AdxCalculator`, `EmaWaveCalculator`, `EmaWaveSignalDetector`, plus the EMA Wave
SL/trailing-SL maths that lives in `IndicatorProcessor`.

## 0. What this plan is for

The change-set carries ~660 lines of untested strategy maths, and Phase 4 rewrites
`AppConfig` underneath it. The tests exist to make Phase 4 *unable* to change signal
behaviour silently. So the bar is: **pin the behaviour that decides whether a signal
fires and at what price**, not to maximise coverage.

Priority order, highest first:

1. Maths that is checkable against an external reference (ADX/Wilder, EMA seeding).
2. State transitions whose off-by-one decides a signal (crossover hold, trend confirm, cooldown).
3. Early-return paths that skip a state update (these are where the real defects are).
4. Everything else.

## 1. Findings from reading the code

Verified on 2026-09-04 by reading the source, not from memory.

### F1 — True Range is computed from the *current* bar's close. Confirmed defect.

`RsiCalculator.calculate()` reads `state.rsiPrevClose` and then immediately overwrites it
with the current bar's close (`RsiCalculator.kt:18-19`). RSI runs first in the bar pipeline
(`IndicatorProcessor.kt:257`). `AtrCalculator` (`:269`) and `AdxCalculator` (`:283`) both run
afterwards and both read `state.rsiPrevClose` as "the previous close"
(`AtrCalculator.kt:22`, `AdxCalculator.kt:40`).

By then it holds **this bar's** close. Since `low <= close <= high`, both gap terms collapse:

```
|high - close| <= high - low
|low  - close| <= high - low
=> TR == high - low, always
```

True Range is therefore permanently equal to the intrabar range, and the gap component is
never captured. This affects:

- **ATR** — every ATR value is an SMA of `high - low`. ATR feeds Divergence+Momentum SL/TP
  (`computeStopLoss`, `computeTakeProfit`), the EMA Wave `ATR_OFFSET` initial SL, the
  `RIBBON_TRAIL`/`CHANDELIER` trailing stops, and the ATR regime filter.
- **ADX** — the smoothed TR is the denominator of +DI/-DI, so understating it inflates DI,
  DX and ADX whenever a bar gaps.

**Correction (2026-09-04, from the task 3.7 review): F1 does not affect ADX at all.**
In `DX = 100·|+DI − −DI| / (+DI + −DI)`, the smoothed TR is a common factor of both `+DI` and
`−DI` and cancels exactly, so `DX` — and therefore `state.adxValue`, the only ADX quantity the
regime filter reads — is invariant to TR. Verified numerically: DX is identical to 1e-14 across
TR values spanning four orders of magnitude. F1's blast radius is **ATR only**. What moves ADX
is F2, the warmup off-by-one. The D8 decision below still stands on the ATR half of the
argument; its ADX half was wrong.

The ATR blast radius is worst on gapping instruments. `application.conf` turns
`regime-filter.mode = "ADX"` on for exactly those: `XYZ:GOLD:1d`, `XYZ:SILVER:1d`, `XYZ:CL:1d`, `XYZ:BRENTOIL:1d`,
`XYZ:COPPER:1d`, `XYZ:NATGAS:1d`, `XYZ:EUR:1d`, `XYZ:GBP:1d`, `XYZ:JPY:1d`, `XYZ:DXY:1d`.

The ATR half is **pre-existing** (`AtrCalculator` is committed and unmodified). The ADX half
is **new, unreleased code**. Disposition is decision D8 below.

### F2 — ADX warmup is one sample short of Wilder. Confirmed off-by-one.

`AdxCalculator.kt:32-37`: the first bar sets `adxWarmupCount = 1` and returns without
accumulating (correct — no previous high/low yet). The second bar increments to 2 and
accumulates its first DM/TR sample. So at `adxWarmupCount == period` the accumulator holds
`period - 1` samples, not `period`. The first DX (`:62-66`) is therefore computed one bar
early from one sample too few, and the first ADX seed (`:85-86`) inherits it.

Reference behaviour: with bars 1..15 you have 14 DM/TR samples, first smoothed value at
bar 15, first ADX at bar 28. This code produces them at bar 14 and bar 27.

The error decays exponentially and is immaterial after ~3× period bars. It is material for
short series — which is precisely the Tier C / new-listing case in the scale-up.

### F3 — `emaWavePrevInsideBar` is not updated when a signal fires. Confirmed defect.

`EmaWaveSignalDetector.kt:70-71` updates the inside-bar flag on the fall-through path only.
The BUY and SELL branches return at `:63` and `:67` before reaching it, as do the disabled
(`:34`) and not-warmed-up (`:40`) guards. After any signal bar the flag keeps its previous
value, so the next bar's `INSIDE_BAR_BREAKOUT` trigger is evaluated against stale state.

### F4 — resetting `emaWaveBarsAboveRibbon` after a signal does nothing. Logic smell.

`:206` / `:255` reset the trend counters after a signal, apparently to force a fresh
trend confirmation. But `updateTrendTracking`'s `else` branch (`:92`) *preserves* the current
trend whenever neither counter reaches `minBarsAboveBelow`. So the trend stays `BULLISH`
regardless of the reset, and only the cooldown actually gates re-entry.

### F5 — the ATR regime filter and the ribbon-slope check both fail open.

`isAtrAboveSma` returns `true` when ATR is NaN (`:431`) or when the buffer is short (`:432`).
`isRibbonSlopingUp`/`Down` return `true` when history is short (`:442`, `:449`). Warmup
therefore *passes* filters rather than suppressing signals. Intended or not, it must be pinned.

### F6 — no exit signal can fire under the default config. Scope finding, not a Phase 3 fix.

The only exit path in the engine is the trailing-SL hit in `updateEmaWavePosition`
(`IndicatorProcessor.kt:774-788`), and `updateEmaWavePosition` returns early when
`trailing-sl.strategy == "NONE"` (`:118` of the function) — which is the configured default.
Meanwhile `exit { ema-crossover-exit = true, ribbon-close-exit = true }` is configured but
unimplemented, and `state.emaWaveBarsInsideRibbon` is written by the detector (`:160`, `:162`)
and **never read anywhere**.

So the engine today emits BUY/SELL only. CONTEXT.md's Signal definition and the
"V3-BE1R + exits" go-live policy both assume exits exist. This is a Phase 4/6 gap; Phase 3
records it and pins the current behaviour.

### F7 — trailing SL is moved using the same bar it is then tested against. Intrabar look-ahead.

`updateEmaWavePosition` folds `candle.high`/`candle.low` into
`emaWaveHighestHighSinceEntry`/`LowestLowSinceEntry` (`:110-115` of the function), computes
the candidate stop from those extremes, and *then* tests `candle.low <= trailSl` (`:769`).
For `CHANDELIER` the stop is derived from this bar's own high and then checked against this
bar's low. No stop could have sat at that level during the bar.

This is the engine-side twin of the simulator bias in plan section 3.2. Also note the entry
bar returns at `:102` before any stop check — the same "SL never checked on a signal bar"
defect. Pin as characterisation; fixing belongs with the Phase 6 cost/fill rebuild.

### F8 — an EMA can be poisoned to permanent NaN by a period change.

`EmaWaveCalculator.computeSingleEma` (`:93-101`) seeds only when
`warmupCount == period && currentEma.isNaN()`. If restored state has
`warmupCount > period` while the EMA is still NaN — reachable when a per-symbol override
changes `ribbon-period` against an existing RocksDB state — the second branch runs
`value * k + NaN * (1 - k)` and the EMA is NaN forever. Phase 4 makes periods
registry-driven, so this becomes reachable by configuration.

### Dismissed

- *`adxDxBuffer` does not survive serialization* — **false**. `IndicatorStateSerde`
  (`state/StateSerdes.kt`) is Jackson over a `data class`; `MutableList<Double>` round-trips
  as a JSON array with its contents.
- *Ordering of `prevOpen/prevHigh/prevLow/prevClose` vs. the detector* — **correct as
  written**. They are assigned at `IndicatorProcessor.kt:342-345`, after the detector runs
  at `:325`, so the detector sees bar N-1. Likewise `emaWavePrevEma8/21` are captured at
  `:276-277` before `EmaWaveCalculator` updates the EMAs at `:280`.
- *NaN guards after comparisons in `:70-71`* — redundant but harmless; NaN comparisons are
  already false.

## 2. Decisions

| # | Decision |
|---|---|
| D8 | **F1 (True Range) is fixed for both ATR and ADX in Phase 3.** Decided 2026-09-04. Both calculators switch from `state.rsiPrevClose` to `state.prevClose`, which `IndicatorProcessor` already maintains correctly at end-of-bar (`:343`). Consequence, accepted: every ATR value changes, so all Divergence+Momentum and EMA Wave SL/TP prices move and previously published backtest numbers for both strategies are superseded. Rationale: no later phase owns this — Phase 6 rebuilds the *Python simulator*, not the Kotlin engine — and Phase 5 loads ~40 gapping equity/commodity perps whose stops derive from ATR, so a known-wrong ATR would feed the capital-gating backtest session. (Note: the ADX half of this rationale, as originally written, was mathematically wrong — see the correction in F1.) Fixing it now also means the Phase 3 golden file is minted on final maths and stays a clean control for Phase 4. |
| D9 | F2 (ADX warmup off-by-one) is **fixed** as part of 3.2. It is new, unreleased code and it has no consumers whose numbers would move. |
| D10 | F3 (`emaWavePrevInsideBar`) is **fixed** as part of 3.4 — move the update above the signal branches. It is a plain state-update bug in new code. |
| D11 | F4, F5, F6, F7, F8 are **characterised, not fixed**, in Phase 3. Each gets a test that pins today's behaviour plus a `// KNOWN:` comment pointing at this document. Fixing them changes signal counts and belongs with Phase 6, where the numbers get re-baselined anyway. |
| D12 | The golden file (3.5) is minted **after** every maths change in this phase, never before. |

## 3. Task specs

### 3.2 — `AdxCalculatorTest`

Reference series: hand-computed Wilder ADX over a fixed 40-bar OHLC series committed as a
test fixture. Assert +DI, -DI and ADX to 1e-6 at the warmup boundary and at three later bars.

Must pin:
- first bar returns without producing DM (no previous high/low),
- the warmup boundary bar at which the first DX and the first ADX appear,
- `+DM`/`-DM` exclusivity: `upMove > downMove && upMove > 0`, both zero on an inside bar,
- Wilder recursion `smoothed = smoothed - smoothed/period + current`,
- ADX seed is the mean of the first `period` DX values, then `(adx*(p-1) + dx)/p`,
- `computeDx` returns 0.0 when smoothed TR is 0 and when `+DI + -DI` is 0,
- `adxDxBuffer` never exceeds `period`.

### 3.3 — `EmaWaveCalculatorTest`

Must pin:
- all five EMAs are NaN before their own period is reached, independently (the 8-EMA is live
  while the 34-EMA is still NaN),
- the seed value equals the SMA of the first `period` inputs, exactly,
- the first recursive value equals `value*k + seed*(1-k)` with `k = 2/(period+1)`,
- the three ribbon EMAs consume high / close / low respectively and do not cross-contaminate,
- F8: a state with `warmupCount > period` and a NaN EMA yields NaN forever (characterisation
  test, `// KNOWN:` comment).

### 3.4 — `EmaWaveSignalDetectorTest`

One test per pipeline step. Drive the detector directly with a hand-built `IndicatorState`
so each condition is isolated; do not go through the topology.

Must pin:
- warmup guard: any of the five EMAs NaN ⇒ empty result **and no state mutation**,
- trend confirmation needs `minBarsAboveBelow` consecutive closes beyond the ribbon; a close
  *inside* the ribbon neither increments nor resets,
- trend is preserved during a pullback (the `else` branch),
- crossover: `barsSinceCrossover == 1` on the crossover bar itself, so
  `crossoverHoldBars = 3` first passes two bars later. **Pin this off-by-one explicitly.**
- a broken crossover resets direction to `NONE` and the counter to 0,
- each entry trigger in isolation, and the priority order when several fire:
  engulfing → hammer → inside-bar-breakout → ribbon-midpoint → ema21-confluence → volume,
- a disabled trigger group never fires,
- zero-body candle is not a hammer (`upperWick < body` is unsatisfiable at `body == 0`),
- regime filter: `NONE` passes; `ADX` needs non-NaN `adxValue > threshold`; `ATR` fails open
  on short buffer (F5),
- ribbon slope fails open on short history (F5),
- cooldown: per-direction and global, `lastBar < 0` always passes,
- F3: after the fix, `emaWavePrevInsideBar` is updated on the signal path too,
- F4: characterisation — trend survives the post-signal counter reset (`// KNOWN:`).

### 3.4b — Micrometer JVM binders

`metrics/MetricsServer.kt`: bind `JvmMemoryMetrics`, `JvmGcMetrics`, `JvmHeapPressureMetrics`,
`JvmThreadMetrics`, `ClassLoaderMetrics`, `ProcessorMetrics`, `UptimeMetrics`. Copy the block
from `binance-kafka-producer`'s `AppMetrics.kt`. No test required beyond the suite still passing.

### 3.5 — Golden-file test

A fixed BTCUSDT 4h slice in, an exact signal set out. Mint **after** 3.2/3.3/3.4 land.
Fixture must be small enough to read in a diff and committed alongside the test.

## 4. Out of scope for Phase 3

- Implementing exits (F6).
- Fixing intrabar look-ahead in trailing SL (F7).
- Fixing the trend-reset no-op (F4) or the fail-open filters (F5).
- Any change to `forward-signals`, which stays `false`.

## 5. Execution notes (added during Phase 3)

### Build environment

`java` on this machine resolves to Corretto 25 with `JAVA_HOME` unset, while the project
declares `jvmToolchain(21)`. The Kotlin compiler daemon crashes on that combination
(`IllegalArgumentException: 25.0.3` in `JavaVersion.parse`, or a `CoreJrtFileSystem` ICE).
Every Gradle invocation in this repo needs:

```
export JAVA_HOME=/Users/stitch80/Library/Java/JavaVirtualMachines/corretto-21.0.11/Contents/Home
```

A stale daemon started under JDK 25 survives the fix — `./gradlew --stop` first.

### Golden fixture (task 3.5)

Input slice committed at
`trading-data-processing-core/src/test/resources/golden/btcusdt_4h_slice.csv`:
400 BTCUSDT 4h bars, `2024-01-01 00:00` → `2024-03-07 12:00`, 23 KB, cut from
`backtest-analyzer/ema_wave/candles_4h.csv`. Columns `open_time,open,high,low,close` — the
source has no volume column, which is harmless because `entry.volume-confirmation = false`.

Config resolution for the slice: `src/main/resources/symbols/BTCUSDT.conf` overrides only the
**divergence** `signal` section (`BTCUSDT:1h`, `BTCUSDT:4h` stop-loss and `max-ema-gap-pct`).
It sets nothing under `ema-wave`, and there is no `ema-wave.overrides` key matching BTCUSDT,
so EMA Wave runs on defaults: `regime-filter.mode = "NONE"` and `trailing-sl.strategy = "NONE"`.

Two consequences for the golden test:

1. `AdxCalculator` is never constructed for this slice (`IndicatorProcessor.kt:103-104` builds it
   only when the mode is `"ADX"`), so the default case gives the ADX path **no** end-to-end
   coverage. Add a **second** golden case running the same slice through a config whose
   `regime-filter.mode` is `"ADX"`, so the highest-risk maths is covered end to end and not only
   by its unit test.
2. With `trailing-sl.strategy = "NONE"`, `updateEmaWavePosition` returns before any exit check,
   so the expected output contains BUY/SELL only — no `EXIT_*` rows. That is finding F6, and the
   golden file records it rather than hiding it.

The test must drive `IndicatorProcessor` through `MockProcessorContext` — the harness in
`src/test/kotlin/com/stitch80/processing/topology/IndicatorProcessorHtfObservabilityTest.kt`
already does this with the real `AppConfig.load()`. Driving the calculator and detector directly
would not exercise config resolution, which is exactly what Phase 4 rewrites.

## 6. Findings from the task 3.7 review (2026-09-04)

Fixed in Phase 3: the engulfing predicate (F9), the override-key validator (F10), and four
vacuous tests. Corrected in this document: F1's ADX rationale. Everything below is **recorded
and deferred** — none of it blocks the branch, and each would change behaviour that Phase 6/7
re-baselines anyway.

### F9 — `isBullishEngulfing` / `isBearishEngulfing` never checked the previous candle's colour. FIXED.

`EmaWaveSignalDetector.kt:323-335`. The predicate was `close > prevOpen && open < prevClose &&
close > open`, which any small bullish candle nested inside a previous *bullish* body satisfies.
The single `BULLISH_ENGULFING` row in the first golden baseline (bar `2024-02-07 12:00Z`) had a
bullish predecessor — a continuation candle labelled a reversal. Because the reversal-candle
group is evaluated first, a false engulfing both mislabels `signalType` and can create a signal
where no genuine trigger fired. Both predicates now require the previous candle to be the
opposite colour, and the golden files were re-minted.

### F10 — `OverrideKeyValidator` certified overrides the runtime then ignored. FIXED.

`OverrideKeyValidator.kt:51` validated a key by normalising it to topic form
(`lowercase()`, `:`→`_`), but `AppConfig.emaWaveConfigFor` does an exact, case-sensitive map
lookup on the wire symbol. `btcusdt:4h` passed validation and never matched at runtime — the
precise failure the validator exists to prevent, and the one about to be trusted across 94
listings. It now reports case and separator mismatches with the canonical form.

### F11 — `RECENT_SWING` stop-loss does not read swings. Deferred.

`IndicatorProcessor.kt:659-681` scans `state.pivotCandleBuffer`, which `PivotDetector.kt:33-35`
maintains as a raw rolling window of the last `pivotLeft + pivotRight + 1` = 11 candles — not
confirmed pivots. So `stop-loss.swing-lookback = 10` is silently capped at 11, and
`minByOrNull { it.low }` picks the *lowest* low, i.e. systematically the widest available stop,
not the "nearest swing" its docstring claims. `swing-confirm-bars` is parsed and never read.
Switching any listing to `RECENT_SWING` would produce stops materially wider than the backtest
that justified the choice. Not reachable today: the default is `ATR_OFFSET`.

### F12 — a reversal overwrites an open position with no exit and no stop check. Deferred.

`IndicatorProcessor.kt:721-731`. A BUY arriving while `emaWaveActivePosition == "SHORT"`
overwrites entry price, extremes and trail SL, then returns before the SL-hit block at `:766`.
No `EXIT_SHORT` is emitted, so a Trade Simulator sees SELL→BUY with no exit event. Latent only
because F6 returns earlier under `trailing-sl.strategy = "NONE"`; it goes live the moment
trailing SL is enabled for the go-live policy. **Fix this before enabling trailing SL.**

### F13 — the buffered path rewrites the whole state object on every unclosed tick. Deferred.

`IndicatorProcessor.kt:232`. Hyperliquid's producer emits `isClosed=false` unconditionally, so
each WebSocket update Jackson-serialises the full `IndicatorState` — which this change-set
nearly doubled. At Phase 5's scale that is a multi-KB store write plus a changelog record per
tick per key. Worth measuring during the Phase 5 backfill, which is the first real load test.

### F14 — warmup reset is defeated on the buffered path. Deferred.

`IndicatorProcessor.kt:199` loads state *before* `processClosedCandle` runs, so
`shouldSkipForWarmup`'s `stateStore.delete` is undone by the `put` at `:232` writing the
pre-delete object back. Unreachable today only because `WarmupService` emits `isClosed=true`.
Separately, `:218` passes the *new* candle's record while processing the *previous* candle's
payload, so forwarded records carry a timestamp one bar ahead.

### Smaller items

- `CopartitionValidator.kt:71-74`: a symbol whose HTF topic does not exist yet passes trivially
  as a single-topic group, then broker auto-creation drifts it and the HTF veto dies silently.
  `:48`: a matched topic with no interval segment collapses groups and can halt startup falsely.
  Neither validator's `AdminClient` entry point has test coverage.
- Dead state and unread config: `emaWavePositionCount`, `emaWavePrevSwingSl`, `emaWaveInPullback`,
  `emaWavePullbackBar`; `chandelier-lookback`, `swing-confirm-bars`, the whole `pyramiding`
  block. `CHANDELIER` uses highest-high-since-entry rather than the configured 22-bar lookback,
  so that key is not merely unread, it is misleading.
- `trend.crossover-hold-bars` means N−1 bars after the crossover bar (pinned by test). Phase 4
  makes these registry-driven; a key whose name overstates its effect by one will bite.
- When ATR is NaN, `computeEmaWaveStopLoss` returns a signal with `slPrice = null` and
  `updateEmaWavePosition` opens a position with a NaN stop rather than suppressing the signal.
  Unreachable at `atr.length = 14`, reachable if ATR length is ever raised.
- The golden test reads the enriched sink only, so `forwardSignal` for EMA Wave has no
  end-to-end coverage before the day someone flips `forward-signals` to true.
- `Main.kt`'s `COPARTITION_CHECK` is an env-only bypass of a safety check; every other toggle in
  this repo is HOCON with `${?VAR}`.
- F8's eventual fix cannot simply re-seed from `sum / period`: by the time the poisoning is
  reachable the sums are far past `period`. It needs a rolling window or an explicit reset.

### Decision recorded — EMA21 Confluence naming (2026-09-04)

The trigger is a half-plane (`close <= EMA(21)` for BUY), not the proximity test that
`CONTEXT.md`, `docs/ema-wave-strategy.md` and the config comment described. Decision: **fix the
prose, keep the maths** — the half-plane is a coherent "pullback reached the level" rule and it
produced every EMA Wave number the project has. Docs corrected 2026-09-04. The emitted
`signalType` string stays `EMA21_CONFLUENCE`: renaming it would break joins against existing
`enriched_klines.ew_signal_type` rows and the Python analyzers, which is a data-contract change
that does not belong in a phase whose job is to land the branch without moving behaviour.
