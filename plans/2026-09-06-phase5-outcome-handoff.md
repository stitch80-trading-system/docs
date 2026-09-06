# Phase 5 outcome, and handoff to the next session

Date: 2026-09-06
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md`
Previous handoff: `docs/plans/2026-09-05-phase2-outcome-handoff.md` — its §6 gotchas and §7
environment notes are still worth reading; its §7 stack state is superseded by §6 below.

---

## 1. Where the project stands

| Phase | State |
|---|---|
| 0 — land the repos | done |
| 1 — monitoring | done |
| 2 — chart viewer | done |
| 3 — processing core | done |
| 4 — instrument registry | **not started — next, and unblocked** |
| **5 — data acquisition** | **done 2026-09-06** |
| 6 — backtest correctness rebuild | **not started — next, and unblocked** |
| 7 — full-universe backtest | blocked on 4 and 6 |
| 8 — admin + backtest UI | blocked on 4 |

All eleven repos clean and pushed:

| repo | branch | head |
|---|---|---|
| `binance-historical-data-loader` | develop | `8f0e791` |
| `hyperliquid-historical-data-loader` | develop | `ee0fb13` |
| `trading-data-processing-core` | develop | `19b2d01` |
| `devops` | develop | `7e19eaf` |
| `data-downloader` | develop | `37fa4a0` |
| `docs` | main | `ae5a5dd` |
| `trading-frontend` | develop | `712b38b` |
| `notification-service` | develop | `686161f` |
| `binance-kafka-producer` | develop | `614105c` |
| `hyperliquid-kafka-producer` | develop | `5779cf9` |
| `backtest-analyzer` | develop | `d2ee46f` |

## 2. What Phase 5 delivered

`enriched_klines_backtest` holds **640,826 bars across 222 series**: 188 venue (94 symbols ×
4h+1d) and 34 Yahoo proxy (daily from 2015). Every listing has a tier. No listing produced zero
bars.

Two reports, both committed:
- `docs/reports/2026-09-06-phase5-coverage.md` (+ `.csv`) — per-series tier assignment
- `docs/reports/2026-09-06-phase5-spot-check.md` — task 5.8

Two reusable scripts:
- `devops/scripts/backfill_universe.py` — drives both loaders, serially, resumable
- `devops/scripts/coverage_report.py` — regenerates the coverage report from the live database

## 3. The theme: five defects, none of which threw an error

Every one reported success while producing or discarding wrong data. This is the single most
useful thing to carry into Phase 6 and 7.

| Defect | What it reported | What it did |
|---|---|---|
| Binance loader read **spot**, not futures | jobs would run | 28 of 70 listings fail; the other 42 load a *different instrument* |
| Hyperliquid inferred "done" from an empty response | COMPLETED | stopped at the server's 5,000-row cap |
| Then: a monotonic openTime high-water mark | "16 windows fetched", COMPLETED | one out-of-range response discarded every later window — ARB kept 5,001 of ~7,600 bars |
| Yahoo timestamp units (`// 10**6` on a `datetime64[s]` index) | "OK, 2936 rows" | a well-formed CSV of 1970-epoch garbage |
| Yahoo published `XYZ:GOLD` via `canonical_coin()` | clean load | proxy rows upserting over venue rows on the shared primary key |

**What caught all of them: comparing loaded rows against an expected bar count.** Job status,
loader logs and connector state were green throughout. `backfill_universe.py` flags anything
under 90% of expected as SHORT — keep that check, and keep believing it over status fields.

## 4. Tiers, and the picture the data actually shows

- **Tier A** — venue bars, may gate capital. Requires `data_source = 'venue'` **and ≥30 signals**.
- **Tier B** — Yahoo proxy, may **never** gate capital, at any signal count. A different
  instrument: no funding, no 24/7 session.
- **Tier C** — venue bars still accumulating. Signal-only, auto-promotes to A.

| | series | note |
|---|---|---|
| Tier A | 112 | 79 of 94 at 4h; 33 of 94 at 1d |
| Tier B | 34 | all Yahoo, permanently |
| Tier C | 76 | mostly TradFi perps listed 2025-11 → 2026-04 |

