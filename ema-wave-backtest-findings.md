# EMA Wave Strategy — Backtest Findings

> Last updated: 2026-04-06
> Data: Daily candles, 2015-01-01 to 2026-04-06
> Source: Yahoo Finance (daily), Hyperliquid API (4h)
> Initial deposit: $100,000 | Risk per trade: 1% of equity

---

## Table of Contents

1. [Baseline Results (No Filter)](#1-baseline-results-no-filter)
2. [ADX Regime Filter Impact](#2-adx-regime-filter-impact)
3. [Per-Instrument Tuning Recommendations](#3-per-instrument-tuning-recommendations)
4. [Variant Comparison](#4-variant-comparison)
5. [BTCUSDT Reference (Crypto Baseline)](#5-btcusdt-reference)

---

## 1. Baseline Results (No Filter)

Default settings: ATR_OFFSET SL (1.0x), no trailing SL, no regime filter.

### V3-BE1R (SL + breakeven at 1R) — Best balanced variant

| Symbol | Category | Signals | Win% | Return | PF | MaxDD% |
|--------|----------|---------|------|--------|-----|--------|
| **NVDA** | Stock/Tech | 76 | 21.1% | **+49.8%** | **1.95** | 10.5% |
| **AAPL** | Stock/Tech | 83 | 24.1% | +37.9% | 1.60 | 9.3% |
| **TSLA** | Stock/Auto | 81 | 17.3% | +33.7% | 1.65 | 14.6% |
| **XYZ100** | Index/Nasdaq | 83 | 22.9% | +30.4% | 1.64 | 12.6% |
| **CL** | Commodity/Oil | 87 | 31.0% | +27.9% | **1.68** | **6.5%** |
| EUR | Forex | 100 | 28.0% | +5.8% | 1.22 | 6.9% |
| SP500 | Index | 71 | 18.3% | +1.3% | 1.04 | 10.9% |
| GOLD | Commodity | 81 | 23.5% | +0.8% | 1.02 | 14.6% |

### V1-SL (Base: ATR SL + opposite signal)

| Symbol | Category | Signals | Win% | Return | PF | MaxDD% |
|--------|----------|---------|------|--------|-----|--------|
| **NVDA** | Stock/Tech | 76 | 31.6% | **+67.4%** | **1.90** | 9.6% |
| AAPL | Stock/Tech | 83 | 24.1% | +23.5% | 1.33 | 11.1% |
| **CL** | Commodity/Oil | 87 | 41.4% | +23.3% | 1.43 | 8.6% |
| TSLA | Stock/Auto | 81 | 25.9% | +23.0% | 1.35 | 17.1% |
| XYZ100 | Index/Nasdaq | 83 | 27.7% | +16.2% | 1.25 | 15.3% |
| SP500 | Index | 71 | 28.2% | +12.8% | 1.24 | 8.6% |
| GOLD | Commodity | 81 | 29.6% | +3.0% | 1.06 | 14.2% |
| EUR | Forex | 100 | 35.0% | -1.1% | 0.97 | 7.3% |

### Observations

- **EMA Wave works best on trending assets**: Tech stocks (NVDA, AAPL, TSLA) and tech indices generate the highest returns
- **Oil (CL) is a standout**: Best risk-adjusted returns with PF 1.68 and lowest MaxDD (6.5%)
- **S&P 500 and Gold are marginal**: These tend toward mean-reversion, less suited for trend-following
- **V3-BE1R consistently outperforms V1-SL** on most instruments — breakeven at 1R adds value
- **Multi-position variants (V5/V6) are dangerous** on traditional assets — heavy drawdowns

---

## 2. ADX Regime Filter Impact

ADX > 25 (period 14). Filters out signals when market is not trending.

**Signal reduction**: ~60-70% fewer signals (e.g., SP500: 71 → 28, EUR: 100 → 28).

### V3-BE1R: No Filter vs ADX > 25

| Symbol | No Filter Return | No Filter PF | ADX Return | ADX PF | Impact |
|--------|-----------------|-------------|-----------|--------|--------|
| **GOLD** | +0.8% | 1.02 | **+12.6%** | **2.01** | **Strong positive** |
| **EUR** | +5.8% | 1.22 | +6.2% | **1.98** | **PF nearly doubled** |
| **NVDA** | +49.8% | 1.95 | +53.0% | **3.69** | **PF nearly doubled** |
| **CL** | +27.9% | 1.68 | +20.7% | **2.43** | **Better risk-adjusted** |
| XYZ100 | +30.4% | 1.64 | +7.4% | 1.50 | Negative |
| AAPL | +37.9% | 1.60 | +4.1% | 1.18 | Negative |
| TSLA | +33.7% | 1.65 | -6.6% | 0.55 | **Strongly negative** |
| SP500 | +1.3% | 1.04 | -7.4% | 0.48 | Negative |

### ADX Filter Verdict

| Category | ADX Impact | Recommendation |
|----------|-----------|----------------|
| **Commodities** (Gold, Oil) | Strong positive | Enable ADX filter |
| **Forex** (EUR, GBP, JPY) | Positive (PF improvement) | Enable ADX filter |
| **NVDA** | Positive (PF 1.95 → 3.69) | Enable ADX filter |
| **Trending stocks** (TSLA, AAPL) | Negative (kills trend signals) | Keep filter OFF |
| **Indices** (SP500, XYZ100) | Negative | Keep filter OFF |

**Root cause**: ADX filter removes signals during early trend development (ADX rises slowly). Strong trending stocks like TSLA generate their best entries before ADX confirms the trend. Commodities and forex tend to have more defined trending/ranging phases.

---

## 3. Per-Instrument Tuning Recommendations

This section serves as a tuning reference. Each instrument should eventually have its own `symbols/<SYMBOL>.conf` override.

### Tier 1: Strong Performers (no changes needed)

| Symbol | Best Variant | Regime Filter | Notes |
|--------|-------------|---------------|-------|
| **NVDA** | V3-BE1R or V4-BE2R | ADX = ON | PF 3.69 with ADX. Best overall performer. |
| **CL** (Oil) | V3-BE1R | ADX = ON | PF 2.43 with ADX. Excellent risk-adjusted. Lowest MaxDD. |
| **AAPL** | V3-BE1R | OFF | +37.9% return. ADX kills it. |
| **TSLA** | V3-BE1R | OFF | +33.7% return. ADX kills it. |

### Tier 2: Moderate Performers (potential for tuning)

| Symbol | Best Variant | Regime Filter | Tuning Ideas |
|--------|-------------|---------------|-------------|
| **XYZ100** (Nasdaq) | V3-BE1R | OFF | +30.4%. Consider trailing SL (CHANDELIER) to lock profits. |
| **EUR** | V3-BE1R | ADX = ON | PF 1.98 with ADX. Try lower ADX threshold (20) for more signals. |
| **GOLD** | V3-BE1R | ADX = ON | PF 2.01 with ADX. Was marginal without filter. ADX is essential. |

### Tier 3: Marginal Performers (needs investigation)

| Symbol | Issue | Possible Fix |
|--------|-------|-------------|
| **SP500** | Only +1.3% with V3-BE1R. Index too mean-reverting. | Consider different strategy entirely, or use wider SL (2.0x ATR). |
| **GOLD** (no filter) | +0.8%. Too many false signals in ranging gold. | Must use ADX filter. |

### Tier 4: Not Yet Tested (future)

Additional instruments in the database but not yet analyzed in detail:
AMD, AMZN, BABA, BRENTOIL, COIN, COPPER, DXY, GBP, GOOGL, JP225, JPY, META, MSFT, NATGAS, NFLX, ORCL, PLTR, SILVER, SMALL2000, TSM.

---

## 4. Variant Comparison

### Which variant to use?

| Variant | Best For | Avoid When |
|---------|----------|-----------|
| **V1-SL** | Maximum returns on strongly trending assets (NVDA 4H: +110%) | Choppy markets — no breakeven protection |
| **V2-NoSL** | Never. Failed on 4H crypto (-9.3%). | Always |
| **V3-BE1R** | Most instruments. Best balance of return and risk. | Very volatile assets where breakeven triggers too early |
| **V4-BE2R** | Similar to V3 but allows more room. Slightly worse on most assets. | — |
| **V5-Multi** | Strong unidirectional trends (NVDA 1D: +393.9%) | Traditional assets — extreme drawdowns |
| **V6-MBE1R** | Same as V5 with breakeven protection | Traditional assets — still too aggressive |

**Default recommendation**: V3-BE1R for all instruments, with V1-SL as alternative for proven trending assets.

---

## 5. BTCUSDT Reference (Crypto Baseline)

For comparison with traditional assets. Data: 2017-2026.

### Daily (1D)

| Variant | Return | PF | MaxDD% |
|---------|--------|-----|--------|
| V3-BE1R | +59.8% | 2.13 | 6.0% |
| V5-Multi | +83.2% | 2.02 | — |
| V1-SL | +54.5% | — | — |

### 4-Hour (4H)

| Variant | Return | PF | MaxDD% |
|---------|--------|-----|--------|
| V1-SL | +110.8% | 1.19 | 31.8% |
| V3-BE1R | +88.9% | 1.21 | — |

85 signals (1D), 542 signals (4H). Dominated by EMA21_CONFLUENCE entries (~85%).

---

## 6. Configuration Management — Current & Future

### Current Approach (HOCON overrides in application.conf)
Per-instrument settings live in `ema-wave.overrides` with `SYMBOL:interval` keys.
SYMBOL is the symbol **as it appears on the wire**: Hyperliquid HIP-3 assets carry
the builder-dex prefix (the API echoes `candle.s = "xyz:GOLD"`, producers publish
`"XYZ:GOLD"`), so keys must use the prefixed form:
```hocon
"XYZ:GOLD:1d" { regime-filter.mode = "ADX" }
"XYZ:NVDA:1d" { regime-filter.mode = "ADX" }
```
Unprefixed keys like `"GOLD:1d"` match nothing and silently fall back to defaults —
the processing core flags such dead keys at startup (`OverrideKeyValidator`).
Note: this doc's tables use bare names (GOLD, NVDA) for readability; the daily
backtests behind them were run on Yahoo Finance data before symbols were unified
on the canonical prefixed form.

**Pros**: Simple, version-controlled, no external dependencies.
**Cons**: Requires rebuild + restart to change settings. All instruments in one file.

### Future Improvement Options

**Option A: External config file (short-term, recommended next step)**
- Move overrides to a separate `instrument-configs.conf` mounted as volume
- Hot-reload on file change (Typesafe Config supports this with watchService)
- No rebuild needed — just edit file and restart or signal reload
- Keep in Git for version control

**Option B: Database-backed config (medium-term)**
- Store instrument configs in a `instrument_settings` table in TimescaleDB
- Columns: symbol, interval, regime_filter_mode, trailing_sl_strategy, adx_threshold, etc.
- Processing core reads on startup + periodically polls for changes
- Enables UI/API for config management
- Pairs well with a quarterly review workflow

**Option C: Config service with API (long-term)**
- Dedicated microservice for instrument configuration
- REST API: `GET /config/{symbol}/{interval}`, `PUT /config/{symbol}/{interval}`
- Event-driven: publishes config changes to Kafka topic
- Processing core subscribes and applies changes in real-time
- Full audit trail of config changes with timestamps and reasons

**Recommendation**: Start with Option A (external file) as it's zero-effort. Move to Option B when you have enough instruments that a spreadsheet/UI would be more practical than editing HOCON. Option C only if you build a web dashboard.

### Quarterly Review Checklist
When re-evaluating instrument configs:
1. Re-download latest data: `python3 download_historical.py`
2. Reload to Kafka and re-run backtests
3. Compare new results against this document's baselines
4. Update configs for instruments where PF or MaxDD changed significantly
5. Update this document with new findings and date

---

## Appendix: Data Sources and Methodology

### Data Pipeline
1. **Yahoo Finance** (yfinance) → CSV files → Kafka → processing core → TimescaleDB
2. **Hyperliquid API** → Kafka → processing core → TimescaleDB (for 4h and live data)
3. **Binance API** → Kafka → processing core → TimescaleDB (for crypto)

### Backtest Methodology
- Initial deposit: $100,000
- Risk per trade: 1% of current equity
- Position size = risk_amount / |entry_price - sl_price|
- No leverage assumptions
- Commissions: not included (would reduce returns by ~0.1-0.5% total)
- Slippage: not modeled

### Caveats
- Daily data from Yahoo Finance may have slight differences from Hyperliquid prices (different data source)
- Traditional assets trade during market hours only — 24/7 Hyperliquid trading may produce different patterns
- ADX filter impact measured on same historical period — walk-forward validation needed before live deployment
- Per-instrument tuning recommendations are preliminary — need out-of-sample confirmation
