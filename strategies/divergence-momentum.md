# Divergence+Momentum Strategy

**Status: removed from the live engine on 2026-09-05.** The project is consolidating the engine on a single strategy (EMA Wave) so the codebase carries one signal path instead of two. Divergence+Momentum (D+M) source is preserved verbatim in [`divergence-momentum/src-snapshot/`](divergence-momentum/src-snapshot/), copied at commit `1538265daf0a9e25887b8ec705719f46e7b3ff89` (branch `develop`) of `trading-data-processing-core`, so it can be rebuilt as a standalone module later without digging through git history. This document is the reference for that rebuild.

---

## Overview

Divergence+Momentum looks for a stalling move — price pressing to a new high or low that RSI does not confirm — and uses a stochastic %K/%D crossover to time the entry. A trigger (a confirmed RSI divergence, or, depending on config, a plain RSI extreme) opens a **setup window** that stays open for a configurable number of bars while the strategy waits for a stochastic crossover plus several confirmation filters (an EMA-gap trend filter, an optional Awesome-Oscillator confirmation, two cooldowns, and an RSI-direction check) to all line up on the same bar.

**Key difference from EMA Wave**: D+M has no live position tracking. EMA Wave's `updateEmaWavePosition()` runs every bar, trails the stop, and emits `EXIT_LONG`/`EXIT_SHORT` signals when it's hit. D+M has no equivalent — `computeStopLoss()`/`computeTakeProfit()` run once, at the bar the signal fires, and record static SL/TP price levels on the signal itself. Nothing in the engine ever checks whether those levels were later hit; that simulation is left entirely to downstream consumers (`StopLossBacktestTest.kt` and the `backtest-analyzer` project both do this independently, from the recorded signal + SL/TP prices).

D+M is also the older of the two strategies and has no master on/off switch in config (`SignalConfig` has no `enabled` field, unlike `EmaWaveConfig`) — it runs for every symbol/interval the processor sees; removal is a code change, not a config flip.

---

## Signal Pipeline

Each closed candle runs through `IndicatorProcessor.processClosedCandle()` (`IndicatorProcessor.kt:241-366`). D+M's portion:

**Every bar, unconditionally:**

1. **Indicators computed** — RSI, EMA(20)/EMA(50), Stochastic %K/%D, Awesome Oscillator, ATR — shared calculators (`IndicatorProcessor.kt:256-269`).
2. **Pivot detection** — `PivotDetector.detect()` (`PivotDetector.kt:31`), called at `IndicatorProcessor.kt:309`. Pushes the candle into an 11-candle rolling buffer (default `pivotLeftBars=5, pivotRightBars=5`; buffer size = left+right+1) and, once full, tests whether the **center** candle is a pivot — on price AND on RSI, at the same relative buffer position, simultaneously (`PivotDetector.kt:75`, `84`; comparisons in `isPivotLow`/`isPivotHigh`, lines `94`/`105`). `state.lastLow*/prevLow*` (or `...High*`) only update when both series pivot together — a price swing with no matching RSI pivot at that index is silently dropped from divergence tracking. Confirmation necessarily lags the actual pivot bar by `pivotRightBars` (5) bars.
3. **Divergence detection** — `DivergenceDetector.detect()` (`DivergenceDetector.kt:26`), called at `IndicatorProcessor.kt:312`. Compares the two most recent confirmed low pivots and the two most recent confirmed high pivots (see "Divergence Definitions" below) and returns four independent booleans: regular bullish, regular bearish, hidden bullish, hidden bearish.

**Then `IndicatorProcessor.detectSignal()`** (`IndicatorProcessor.kt:501-546`, called at line `315`):