**The headline finding: at 1d, Tier A is crypto and nothing else.** Zero commodity, zero
equity, zero index. The 42 TradFi venue listings carry 140–529 daily bars and median signal
counts of 3–5. At 4h every family is represented.

So daily evidence for equities, indices and commodities exists **only** as Tier B proxy data,
which may never gate capital. For those ~40 listings, **4h is the only venue interval that can
support a capital decision**.

The 30-signal threshold was chosen over the plan's "bar count crosses a threshold" wording
because signal count is what the statistics rest on — a 1,000-bar equity perp and a 1,000-bar
crypto perp differ by an order of magnitude in signals.

## 5. Decisions to settle before Phase 7

1. **`CL` negative prices.** 2020-04-20 closed at −37.63; 2020-04-21 opened at −14. Correct
   data — the April 2020 WTI settlement. But percentage arithmetic is undefined across it: a
   stop-loss percentage, log return or position size off a negative price is meaningless
   rather than merely wrong. Phase 6 must handle, exclude or truncate these two bars
   deliberately; computing straight through yields plausible-looking nonsense.

2. **The four gapped Hyperliquid 4h series.** `BTC`, `ETH`, `SOL`, `ARB` are each missing
   2,262–2,356 bars, every gap ending at exactly `2024-05-25T20:00Z` — one venue-side
   boundary, not four faults. They are Tier A on signal count, and the viewer draws the hole as
   a vertical price discontinuity. EMA ribbon, ATR and every derived stop are computed straight
   across it. Either start these series after the gap, or treat the pre-gap segment separately.

3. **May a proxy series with OHLC violations back a Tier B claim?** Yahoo forex closes fall
   outside their own low–high range on 6.2% of `JPY` bars, 2.9% of `EUR`, 2.4% of `GBP`, plus
   one bar each in `BRENTOIL` and `COPPER` (both universe underlyings). True Range is computed
   from those bounds. `EUR`/`GBP`/`JPY` are not in the universe; the other two are.

4. **The regime filter changes Phase 7's cost, and the plan does not account for it.** The
   handoff's argument that the stop-loss sweep is cheap rests on `computeEmaWaveStopLoss`
   post-processing an *already-detected* signal — so all three stop strategies compute in one
   engine pass. The regime filter is the opposite: `EmaWaveSignalDetector` line 189 does
   `if (!isRegimeFilterPassed(state)) return null`, deciding whether the signal exists at all.
   It therefore **cannot** be swept in one pass — each setting needs its own full engine run.

5. **Tier assignments are conditional on the regime-filter config that produced them.** All
   signal counts here are unfiltered: `regime-filter.mode = "NONE"` is the default and ADX is
   only computed for 11 named `symbol:interval` overrides, 6 of which are in the universe.
   Enabling the filter reduces signal counts — that is its purpose — so series near the
   30-signal line could fall below it. Recompute tiers if the filter policy changes.

6. **The 11 ADX overrides cite superseded evidence.** Their profit factors come from
   `ema-wave-backtest-findings.md`, last reviewed 2026-04-06, and the plan states all published
   numbers are superseded by the True Range fix. Treat them as a prior, not as evidence.

7. Still open from the previous handoff: **per-instrument stop-loss config**. Zero per-symbol
   SL overrides exist; `stop-loss` and `trailing-sl` are global. Phase 4 must be able to hold
   it; Phase 7 produces the evidence.

## 6. Environment

**Stack.** `cd devops/docker && docker compose -f full-stack.yaml up -d`.

Grafana binds host **:3000** and will fail if the `trading-frontend` dev server is running
there. The core services can be started without it:
`docker compose -f full-stack.yaml up -d kafka-1 kafka-2 kafka-3 schema-registry-local kafka-connect timescaledb`.

After a fresh volume, register the sinks: `./connect/register-sink.sh localhost:8083`. Init
scripts `001`→`005` run in order only on an empty volume; `005` adds `data_source`.

