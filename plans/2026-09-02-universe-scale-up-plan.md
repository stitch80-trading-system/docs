# Universe Scale-Up Plan — 94 Instruments

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](../reports/2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-09-02
Status: approved for execution
Supersedes nothing. Extends `adr/0001-signal-engine-is-source-of-truth.md`.

## Status — updated 2026-09-08 (rev 6 — Phase 4 landed)

**Phase 4 is done.** The instrument registry exists, is seeded, and is consumed end to end:
`docs` `663b4b4` · `devops` `6842add` · `backtest-analyzer` `d707aaf` ·
`trading-data-processing-core` `ed5056f`. **Nothing is pushed.** Outcome and handoff:
**`docs/plans/2026-09-08-phase4-outcome-handoff.md`**.

Test suites went **249 → 510** across the three code repos. The registry holds **83 instruments,
128 listings, 222 members**, of which **112 may gate capital**. `config.instruments` is live and
compacted with 222 records.

**Phase 7 and Phase 8 are both unblocked.**

**The engine's behaviour is unchanged.** `EmaWaveGoldenFileTest` never went red across the whole
phase and the golden CSVs are byte-identical to their pre-phase state. Everything ships off:
`registry.enabled = false`, `enforce-membership = false`, `forward-signals = false`.

**The plan's "done when" for this phase was already half-true when it was written.** The engine never
had a symbol list — `application.conf` carries topic *patterns*, so the instrument set was emergent
rather than declared. Phase 4's real contribution is making it declared, versioned and reproducible,
not replacing a list that did not exist.

**Two defects found here would not have been caught by testing**, and both are written up in the
handoff §4: a screener that passed 4 of 761 candidates because one constant conflated two statistics'
windows, and a registry override path that would have silently done nothing because the registry
publishes snake_case while HOCON is kebab-case.

**Amendment to Phase 4's task 4.4:** the screener's `--write` path refuses on every run today, by
design — 19 HIP-3 sub-dex listings would go unevaluated because `fetch_hyperliquid()` does not
enumerate sub-dexes, and the guard refuses rather than emitting a draft that lost them. Closing that
is a prerequisite for ever writing a second universe version.

## Status — updated 2026-09-07 (rev 5 — Phase 6 landed)

**Phase 6 is done and pushed** — `backtest-analyzer/develop` @ `3fc1ad5`, fifteen commits, test
suite from **zero to 213**. Six new modules, one binding spec (`ema_wave/EXECUTION_MODEL.md`), and
three reports. Outcome and handoff: **`docs/plans/2026-09-07-phase6-outcome-handoff.md`**.

**The finding that changes the plan: at 4h the strategy has no edge to pay costs out of.** BTCUSDT
V1-SL is **+2.0% at PF 1.01** with every fee and funding rate zeroed, and **−17.7% at PF 0.94**
with them modelled. At 1d it is +19.0% net, PF 1.40; the ten-name 1d portfolio is +388.5%, PF 1.53.
Nothing at 4h approaches the July gate on any variant or instrument.

**Both blocking decisions are settled (2026-09-07): the gate applies at portfolio level, and 4h is
dropped.** Phase 7 is 1d-only, ranking on **V1-SL** — V3-BE1R, the July go-live policy, is not
engine-expressible because the engine has no breakeven logic.

**Dropping 4h shrinks the capital-gating universe from 79 Tier A series to 33, all crypto.** Every
equity (16), commodity (7) and index (4) listing is Tier C at 1d — 140–529 bars, median 3–5
signals. Phase 7 therefore answers the question for crypto perpetuals only; the TradFi half is
unmeasurable at 1d today and auto-promotes as bars accumulate. Detail in the handoff §4.

Phase 6 also filed four engine defects, none of them Phase 6's to fix. The urgent one is **F12**:
a reversal overwrites an open position with no exit emitted and no stop check. Fix it before
enabling trailing SL.

**Next up: Phase 4 (instrument registry) — the only thing blocking both Phase 7 and Phase 8.**
`ema_wave/registry.py` now defines exactly the interface it must satisfy.

## Status — updated 2026-09-05 (rev 3 — Phase 2 landed, Divergence+Momentum decommissioned)

**Done and pushed.** Phase 0 (all nine repos), Phase 1 (monitoring), **Phase 2 (chart viewer)**
and **Phase 3 (processing core: test, stabilise, land)** are complete. All repos are clean and
pushed: engine `7284639` · `devops` `c31e1c8` · `notification-service` `686161f` ·
`trading-frontend` `88454a0`.

**Phase 2 outcome (2026-09-05).** `trading-frontend/develop` @ `88454a0`, pushed — a Next.js 16
app with a read-only API over TimescaleDB and a `/charts` route on Lightweight Charts v5:
candles, EMA(34) ribbon, EMA(8/21), ADX in a second pane, signal markers, symbol/interval
pickers, live-vs-backtest toggle and the gap indicator. Verified end to end: deleting three
mid-series bars produced the warning banner, an on-chart marker and a working click-to-jump.
npm; the Docker service is profile-gated on host port 3001 (added in `devops` `9e55e94`).
The Opus review found two paths that rendered a green "clean" over a series that had only been
partly inspected — `limit` truncation, and an unparseable interval silently disabling gap
detection. Both fixed: **"clean" now requires five conditions**, and that check must not be
relaxed, since Phase 5 spot-checks 94 instruments through this UI. Two further rounds of user
testing fixed a zoom that reset on every resize, a crosshair stuck in the library's default Magnet
mode, and added an OHLC readout. Final state `88454a0`. Details and the full gotcha list:
**`docs/plans/2026-09-05-phase2-outcome-handoff.md`**.

**Divergence+Momentum decommissioned (2026-09-05), plus the stop-loss sweep groundwork.** Asked
for mid-session and done: the strategy is **removed from the engine entirely** (~2,870 lines, 24
files) and documented for possible future reimplementation — `docs/strategies/divergence-momentum.md`
with a verbatim source snapshot beside it. Along the way, defect **`F11` is fixed** (RECENT_SWING now
uses confirmed pivots via EMA Wave's own detector, no longer D+M's raw 11-candle buffer), and the
engine now emits **all three stop prices on every signal bar** — `ew_sl_atr_*`, `ew_sl_swing_*`,
`ew_sl_ribbon_*` — because the stop strategy only prices an already-detected signal and never
changes which signals fire. **EMA Wave behaviour is provably unchanged: the Phase 3 golden files are
byte-identical.** Engine tests went 108-with-1-failing to **99 with zero failing**. The July
decommission list is now complete (see §7). Two consequences are recorded as amendments below:
Phase 4's schema work shrank, and Phase 7's sweep grew but stayed cheap.

**Next up: Phase 4 (instrument registry) — unblocked.**

**The local stack was rebuilt clean on 2026-09-05** — torn down with `down -v` rather than
migrating the Divergence+Momentum columns out of live data, then brought back up. The schema is now
D+M-free with the six new `ew_sl_{atr,swing,ribbon}_*` stop prices (45 columns → 33). **Only
smoke-test data was loaded** (1,486 rows, BTCUSDT 4h, 41 signals): the full 13-series dev dataset
was deliberately *not* rebuilt, because tasks 5.4/5.5 below reload all of those underlyings at
greater depth and task 5.2 changes the ingestion schema first.

**That smoke test found a real bug.** The connector config lived in two places —
`register-sink.sh` had it inlined while the `enriched-klines*.json` templates beside it were
referenced by nothing. They drifted, the script won, and on a fresh stack the JDBC sink died with
*"Table is missing fields … and auto-evolution is disabled"* — stopping **every** row, not just the
new columns. Fixed in `devops` `66e15c7`: the templates are now the single source of truth. Worth
knowing before Phase 5 trusts a backfill, because the failure is silent from the loader's side —
jobs report COMPLETED and Kafka fills up while TimescaleDB stays empty.

Phase 5 (data acquisition) is long-running and should start early; use `/charts` for its
per-listing spot-check (task 5.8).

**Phase 3 outcome.** ~90 tests now cover the ~660 lines of strategy maths that had none, and the
golden-file test pins the exact emitted signal set for a fixed BTCUSDT 4h slice under two
configs — so Phase 4's `AppConfig` rewrite cannot change signals silently. **When that test
fails during Phase 4, that is the test working**; the regeneration ritual is documented in its
KDoc. Five correctness defects were found and fixed along the way, the largest being that True
Range was computed from the current bar's close, making `TR ≡ high − low` on every bar. Full
findings, decisions, and the items deliberately left alone are in
`docs/plans/2026-09-04-phase3-test-plan.md`.

**Numbers superseded.** The True Range fix changes every ATR value, and therefore every
stop-loss and take-profit the engine computes. All previously published Divergence+Momentum and
EMA Wave figures are stale — including those in `ema-wave-backtest-findings.md`, which were
already suspect for the reasons in section 3.2.

**Known and deferred, in priority order.** `F12` — a reversal overwrites an open position with
no exit signal and no stop check; latent only because trailing SL is off, so **fix it before
enabling trailing SL for the go-live policy**. `F11` — `RECENT_SWING` reads a raw 11-candle
window rather than confirmed pivots. `F6` — the engine emits no exit signals at all under the
default config, which the "V3-BE1R + exits" policy assumes exist.

**The one thing still not proven:** `ema-wave.forward-signals` remains `false`. Nothing in
Phase 3 went live.

**Do not re-open without new evidence** — these were decided, and the reasoning is in
`adr/0001-signal-engine-is-source-of-truth.md`, this document's Decisions table, and the
project memory: engine-as-truth, V3-BE1R as the go-live policy, the three-tier evidence model,
registry in Postgres published over Kafka, and Grafana as monitoring-only.

---

## 1. Goal

Move the system from 3 instruments to the 94-listing universe from the
"Swing Universe" research (2026-09-02), with:

- an instrument registry that scales and stays reproducible,
- a backtest layer whose numbers can gate real capital,
- a frontend to see candles, indicators and signals.

## 2. Decisions locked on 2026-09-02

| # | Decision | Reason |
|---|---|---|
| D1 | Instrument registry lives in **Postgres**, is published to a **compacted Kafka topic**, and is edited through a **Next.js admin UI**. | The universe is the output of a monthly screener job, not a hand-written list. Engine keeps no DB dependency. Each backtest records `universe_version_id`, so runs stay reproducible. |
| D2 | The first backtest session covers **all 94 listings**. | Gives the evidence to prune. Guessing the subset first would hide family-level behaviour. |
| D3 | **Three-tier evidence model** (see section 4). Only Tier A can gate capital. | Yahoo bars are a different instrument from a 24/7 perp. Mixing them is the failure ADR 0001 exists to prevent. |
| D4 | Backtest produces **two outputs**: per-name isolated ranking, and a shared-equity portfolio simulation. | They answer different questions. Ranking screens instruments; the portfolio run decides go-live. |
| D5 | Frontend is **one Next.js app**, delivered in two phases: the chart view early (Phase 2), admin and backtest views later (Phase 8). | One API over TimescaleDB, one deploy, shared auth. The chart route needs only TimescaleDB, so it ships long before the registry exists — and it doubles as a data-quality tool for the backfill. |
| D7 | **Grafana is for monitoring only** — infrastructure and application health. The four candle/indicator dashboards are deleted and the TimescaleDB datasource is removed from Grafana. Alerts go to an **admin-only Telegram chat via Alertmanager**, never through `notification-service`. | One tool, one job. Routing "service X is down" through a service that may itself be down is not monitoring. Signal subscribers must never receive operational alerts. |
| D6 | Charting library is **TradingView Lightweight Charts v5** (Apache-2.0). | Free, multi-pane for indicator subcharts, native markers for signals. The paid Charting Library is not needed. |

## 3. Findings that drive this plan

Verified on 2026-09-02 by reading the code, not from memory.

### 3.1 Processing core is nearly ready to land

EMA Wave is fully implemented and clean. No TODOs, no stubs, no dead code.
~1,163 insertions across 12 modified and 5 new files.

**The one gap:** `EmaWaveCalculator`, `AdxCalculator` and
`EmaWaveSignalDetector` (~660 lines of strategy math) have **no unit tests**.
The startup validators are tested; the strategy is not.

### 3.2 Three confirmed simulator bugs, one dismissed claim

| Issue | Status |
|---|---|
| Look-ahead bias on signal exit | **Not a bug.** The loop reaches the next-signal bar first, so `candles[ns_idx].close == c.close`. Same bar. |
| Stop-loss never checked on a signal bar | **Real.** In `run_single_position`, the opposite-signal branch `break`s before the SL check. A trade that broke its stop intrabar exits at the close instead. Optimistic bias. |
| No fees, slippage or funding | **Real.** No cost model anywhere. The July gate "after-cost PF >= 1.5" is currently unmeasurable. |
| Gap through the stop fills at the stop | **Real and now critical.** `close_price = current_sl` unconditionally. Acceptable for crypto. Wrong for the ~40 equity/index/commodity perps, which the research says gap through stops on earnings and weekends. |
| No portfolio accounting | **Real, structural.** Each instrument gets its own $100K and 1% risk. 94 instruments = $9.4M of independent risk, no shared equity, no position cap, no correlation limit. |

### 3.3 Data provenance is currently broken

`data-downloader/load_to_kafka.py` publishes Yahoo bars to
`hist.hyperliquid.klines.<coin>.1d` — the **same namespace as real venue data**.
`enriched_klines_backtest` therefore mixes proxy and venue bars with no column
to separate them. All previously published traditional-asset numbers
(NVDA +49.8%, CL +27.9%) are unsafe to cite until this is fixed.

### 3.4 Bar depth limits what can be proven

The research captured 200 daily bars and cut anything under 120 days.
EMA Wave burns ~40 bars on warmup (34 ribbon + 5 trend confirm + ADX).

| Timeframe | Usable bars | Approx. signals per name | Verdict |
|---|---|---|---|
| 1d, new listing | 80–160 | 3–7 | Not measurable |
| 4h, new listing | ~1,160 | 50–150 | Measurable |
| 1d, deep crypto | 2,000+ | 85+ | Measurable |

### 3.5 Venue routing cannot be expressed today

The engine binds a symbol to a venue through the topic name. The research puts
22 underlyings on **both** venues at different costs and supplies a `cheaper`
column. The registry needs `underlying -> listings[] -> primary`, plus the alias
map (`XYZ100->QQQ`, `SP500->SPY`, `BRENTOIL->BZ`, `GOLD->XAU`, `SILVER->XAG`).

### 3.6 Monitoring was partly broken before Phase 1 started

All pre-existing, all found while executing Phase 1, all now fixed:

- Dev Prometheus scraped `trading-data-processing-core` at `:8086`; its real port is `9190`.
  **The main application had no metrics in dev at all.**
- `hyperliquid-kafka-producer` was missing from the dev scrape config entirely.
- Both Spring Boot loaders were scraped at `/metrics`. They set
  `management.endpoints.web.base-path: /`, so the real path is `/prometheus` — those targets had
  never worked either.
- `hyperliquid-historical-data-loader` and `notification-service` both bound port **8091**. They
  could not run on the same host, and Prometheus would have scraped whichever won while
  labelling it `notification-service`. The loader moved to 8092.
- `notification-service` and `trading-data-processing-core` bind **no** Micrometer JVM binders,
  so seven panels on the existing `notification-service` dashboard had always rendered empty.
  Fixed for `notification-service`; the engine follows in task 3.4b.

### 3.7 Repository state

- **Five repos have zero commits**: `backtest-analyzer`, `data-downloader`,
  `docs`, `hyperliquid-historical-data-loader`, `hyperliquid-kafka-producer`.
  They are fresh `git init` with a remote. They need an initial commit.
- **Four repos on `develop`** with modifications: `devops`,
  `binance-kafka-producer`, `binance-historical-data-loader`,
  `notification-service`.
- **No secrets found** in any pending change.
- **Eight `candles_1h.csv` files over 1MB** in `divergence_momentum/`, which the
  July decision said to archive. They must not enter git history.

## 4. The three-tier evidence model

This is the rule that keeps backtest numbers honest.

| Tier | Data | Covers | May gate capital? |
|---|---|---|---|
| **A** | Venue bars, replayed through the Signal Engine, priced with real fees and funding | ~25 deep-history crypto names now; every listing over time | **Yes.** The July rule applies here. |
| **B** | Yahoo daily, published to a **separate** `proxy.yahoo.klines.*` namespace | ~30 traditional underlyings with a real cash market | **No.** Answers "is this family worth carrying?" Labelled `proxy` in every report. |
| **C** | Venue bars still accumulating | New listings, HIP-3 synthetics | **No.** Signal-only. Auto-promotes to Tier A when bar count crosses a threshold. |

Enforcement: a `data_source` column (`venue` / `proxy`) on
`enriched_klines_backtest`, set at ingestion and carried into every report.
A Tier B number may never appear without its label.

## 5. Phase map

```
Phase 0  Land ready repos        (independent)
Phase 1  Monitoring and health   (independent - must finish before Phase 5)
Phase 2  Chart viewer            (independent - closes the gap Phase 1 opens)

Phase 3  Core: test + land
   |
   +--> Phase 4  Registry ----+----> Phase 8  Admin + backtest UI
                              |         ^
                              |         +--- Phase 2 (app shell)
                              |
                              +----+
Phase 5  Data acquisition ---------+--> Phase 7  Backtest session
Phase 6  Backtest rebuild ---------+
```

- Phase 1 is independent and must complete **before Phase 5**, so the
  94-instrument backfill runs with visibility.
- Phase 3 must land **before** Phase 4, because Phase 4 rewrites `AppConfig`.
- Phase 5 and Phase 6 run **in parallel** with Phases 3–4. Phase 5 is
  long-running (Hyperliquid allows ~60 requests/minute) — start it early.
- Phase 2 has no dependencies and should start as soon as Phase 1 frees the
  chart view. It is the smallest phase in the plan.
- Phase 8 needs the Phase 2 app shell and the Phase 4 registry schema.

---

## Phase 0 — Land the ready repositories

**Goal:** every repo except `trading-data-processing-core` is committed and pushed.

| # | Task | Model |
|---|---|---|
| 0.1 | Add `.gitignore` rules for `*.csv` data files in `backtest-analyzer`. Archive `divergence_momentum/` per the July decision — code and findings only, no candle CSVs. | Haiku |
| 0.2 | Initial commit + push for the five empty repos. | Haiku |
| 0.3 | Commit + push the four repos on `develop`. | Haiku |
| 0.4 | Verify no file over 1MB and no secret entered any history. | Main loop |

**Done when:** `git status` is clean in nine repos, all pushed, and no blob over
1MB exists in any new commit.

**Risk:** committing large CSVs is irreversible without history rewrite. Check
before pushing, not after.

---

## Phase 1 — Monitoring and health

**Goal:** Grafana shows infrastructure and application health, and nothing else.
No candles, no indicators, no signals.

**Why here:** Phase 5 loads 94 instruments of history. That is the first real
stress on disk, memory and Kafka. Monitoring must exist before it, so problems
are seen instead of discovered.

### What is broken today

- Dev `prometheus.yml` scrapes `trading-data-processing-core` at `:8086`.
  Nothing listens there — the real port is `:9190`. **The main application has
  had no metrics in dev.**
- `hyperliquid-kafka-producer` is missing from the dev scrape config entirely.
- The dev config still scrapes the historical loaders, which are not run.
- `node-exporter` exists only in `prod.yaml`. Dev has no host metrics at all.
- `trading-data-processing-core` has no dashboard. Only `binance-producer` and
  `notification-service` do.
- No container metrics, no Kafka consumer lag, no alerting.

| # | Task | Model |
|---|---|---|
| 1.1 | Delete the four candle/indicator dashboards (`trading-candles-indicators`, `ema-wave-candles-indicators`, and both `-backtest` variants). Remove the TimescaleDB datasource from Grafana provisioning. Grafana becomes Prometheus-only. | Sonnet |
| 1.2 | Fix dev `prometheus.yml`: processing core `:8086` -> `:9190`, add `hyperliquid-kafka-producer:8087`, drop the historical-loader targets. | Sonnet |
| 1.3 | Add `node-exporter` to `full-stack.yaml`, so host CPU, memory, disk and network exist in dev as they do in prod. | Sonnet |
| 1.4 | Add `cAdvisor` to both stacks. It is the only thing that shows a container approaching the memory limit `PRODUCTION.md` sets for it. | Sonnet |
| 1.5 | Add a Kafka exporter (consumer lag per topic and group, rebalances) and a Postgres exporter (connections, table and disk growth). | Sonnet |
| 1.6 | Dashboard **Host**: CPU, cores, memory, disk free, disk growth rate, network, load. | Sonnet |
| 1.7 | Dashboard **Containers**: per-container CPU and memory against its limit. | Sonnet |
| 1.8 | **One dashboard per service** — Binance Kafka Producer, Hyperliquid Kafka Producer, Notification Service, Trading Data Processing Core. Each carries its own throughput plus a collapsed `Process health` row (up, JVM, GC, threads, CPU, uptime). Replaces the single cross-service Applications dashboard. | Sonnet |
| 1.9 | Dashboard **Pipeline**: cross-service only — end-to-end flow row, Kafka consumer lag per group and topic, TimescaleDB health and growth. Per-service detail lives on that service's own page. | Sonnet |
| 1.10 | Alertmanager with a **native Telegram receiver**, its own bot token and an **admin-only chat id**, kept separate from signal subscribers. | Sonnet |
| 1.11 | Alert rules: disk free below 15%, consumer lag rising for 15 minutes, service down over 2 minutes, container above 90% of its memory limit, no candles ingested for N minutes. | Opus (design), Sonnet (implement) |
| 1.12 | Review. | Opus (reviewer) |

**Design rule:** operational alerts never travel through `notification-service`.
If that service dies, an alert routed through it dies with it. Alertmanager
talks to Telegram directly.

**Done when:**
- Grafana has no TimescaleDB datasource and no candle dashboard.
- Seven dashboards exist: Host, Containers, Pipeline, and one per service.
- A deliberately stopped container produces a Telegram alert in the **admin
  chat** within two minutes.
- **No signal subscriber receives that alert.**

**Risk:** deleting the candle dashboards leaves no chart view until Phase 2.
That gap is deliberately short — Phase 2 exists to close it.

---

## Phase 2 — Chart viewer

**Goal:** replace the candle dashboards Phase 1 deleted, as early as possible.

**Why here.** Two reasons, and the second matters more than the first.

1. Phase 1 removes the Grafana candle dashboards. Without this phase there is no
   chart view until the end of the project.
2. **It is a data-quality tool.** A bar-count report will happily pass a backfill
   containing flat candles, duplicated bars, or a gap in the middle of a series.
   Looking at the chart catches those. Phase 5 uses it to spot-check the
   94-instrument backfill before Phase 7 spends a session on bad data.

The chart route needs only TimescaleDB — not the registry, not backtest results —
so it has no dependency on any other phase.

| # | Task | Model |
|---|---|---|
| 2.1 | Scaffold the Next.js app and the read API over TimescaleDB. This shell is reused unchanged by Phase 8. | Sonnet |
| 2.2 | API: candles and indicators for a symbol, interval and date range, from `enriched_klines` and `enriched_klines_backtest`. | Sonnet |
| 2.3 | `/charts` with TradingView Lightweight Charts v5: candles, EMA(34) ribbon, EMA(8/21) overlay, ADX in a second pane, signal markers. | Sonnet |
| 2.4 | Symbol and interval picker, live-versus-backtest toggle, and a gap indicator that marks missing bars in the series. | Sonnet |
| 2.5 | Review. | Opus (reviewer) |

**Deliberately simple:** the symbol list comes from `SELECT DISTINCT` on the
table, not from a registry — the registry does not exist until Phase 4. Phase 8
replaces it. Do not build a registry dependency here.

**Amendment 2026-09-05 — ADX is per-`SYMBOL:interval`, and the chart must show both
states.** `AdxCalculator` is constructed only when `regime-filter.mode == "ADX"`
(`IndicatorProcessor.kt:103-104`), which is resolved per symbol and interval. A
local dataset of 34,388 rows now covers every case: ADX present via genuine
`application.conf` overrides (`XYZ:GOLD 1d`, `XYZ:NVDA 1d`), absent because no
override matches (`XYZ:NVDA 4h` — overrides are 1d only), and absent by default
(BTCUSDT, ETHUSDT). Same instrument, ADX on one interval and not the other. Task
2.3 must render an explicit "not computed for this instrument" state rather than
an empty axis — that state is permanent and correct, not a loading failure. Note
too that enabling ADX changes *which signals fire*, not just whether a column is
populated.

**Correction to a Phase 5 assumption: HIP-3 tokenized assets do not gap on
weekends.** Measured on `XYZ:NVDA 1d`: 297 consecutive 24-hour steps including
every weekend, and no flat bars. They are perpetual futures and trade 24/7;
weekend bars are merely *thin* (~1.1-1.5% range versus 3.6-3.8% on weekdays). So
the gap indicator needs no weekday special-casing for venue data. The
weekend-gap problem belongs to Tier B Yahoo proxy data, which is not in the
database yet.

**Fixed 2026-09-05 — `hyperliquid-historical-data-loader` buffer ceiling.**
Backfills failed with `DataBufferLimitException` because `fetchBatch` sends the
whole remaining range and lets Hyperliquid cap the response server-side, while
Spring WebClient buffered at most 256 KB. Measured against the live API: the
venue caps at ~5,000 candles, worst case ~704 KB. `xyz:XYZ100 4h` (284 KB)
failed where `xyz:NVDA 4h` (245 KB) passed, which disguised a systematic problem
as an instrument-specific one. Now a configurable 4 MB ceiling, verified by
re-running the failed job. Landed on `develop` @ `c103164` with regression tests
against a local server. **Phase 5's backfill is unblocked.**

**Also fixed 2026-09-05 — `totalApiCalls` was dead in both loaders.** Declared
on `JobState` and surfaced through `JobResponse`, but never written, so every
job reported 0 calls. The count lives inside the pagination loop and had no way
out of a `Flow<KlineData>`. Now reported on the progress, completed and failed
paths in both loaders (`614e21a` Hyperliquid, `5dae075` Binance). This is the
rate-limit budget Phase 5 needs to plan against: Hyperliquid allows ~60
`candleSnapshot` calls/minute, and a 5,869-bar 4h backfill costs 6 calls on
Binance.

**A local stack with real data now exists.** Setup, the verified backfill recipe
for both loaders, column semantics, the HIP-3 wire-symbol casing rule and the
signal-type distribution are in `docs/plans/2026-09-05-phase2-handoff.md`. The
frontend repo `stitch80-trading-system/trading-frontend` is created and empty.
Start there rather than from scratch.

**Done when:** a BTCUSDT 4h chart renders with ribbon, ADX pane and signal
markers; switching between the live and backtest tables works; and a series with
a deliberately deleted bar shows the gap.

---

## Phase 3 — Processing core: test, stabilise, land

**Goal:** the strategy math is covered by tests, then the branch lands.

| # | Task | Model |
|---|---|---|
| 3.1 | Design the test plan. Which invariants actually matter for `EmaWaveCalculator`, `AdxCalculator`, `EmaWaveSignalDetector`? | Opus (high) |
| 3.2 | `AdxCalculator`: verify Wilder smoothing against a published reference series. This is the highest-risk maths in the change. | Sonnet |
| 3.3 | `EmaWaveCalculator`: SMA seeding, recursive EMA, warmup boundary for all five EMAs. | Sonnet |
| 3.4 | `EmaWaveSignalDetector`: one test per pipeline step — trend confirmation (5 bars), crossover hold (3 bars), pullback, each entry trigger, regime filter, cooldown, SL strategy. | Sonnet |
| 3.4b | **Bind Micrometer JVM metrics** (`JvmMemoryMetrics`, `JvmGcMetrics`, `JvmHeapPressureMetrics`, `JvmThreadMetrics`, `ClassLoaderMetrics`, `ProcessorMetrics`, `UptimeMetrics`) in `metrics/MetricsServer.kt`. The engine binds none today, so its JVM panels on the Phase 1 Applications dashboard are empty by design until this lands. Copy the block from `binance-kafka-producer`'s `AppMetrics.kt`. | Sonnet |
| 3.5 | Golden-file test: a fixed BTCUSDT 4h slice in, an exact signal set out. Protects against silent regression in Phase 4. | Sonnet |
| 3.6 | Run the suite, report failures only. | Haiku |
| 3.7 | Review the whole change-set before commit. | Opus (reviewer) |
| 3.8 | Commit + push. | Haiku |

**Done when:** all new tests pass, the golden file is committed, `reviewer`
raises no correctness finding, and `develop` is pushed.

**Note:** `ema-wave.forward-signals` stays `false`. This phase does not go live.

---

## Phase 4 — Instrument registry (control plane)

**Goal:** the engine takes its instrument set from a registry, not from HOCON.

**Boundary with ADR 0001:** the registry owns *which instruments exist, where
they trade, and what they cost*. The engine keeps owning *strategy semantics*.
Per-instrument strategy overrides live in the registry as **versioned overrides
of engine defaults** — so a replay can reproduce the exact parameter set that
was live at any time.

### Schema (draft)

```
instrument        id, underlying, family, cluster_id, display_name
listing           id, instrument_id, venue, wire_symbol, fee_bps,
                  funding_apr, funding_sd, is_primary
universe_version  id, created_at, screener_run_id, status (draft|active|retired)
universe_member   version_id, listing_id, interval, tier (A|B|C),
                  bar_count, first_bar_at, strategy_overrides jsonb, enabled
screener_run      id, run_at, filters jsonb, screened, passed
```

Two things to get right, both discovered while writing example rows:

**`universe_member` is one row per interval, not an array of intervals.** Tier is
a property of (listing, interval), not of the listing. `xyz:GOLD` has 629 bars on
4h and 106 on 1d — the same listing is Tier C on one and unusable on the other.
An `intervals[]` array cannot express that.

**`bar_count` and `first_bar_at` are stored, not derived at read time.** They come
from the coverage report in task 5.7. Storing them makes the tier auditable rather
than asserted, and turns the Tier C -> A promotion into a query instead of a
judgement call.

**A Yahoo proxy is just a `listing` with `venue = 'yahoo'`** and null fees. The
three-tier model then falls out of the schema: Tier B is a member whose listing
points at a `yahoo` venue. No separate machinery needed.

### Example rows

`screener_run`

| id | run_at | filters | screened | passed |
|---|---|---|---|---|
| `sr_2026_09_02` | 2026-09-02T00:00Z | `{"min_oi_usd":10000000,"min_history_days":120,"max_abs_funding_apr":12,"min_efficiency_ratio":0.20,"min_vol_usd_24h":10000000,"max_funding_sd":35,"max_ann_vol_pct":160,"exclude_hourly_funding":true}` | 254 | 94 |

`instrument`

| id | underlying | family | cluster_id | display_name |
|---|---|---|---|---|
| 1 | BTC | crypto | `crypto-complex` | Bitcoin |
| 2 | XAU | commodity | `precious-metals` | Gold |
| 3 | NVDA | equity | `standalone:NVDA` | NVIDIA |
| 4 | PLTR | equity | `standalone:PLTR` | Palantir |

`listing` — values are real, from `docs/data/universe-2026-09-02.csv`.
Binance wire symbols marked (?) are unresolved until task 5.1b.

| id | instrument_id | venue | wire_symbol | fee_bps | funding_apr | funding_sd | is_primary |
|---|---|---|---|---|---|---|---|
| 101 | 1 | binance | `BTCUSDT` (?) | 10 | 9.3 | 2 | true — 35 bp vs 41 |
| 102 | 1 | hyperliquid | `BTC` | 9 | 11.5 | 4 | false |
| 103 | 2 | binance | `XAUUSDT` (?) | 10 | 9.8 | 16 | false |
| 104 | 2 | hyperliquid | `xyz:GOLD` | 18 | 4.9 | 9 | true — 31 bp vs 37 |
| 105 | 3 | binance | `NVDAUSDT` (?) | 10 | 3.6 | 10 | true — 20 bp vs 31 |
| 106 | 3 | hyperliquid | `xyz:NVDA` | 18 | 4.6 | 10 | false |
| 107 | 4 | hyperliquid | `xyz:PLTR` | 18 | -0.7 | 12 | true — only listing |
| 108 | 3 | yahoo | `NVDA` | null | null | null | false |

`universe_version`

| id | created_at | screener_run_id | status |
|---|---|---|---|
| 6 | 2026-08-01T00:05Z | `sr_2026_08_01` | retired |
| 7 | 2026-09-02T00:05Z | `sr_2026_09_02` | active |
| 8 | 2026-10-01T00:05Z | `sr_2026_10_01` | draft — awaiting review |

`universe_member`

| version_id | listing_id | interval | tier | bar_count | strategy_overrides | enabled |
|---|---|---|---|---|---|---|
| 7 | 101 | 4h | A | 12480 | `{}` | true |
| 7 | 101 | 1d | A | 2080 | `{}` | true |
| 7 | 104 | 4h | C | 629 | `{"regime_filter":{"mode":"ADX","threshold":25}}` | true |
| 7 | 104 | 1d | C | 106 | `{"regime_filter":{"mode":"ADX","threshold":25}}` | false |
| 7 | 105 | 4h | C | 1140 | `{"regime_filter":{"mode":"OFF"}}` | true |
| 7 | 108 | 1d | B | 2690 | `{"regime_filter":{"mode":"OFF"}}` | true |

The two NVDA rows read together are the situation for most of this universe: the
Binance perp has real venue bars but too few (Tier C), while Yahoo has ten years
of proxy bars (Tier B). Neither may gate capital.

**Amendment 2026-09-05 — how wide `strategy_overrides` must be depends on the Divergence+Momentum
decision, and stop-loss is not per-symbol today.** Raised while reviewing Phase 2. Two things to get
right:

*How wide the jsonb must be depends entirely on whether Divergence+Momentum survives.* There are
**two independent override blocks**, and they are very unevenly sized (verified 2026-09-05):

| Block | Per-symbol override keys in use |
|---|---|
| `ema-wave.overrides` | **`regime-filter.mode` only** — 11 entries, all `:1d` |
| `signal.overrides` (Divergence+Momentum) | 18 keys — `divergence.*`, `momentum.*`, `stoch-trigger.*`, `htf-veto.*`, `mode` |

**Resolved 2026-09-05: D+M was removed from the engine** (`trading-data-processing-core` @
`c8e4150`). The per-symbol override surface is now **11 blocks, every one of them nothing but
`regime-filter.mode`** — so `strategy_overrides jsonb` needs to model little more than the
`{"regime_filter":{…}}` example already in this plan, and 4.2 is close to done as drafted. The
three-level merge (`SYMBOL:interval → interval → default`) must still survive the move.

*Stop-loss config is new tuning work, not migration.* Verified 2026-09-05: **zero** per-symbol SL
overrides exist. `stop-loss { strategy = "ATR_OFFSET", atr-multiplier = 1.0, … }` and `trailing-sl
{ strategy = "NONE", … }` are global. So "tie SL to the instrument" means *deciding* a per-instrument
stop, which needs per-instrument backtest evidence the way each ADX override carries its profit-factor
justification. Phase 4 must be able to *hold* it; Phase 6/7 produces it. **This does not widen Phase
4's "done when".**

| # | Task | Model |
|---|---|---|
| 4.1 | Write ADR 0002 — instrument registry, and its boundary with ADR 0001. | Opus (high) |
| 4.2 | Finalise schema; add alias map and cluster assignment from the research. | Opus (high) |
| 4.3 | Migrations + seed loader. Seed from the research artifact data. | Sonnet |
| 4.4 | Screener job: Binance `fapi` + Hyperliquid `info` -> seven filters -> new `universe_version` in `draft`. | Sonnet |
| 4.5 | Publisher: active `universe_version` -> compacted topic `config.instruments`. | Sonnet |
| 4.6 | Engine: consume `config.instruments` as a `GlobalKTable`; replace the HOCON symbol list; keep HOCON as the default-parameter source. Hot reload without restart. | Sonnet |
| 4.7 | Retire `OverrideKeyValidator`'s reason for existing — dead keys become impossible once keys come from the registry. Keep the validator for HOCON defaults. | Sonnet |
| 4.8 | Review. | Opus (reviewer) |

**Done when:** the engine starts with zero symbols in `application.conf`, loads
94 listings from Kafka, and a registry edit changes the active set without a
restart.

**Risk:** this is the highest-risk phase. The golden-file test from Phase 3 is
the safety net — signals for BTCUSDT must be byte-identical before and after.

---

## Phase 5 — Data acquisition

**Goal:** enough history in TimescaleDB to run the session. Long-running — start
in parallel with Phase 3.

| # | Task | Model |
|---|---|---|
| 5.1 | Generate the seed instrument list (94 listings, venue, family, cluster, fee, funding) from the research artifact. | Main loop |
| 5.1b | **Resolve real wire symbols.** The research uses short names (`BTC`, `NVDA`). Binance futures uses `BTCUSDT` and its own equity-perp convention; Hyperliquid HIP-3 uses a deployer prefix (`xyz:GOLD`). Map every listing against `fapi/v1/exchangeInfo` and Hyperliquid `info`. A wrong symbol fails silently as an empty backfill. | Sonnet |
| 5.2 | Add `data_source` (`venue`/`proxy`) to `enriched_klines_backtest` and the ingestion path. | Sonnet |
| 5.3 | Move the Yahoo pipeline to `proxy.yahoo.klines.*`. Extend `instruments.py` to the ~30 traditional underlyings in the research. | Sonnet |
| 5.4 | Binance backfill: 70 listings x {4h, 1d}, maximum available depth. | Haiku |
| 5.5 | Hyperliquid backfill: 24 listings x {4h, 1d}. Respect ~60 requests/minute. | Haiku |
| 5.6 | Yahoo backfill: ~30 underlyings, daily, from 2015. | Haiku |
| 5.7 | Coverage report: bars per listing per interval -> assign Tier A / B / C. | Haiku |
| 5.8 | **Visual spot-check** every listing in the Phase 2 chart viewer. Bar counts do not catch flat candles, duplicated bars or mid-series gaps. | Opus (review) |

**Done when:** the coverage report exists and every listing has a tier.

**Risk:** the tier assignment decides what the session can prove. Review it
before Phase 7, not after.

**Risk:** an unresolved wire symbol produces an empty backfill, not an error.
Task 5.1b must complete before 5.4 and 5.5, and the coverage report in 5.7 must
flag any listing with zero bars as a failure, not as a Tier C assignment.

---

## Phase 6 — Backtest correctness rebuild

**Goal:** simulator output that can gate capital. Runs in parallel with 1–3.

| # | Task | Model |
|---|---|---|
| 6.1 | Design the corrected execution model: intrabar ordering rule, gap fill rule, cost application point. Decide the conservative convention for "stop and signal in the same bar". | Opus (max) |
| 6.2 | Fix: check the stop **before** the opposite-signal branch. | Sonnet |
| 6.3 | Fix: if the bar opens beyond the stop, fill at the open, not at the stop. | Sonnet |
| 6.4 | Add the cost model: `fee_bps` per round trip plus funding accrued per bar held, both from the registry. | Sonnet |
| 6.5 | Build the portfolio simulator: one shared equity, 1% risk per trade, max concurrent positions, max positions per correlation cluster. | Sonnet |
| 6.6 | Keep the per-name isolated runner for ranking. Add consolidated JSON output. | Sonnet |
| 6.7 | Reconcile with ADR 0001: confirm the simulator's V3-BE1R matches engine behaviour, including `ema-crossover-exit` and `ribbon-close-exit`. Report any divergence as a defect in the simulator, not the engine. | Opus (max) |
| 6.8 | Regression: re-run BTCUSDT 4h and 1d. Explain every difference from the published numbers. | Opus (high) |
| 6.9 | Review. | Opus (reviewer) |

**Done when:** BTCUSDT numbers are reproduced, each delta from the old numbers
has a named cause, and a portfolio run over 10 instruments produces a sane
equity curve.

---

## Phase 7 — Full-universe backtest session

**Goal:** the evidence to prune 94 listings to a live set.

| # | Task | Model |
|---|---|---|
| 7.1 | Run the engine backtest branch over all loaded history. | Haiku |
| 7.2 | Export signals and candles per listing per interval. | Haiku |
| 7.3 | Per-name isolated run: 94 listings x intervals x variants. | Haiku |
| 7.4 | Portfolio run with cluster caps. | Haiku |
| 7.5 | Analysis: ranking, family breakdown, cluster behaviour, Tier A vs Tier B split, cost sensitivity. | Opus (max) or Fable |
| 7.6 | Recommend the live set and update the universe. | Opus (max) |
| 7.7 | Regenerate `ema-wave-backtest-findings.md` from Tier A results only. | Sonnet |

**Done when:** a report exists that names which instruments pass the July gate
(after-cost PF >= 1.5), with every number tagged by tier.

**Expect:** far fewer than 94 will pass. The research says so itself — 94
markets is more than one strategy should carry.

**Amendment 2026-09-05 — "variants" means exit variants, not stop-placement strategies, and
nothing in this plan compares the three.** Raised while reviewing Phase 2. Two different things get
called "SL strategy" and only one of them is swept:

- **Engine `stop-loss.strategy`** — `ATR_OFFSET` (default), `RECENT_SWING`, `RIBBON_OFFSET`. This
  decides *where the initial stop goes*, and under ADR 0001 the engine owns it. It is set in
  `application.conf` and baked into `ew_sl_price` at signal time.
- **Analyzer variants V1–V6** — V1-SL, V2-NoSL, V3-BE1R, V4-BE2R, V5-Multi, V6-MBE1R. These decide
  *what happens to the stop after entry* (breakeven at 1R, at 2R, multi-position). This is what task
  7.3 sweeps.

Task 7.1 runs the engine backtest branch **once**, so the whole session is measured at a single
`stop-loss.strategy` — the `ATR_OFFSET` default. Comparing the three would need N engine runs plus
N export and analysis passes, and that is **not currently in any phase**.

**Resolved 2026-09-05 — the full sweep is now cheap, and the engine already emits what it needs.**
The user asked for V1–V6 across **all three stop strategies** for every instrument. Two findings
made that far less costly than it looks:

- `computeEmaWaveStopLoss` post-processes an **already-detected** signal. The stop strategy sets a
  price; it never changes which signals fire. So all three can be computed in a single engine pass —
  no need to re-run the backfill three times.
- **`F11` is fixed** and `RECENT_SWING` now uses confirmed pivots via EMA Wave's own
  `EmaWaveSwingPivotDetector`, configured by `app.ema-wave.stop-loss.swing-*` instead of D+M's
  pivot config (engine `3441640`).

The engine now emits `ew_sl_atr_price/pct`, `ew_sl_swing_price/pct` and `ew_sl_ribbon_price/pct` on
every signal bar, alongside the unchanged `ew_sl_price`/`ew_sl_strategy` that live trading reads.

**Task 7.3 therefore becomes: 94 listings x intervals x 6 variants x 3 stop strategies** — 18
configurations per listing-interval, ~3,384 analyzer runs over **one** engine dataset. That is
Python CPU only. Task 7.5's analysis must handle the 3x wider result matrix, and every reported
number must name its stop strategy as well as its variant and tier.

---

## Phase 8 — Frontend: admin and backtest views

**Goal:** manage the registry and read backtest results, inside the app built in
Phase 2.

| # | Task | Model |
|---|---|---|
| 8.1 | `/instruments`: registry CRUD, screener run history, pin and exclude. | Sonnet |
| 8.2 | `/backtests`: run results, equity curves, per-name ranking, tier labels. | Sonnet |
| 8.3 | Replace the Phase 2 `SELECT DISTINCT` symbol list with the registry, including venue and cluster. | Sonnet |
| 8.4 | Review. | Opus (reviewer) |

**Done when:** excluding an instrument in the UI removes it from the engine
without a restart.

**Grafana:** already monitoring-only since Phase 1. Do not add candle views back.

## 6. Model routing

| Activity | Model | Agent |
|---|---|---|
| Architecture, ADRs, correctness design, reconciliation | Opus, high or max effort | main loop |
| Open-ended research (e.g. library or venue evaluation) | Fable | `research` skill |
| Implementation against a settled spec | Sonnet | `implementer` |
| Bulk reading, summarising, log and diff review | Haiku | `scout` |
| Test suites, builds, data loads, exports | Haiku | `test-runner` |
| Review of a finished change-set | Opus | `reviewer` |

Rule: plan in the main loop, execute through agents, verify results in the main
loop. Never accept an agent's finding without checking the claim that matters.

## 7. Cross-cutting work

- ADR 0002: instrument registry (Phase 4).
- Update `CONTEXT.md`: add Registry, Universe Version, Tier, Cluster, Listing.
- **July decommission list: COMPLETE (2026-09-05).** `divergence_momentum` removed from the engine
  and documented; root-level CSV/tarball leftovers deleted (12 files, 1.7 MB — Feb-2026 ad-hoc
  exports of the now-deleted D+M columns, plus a tarball snapshot of a repo that exists as a live
  clone beside it); CoinGecko connector removed. The CoinGecko piece turned out to be **dead
  config**: `coingecko-markets-source.json` pointed at
  `com.stitch80.connect.coingecko.CoinGeckoSourceConnector`, whose implementation lives in a
  *different* project (`DataflowLabProjects/crypto-streams-analytics`) and was never here — it was
  not loaded in kafka-connect, so registering it would have failed. Removed the two connect files,
  the `PRODUCTION.md` paragraph, and `COINGECKO_API_KEY` from `.env`/`.env.example`. The
  `raw.coingecko.markets` case in `CopartitionValidatorTest` was **renamed, not deleted**, so the
  "topics matching no pattern are ignored" coverage is unchanged.
  **`divergence_momentum` is DONE (2026-09-05)** — and it went further than the July wording
  ("disable in engine config"): the strategy was **removed from the engine entirely** and
  documented for possible future reimplementation as a separate module.
  Engine `c8e4150`, devops `354f9ff`, notification-service `686161f`. ~2,870 lines and 24 files.
  Reference: `docs/strategies/divergence-momentum.md`, with a verbatim source snapshot beside it.
  EMA Wave behaviour is provably unchanged — the Phase 3 golden files are byte-identical.
- Re-run the screener monthly. The research expires — funding is a 14-day
  average and volume is one snapshot.

## 8. Open risks

| Risk | Mitigation |
|---|---|
| Phase 4 silently changes signals | Golden-file test from Phase 3 must pass unchanged |
| Tier B numbers leak into a capital decision | `data_source` column plus label in every report |
| Backfill takes longer than expected | Start Phase 5 in parallel with Phase 3 |
| Few instruments pass the gate | Expected. The session's job is to find out, not to confirm |
| A backfill passes on bar count but contains bad data | Phase 2 chart viewer exists by then; task 5.8 spot-checks every listing visually |
| Phase 2 grows into the whole frontend and delays everything | Scope is fixed: read-only charts, `SELECT DISTINCT` symbol list, no registry, no auth work |
| Alerts routed through `notification-service` die with it | Alertmanager talks to Telegram directly, with its own bot |
| Operational alerts reach signal subscribers | Separate bot and admin-only chat id; verified by the Phase 1 acceptance test |
| Alert fatigue from too many rules | Start with the five rules in 1.11; add only after a real incident |
| 94 instruments overload the engine | 94 x 2 intervals is small for Kafka Streams. Watch state-store size and co-partitioning, which `CopartitionValidator` already guards |
