# Divergence+Momentum Strategy

> [!NOTE]
> Removed. This strategy was taken out of the signal engine on 2026-09-05. The document and the source snapshot under strategies/divergence-momentum/ are kept as a record.

## Overview

The Divergence+Momentum strategy combines RSI divergence detection with stochastic momentum triggers to identify potential reversals and trend continuations. Unlike the EMA Wave trend-following approach, this strategy uses fixed take-profit levels (TP1/TP2/TP3) alongside stop-loss.

**Signal types:**
- **MOMENTUM** — Stochastic crossover with RSI confirmation. Most common signal (~95%).
- **DIVERGENCE** — Regular RSI divergence (price makes new high/low, RSI doesn't confirm). Counter-trend.
- **HIDDEN_DIVERGENCE** — Hidden RSI divergence (trend continuation signal).

---

## Signal Examples

### Momentum BUY

Stochastic K crosses above D with RSI in oversold zone. Entry at close, with 3 take-profit targets:

![Momentum BUY — BTCUSDT](charts/divergence-momentum/dm-momentum-buy-btcusdt.png)

### Momentum SELL

Stochastic K crosses below D with RSI in overbought zone:

![Momentum SELL — BTCUSDT](charts/divergence-momentum/dm-momentum-sell-btcusdt.png)

### RSI Divergence

Price makes a higher high, but RSI makes a lower high — bearish divergence signals potential reversal:

![Bearish Divergence — BTCUSDT](charts/divergence-momentum/dm-divergence-sell-btcusdt.png)

### Hidden Divergence

Price makes a higher low, but RSI makes a lower low — hidden bullish divergence signals trend continuation:

![Hidden Bullish Divergence — GOLD](charts/divergence-momentum/dm-hidden-divergence-buy-gold.png)

---

## Risk Management

### Stop-Loss Strategies

| Strategy | Config | Description |
|----------|--------|-------------|
| **Fixed %** | `FIXED_PCT` | Fixed percentage from entry |
| **ATR** | `ATR` | ATR-based distance |
| **Time Decay** | `TIME_DECAY` | SL tightens over time (ATR multiplier decays) |

### Take-Profit Levels

Three targets computed at signal time:
- **TP1** (conservative) — Typically 1R from entry
- **TP2** (standard) — Typically 2R from entry
- **TP3** (extended) — Typically 3R from entry

TP levels are shown as green dashed lines on the charts above.

---

## Configuration

Settings in `application.conf` under `app.signal`:

```hocon
signal {
  stoch-k-buy = 30.0        # Stochastic K threshold for BUY
  stoch-k-sell = 70.0       # Stochastic K threshold for SELL
  rsi-buy = 30.0            # RSI threshold for BUY
  rsi-sell = 70.0           # RSI threshold for SELL
  cooldown = 20             # Bars between same-direction signals
  global-cooldown = 10      # Bars between any signals
}
```

Per-symbol overrides in `symbols/BTCUSDT.conf`, `ETHUSDT.conf`, `SOLUSDT.conf`.

---

## Key Source Files

| File | Purpose |
|------|---------|
| `SignalDetector.kt` | Signal detection logic (momentum + divergence) |
| `DivergenceDetector.kt` | RSI divergence detection |
| `PivotDetector.kt` | Swing high/low pivot detection |
| `IndicatorProcessor.kt` | SL/TP computation, HTF veto filter |
