# TradingSystem

A Kafka-based pipeline that ingests exchange market data, computes indicators, emits trading signals, and (eventually) automates execution. This glossary pins the language shared by the Kotlin services, Python analyzers, and strategy docs.

## Language

### Strategy

**EMA Wave**:
The trend-following strategy: EMA(34) ribbon defines the trend, EMA(8/21) crossover confirms momentum, entries fire on pullbacks into the ribbon.
_Avoid_: EMA34 (that's the ribbon period, not the strategy name)

**Ribbon**:
The zone between EMA(34) of Highs and EMA(34) of Lows. Price inside the ribbon is a pullback; sustained closes beyond it define the trend.
_Avoid_: band, channel

**EMA21 Confluence**:
The entry trigger that fires when a pullback has reached the EMA(21) level while inside the
ribbon: `close <= EMA(21)` for a BUY, `close >= EMA(21)` for a SELL. It is a **half-plane
test, not a proximity test** — there is no tolerance band, so any close at or beyond EMA(21)
qualifies. That is why it accounts for ~85% of all EMA Wave signals.
_Avoid_: describing it as the close "touching" EMA(21) — the name is historical; compare
Ribbon Midpoint, which genuinely is a 0.1% proximity test.

**Signal**:
An event emitted by the Signal Engine: BUY, SELL, EXIT_LONG, or EXIT_SHORT, with an attached signal type and stop-loss. A signal is advice; it is not an order or a position.
_Avoid_: trade, order (those belong to execution, which does not exist yet)

**Variant**:
A position-management policy (V1-SL, V3-BE1R, V5-Multi, …) applied by the Trade Simulator when replaying signals. Variants are simulator constructs — the Signal Engine does not implement them, and some (multi-position V5/V6) cannot currently be expressed by the engine at all.
_Avoid_: strategy version, mode

### Components

**Signal Engine**:
The Kotlin/Kafka Streams processing core (`trading-data-processing-core`). Computes indicators on closed bars and emits Signals. Holds no positions beyond trailing-SL bookkeeping.
_Avoid_: processing core, engine (unqualified)

**Trade Simulator**:
The Python analyzers (`backtest-analyzer/`) that replay engine-emitted Signals under a Variant's position-management policy to produce P&L, PF, and drawdown numbers. All published backtest results come from this layer.
_Avoid_: backtester (ambiguous — see Backtest Branch)

**Backtest Branch**:
The Signal Engine topology branch that consumes `hist.*` topics and writes `enriched_klines_backtest`. It recomputes indicators and signals over historical data; it does not simulate trades.
_Avoid_: calling this "the backtest" (the P&L numbers come from the Trade Simulator, not this branch)

**Signal-Only Mode**:
Operating state where signals are delivered (Telegram) but never executed. The current state of the live pipeline.

**Go-Live Policy**:
The single position-management policy implemented inside the Signal Engine and designated for live automation. Exactly one exists at a time; simulator Variants are candidates for it, not alternatives to it.

### Data

**Warmup**:
The bars an indicator needs before its value is valid (34 for the ribbon EMAs, ~28 for ADX). Signals must not be trusted until all involved indicators are past warmup.

**Enriched Kline**:
A closed candle plus all computed indicator values and any signal that fired on it. The unit of record in TimescaleDB.

### Universe

**Underlying**:
The asset itself, independent of where it trades — `BTC`, `XAU`, `NVDA`. 72 of them in the
screened universe.
_Avoid_: symbol, ticker (those are venue-specific — see Listing)

**Listing**:
One underlying on one venue, with its own wire symbol, fees and funding. `BTC` has two
listings: Binance and Hyperliquid. 94 listings across 72 underlyings, 22 dual-listed.
The `is_primary` listing is the cheaper one to hold; Binance wins 15 of the 22.
_Avoid_: instrument (that is the Underlying), symbol

**Wire symbol**:
What the venue actually calls a listing on the wire, and the key config overrides match
against. Binance futures uses `BTCUSDT`; Hyperliquid HIP-3 assets carry a deployer prefix,
`xyz:GOLD`. The research's short names (`BTC`, `GOLD`) are neither.

**Universe Version**:
An immutable snapshot of the screened instrument set, produced by one Screener run. Exactly
one is `active`. Every backtest records the version it ran against, so any run can be
reproduced.

**Screener**:
The monthly job that applies the seven market-structure filters and writes a new draft
Universe Version. The universe expires: funding is a 14-day average and volume is a single
snapshot.

**Tier**:
How much a number is allowed to decide. **A** = venue bars replayed through the Signal
Engine with real fees and funding — the only tier that may gate capital. **B** = Yahoo proxy
data, answers "is this family worth carrying" and never gates capital. **C** = venue bars
still accumulating; signal-only until the bar count promotes it to A. Tier is a property of
(listing, interval), not of the listing — `xyz:GOLD` has 629 bars on 4h and 106 on 1d.
_Avoid_: using a Tier B number without saying so

**Cluster**:
A correlation group at ρ ≥ 0.7 over 136 days of returns. The 72 underlyings collapse into 40
clusters, one of which — the crypto complex — swallows 23 names. Holding ten names from one
cluster is holding one position at ten times the size.
_Avoid_: sector, family (Family is the asset class: crypto / equity / commodity / index)

