# Phase 2 handoff — chart viewer

Date: 2026-09-05 (revised — the environment questions below were **run and verified**, not guessed)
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

Every repo is committed and clean. `trading-data-processing-core/develop` @ `1538265`,
`docs/main` @ latest. Nothing is half-finished.

Phase 2 has **no dependency on any other phase**. The app reads TimescaleDB and nothing else.

## 2. Why Phase 2 is next

Phase 1 deleted the four Grafana candle dashboards and removed Grafana's TimescaleDB datasource
(decision D7 — one tool, one job). **There is currently no way to look at a candle in this
system.** Phase 2 closes that gap.

The second reason matters more while you build: **this is a data-quality tool.** Phase 5 backfills
94 listings, and a bar-count report will happily pass a series with flat candles, duplicated bars,
or a hole in the middle. Task 5.8 spot-checks every listing visually using what you build. If the
chart is unpleasant to scrub through, that check will not really happen.

## 3. The environment — all of this was run and verified on 2026-09-05

### Toolchain present on this machine

```
node  v24.14.1      npm  11.14.1      pnpm  9.15.9      (yarn, bun: not installed)
```

Java, only needed for the Kotlin services: `export JAVA_HOME=…/corretto-21.0.11/Contents/Home`
before any `./gradlew`. The default `java` is Corretto 25 and crashes the Kotlin daemon.

### The stack is running and the database has data

As of this handoff these containers are **up**: `timescaledb`, `kafka-1/2/3`, `schema-registry`,
`kafka-connect` (plus the pre-existing `conduktor-local`, `cdk-postgres-local`). Both JDBC sink
connectors are registered and `RUNNING`. The two Kotlin apps were run to load data and then
**stopped** — you do not need them for Phase 2.

**`enriched_klines_backtest` contains 14,543 rows, generated end-to-end by the current
post-Phase-3 engine:**

| symbol | interval | bars | range | ribbon | ema21 | adx | ew_signal |
|---|---|---|---|---|---|---|---|
| BTCUSDT | 1d | 2,805 | 2019-01-01 → 2026-09-05 | 2,772 | 2,785 | **0** | 78 |
| BTCUSDT | 4h | 5,869 | 2024-01-01 → 2026-09-05 | 5,836 | 5,849 | **0** | 168 |
| ETHUSDT | 4h | 5,869 | 2024-01-01 → 2026-09-05 | 5,836 | 5,849 | **0** | 183 |

`enriched_klines` (the **live** table) is **empty** — no real-time producers are running. The
live/backtest toggle in task 2.4 will show an empty live side until someone starts
`binance-kafka-producer`. Build the toggle; just do not mistake the empty side for a bug.

The NULL ribbon counts are the 34-bar warmup (5,869 − 5,836 = 33) and the 21-bar EMA warmup. That
is correct behaviour, and rendering it honestly — no line before warmup completes — is right.

Connection: `localhost:5432`, database `trading_data`, user `trading`. The password is in
`devops/docker/.env` as `TIMESCALEDB_PASSWORD`. **Read it from there; do not hardcode it.**
Note `devops/docker/connect/register-sink.sh` echoes the password to stdout when it runs — avoid
pasting its output anywhere.

### ⚠ ADX is NULL in every row — task 2.3 needs a decision

`AdxCalculator` is only constructed when `regime-filter.mode == "ADX"`
(`IndicatorProcessor.kt:103-104`). The default is `"NONE"`, and the only ADX overrides in
`application.conf` are for HIP-3 symbols (`XYZ:GOLD:1d` and friends) that are not loaded locally.
**So no BTCUSDT or ETHUSDT row has an ADX value, and task 2.3's "ADX in a second pane" would render
an empty pane.**

Three ways out — pick deliberately and say which:
1. Build the pane, and have it show an explicit "ADX not computed for this instrument" state rather
   than an empty axis. Honest, cheap, and correct for what the engine actually produces.
2. Flip `ema-wave.regime-filter.mode` to `"ADX"` for a symbol and re-run the pipeline (recipe
   below) so there is real ADX to render.
3. Substitute a second pane that always has data — volume is in `base_volume` on every row.

Option 1 is the smallest and the most truthful; option 2 gives you real data to look at. This is
worth raising with the user rather than quietly picking.