4. **Pending-veto re-check, first** — `checkPendingVeto()` (`IndicatorProcessor.kt:451`, called at line `508`). If a signal from an earlier bar is waiting on the HTF condition to clear, it's re-tested here. If it now resolves to a real signal, that signal is returned immediately for this bar and steps 5-7 are skipped. If it's still pending (or absent), execution falls through to fresh detection in the same bar — the pending check does not by itself suppress a fresh trigger.
5. **Fresh detection** — `SignalDetector.detect()` (`SignalDetector.kt:37`), in four phases:
   - **a. Trend** (`SignalDetector.kt:110`) — `uptrend = ema20 > ema50`, `downtrend = ema20 < ema50` (both require non-NaN EMAs).
   - **b. Trigger evaluation** (`SignalDetector.kt:120-149`) — a BUY trigger is `regular bullish divergence` OR (`use-hidden-divergences=true` AND `hidden bullish divergence` AND uptrend) (`SignalDetector.kt:151-153`), OR an RSI momentum trigger: RSI oversold or rebounding from overbought (`SignalDetector.kt:159-163`). SELL mirrors it (`155-157`, `165-169`). Whether divergence alone, momentum alone, or either opens the setup depends on `signal.mode` (`SignalDetector.kt:171-176`; default `"Divergence+Momentum"` = either).
   - **c. Setup window open/expire** (`updateSetupWindows`/`expireSetupWindows`, `SignalDetector.kt:180`, `195`) — a trigger opens a window of `divergence.valid-window-bars` (20) bars and records which trigger type opened it (`"DIVERGENCE"`, `"HIDDEN_DIVERGENCE"`, or `"MOMENTUM"`); a window not resolved by its expiry bar is discarded.
   - **d. Signal-bar gates** (`checkBuySignal`/`checkSellSignal`, `SignalDetector.kt:238`, `259`) — while a window is open, ALL of the following must hold on the *same* bar:
     - EMA-gap filter — `isEmaGapAcceptable()` (`SignalDetector.kt:289`): blocks BUY when `(ema20-ema50)/ema50*100 < -maxEmaGapPct`, blocks SELL when `> +maxEmaGapPct`. Disabled by default (`max-ema-gap-pct=0`); some symbol overrides enable it.
     - AO confirmation — `isAoConfirmed()` (`SignalDetector.kt:297`): disabled by default, always passes.
     - Stochastic trigger — `isStochBuyTriggered()`/`isStochSellTriggered()` (`SignalDetector.kt:306`, `310`): a %K/%D crossover in the trigger's favor, with %K on the correct side of `buy-k-max`/`sell-k-min` and still moving that direction.
     - Same-direction cooldown — `isCooldownExpired()` (`SignalDetector.kt:314`): `stoch-trigger.cooldown-bars` (24) bars since the last same-direction signal.
     - Cross-direction cooldown — `isGlobalCooldownExpired()` (`SignalDetector.kt:318`): `stoch-trigger.global-cooldown-bars` (18) bars since the last signal of either direction.
     - Reversal confirmation — `isReversalConfirmedBuy()`/`Sell()` (`SignalDetector.kt:321`, `332`): RSI must be rising (BUY) / falling (SELL) vs. the prior bar or the one before it; if the window was opened by momentum alone (no divergence trigger), price action must also confirm — close beyond open, or a new local low/high beyond the previous bar.
6. **HTF veto** — `applyHtfVeto()` (`IndicatorProcessor.kt:378`, applied at line `533`) — tests whatever step 5 produced against higher-timeframe state (see below).
7. **Defer if vetoed** — `deferVetoedSignal()` (`IndicatorProcessor.kt:554`): a fresh signal that fails the HTF veto is not dropped. It's stashed in `state.pendingVeto*` fields and retried by step 4 on subsequent bars until the HTF condition clears (fires late, keeping its original trigger type), the original setup window's expiry bar passes (discarded), or a new signal fires normally (replaces it).

**Finally, only if a signal survived:**

8. **SL/TP attach** — `computeStopLoss()` (`IndicatorProcessor.kt:880`) then `computeTakeProfit()` (`IndicatorProcessor.kt:935`) — call order matters, see below.
9. **Forward** — the enriched record (all indicator values) is always forwarded; the signal itself is forwarded to the signals topic only on BUY/SELL, and only if the candle is recent enough (`forwardSignal()`, `IndicatorProcessor.kt:576-591`).

---

## Indicators It Needs

| Indicator | Params (default) | Config path | Shared with EMA Wave? |
|---|---|---|---|
| RSI | length 14 | `indicators.rsi.length` | No — D+M-only (`rsi` enriched column) |
| Stochastic %K/%D | K=14, D=3, smooth=3 | `indicators.stochastic` | No — D+M-only (`stochK`/`stochD` columns) |
| Awesome Oscillator | fast=5, slow=34 | `indicators.ao` | No — D+M-only (`ao` column); consumption is disabled by default (`ao-confirmation.enabled=false`) |
| EMA(20) / EMA(50) | 20 / 50 | `indicators.ema` | No — D+M-only (`ema20`/`ema50` columns). Distinct from EMA Wave's own ribbon EMAs (34/8/21, stored as `emaWave34*`/`emaWave8`/`emaWave21`) |
| ATR(14) | length 14 | `indicators.atr.length` | **Yes** — both strategies genuinely consume it (D+M: `ATR`/`TIME_DECAY` SL, `ATR`/`RR_RATIO`-fallback TP; EMA Wave: `ATR_OFFSET` SL, trailing SL, regime filter). Stays after D+M removal. |
| ADX | `regime-filter.adx-period` (14) | `ema-wave.regime-filter` | Computed and consumed by EMA Wave only — D+M never reads it. Stays in the enriched schema because EMA Wave's regime filter needs it, not because D+M shares it. |

