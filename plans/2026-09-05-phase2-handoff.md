# Phase 2 handoff — chart viewer

Date: 2026-09-05 (rev 4 — every environment claim below was **run and verified**, not inferred)
For: a fresh session picking up the universe scale-up at Phase 2.
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md` — read its **Status** section, then
**Phase 2**. This document is the delta.

---

## 1. Where the project stands

| Phase | State |
|---|---|
| 0 — land the repos | done, pushed |
| 1 — monitoring | done, pushed |
| **2 — chart viewer** | **not started — this is you** |
| 3 — processing core | done, pushed 2026-09-04 |
| 4 — instrument registry | unblocked, not started |
| 5–8 | not started |

All repos committed and clean. `trading-data-processing-core/develop` @ `1538265`.
Phase 2 has **no dependency on any other phase** — the app reads TimescaleDB and nothing else.

**The frontend repo exists:** `https://github.com/stitch80-trading-system/trading-frontend`
(private, empty). Clone it as a sibling directory under `/Users/stitch80/TradingSystem/`.

## 2. Why Phase 2 is next

Phase 1 deleted the four Grafana candle dashboards and removed Grafana's TimescaleDB datasource
(decision D7 — one tool, one job). **There is currently no way to look at a candle in this system.**

The second reason matters more while you build: **this is a data-quality tool.** Phase 5 backfills
94 listings, and a bar-count report will happily pass a series with flat candles, duplicated bars,
or a hole in the middle. Task 5.8 spot-checks every listing visually using what you build. If the
chart is unpleasant to scrub through, that check will not really happen.

## 3. The environment — verified 2026-09-05

### Toolchain

```
node v24.14.1 · npm 11.14.1 · pnpm 9.15.9      (yarn, bun: not installed)
```

Java is only needed for the Kotlin services. Before any `./gradlew`:
`export JAVA_HOME=…/corretto-21.0.11/Contents/Home` — the default `java` is Corretto 25 and
crashes the Kotlin daemon.

### The stack is up and the database has 34,388 rows

Containers currently running: `timescaledb`, `kafka-1/2/3`, `schema-registry`, `kafka-connect`
(plus pre-existing `conduktor-local`, `cdk-postgres-local`). Both JDBC sinks are registered and
`RUNNING`. The Kotlin apps were run to load data and then **stopped** — Phase 2 does not need them.

**`enriched_klines_backtest`** — all of it generated end-to-end by the current post-Phase-3 engine:

| symbol | interval | bars | range | adx rows | ew signals |
|---|---|---|---|---|---|
| BNBUSDT | 1d | 979 | 2024-01-01 → 2026-09-05 | 0 | 29 |
| BTCUSDT | 1d | 2,805 | 2019-01-01 → 2026-09-05 | 0 | 78 |
| BTCUSDT | 4h | 5,869 | 2024-01-01 → 2026-09-05 | 0 | 168 |
| ETHUSDT | 4h | 5,869 | 2024-01-01 → 2026-09-05 | 0 | 183 |
| SOLUSDT | 1d | 2,217 | 2020-08-11 → 2026-09-05 | 2,190 | 26 |
| SOLUSDT | 4h | 5,869 | 2024-01-01 → 2026-09-05 | 5,842 | 98 |
| XRPUSDT | 4h | 5,869 | 2024-01-01 → 2026-09-05 | 0 | 181 |
| XYZ:AAPL | 1d | 289 | 2025-11-21 → 2026-09-05 | 0 | 5 |
| XYZ:GOLD | 1d | 258 | 2025-12-22 → 2026-09-05 | 231 | 3 |
| XYZ:NVDA | 1d | 298 | 2025-11-12 → 2026-09-05 | 271 | 2 |
| XYZ:NVDA | 4h | 1,778 | 2025-11-12 → 2026-09-05 | **0** | 53 |
| XYZ:XYZ100 | 1d | 328 | 2025-10-13 → 2026-09-05 | 0 | 9 |
| XYZ:XYZ100 | 4h | 1,960 | 2025-10-13 → 2026-09-05 | 0 | 59 |

`enriched_klines` (the **live** table) is **empty** — no real-time producers are running. The
live/backtest toggle will show an empty live side until someone starts `binance-kafka-producer`.
Build the toggle; do not mistake the empty side for a bug.