### Reloading or extending the data

If you need more symbols, other intervals, or a rebuild, this is the verified recipe:

```bash
# 1. infrastructure
cd devops/docker
docker compose -f full-stack.yaml up -d kafka-1 kafka-2 kafka-3 schema-registry-local kafka-connect timescaledb

# 2. JDBC sinks (idempotent-ish: 409 if already registered, which is fine)
./connect/register-sink.sh

# 3. processing core — consumes hist.* and writes enriched.klines.backtest
cd ../../trading-data-processing-core
export JAVA_HOME=/Users/stitch80/Library/Java/JavaVirtualMachines/corretto-21.0.11/Contents/Home
./gradlew run

# 4. loader (separate shell), Spring Boot on :8090
cd ../binance-historical-data-loader
export JAVA_HOME=…same…
./gradlew bootRun

# 5. submit a backfill; startTime is epoch millis, endTime optional
curl -X POST http://localhost:8090/api/v1/jobs/klines \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"BTCUSDT","interval":"4h","startTime":1704067200000}'

# poll: GET /api/v1/jobs/{id}  ·  list: GET /api/v1/jobs
```

Timings observed: 5,869 4h bars took ~50s end-to-end from REST call to rows in TimescaleDB. The
loader paginates 1,000 bars per Binance call with a 100 ms delay. Binance's public API was
reachable without a key.

There is an equivalent `hyperliquid-historical-data-loader` for HIP-3 / traditional assets — not
exercised in this session, so treat its behaviour as unverified.

**Both Phase 3 startup validators fired correctly during this run**, which is a useful smoke
signal: `CopartitionValidator` reported "passed for 3 kline topic(s)", and `OverrideKeyValidator`
warned about 15 dead override keys — correct, because those HIP-3 topics do not exist locally.
Those warnings are expected noise in a local stack, not a problem to fix.

## 4. The data you will chart

Two tables, same shape: `enriched_klines` (live) and `enriched_klines_backtest`. The toggle in task
2.4 is just which one you select from.

```
symbol, interval, open_time, close_time          -- keys; open_time is TIMESTAMPTZ
open, high, low, close, base_volume              -- candles; NUMERIC
ema_34_high, ema_34_close, ema_34_low            -- the ribbon
ema_8, ema_21                                    -- signal EMAs
adx                                              -- currently NULL everywhere; see §3
ew_signal, ew_signal_type                        -- EMA Wave markers
ew_sl_price, ew_sl_pct, ew_sl_strategy           -- stop level, on signal bars only
ew_tp1_price … ew_tp3_price
rsi, stoch_k, stoch_d, ao, ema_20, ema_50, atr   -- Divergence+Momentum indicators
signal, signal_type, sl_price, tp1_price…        -- Divergence+Momentum signals
```

**OHLC are `NUMERIC`**, which most Postgres drivers hand back as **strings** to avoid precision
loss. Silently becoming `NaN` in a chart series is a bad afternoon — parse explicitly. Indicators
are `DOUBLE PRECISION` and come back as numbers.

Two strategies share the table: unprefixed columns are Divergence+Momentum, `ew_`-prefixed are EMA
Wave. Task 2.3 needs only the EMA Wave set.

Observed `ew_signal_type` distribution across all 14,543 rows — useful for designing markers:

```
EMA21_CONFLUENCE 345 · RIBBON_MIDPOINT 60 · BEARISH_HAMMER 9 · BULLISH_HAMMER 7
BULLISH_ENGULFING 5 · INSIDE_BAR_BREAKOUT 2 · BEARISH_ENGULFING 1
```

One type is 83% of signals and four types are in single digits. A legend that gives all seven equal
visual weight will misrepresent the data; design for the long tail being genuinely rare.

## 5. Things that would otherwise cost you time

### The stale-stop-level warning from the previous draft no longer applies

The earlier handoff warned that rows in TimescaleDB predated the Phase 3 True Range fix. **That is
now moot** — the database was empty, and everything in it was generated by the current engine.
`ew_sl_price` values are correct as of `1538265`. Spot-checked: a SELL at close 77948.39 with
`ew_sl_price` 79113.59 — stop above entry, as it should be.

### The engine emits no exit signals