---

## Divergence Definitions

All four types compare the two most recent *confirmed* pivots of the relevant kind (`DivergenceDetector.kt:26-97`). "Confirmed" means the joint price+RSI pivot rule in `PivotDetector` above — not simply the two most recent local extremes.

| Type | Price condition (last pivot vs. previous pivot) | RSI condition | Extra gate |
|---|---|---|---|
| Regular bullish | `lastLow < prevLow` | `lastLowRsi > prevLowRsi` | `lastLowRsi <= momentum.buyRsiMax` (35) |
| Regular bearish | `lastHigh > prevHigh` | `lastHighRsi < prevHighRsi` | `lastHighRsi >= momentum.sellRsiMin` (65) |
| Hidden bullish (continuation) | `lastLow > prevLow` | `lastLowRsi < prevLowRsi` | none |
| Hidden bearish (continuation) | `lastHigh < prevHigh` | `lastHighRsi > prevHighRsi` | none |

All four additionally require (`DivergenceDetector.kt:37-89`):
- the two compared pivots are within `max-pivot-distance` (40) bars of each other (`lowDistOk`/`highDistOk`);
- the **magnitude** of the price difference between the two pivots is `>= min-price-diff-pct` (0.6%);
- the **magnitude** of the RSI difference between the two pivots is `>= min-rsi-diff-points` (3.5 points).

**Pivot confirmation rule** (`PivotDetector.kt:31-91`): a pivot low at buffer center index C is confirmed when `low[C] <= low[i]` for every bar to its left within `pivotLeftBars` AND every bar to its right within `pivotRightBars` (pivot high is the mirror, with `>=`) — and the same must hold independently for RSI at that exact index. Both series must pivot together for `state.lastLow*`/`prevLow*` (or High) to update. Because the buffer must fill both left and right sides, confirmation is unavoidably `pivotRightBars` (5) bars behind the actual pivot bar.

**Validity window**: once a divergence (or, per `mode`, a momentum) trigger fires, the resulting setup window stays open for `valid-window-bars` (20) bars waiting for the stochastic trigger, both cooldowns, and reversal confirmation to align (see pipeline step 5d); an unresolved window expires and is discarded.

**Hidden divergences carry an extra gate that regular divergences don't**: hidden bullish additionally requires `use-hidden-divergences=true` (default true) AND the prevailing EMA(20)/EMA(50) trend must agree with the continuation direction — uptrend for hidden bullish, downtrend for hidden bearish (`SignalDetector.kt:151-157`). Regular divergences have no trend gate.

---

## The HTF Veto

Disabled by default (`htf-veto.enabled=false`); the `1h` and `4h` interval overrides both enable it (against `4h` and `1d` state respectively). When enabled, `applyHtfVeto()` (`IndicatorProcessor.kt:378-438`) reads the **already-computed state of a different, higher interval of the same symbol** from the same state store (keyed `"$symbol:${higher-interval}"`) — it computes nothing itself. If that higher-interval state doesn't exist yet, the check gracefully no-ops and passes the signal through unvetoed, logging a warning on first occurrence per key and debug thereafter (`IndicatorProcessor.kt:387-401`) — this fails *open*, not closed.

- **BUY** vetoed when the HTF RSI is outside `[buy-htf-rsi-min, buy-htf-rsi-max]` (default 35-55).
- **SELL** vetoed when EITHER the HTF stochastic %K `> sell-htf-stoch-k-max` (default 80) OR the HTF RSI `> sell-htf-rsi-max` (default 100, i.e. effectively disabled by default; the `4h` override tightens it to 55).

A vetoed signal is not simply dropped (see pipeline step 7): it's deferred and retried on every subsequent bar of the base interval until the HTF condition clears, the original setup window's expiry bar passes, or a fresh signal replaces it. Because the HTF state only changes when an HTF candle actually closes, a `4h` signal deferred on `1d` state can sit pending for up to a full day.

---

## Stop-Loss and Take-Profit