**Engine.** `export JAVA_HOME=$(/usr/libexec/java_home -v 21)` before any gradle — the default
`java` is 25 and crashes the Kotlin daemon. `./gradlew installDist` then
`./build/install/trading-data-processing-core/bin/trading-data-processing-core`.

**Loaders.** Spring Boot fat jars, `./gradlew bootJar` (not `installDist`). Binance on
**8090**, Hyperliquid on **8092**.

**Backfill.** `python3 devops/scripts/backfill_universe.py [--venue …] [--intervals …] [--only …] [--force]`.
Strictly serial by design. Full run is ~188 jobs.

**Coverage report.** `python3 devops/scripts/coverage_report.py`.

**Yahoo.** `python3 download_historical.py --start 2015-01-01 --output ./data` then
`python3 load_to_kafka.py --input ./data`. Needs `yfinance`, `pandas`, `confluent-kafka`,
`fastavro`.

**Frontend.** `npm run dev` in `trading-frontend`, needs `.env.local` with `DATABASE_URL`.

## 7. Things that will otherwise cost you time

**Binance is USDT-M futures now.** `fapi.binance.com` + `/fapi/v1/klines`, env-overridable. The
futures weight budget is **2400/min**, not spot's 6000, and a `limit=1000` call costs 5 weight
— so 125 ms is the floor and the config uses 150 ms. Any comment citing 6000 is a spot number.

**Hyperliquid's `candleSnapshot` windowing is not characterizable.** Deterministic, but with no
coherent rule: from 2023-01-01 a 135-day 4h window returns 809 rows while 140 days from the
same start returns 0; a 500-candle window works from 2023, 2025 and 2026 but not from
2024-01-01, and stays empty subdivided to 60 candles. **The window size is load-bearing, not a
performance knob** — 500/400/360 return zero rows for ARB 4h where 300 and below work. It is
set to 250. Never infer "history exhausted" from a response; walk every window and validate
against an expected count.

**Both loaders clear the Kafka topic on job start**, so a symbol+interval cannot be filled by
several chunked jobs. Chunking must live inside the loader.

**Hyperliquid's batch endpoint is a rate-limit trap.** `submitBatchJobs` launches one
un-throttled coroutine per coin; 24 coins is ~1,300 req/min against a ~60/min budget.

**TimescaleDB stalls on heavy aggregates.** A `count(DISTINCT symbol)` with `string_agg` over
the full table timed out at 120s. Use `\COPY … TO` plus `docker cp` and aggregate in Python —
that is what `coverage_report.py` does.

**Proxy and venue symbol spaces must stay disjoint.** Yahoo publishes bare names (`GOLD`,
`NVDA`); Binance `XAUUSDT`/`NVDAUSDT`; Hyperliquid `XYZ:GOLD`/`XYZ:NVDA`. `data_source` sits
**outside** the primary key and that is only safe while this holds. If any producer is changed
so two sources can publish the same symbol at the same interval, the column must move **into**
the primary key.

**`next dev` cold-compiles for ~60s** after an edit. `/api/series` answering in 70s once and
0.5s thereafter is compilation, not a query regression — the underlying aggregate is ~3s.

**Weekend gaps are classified only for proxy series.** Venue feeds are 24/7 and any missing bar
there is real; `detectGaps` stays deliberately calendar-blind. `classifyGap` is strict — a
holiday adjacent to a weekend classifies as `other`, which is why `GOLD` splits 525 weekend /
111 other rather than 608/28. Those 111 are the US market holiday calendar.

## 8. Suggested next move

Phase 4 (registry) and Phase 6 (backtest rebuild) are both unblocked and independent; Phase 7
needs both.

Phase 6 is the better next step. Phase 5 has just produced the data it consumes, the three
data-shaped decisions in §5 are all Phase 6's to make, and the plan already flags the simulator
as carrying confirmed correctness bugs — a stop-loss never checked on a signal bar, gaps
filling at the stop rather than the open, and no cost model at all. Until those are fixed, no
number the system produces can gate capital regardless of tier.

Phase 4 is the higher-risk phase, with the Phase 3 golden-file test as its safety net. **When
that test fails during Phase 4, that is the test working** — the regeneration ritual is in its
KDoc.
