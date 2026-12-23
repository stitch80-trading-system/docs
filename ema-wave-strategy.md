# EMA Wave Trend-Following Strategy

> [!NOTE]
> This document describes the rule as implemented in the signal engine. Options marked "configured but not implemented in the engine" are parsed from configuration and have no effect. The performance of the rule was reviewed in [reports/2026-12-22-ema-wave-go-no-go-review.md](reports/2026-12-22-ema-wave-go-no-go-review.md), which found no demonstrated edge.

## Overview

The EMA Wave strategy is a trend-following system that uses an EMA(34) ribbon to identify market regime and EMA(8/21) crossovers to time entries during pullbacks into the ribbon zone.

**Core concept**: Enter with the trend when price pulls back to the EMA ribbon, exit when the trend reverses or a stop-loss is hit. The engine itself does not implement the trend-reversal exits; see [Exit Conditions](#exit-conditions).

**Key difference from the removed Divergence+Momentum strategy**: No take-profit levels. The rule is meant to hold a position until an opposite signal or a stop, to ride long moves. In the engine, the only exit signal is a trailing stop hit, and trailing is off by default.

---

## Signal Pipeline

Each bar goes through this pipeline in `EmaWaveSignalDetector.detect()`:

1. **Verify warmup** — All 5 EMAs (34H, 34C, 34L, 8, 21) must be valid
2. **Update trend tracking** — Count consecutive bars above/below ribbon
3. **Update crossover state** — Track EMA(8)/EMA(21) crossover direction and hold duration
4. **Detect pullback** — Check if price is inside the ribbon zone
5. **Evaluate entry triggers** — At least one must fire (see below)
6. **Apply regime filter** — Optional ADX or ATR filter
7. **Check cooldown** — Prevent signal clustering
8. **Compute stop-loss** — ATR_OFFSET, RECENT_SWING, or RIBBON_OFFSET
9. **Update trailing SL** — Track position and trail stop (if enabled)

---

## Entry Conditions

All three must be true before evaluating triggers:
- **Trend confirmed**: 5+ consecutive bars above ribbon (BUY) or below ribbon (SELL)
- **Crossover held**: EMA(8) crossed above EMA(21) and held for 3+ bars (BUY), or below (SELL)
- **In ribbon zone**: Current close is between EMA(34 Low) and EMA(34 High)

### Entry Triggers (at least one must fire)

| Trigger | Config Key | Description |
|---------|-----------|-------------|
| **EMA21 Confluence** | `ema21-confluence` | Close has reached EMA(21) — `close <= EMA(21)` for BUY, `>=` for SELL — while in ribbon zone. A half-plane, not a proximity band. Most common trigger (~85% of signals). |
| **Ribbon Midpoint** | `ribbon-midpoint` | Close is near EMA(34 Close) within 0.1% tolerance. |
| **Reversal Candle** | `reversal-candle` | Bullish/bearish engulfing, hammer/pin bar, or inside bar breakout. |
| **Volume Confirmation** | `volume-confirmation` | Volume exceeds SMA. Currently disabled. |

### Entry Trigger Examples

**EMA21 Confluence** — the most common trigger (~85% of signals). Price pulls back at least as far as EMA(21) while remaining inside the EMA(34) ribbon. The test is a half-plane with no tolerance band — `close <= EMA(21)` for a BUY, `close >= EMA(21)` for a SELL — so it fires on any close at or beyond the level, not only on a close near it. The name is historical; unlike Ribbon Midpoint below, this trigger is not a proximity test:

![EMA21 Confluence BUY — NATGAS 2022-02-07 (11% ribbon width)](charts/ema-wave/ema21-confluence-buy-natgas.png)

![EMA21 Confluence SELL — BTCUSDT 2021-07-04 (8% ribbon width)](charts/ema-wave/ema21-confluence-sell-btcusdt.png)

**Ribbon Midpoint** — price touches EMA(34 Close), the exact middle of the ribbon. The close must be within 0.1% of the EMA(34 Close) value:

![Ribbon Midpoint BUY — NATGAS 2024-06-26 (0.01% from midline)](charts/ema-wave/ribbon-midpoint-buy-natgas.png)

![Ribbon Midpoint SELL — COIN 2024-09-26 (0.01% from midline)](charts/ema-wave/ribbon-midpoint-sell-coin.png)

**Reversal Candles** — engulfing patterns and pin bars (hammers) that form inside the ribbon zone signal reversal in the direction of the prevailing trend:

![Bullish Engulfing BUY — NATGAS 2026-01-30 (13.4% ribbon width)](charts/ema-wave/bullish-engulfing-buy-natgas.png)

![Bearish Engulfing SELL — BABA 2018-07-10](charts/ema-wave/bearish-engulfing-sell-baba.png)

![Bullish Hammer BUY — AMD 2018-10-03 (6% ribbon width)](charts/ema-wave/bullish-hammer-buy-amd.png)

![Bearish Hammer SELL — BABA 2025-04-23 (4.2% ribbon width)](charts/ema-wave/bearish-hammer-sell-baba.png)

---

## Stop-Loss Strategies (Initial)

Computed at signal time in `IndicatorProcessor.computeEmaWaveStopLoss()`.

| Strategy | Config Key | BUY SL | SELL SL |
|----------|-----------|--------|---------|
| **ATR Offset** (default) | `ATR_OFFSET` | EMA(34 Low) - atrMultiplier x ATR | EMA(34 High) + atrMultiplier x ATR |
| **Recent Swing** | `RECENT_SWING` | Lowest swing low below ribbon (lookback N bars) | Highest swing high above ribbon |
| **Ribbon Offset** | `RIBBON_OFFSET` | EMA(34 Low) - ribbonOffsetMultiplier x ribbon_width | EMA(34 High) + ribbonOffsetMultiplier x ribbon_width |

### Initial SL Example

ATR_OFFSET SL placement — stop placed below the ribbon edge with ATR buffer, with ADX panel:

![Initial SL — ATR_OFFSET with ADX](charts/ema-wave/initial-sl-atr-offset.png)

---

## Trailing Stop-Loss Strategies

Computed per bar in `IndicatorProcessor.updateEmaWavePosition()`. Only moves SL in favorable direction (never widens).

| Strategy | Config Key | Description |
|----------|-----------|-------------|
| **None** (default) | `NONE` | No trailing. Use initial SL only. |
| **Ribbon Trail** | `RIBBON_TRAIL` | Trail at EMA(34 Low/High) +/- ribbonAtrMultiplier x ATR. Follows the ribbon edge. |
| **EMA21 Trail** | `EMA21_TRAIL` | Switch to EMA(21) as trailing SL after reaching ema21ProfitThreshold % profit. |
| **Step Trailing** | `STEP_TRAILING` | Move SL in R-multiple steps. At 1R: breakeven. At 2R: entry + 1R. At 3R: entry + 2R. |
| **Chandelier** | `CHANDELIER` | Highest high since entry - chandelierAtrMultiplier x ATR (longs). Classic volatility-based trailing. |

When trailing SL is hit, an `EXIT_LONG` or `EXIT_SHORT` signal is emitted with type `TRAILING_SL_{strategy}`.

### Trailing SL Examples

**Chandelier** — trails at highest high minus N x ATR. Best for volatile trending assets:

![Chandelier Trailing SL — NVDA](charts/ema-wave/trailing-sl-chandelier.png)

**Ribbon Trail** — follows the EMA(34) ribbon edge with ATR buffer:

![Ribbon Trail SL — GOLD](charts/ema-wave/trailing-sl-ribbon-trail.png)

**EMA21 Trail** — switches to EMA(21) after reaching profit threshold:

![EMA21 Trail SL — AAPL](charts/ema-wave/trailing-sl-ema21-trail.png)

**Step Trailing** — moves SL in R-multiple steps (breakeven at 1R, +1R at 2R, etc.):

![Step Trailing SL — TSLA](charts/ema-wave/trailing-sl-step.png)

---

## Exit Conditions

The engine emits exit signals only when a trailing stop is configured. With the default `trailing-sl.strategy = "NONE"` it emits no exit signals. The initial stop-loss price is attached to the entry signal, and applying it is left to whatever consumes the signal.

1. **Trailing SL hit** — A bar is tested against the stop carried over from the previous bar; only if the position survives is the stop updated from that bar, for use on the next one. The exit fills at the stop, or at the bar's open when the bar opens beyond it. Implemented when a trailing strategy other than `NONE` is set.
2. **New signal while a position is open** — With a trailing strategy set, the open position is first tested against its stop on that bar, whatever the direction of the new signal. If the stop is hit, the stop exit is emitted before the new entry. If it is not hit and the new signal is in the opposite direction, an exit of type `REVERSAL` is emitted before the new entry; a signal in the same direction replaces the position without an exit. With `NONE`, the new signal replaces the position the engine tracks and no exit is emitted.
3. **EMA crossover exit** — EMA(8) crosses back below EMA(21) for longs (config: `ema-crossover-exit`). Configured but not implemented in the engine.
4. **Ribbon close exit** — Price closes inside ribbon for N consecutive bars (config: `ribbon-close-exit`, `ribbon-close-consecutive = 3`). Configured but not implemented in the engine.
5. **RSI divergence warning** (config: `rsi-divergence-warning`). Configured but not implemented in the engine.

The charts below illustrate the exit rules as described; they are not engine output.

### Exit Condition Examples

**Opposite signal exit** — SELL position closed when a BUY signal fires:

![Exit: Opposite Signal — GOLD](charts/ema-wave/exit-opposite-signal.png)

**EMA crossover exit** — BUY position closed when EMA(8) crosses below EMA(21):

![Exit: EMA Crossover — GOLD](charts/ema-wave/exit-ema-crossover.png)

**Ribbon close exit** — BUY position closed after 3 consecutive closes inside ribbon:

![Exit: Ribbon Close — GOLD](charts/ema-wave/exit-ribbon-close.png)

---

## Regime Filter

Optional filter to suppress signals in choppy/non-trending markets.

| Mode | Config | Logic |
|------|--------|-------|
| **None** (default) | `mode = "NONE"` | No filtering. All signals pass. |
| **ADX** | `mode = "ADX"` | Requires ADX > threshold (default 25.0). Computed by `AdxCalculator.kt`. |
| **ATR** | `mode = "ATR"` | Requires current ATR > SMA of ATR over N periods. |

See [Backtest Findings](ema-wave-backtest-findings.md) for per-instrument impact analysis.

---

## Cooldown

Prevents signal clustering after a trade:
- **Same-direction cooldown**: 20 bars before another BUY after BUY (or SELL after SELL)
- **Global cooldown**: 10 bars before any signal after any signal

---

## Configuration Reference

All settings in `trading-data-processing-core/src/main/resources/application.conf` under `ema-wave {}`:

```hocon
ema-wave {
  enabled = true
  forward-signals = false    # Set true to send signals to Telegram

  ribbon {
    ribbon-period = 34       # EMA period for High/Close/Low ribbon
    signal-fast-period = 8   # Fast signal EMA
    signal-slow-period = 21  # Slow signal EMA
  }

  trend {
    min-bars-above-below = 5   # Bars above/below ribbon to confirm trend
    crossover-hold-bars = 3    # Bars crossover must hold before signal
    require-ribbon-slope = false
  }

  entry {
    reversal-candle = true
    ribbon-midpoint = true
    ema21-confluence = true
    volume-confirmation = false
  }

  stop-loss {
    strategy = "ATR_OFFSET"
    atr-multiplier = 1.0
  }

  trailing-sl {
    strategy = "NONE"              # NONE, RIBBON_TRAIL, EMA21_TRAIL, STEP_TRAILING, CHANDELIER
    ribbon-atr-multiplier = 0.5
    ema21-profit-threshold = 1.0   # % profit before EMA21 trailing activates
    chandelier-atr-multiplier = 3.0
    chandelier-lookback = 22       # configured but not implemented in the engine
  }

  exit {
    ema-crossover-exit = true      # configured but not implemented in the engine
    rsi-divergence-warning = false # configured but not implemented in the engine
    ribbon-close-exit = true       # configured but not implemented in the engine
    ribbon-close-consecutive = 3   # configured but not implemented in the engine
  }

  regime-filter {
    mode = "NONE"                  # NONE, ADX, ATR
    adx-threshold = 25.0
    adx-period = 14
    atr-percentile-period = 20
  }

  cooldown {
    cooldown-bars = 20
    global-cooldown-bars = 10
  }
}
```

Per-symbol overrides go in the `ema-wave.overrides` block of `application.conf`, keyed `SYMBOL:interval`.

---

## Data Sources

| Source | Assets | Use Case |
|--------|--------|----------|
| **Binance** (existing) | BTC, ETH, SOL + crypto | Real-time + historical |
| **Hyperliquid** (new) | S&P 500, Nasdaq, Gold, Silver, Oil, stocks, forex | Real-time (limited history) |
| **Yahoo Finance** (backtest) | All traditional assets | Historical daily data (2015+) via `data-downloader/` |

---

## Key Source Files

| File | Purpose |
|------|---------|
| `EmaWaveSignalDetector.kt` | Entry signal detection (trend, crossover, triggers) |
| `EmaWaveCalculator.kt` | EMA ribbon + signal EMA computation |
| `IndicatorProcessor.kt` | Orchestration: SL computation, trailing SL, position management |
| `IndicatorState.kt` | All state fields (position tracking, trailing SL, regime filter) |
| `AdxCalculator.kt` | ADX computation for regime filter |
| `AppConfig.kt` | Configuration parsing (EmaWaveConfig, TrailingSlConfig, etc.) |
| `application.conf` | Default settings |