D+M computes SL and TP **once**, at the bar the signal fires — there is no per-bar position tracking or trailing for D+M (contrast EMA Wave's `updateEmaWavePosition()`). The recorded prices are a one-shot forecast; nothing downstream in the engine re-checks them.

### Stop-loss

Configured independently per direction (`stop-loss.buy` / `stop-loss.sell`), computed by `computeStopLoss()` (`IndicatorProcessor.kt:880-926`):

| Strategy | SL price |
|---|---|
| `NONE` (default, both directions) | not recorded (`slPrice=null`) |
| `FIXED_PCT` | `entry ± param%` |
| `ATR` | `entry ± param × ATR(14)` |
| `TIME_DECAY` | `entry ± param × ATR(14)` at signal time — identical to `ATR` at the moment of computation. `end-param` (the narrower end-of-hold multiplier) is stored in config but **the live engine never applies it** — there is no per-bar narrowing logic anywhere in `IndicatorProcessor.kt` for a D+M position. The linear-decay-over-holding-period behavior described in the config's comment exists only as a separate, experimental simulation in `StopLossBacktestTest.kt`'s `timeDecaySlFn()` (`StopLossBacktestTest.kt:286-295`), which replays historical signals from the database — it is not something the live signal path performs. |

If a strategy needs ATR and ATR isn't warmed up yet, `computeStopLoss` falls back to `NONE` (`IndicatorProcessor.kt:897-901`).

### Take-profit

Three independently configured levels (`take-profit.tp1/tp2/tp3`), computed by `computeTakeProfit()` → `computeTpLevel()` (`IndicatorProcessor.kt:935-998`), applied identically to both directions:

| Strategy | TP distance from entry |
|---|---|
| `NONE` | that level is not recorded |
| `RR_RATIO` | SL distance `× param`; if SL is `NONE`/absent, falls back to `1 × ATR(14)` as the risk unit |
| `ATR` | `ATR(14) × param` |
| `FIXED_PCT` | `entry × param%` |

Defaults: TP1 = `RR_RATIO × 1.0` ("conservative"), TP2 = `ATR × 2.0` ("standard"), TP3 = `RR_RATIO × 3.0` ("extended") — per the `SignalResult` field comments (`SignalDetector.kt:22-24`).

**Ordering constraint noted in the code**: the doc comment on `computeTakeProfit()` states it "must be called AFTER `computeStopLoss()`" because the default `RR_RATIO` levels read `signal.slPrice` as their base distance (`IndicatorProcessor.kt:928-933`). This is enforced only by call order — `computeStopLoss()` then `computeTakeProfit()` at `IndicatorProcessor.kt:319-320` — there is no runtime assertion. Reordering the two calls would not error; it would silently make every `RR_RATIO` level fall back to the ATR-based default instead of using the real SL distance.

### Why SL is populated on far fewer signals than TP

In the current database, D+M populated TP1/TP2/TP3 on all 663 signals but SL on only 198. This follows directly from the defaults and overrides: `stop-loss.buy.strategy` and `stop-loss.sell.strategy` both default to `NONE`, and neither the `"1h"` nor the `"4h"` interval-level override sets a stop-loss strategy — only the three per-symbol overrides (BTCUSDT, ETHUSDT, SOLUSDT; see the table below) turn SL on, each for specific direction/interval combinations only (e.g. `BTCUSDT:1h` enables SL for SELL but the comment explicitly keeps BUY at `NONE`: "BUY hurt by all SL strategies -- keep NONE"). Any signal from a symbol with no override, or from the un-overridden direction of a symbol that does have one, gets `slStrategy="NONE"`/`slPrice=null`. TP has no `NONE` default at any level and only needs ATR to be non-NaN — true for essentially every signal, since ATR warms up in 14 bars and the shortest setup/cooldown window (18 bars) is already wider than that — so TP fires on nearly every signal regardless of symbol.

---

## Configuration Reference

Every key under `app.signal` in `application.conf` (`application.conf:93-219`; verbatim copy in [`src-snapshot/application-signal-block.conf`](divergence-momentum/src-snapshot/application-signal-block.conf)):

| Key | Type | Default | What it does |
|---|---|---|---|
| `mode` | String | `"Divergence+Momentum"` | Which triggers open a setup window: `"Divergence Only"`, `"Momentum Only"`, or (any other value, including the default) either. Env override `SIGNAL_MODE`. |
| `use-hidden-divergences` | Boolean | `true` | Gates hidden-divergence triggers; hidden divergence also requires EMA(20)/EMA(50) trend alignment (regular divergence does not). |
| `max-ema-gap-pct` | Double | `0.0` | `0` disables. Otherwise blocks BUY when the EMA(20)-EMA(50) % gap is more bearish than `-max-ema-gap-pct`, blocks SELL when more bullish than `+max-ema-gap-pct`. |
| `divergence.pivot-left-bars` | Int | `5` | Bars to the left of a candidate pivot that must not be violated. |
| `divergence.pivot-right-bars` | Int | `5` | Bars to the right that must not be violated; also the confirmation lag. |
| `divergence.max-pivot-distance` | Int | `40` | Max bar-index gap allowed between the two pivots being compared for divergence. |
| `divergence.valid-window-bars` | Int | `20` | Bars a setup window stays open waiting for the signal-bar gates to align. |
| `divergence.min-price-diff-pct` | Double | `0.6` | Minimum % price difference required between the two compared pivots. |
| `divergence.min-rsi-diff-points` | Double | `3.5` | Minimum RSI-point difference required between the two compared pivots. |
| `momentum.buy-rsi-max` | Double | `35.0` | RSI at/below this alone opens a BUY setup (oversold). |
| `momentum.sell-rsi-min` | Double | `65.0` | RSI at/above this alone opens a SELL setup (overbought). |
| `momentum.buy-rsi-rebound` | Double | `38.0` | Rebound-BUY ceiling: RSI at/below this counts if it was `>60` within the lookback. |
| `momentum.sell-rsi-rebound` | Double | `62.0` | Rebound-SELL floor: RSI at/above this counts if it was `<40` within the lookback. |
| `momentum.rebound-lookback` | Int | `20` | Bars of RSI history scanned for the rebound high/low. |
| `ao-confirmation.enabled` | Boolean | `false` | Master switch for the AO gate. Env override `AO_ENABLED`. |
| `ao-confirmation.mode` | String | `"Slope"` | `"Slope"`: AO must be rising (BUY) / falling (SELL) that bar. Any other value: `"ZeroCross"` behavior — AO must have crossed zero within `zero-cross-window` bars of the setup opening. Env override `AO_MODE`. |
| `ao-confirmation.zero-cross-window` | Int | `20` | Bars after setup-open in which a zero-cross must occur (ZeroCross mode only). |
| `stoch-trigger.buy-k-max` | Double | `35.0` | %K ceiling for a bullish K/D crossover to count as the BUY trigger. |
| `stoch-trigger.sell-k-min` | Double | `65.0` | %K floor for the SELL trigger. |
| `stoch-trigger.cooldown-bars` | Int | `24` | Minimum bars between two signals of the *same* direction. |
| `stoch-trigger.global-cooldown-bars` | Int | `18` | Minimum bars between any two signals regardless of direction. |
| `htf-veto.enabled` | Boolean | `false` | Master switch for the higher-timeframe veto. |
| `htf-veto.higher-interval` | String | `""` | Which interval's state to read (e.g. `"4h"`, `"1d"`). |
| `htf-veto.buy-htf-rsi-min` | Double | `35.0` | BUY vetoed if HTF RSI below this. |
| `htf-veto.buy-htf-rsi-max` | Double | `55.0` | BUY vetoed if HTF RSI above this. |
| `htf-veto.sell-htf-stoch-k-max` | Double | `80.0` | SELL vetoed if HTF stoch %K above this. |
| `htf-veto.sell-htf-rsi-max` | Double | `100.0` | SELL vetoed if HTF RSI above this (`100` = effectively disabled). |
| `stop-loss.buy.strategy` / `stop-loss.sell.strategy` | String | `"NONE"` / `"NONE"` | Per-direction SL strategy: `NONE`, `FIXED_PCT`, `ATR`, `TIME_DECAY`. |
| `stop-loss.buy.param` / `stop-loss.sell.param` | Double | `0.0` / `0.0` | Primary SL parameter — meaning depends on strategy (see SL table above). |
| `stop-loss.buy.end-param` / `stop-loss.sell.end-param` | Double | `0.0` / `0.0` | `TIME_DECAY` end multiplier. Stored but not applied by the live engine (see above). |
| `take-profit.tp1.strategy` | String | `"RR_RATIO"` | TP1 strategy. |
| `take-profit.tp1.param` | Double | `1.0` | TP1 parameter (R-multiple for `RR_RATIO`). |
| `take-profit.tp2.strategy` | String | `"ATR"` | TP2 strategy. |
| `take-profit.tp2.param` | Double | `2.0` | TP2 parameter (ATR multiplier). |
| `take-profit.tp3.strategy` | String | `"RR_RATIO"` | TP3 strategy. |
| `take-profit.tp3.param` | Double | `3.0` | TP3 parameter (R-multiple). |
| `overrides` | section | — | Interval-level (`"1h"`, `"4h"`) and `"SYMBOL:interval"`-level partial overrides. 3-level merge: `SYMBOL:interval` → `interval` → default (`AppConfig.kt:65-91`, `AppConfig.signalConfigFor`). |

### Per-symbol overrides (tuning evidence)

The interval-level overrides (`application.conf:174-211`):

```hocon
"1h" {
  htf-veto.enabled = true
  htf-veto.higher-interval = "4h"
  # Default 1H SL: no BUY SL (BTC/ETH BUY hurt by SL), no SELL SL by default
  # Symbol-specific overrides below
}

"4h" {
  # 4H high-confidence preset — stricter thresholds, momentum re-enabled
  mode = "Divergence+Momentum"
  momentum.buy-rsi-max = 30.0
  momentum.sell-rsi-min = 70.0
  momentum.buy-rsi-rebound = 35.0
  momentum.sell-rsi-rebound = 65.0
  divergence.min-price-diff-pct = 1.0
  divergence.min-rsi-diff-points = 5.0
  divergence.valid-window-bars = 20
  stoch-trigger.buy-k-max = 30.0
  stoch-trigger.sell-k-min = 70.0
  stoch-trigger.cooldown-bars = 20
  stoch-trigger.global-cooldown-bars = 8
  htf-veto.enabled = true
  htf-veto.higher-interval = "1d"
  htf-veto.buy-htf-rsi-min = 30.0
  htf-veto.buy-htf-rsi-max = 100.0   # no upper BUY limit for 4H
  htf-veto.sell-htf-stoch-k-max = 100.0   # disable stoch-based SELL veto
  htf-veto.sell-htf-rsi-max = 55.0         # RSI-based SELL veto for all symbols
}
```

The three per-symbol files it `include`s (`src/main/resources/symbols/*.conf`), reproduced in full — each is inherited on top of the matching `"interval"` override above, per the 3-level merge:

```hocon
# BTCUSDT.conf
# BTC 1H: SELL benefits from time-decay SL (2.5->1.0x ATR), +40.6 vs baseline.
# BUY hurt by all SL strategies -- keep NONE (inherits from "1h" default).
"BTCUSDT:1h" {
  stop-loss.sell.strategy = "TIME_DECAY"
  stop-loss.sell.param = 2.5
  stop-loss.sell.end-param = 1.0
}

# BTC 4H: EMA gap filter improves win rate 36% -> 57% at 3% threshold.
# SELL: Fixed 1.5% SL, +3.5 vs baseline.
"BTCUSDT:4h" {
  max-ema-gap-pct = 3.0
  stop-loss.sell.strategy = "FIXED_PCT"
  stop-loss.sell.param = 1.5
}
```

```hocon
# ETHUSDT.conf
# ETH 1H: SELL benefits from Fixed 2.5% SL, +45.5 vs baseline.
# BUY hurt by all SL strategies -- keep NONE.
"ETHUSDT:1h" {
  stop-loss.sell.strategy = "FIXED_PCT"
  stop-loss.sell.param = 2.5
}

# ETH 4H: stoch 25/75 improves WR 53.1% -> 54.1% and flips PnL positive (+0.057).
# EMA gap filter is neutral for ETH -- not enabled.
# BUY: ATR 1.0x SL, +14.8 vs baseline. SELL: Fixed 1.0% SL, +21.9 vs baseline.
"ETHUSDT:4h" {
  stoch-trigger.buy-k-max = 25.0
  stoch-trigger.sell-k-min = 75.0
  stop-loss.buy.strategy = "ATR"
  stop-loss.buy.param = 1.0
  stop-loss.sell.strategy = "FIXED_PCT"
  stop-loss.sell.param = 1.0
}
```

```hocon
# SOLUSDT.conf
# SOL 1H: default params underperform (47.2% WR, -0.12 PnL). Tighter stoch
# (20/80) + stricter RSI (33/67) brings PnL to +0.136 at 48.9% WR.
# BUY: time-decay SL (2.5->1.0x ATR), +49.9 vs baseline.
# SELL: Fixed 0.5% SL, +133.3 vs baseline (massive rescue from -158 baseline).
"SOLUSDT:1h" {
  stoch-trigger.buy-k-max = 20.0
  stoch-trigger.sell-k-min = 80.0
  momentum.buy-rsi-max = 33.0
  momentum.sell-rsi-min = 67.0
  stop-loss.buy.strategy = "TIME_DECAY"
  stop-loss.buy.param = 2.5
  stop-loss.buy.end-param = 1.0
  stop-loss.sell.strategy = "FIXED_PCT"
  stop-loss.sell.param = 0.5
}

# SOL 4H: tighter stoch (20/80) reduces PnL drag from -0.316 to -0.099.
# EMA gap filter is harmful for SOL -- not enabled.
# SELL veto: inherits RSI-based from "4h" default (1D RSI <= 55).
# BUY: ATR 0.5x SL, +25.4 vs baseline. SELL: no SL (all strategies hurt).
"SOLUSDT:4h" {
  stoch-trigger.buy-k-max = 20.0
  stoch-trigger.sell-k-min = 80.0
  stop-loss.buy.strategy = "ATR"
  stop-loss.buy.param = 0.5
}
```

No other symbols have overrides — every other symbol running D+M uses the `"1h"`/`"4h"` interval defaults (or the bare top-level defaults for any other interval).

---

## Known Defects and Limitations

- **F11** (project defect, already tracked): `state.pivotCandleBuffer` is a rolling window of the last `pivotLeftBars + pivotRightBars + 1` = **11 raw candles**, written only by `PivotDetector.detect()` (`PivotDetector.kt:33-36`) — not a list of confirmed pivots. EMA Wave's `RECENT_SWING` stop-loss strategy also reads this same buffer (`IndicatorProcessor.kt:651`, in `computeEmaWaveStopLoss()`) expecting it to contain swing points; it actually just filters the last ≤11 raw candles for anything beyond the ribbon edge. Its effective lookback is silently capped by D+M's own `divergence.pivot-*-bars` config (11 by default), a config section with no conceptual relationship to `ema-wave.stop-loss.swing-lookback` (default 10).
- **Removal-time trap, a direct consequence of F11**: `pivotCandleBuffer` has exactly one writer in the entire codebase — `PivotDetector.detect()`, called only from `IndicatorProcessor.kt:309`. Nothing else populates it. If D+M's `PivotDetector` and its call site are deleted (as the removal step will naturally do) without leaving something else to fill `pivotCandleBuffer`, EMA Wave's `RECENT_SWING` SL strategy keeps compiling and running, but its `candidates` list is permanently empty — `.filter{}.minByOrNull{}` always returns `null`, and it silently falls back to the `ATR_OFFSET` formula every time (`IndicatorProcessor.kt:663-667`, `675-677`), with no error, warning, or log line marking the change. **Verified not currently live**: no config anywhere selects `RECENT_SWING` today (`ema-wave.stop-loss.strategy` defaults to `"ATR_OFFSET"` and no override changes it), so nothing breaks *today* — but this becomes a silent behavior change the moment anyone enables `RECENT_SWING` after D+M's removal. Worth a one-line note in the removal step, or fixing before that strategy is ever turned on.
- **Joint price+RSI pivot requirement** (`PivotDetector.kt:75`, `84`): a real price swing that doesn't coincide with an RSI pivot at the exact same buffer index is dropped entirely, not partially credited. During RSI warmup (first ~14 bars per symbol/interval) `candle.rsi` can be `NaN`, so no pivot registers no matter what price does.
- **HTF veto fails open** (`IndicatorProcessor.kt:388-401`): if the higher-interval state doesn't exist (e.g. at startup, or if HTF candles land on a different Streams task), the veto passes every signal through unchecked rather than blocking. This is a deliberate, logged choice, not a crash, but it means "veto enabled" is not the same guarantee as "veto always applied."
- **`TIME_DECAY` only computes the initial SL**: as noted above, the `end-param` narrowing is defined in config and even documented in the top-of-block comment ("linearly narrows to end-param×ATR over the holding period") but has no corresponding runtime logic in `IndicatorProcessor.kt` — only the standalone `StopLossBacktestTest.kt` backtest implements the actual decay curve, over historical data pulled independently from the database.
- **No master enable flag**: `SignalConfig` (`AppConfig.kt:219-230`) has no `enabled` field, so there is no config-level way to turn D+M off short of code removal.

---

## Reimplementation Notes

A standalone D+M module would need:

**Input record** — one closed OHLC candle per symbol/interval, in order: `symbol`, `interval`, `closeTime` (used only for the signal-age forwarding guard and logging), `open`, `high`, `low`, `close`. D+M never reads volume (that's an EMA-Wave-only concern) and only reads `open` for the reversal-confirmation price check.

**Per-symbol:interval state to carry** (subset of `IndicatorState.kt` that D+M reads or writes; the rest of that data class is EMA Wave's):
- Bar counter: `barIndex` (`IndicatorState.kt:12`) — shared/general, drives every cooldown and expiry.
- RSI state: `rsiAvgGain`, `rsiAvgLoss`, `rsiPrevClose`, `rsiWarmupCount`, `rsiValue` (`15-19`).
- EMA(20)/EMA(50) state: `ema20`, `ema50`, `emaWarmupCount`, `emaSumShort`, `emaSumLong` (`22-26`) — a *separate* pair of EMAs from EMA Wave's ribbon.
- Stochastic state: `stochHighs/Lows/Closes`, `stochKRawBuffer`, `stochKBuffer`, `stochK`, `stochD`, `stochPrevK`, `stochPrevD` (`29-37`).
- AO state: `aoHl2Buffer`, `aoValue`, `aoPrevValue` (`40-42`).
- ATR state: `atrTrBuffer`, `atrValue` (`44-46`) — needed for SL/TP; this one genuinely is shared, so a standalone module either recomputes it or needs read access to the engine's copy.
- Pivot/divergence tracking: `pivotCandleBuffer`, `prevLowPrice/Rsi/Idx`, `lastLowPrice/Rsi/Idx`, `prevHighPrice/Rsi/Idx`, `lastHighPrice/Rsi/Idx`, `rsiBuffer` (`48-65`) — see the F11 warning above if this buffer is ever shared with another consumer again.
- Setup/signal state: `setupBuyStart/Expiry`, `aoSeenBuy`, `setupBuyTrigger`, `setupSellStart/Expiry`, `aoSeenSell`, `setupSellTrigger`, `lastBuyBar`, `lastSellBar`, `lastSignalBar` (`68-78`).
- Pending HTF veto: `pendingVetoSignal`, `pendingVetoSignalType`, `pendingVetoSignalSource`, `pendingVetoExpiry` (`83-86`).
- Momentum rebound buffer: `rsiReboundBuffer` (`89`).
- Prior-candle confirmation fields: `prevOpen`, `prevClose`, `prevHigh`, `prevLow`, `prevRsi`, `prevPrevRsi` (`92-97`) — note these are written unconditionally by `IndicatorProcessor` itself after every bar (`IndicatorProcessor.kt:340-345`), not by any of D+M's own detector classes; a standalone module needs to reproduce that bookkeeping itself.

**Cross-symbol/interval requirement**: the HTF veto reads a *different* key (`"$symbol:${higherInterval}"`) from the same state store, not just its own state. A standalone module needs equivalent access to another instance's state — a single-key state abstraction isn't enough.

**Output fields**: `signal` (`"BUY"`/`"SELL"`/null), `signalType` (`"DIVERGENCE"`/`"HIDDEN_DIVERGENCE"`/`"MOMENTUM"`), `signalSource` (`"DIVERGENCE_MOMENTUM"`), `slStrategy`, `slPct`, `slPrice`, `tp1Price`, `tp2Price`, `tp3Price` (`SignalDetector.kt:15-25`, the `SignalResult` shape) — plus, if the enriched-record schema is reproduced, the six D+M-only indicator columns for visibility/debugging: `rsi`, `stochK`, `stochD`, `ao`, `ema20`, `ema50` (`EnrichedRecordBuilder.kt:47-52`).

**Integration test for reference**: `StopLossBacktestTest.kt` (preserved in the snapshot) is not a unit test of the code above — it's an independent, from-scratch SL-strategy simulator that reads `enriched_klines` rows (`signal`, `signal_type`, `rsi`, `stoch_k`, OHLC) for `1h`/`4h` and back-tests six SL approaches (baseline, fixed %, ATR, trailing, breakeven, time-decay) against whatever D+M already signaled. It's useful as a template for evaluating a reimplemented module's output, not as a spec for the module's internals.

---

## Source Files Preserved

| File | Original path | Purpose |
|---|---|---|
| `SignalDetector.kt` | `src/main/kotlin/com/stitch80/processing/signal/` | 4-phase signal pipeline: trend, triggers, setup windows, signal-bar gates |
| `DivergenceDetector.kt` | `src/main/kotlin/com/stitch80/processing/divergence/` | Regular/hidden bullish/bearish divergence detection |
| `PivotDetector.kt` | `src/main/kotlin/com/stitch80/processing/divergence/` | Joint price+RSI pivot confirmation |
| `StopLossBacktestTest.kt` | `src/test/kotlin/com/stitch80/processing/backtest/` | Standalone SL-strategy backtest against `enriched_klines` |
| `application-signal-block.conf` | extracted from `src/main/resources/application.conf:93-219` | The full `app.signal` config block, including per-symbol overrides |
| `IndicatorProcessor-dm-excerpts.kt` | extracted from `src/main/kotlin/com/stitch80/processing/topology/IndicatorProcessor.kt` | Detector wiring, the per-bar call site, `applyHtfVeto`, `computeStopLoss`, `computeTakeProfit`/`computeTpLevel` |

See [`src-snapshot/README.md`](divergence-momentum/src-snapshot/README.md) for provenance notes.