Connection: `localhost:5432`, db `trading_data`, user `trading`. Password is in
`devops/docker/.env` as `TIMESCALEDB_PASSWORD` — read it from there, never hardcode.
Note `devops/docker/connect/register-sink.sh` echoes the password to stdout; do not paste its
output anywhere.

### ADX — resolved, and the dataset now covers every case

The earlier draft flagged that `adx` was NULL everywhere. **Fixed by loading data that exercises
the real config.** `AdxCalculator` is constructed only when `regime-filter.mode == "ADX"`, which is
per-`SYMBOL:interval`. The table above is deliberately mixed:

- **ADX present via genuine `application.conf` overrides** — `XYZ:GOLD 1d`, `XYZ:NVDA 1d`.
- **ADX absent because no override matches** — `XYZ:NVDA 4h` (overrides are 1d only) and
  `XYZ:XYZ100 1d` (not in the override list). Same instrument, ADX on one interval and not the
  other: the case most likely to break a naive chart.
- **ADX absent by default** — BTCUSDT, ETHUSDT.
- **SOLUSDT** was loaded with the regime mode forced globally, purely to have a crypto series with
  ADX. Its lower signal count (98 vs BTC's 168 on 4h) is the ADX filter actively suppressing
  signals — enabling ADX changes *which signals fire*, it does not only add a column.

**So task 2.3's ADX pane has real data, and the chart must handle both states.** Render an explicit
"ADX not computed for this instrument" rather than an empty axis — that state is permanent and
correct for most crypto, not a loading failure.

### Rebuilding or extending the data

```bash
# 1. infrastructure
cd devops/docker
docker compose -f full-stack.yaml up -d kafka-1 kafka-2 kafka-3 schema-registry-local kafka-connect timescaledb

# 2. JDBC sinks (409 if already registered — fine)
./connect/register-sink.sh

# 3. processing core. Prefer installDist over `./gradlew run`: it lets you override any
#    HOCON key via JAVA_OPTS without editing committed config.
cd ../../trading-data-processing-core
export JAVA_HOME=/Users/stitch80/Library/Java/JavaVirtualMachines/corretto-21.0.11/Contents/Home
./gradlew installDist
./build/install/trading-data-processing-core/bin/trading-data-processing-core
#   force ADX for every symbol in this run (how SOLUSDT above was produced):
#   JAVA_OPTS="-Dapp.ema-wave.regime-filter.mode=ADX" ./build/install/.../bin/trading-data-processing-core

# 4a. Binance loader — Spring Boot on :8090, field is "symbol"
cd ../binance-historical-data-loader && ./gradlew bootRun
curl -X POST http://localhost:8090/api/v1/jobs/klines -H 'Content-Type: application/json' \
  -d '{"symbol":"BTCUSDT","interval":"4h","startTime":1704067200000}'

# 4b. Hyperliquid loader — :8092 (NOT 8091; Phase 1 moved it), field is "coin", lowercase dex prefix
cd ../hyperliquid-historical-data-loader && ./gradlew bootRun
curl -X POST http://localhost:8092/api/v1/jobs/klines -H 'Content-Type: application/json' \
  -d '{"coin":"xyz:NVDA","interval":"1d","startTime":1735689600000}'

# poll: GET /api/v1/jobs/{id}   list: GET /api/v1/jobs   batch: POST /api/v1/jobs/klines/batch
```

Observed: 5,869 Binance 4h bars took ~50 s from REST call to rows in TimescaleDB. Binance's public
API needs no key. Hyperliquid HIP-3 assets live on deployer dexes — `{"type":"meta","dex":"xyz"}`
lists 119 of them (`xyz:NVDA`, `xyz:XYZ100`, `xyz:GOLD`, `xyz:TSLA`, `xyz:AAPL`, …).

**You submit `xyz:NVDA` lowercase; the pipeline stores `XYZ:NVDA` uppercase.** Config override keys
must use the uppercase stored form (`"XYZ:NVDA:1d"`). This is what the `application.conf` comment
block warns about, and it is now confirmed working end to end.

**Kafka Streams picks up new topics on a metadata refresh**, so rows for a newly created topic can
lag the loader finishing by a minute or two. Wait before concluding something is broken.

### Hyperliquid loader buffer ceiling — fixed 2026-09-05

`xyz:XYZ100 4h` used to fail with `DataBufferLimitException: Exceeded limit on max bytes to
buffer : 262144`. `fetchBatch` sends the whole remaining range and lets Hyperliquid cap the
response server-side (~5,000 candles, ~704 KB worst case), while Spring WebClient buffered 256 KB.
`xyz:NVDA 4h` at 245 KB passed while `xyz:XYZ100 4h` at 284 KB failed, so it looked
instrument-specific. Now a configurable 4 MB ceiling —
`hyperliquid.max-in-memory-size-bytes` — landed on `develop` @ `c103164`. No action needed;
noted because the fix is why `XYZ:XYZ100 4h` is in the table above.

Both loaders also now report `totalApiCalls` on a job. It was declared and surfaced but never
written, so every job claimed 0 calls (`develop` @ `614e21a` Hyperliquid, `5dae075` Binance).
Useful when judging backfill cost: `XRPUSDT 4h` is 5,869 bars over 6 calls, and Hyperliquid's
budget is ~60 calls/minute.

## 4. The data you will chart

Two tables, same shape: `enriched_klines` (live) and `enriched_klines_backtest`. The task 2.4
toggle is just which one you select from.

```
symbol, interval, open_time, close_time          -- keys; open_time is TIMESTAMPTZ
open, high, low, close, base_volume              -- candles; NUMERIC
ema_34_high, ema_34_close, ema_34_low            -- the ribbon
ema_8, ema_21                                    -- signal EMAs
adx                                              -- populated per SYMBOL:interval; see §3
ew_signal, ew_signal_type                        -- EMA Wave markers
ew_sl_price, ew_sl_pct, ew_sl_strategy           -- stop level, signal bars only
ew_tp1_price … ew_tp3_price
rsi, stoch_k, stoch_d, ao, ema_20, ema_50, atr   -- Divergence+Momentum indicators
signal, signal_type, sl_price, tp1_price…        -- Divergence+Momentum signals
```

**OHLC are `NUMERIC`**, which most Postgres drivers return as **strings** to preserve precision.
Silently becoming `NaN` in a chart series is a bad afternoon — parse explicitly. Indicators are
`DOUBLE PRECISION` and come back as numbers.

Unprefixed columns are Divergence+Momentum; `ew_`-prefixed are EMA Wave. Task 2.3 needs only the
EMA Wave set.

Observed `ew_signal_type` distribution — one type is ~83% of signals and several are in single
digits, so a legend giving all seven equal visual weight will misrepresent the data:

```
EMA21_CONFLUENCE ≫ RIBBON_MIDPOINT > BEARISH_HAMMER · BULLISH_HAMMER
· BULLISH_ENGULFING · INSIDE_BAR_BREAKOUT · BEARISH_ENGULFING
```

## 5. Things that would otherwise cost you time

### ⚠ Correction: HIP-3 tokenized assets do **not** gap on weekends

An earlier draft of this handoff warned that the ~40 equity/index/commodity instruments close on
weekends, and that a gap indicator would cry wolf every Saturday. **That was wrong, and it would
have led you to build the wrong thing.** Measured on `XYZ:NVDA 1d`:

- **297 consecutive gaps of exactly 24 h** — every day of the week, weekends included. These are
  *perpetual futures*, they trade 24/7. The bar series is continuous.
- **Zero flat bars** (`high = low` never occurs).
- But weekend bars are **thin**: average range 1.11% Sat / 1.53% Sun versus 3.6–3.8% on weekdays.

So for **venue** data, treat any missing bar as a genuine gap regardless of weekday — no calendar
special-casing. The weekend-gap problem belongs to **Yahoo proxy data** (Tier B, via
`data-downloader`), which is real cash-market daily data and does close. That namespace is not in
the database yet.

The thin-weekend-bar pattern is itself worth surfacing: it is real, it is not corruption, and
someone eyeballing a tokenized-stock chart will notice it and ask.

### The engine emits no exit signals

Finding F6. Under the default config `trailing-sl.strategy = "NONE"`, and the only exit path
returns before it is reached; `exit.*` config exists but is unimplemented. So `ew_signal` holds
**only `BUY` and `SELL`** — never `EXIT_LONG`/`EXIT_SHORT`, despite `CONTEXT.md` listing them.
Confirmed against all 34,388 loaded rows. Do not build exit-marker rendering; do not debug their
absence.

### EMA21_CONFLUENCE means something looser than it sounds

A **half-plane** (`close <= EMA(21)` for a BUY), not a proximity test — glossary corrected
2026-09-04. Use the `CONTEXT.md` wording in any legend or tooltip.

### Stop levels are current, not stale

An earlier draft warned that stored `ew_sl_price` predated the Phase 3 True Range fix. **Withdrawn**
— the database was empty, so everything in it came from the current engine. Spot-checked: a SELL at
close 77948.39 with `ew_sl_price` 79113.59 — correct side, correct magnitude.

### Conventions

- Every component is its own repo at `https://github.com/stitch80-trading-system/<name>`, checked
  out as a sibling under `/Users/stitch80/TradingSystem/`.
- **Model routing** (plan §6): plan in the main loop, execute through subagents, verify in the main
  loop. Sonnet `implementer` for code against a settled spec, Haiku `scout` for bulk reading, Haiku
  `test-runner` for suites, Opus `reviewer` for finished change-sets. Implementers cannot ask
  questions — give complete specs.
- **Cap subagent output.** A Phase 3 agent was killed for exceeding the 64k output limit writing one
  large test file. Keep agent reports under ~40 lines; split big tasks.

## 6. The work

| # | Task | Model |
|---|---|---|
| 2.1 | Scaffold the Next.js app and the read API over TimescaleDB. **This shell is reused unchanged by Phase 8.** | Sonnet |
| 2.2 | API: candles and indicators for a symbol, interval and date range, from both tables. | Sonnet |
| 2.3 | `/charts` with Lightweight Charts v5: candles, EMA(34) ribbon, EMA(8/21) overlay, ADX in a second pane, signal markers. | Sonnet |
| 2.4 | Symbol and interval picker, live-versus-backtest toggle, and a gap indicator marking missing bars. | Sonnet |
| 2.5 | Review. | Opus (reviewer) |

**Done when:** a BTCUSDT 4h chart renders with ribbon, ADX pane and signal markers; switching
between live and backtest tables works; and a series with a deliberately deleted bar shows the gap.

**Charting library is decided** (D6): **TradingView Lightweight Charts v5**, Apache-2.0 — multi-pane
for the ADX subchart, native markers for signals. Do not re-evaluate; if you hit a v5 API wall, say
so rather than quietly switching.

### Scope guards — the plan is explicit

- **Symbol list from `SELECT DISTINCT`, not a registry.** The registry does not exist until Phase 4;
  Phase 8 replaces this picker. **Do not build a registry dependency.**
- **No auth work.** Named in the plan's risk table as how this phase grows out of control.
- Read-only. No writes, no admin views — those are Phase 8.
- Listed risk: "Phase 2 grows into the whole frontend and delays everything." Hold the line; if
  something extra seems genuinely required, ask rather than absorb it.

### The gap indicator

Still the feature that makes this a data-quality tool rather than a pretty chart — but per §5 the
rule is simpler than previously written: **derive the expected step from the interval string and
flag any deviation.** Venue data is continuous 24/7 for both crypto and HIP-3 perps, so no weekday
special-casing. Revisit only when Tier B Yahoo proxy data enters the database, which it has not yet.

Test fixture: delete one bar from the middle of BTCUSDT 4h, confirm the gap renders, then reload
from §3.

Worth considering alongside gaps, since they are the failure modes a bar-count report misses:
duplicate `open_time` values, flat bars (`high = low`), and the thin-weekend pattern above.

## 7. Decide before you start

1. **Package manager** — `npm` and `pnpm` both available; nothing pins either.
2. **How the app reaches Postgres.** 5432 is published on the host, so a local `next dev` connects
   directly. Decide whether the app also belongs in `full-stack.yaml`, since Phase 8 and deployment
   will want that — cheaper to decide now than to retrofit.

*(Resolved since the first draft: the repo is created and named; the ADX question is settled by the
dataset in §3.)*

## 8. Do not re-open

Decided, with reasoning in `adr/0001-signal-engine-is-source-of-truth.md`, the plan's Decisions
table, and project memory: engine-as-truth; V3-BE1R as the go-live policy; the three-tier evidence
model; registry in Postgres over a compacted Kafka topic; Grafana as monitoring-only; Lightweight
Charts v5; one Next.js app in two phases.

## 9. First moves

1. Read the plan's Status and Phase 2 sections.
2. Confirm the stack is still up (`docker ps`) and the row count still reads 34,388. If it was torn
   down, §3 rebuilds it.
3. Clone `trading-frontend` and settle the two questions in §7.
4. Scaffold. The shell is Phase 8's too, so the API boundary is worth getting right even though only
   the chart route ships now.