Finding F6. Under the default config `trailing-sl.strategy = "NONE"`, and the only exit path
returns before it is reached. `exit.*` config exists but is unimplemented. So `ew_signal` holds
**only `BUY` and `SELL`** — never `EXIT_LONG`/`EXIT_SHORT`, despite `CONTEXT.md` listing them as
valid Signal values. Confirmed against the loaded data. Do not build exit-marker rendering, and do
not debug their absence.

### EMA21_CONFLUENCE means something looser than it sounds

It is a **half-plane** (`close <= EMA(21)` for a BUY), not a proximity test — the glossary was
corrected on 2026-09-04. If you write a legend or tooltip explaining trigger types, use the wording
now in `CONTEXT.md`.

### Conventions

- **Every component is its own git repo** at `https://github.com/stitch80-trading-system/<name>`,
  checked out as a sibling directory under `/Users/stitch80/TradingSystem/`.
- **Model routing** (plan §6): plan in the main loop, execute through subagents, verify in the main
  loop. Sonnet `implementer` for code against a settled spec, Haiku `scout` for bulk reading, Haiku
  `test-runner` for suites, Opus `reviewer` for the finished change-set. Implementers cannot ask
  questions — give complete specs.
- **Cap subagent output.** A Phase 3 agent was killed for exceeding the 64k output limit writing one
  large test file. Tell agents to keep reports under ~40 lines, and split big tasks.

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
so rather than quietly switching libraries.

### Scope guards — the plan is explicit

- **Symbol list from `SELECT DISTINCT`, not a registry.** The registry does not exist until Phase 4;
  Phase 8 replaces this picker. **Do not build a registry dependency.**
- **No auth work.** Named in the plan's risk table as how this phase grows out of control.
- Read-only. No writes, no admin views — those are Phase 8.
- The listed risk is "Phase 2 grows into the whole frontend and delays everything." Hold the line;
  if something extra seems genuinely required, ask rather than absorb it.

### The gap indicator deserves real thought

It is the feature that makes this a data-quality tool rather than a pretty chart. Decide
deliberately how you detect a gap (expected step derived from the interval string vs. observed
deltas), how you show it, and how you handle instruments that gap *legitimately*. That last point
matters more than it sounds: the ~40 equity/index/commodity perps arriving in Phase 5 close on
weekends and holidays. An indicator that screams "gap" every Saturday on every traditional asset is
one people stop reading — which quietly defeats task 5.8.

You have a natural test fixture: delete a single bar from the middle of BTCUSDT 4h and confirm the
gap shows, then re-insert it (or reload from the recipe in §3).

## 7. Decide before you start

1. **Repo name.** A new GitHub repo for the frontend **is approved**. Nothing names it. Existing
   repos are kebab-case and descriptive (`trading-data-processing-core`, `binance-kafka-producer`,
   `notification-service`). Since Phase 8 adds admin and backtest views to the same app, a neutral
   name like `trading-frontend` fits better than a chart-specific one — **confirm with the user
   before creating the repo**, and create it under `stitch80-trading-system/`.
2. **Package manager.** `npm` and `pnpm` are both available; nothing in the project pins either.
3. **How the app reaches Postgres.** 5432 is published on the host, so a local `next dev` connects
   directly. Decide whether the app also belongs in `full-stack.yaml`, since Phase 8 and deployment
   will want that — it is cheaper to decide now than to retrofit.
4. **The ADX pane** — see §3. This one changes what task 2.3 delivers.

## 8. Do not re-open

Decided, with reasoning in `adr/0001-signal-engine-is-source-of-truth.md`, the plan's Decisions
table, and project memory: engine-as-truth; V3-BE1R as the go-live policy; the three-tier evidence
model; registry in Postgres published over a compacted Kafka topic; Grafana as monitoring-only;
Lightweight Charts v5; one Next.js app delivered in two phases.

## 9. First moves

1. Read the plan's Status and Phase 2 sections.
2. Confirm the containers are still up (`docker ps`) and the row count still reads 14,543. If the
   stack was torn down, §3 rebuilds it.
3. Settle the four questions in §7 with the user — especially the ADX pane.
4. Scaffold. Remember the shell is Phase 8's too, so the API boundary is worth getting right even
   though only the chart route ships now.
