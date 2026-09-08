# Phase 4 outcome, and handoff to the next session

Date: 2026-09-08
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md`
Execution plan: `docs/plans/2026-09-07-phase4-registry-plan.md`
Previous handoff: `docs/plans/2026-09-07-phase6-outcome-handoff.md` — its §6 environment notes and
§7 gotchas still apply.

---

## 1. Where the project stands

| Phase | State |
|---|---|
| 0–3, 5, 6 | done |
| **4 — instrument registry** | **done 2026-09-08** |
| 7 — full-universe backtest | **unblocked** |
| 8 — admin + backtest UI | **unblocked** |

**All four repos are pushed.** `docs` on `main`; `devops`, `backtest-analyzer` and
`trading-data-processing-core` on `develop`. See §2 for the ranges.

## 2. What Phase 4 delivered

| Repo | Range | Tests |
|---|---|---|
| `docs` | `34e9e3a..663b4b4` | ADR 0002 |
| `devops` | `7e19eaf..6842add` | 36 → **110** |
| `backtest-analyzer` | `d4953a0..d707aaf` | 249 → **261** |
| `trading-data-processing-core` | `19b2d01..ed5056f` | 113 → **139** |

**Test totals: 249 → 510 across the three code repos.**

- **ADR 0002** — `docs/adr/0002-instrument-registry-is-the-control-plane.md`. The boundary with
  ADR 0001, the three symbol namespaces, tier as a property of `(listing, interval)`,
  `may_gate_capital` as derived, and why six ADX overrides are carried unverified.
- **Schema** — `devops/docker/init-scripts/006-instrument-registry.sql`: five tables and the
  `active_universe` view. Applied by hand to the live database; additive and idempotent.
- **Seed loader** — `devops/scripts/registry_seed.py`. 83 instruments, 128 listings, 222 members.
- **Screener** — `devops/scripts/screener.py`. Seven filters as a pure function over fetched
  candidates.
- **Publisher** — `devops/scripts/registry_publish.py` → compacted `config.instruments`, 222 records.
- **Engine consumer** — a `ConfigResolver` seam, a global store, and generation-based cache
  invalidation in `IndicatorProcessor`.
- **Analyzer** — `backtest-analyzer/ema_wave/registry_store.py`: two backing stores behind one
  protocol; `lookup()` and every caller unchanged.

### The registry, as seeded

```
83 instruments · 128 listings (70 binance, 24 hyperliquid, 34 yahoo) · 222 members · 51 clusters
tiers:  4h A=79 C=15   ·   1d A=33 B=34 C=61
may_gate_capital: 112 of 222 — every one Tier A and venue-sourced; all 34 Tier B are proxy
```

## 3. The result that matters

**`EmaWaveGoldenFileTest` never went red once**, across every task including the two that rewrote how
the live signal path resolves its per-instrument config. The golden CSVs are byte-identical to their
pre-phase state. That is the strongest available statement that **this phase changed no signals**.

Everything ships **off**: `registry.enabled = false`, `enforce-membership = false`,
`forward-signals = false`. With those defaults the engine's behaviour is what it was before Phase 4 —
the `ConfigResolver` seam defaults to the HOCON implementation, so every existing test and the golden
file exercise the identical path.

## 4. What was wrong, and would not have been found by testing

Two defects in this phase produced entirely plausible output and were invisible to every test.

**The screener passed 4 of 761 candidates.** That reads as a strict screener. The cause was a single
constant: `CORRELATION_WINDOW_DAYS = 136` reused as the window for Kaufman's Efficiency Ratio. The two
statistics want opposite windows — correlation clustering stabilises with a longer lookback, while ER
decays roughly as 1/√N over any round-tripping path. BTCUSDT's ER was **0.0119 at 136 days against a
0.20 threshold, and 0.29–0.40 at 20/30/50 days**. That one constant rejected 483 of 528 Binance
candidates. After the split: **52 of 761**.

**Registry overrides would have silently done nothing.** The registry publishes snake_case
(`{"regime_filter": {"mode": "ADX"}}`); HOCON is kebab-case (`regime-filter`). `withFallback` does not
override `regime-filter` with `regime_filter` — it adds an unused key. Every override would have
no-opped while the engine logged 222 records loaded and its generation counter climbed. Fixed by
`kebabizeKeys()`, which rewrites map keys recursively and leaves values untouched, so `"ATR_OFFSET"`
survives as a value.

**Both surfaced only because rounds were required to report what they could not measure rather than
substitute something reasonable.** The engine defect was caught by an implementer checking a
pseudocode assumption; the screener defect by a reviewer hand-verifying a flagship symbol against
live data.

## 5. Decisions settled

1. **The six ADX overrides are carried, flagged unverified.** `universe_member.overrides_verified` is
   `false` on all six. Their `application.conf` profit factors were computed on **1–3 signals each**
   and predate both the Phase 3 True Range fix and the Phase 6 cost model. Phase 7 must re-derive or
   drop them.
2. **Five of the eleven HOCON override keys are dead** — `XYZ:NATGAS/EUR/GBP/JPY/DXY:1d` reference
   symbols with no bars anywhere. They were written for Hyperliquid HIP-3 listings that never
   materialised on-venue; those assets exist only as Yahoo proxies. They stay in `application.conf`
   (removing them was never authorised) and `OverrideKeyValidator` now reports them.
3. **`family` admits five values, not four** — `forex` added for DXY/EUR/GBP/JPY, Yahoo-only Tier B
   series with ~3,000 daily bars each. `CONTEXT.md`'s Family entry is now one word stale.
4. **No default DSN anywhere.** `REGISTRY_DSN` is required and raises when unset. The absence of
   `REGISTRY_DSN` in `backtest-analyzer` selects `CsvStore` — a documented fallback, now recorded in
   the report (§7).
5. **The screener measures or refuses.** Any filter input it cannot measure is `None`, the candidate
   is `unscreenable`, and `--write` refuses. It never substitutes.

## 6. Environment

Unchanged from the Phase 5 handoff §6. Additions:

**Everything registry needs the DSN exported** (the password is a 20-char secret in the gitignored
`devops/docker/.env`; never write it into a file):
```bash
export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
export REGISTRY_ADMIN_DSN="$REGISTRY_DSN"     # the test fixtures read this one
```

**Applying a migration to the running stack** — `001`–`005` run only on an empty volume; from `006`
on they are additive, idempotent and applied by hand:
```bash
docker exec -i timescaledb psql -U trading -d trading_data < devops/docker/init-scripts/006-instrument-registry.sql
```
`docker compose down -v` destroys the 640,826-row backfill and is not a migration strategy.

**The registry scripts:**
```bash
python3 devops/scripts/registry_seed.py [--draft] [--force]
python3 devops/scripts/registry_publish.py [--write]        # default --dry-run
python3 devops/scripts/screener.py --dry-run [--limit N]    # default --dry-run; --write refuses today, see §7
```

**Running the engine against the registry:**
```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21)   # default java is 25 and crashes the Kotlin daemon
./gradlew installDist
APP_REGISTRY_ENABLED=true ./build/install/trading-data-processing-core/bin/trading-data-processing-core
```

**A stray engine instance (PID 62368) had been running since 2026-09-06 13:24**, holding the default
state-dir lock and forcing every verification run onto an isolated app-id, state-dir and ports. It was
**killed at the end of this session** (§10). If a future run hits `state directory is locked`, look for
exactly this: a forgotten engine from an earlier session, not a problem with your own invocation.

## 7. Things that will otherwise cost you time

**`screener.py --write` refuses on every run today, and that is the deliverable working.** The 19
`XYZ:*` HIP-3 sub-dex listings sit on `venue='hyperliquid'`, a covered venue, but
`fetch_hyperliquid()` never enumerates sub-dexes — so they would go unevaluated, and the guard refuses
rather than emitting a draft that silently lost them. **The instinct to relax the guard is wrong; the
fix is enumerating sub-dexes.**

**`Listing.wire_symbol` contradicts its own name for 70 of 94 listings.** Binance rows hold the seed
short name (`BTC`); Hyperliquid rows hold the real wire symbol (`XYZ:GOLD`). Anyone addressing a venue
API with it is wrong for every Binance listing — **`api_symbol` is the field**. Preserved deliberately:
the Phase 4 contract was that no caller changes.

**Test counts differ by environment, by design.** `backtest-analyzer` is **261 with `REGISTRY_DSN`**
and **257 + 4 skipped without it**. Seeing 257 does not mean tests regressed; it means the Postgres
tests skipped and the CSV fallback was exercised instead.

**A backtest now records which registry store served it.** `--json-out` reports carry
`run.registry` = `{"store": "csv"|"postgres", "csv_path": …, "universe_version_id": …}`. **Check it on
every Phase 7 run.** Without the env var exported a sweep reads the seed CSV, and before this field
existed those numbers would have been indistinguishable from registry-backed ones.

**A `ps | grep` wait loop will hang forever, and it cost this phase three subagents.** The idiom

```sh
until ! ps aux | grep -q "[v]alidate_r2.py"; do sleep 5; done
```

**can never terminate.** The `[v]` bracket trick stops `grep` matching its own grep process; it does
**not** stop it matching the **enclosing shell**, whose `eval '…'` command line contains the literal
pattern. So `ps aux` always finds the loop itself. One was found still spinning **13.5 hours** after
its target had exited — zero real matching processes, yet the test still returned MATCH.

Two corollaries that made it invisible: the **harness marked the task finished while the OS process
kept running** (the owning agent believed it had timed out at exit 144; the shell was alive with a live
`sleep 5` child hours later), and **`ListAgents` lists subagents only** — background shell tasks do not
appear there. To wait on a background process, poll a **PID** (`kill -0 "$pid"`) or a sentinel file,
never a `ps | grep` of a pattern that appears in the waiting command's own argv.

**Every pre-Phase-6 backtest figure remains superseded**, for the reasons in the Phase 6 handoff §3.

**The screener's `min_efficiency_ratio = 0.20` threshold is unvalidated.** Its provenance and original
window are recorded nowhere, and the window it is paired with was chosen on statistical grounds
(30 days) rather than recovered. Of the seeded 70 Binance listings, 35 pass. **Settle the
threshold/window pair before the first real `--write`.**

**Three `CONTEXT.md` corrections are outstanding**, all consequences of this phase:
- `:94` — `xyz:GOLD` "has 629 bars on 4h and 106 on 1d". The real figures are **1,547 bars Tier A at
  4h and 259 bars Tier C at 1d**; the stale numbers predate Phase 5 and, worse, invert the tier
  letters. The same figure also sits in `2026-09-02-universe-scale-up-plan.md:457,515`.
- The **Family** entry lists four families; there are now five (`forex`).
- The **Wire symbol** entry's example `xyz:GOLD` is lowercase — that is the *API* symbol. Config
  override keys match uppercase `XYZ:GOLD`.

## 8. Deferred findings, triaged by the final review

Twenty-three were deferred during execution; **none is must-fix-before-merge.** Ten are worth doing
soon:

| Finding | Where |
|---|---|
| `pytest.skip` on unset DSN means a suite can report green without running | `devops/scripts/tests/test_migration_006.py` |
| `len(keys) != 11` guard against a silent-zero override parse is untested | `registry_seed.py` |
| `--force` delete-and-reseed path is untested — it deletes a universe version | `registry_seed.py` |
| Collision check scans only the incoming batch, never existing rows | `registry_seed.py` — see below |
| `min_efficiency_ratio` threshold/window pair unvalidated | `screener.py` |
| `_hyperliquid_candidate()` still hardcodes `24 * 365` instead of the shared helper | `screener.py` |
| `(key, generation)` cache is never evicted | `RegistryConfigResolver.kt` — see below |
| Typo'd registry jsonb override keys merge silently; Task 8's validator covers HOCON keys only | `RegistryConfigResolver.kt` |
| No direct test pins "split on the last colon" for the registry branch | `OverrideKeyValidator.kt` |
| `Main.kt` still passes an inert `enforceMembership` (commented, not removed) | `Main.kt:186` |

Two need their **trigger** stated correctly, because the obvious one is wrong:

- **The cache leak is driven by republish frequency, not uptime.** Key space is bounded — unknown keys
  return early and never enter the cache, and an unchanged record does not bump the generation. An
  engine up for a year with no republish leaks nothing; one wired to an automated screener→publish
  loop leaks 222 entries per run.
- **The collision check's real trigger is a second `registry_seed.py` run with refreshed CSVs**, not a
  second screener run. `screener.py` writes only `screener_run`, `universe_version` and
  `universe_member` — it never touches `listing`, so it cannot reach the hole. A re-seed needs no flag
  (a new `screener_run_id` skips `AlreadySeeded`) and lets `ON CONFLICT DO UPDATE` silently rewrite
  `venue`, `fee_bps`, `funding_apr` and `costs_modelled` — cost data that gates capital.

**`InstrumentConfig.avsc` is illustrative documentation, not the source of truth.** Nothing in
`src/main/kotlin` reads it; production uses `GenericAvroSerde` with the reader schema from Schema
Registry, whose `BACKWARD` compatibility is the actual enforcement. It now carries a `doc` saying so.
Do not build a sync mechanism for a file nothing reads.

**One cosmetic residue:** `report_json.build_report`'s `registry_provenance` defaults to `None`. Both
production callers pass it, but a future third `--json-out` path would silently regress with no test
to catch it.

## 9. Suggested next move

**Phase 7 (full-universe backtest).** It is unblocked: the registry is seeded, `backtest-analyzer`
reads it with no caller changed, and every run now records its own data provenance.

Before starting, three things from the Phase 6 handoff still stand and are not superseded by this
phase: gate on a **distribution** rather than a point estimate (a tie-break rule carrying no
information moved the headline return by 7.5×); rank on **V1-SL**, the only engine-expressible
variant; and if the sweep is to cover **trailing-SL modes**, fix engine defects F12 and the gap fill
first — any trailing-SL number produced before those fixes is not measuring the system you would
deploy.

Phase 8 is equally unblocked and is the cheaper of the two.

---

## 10. The state you will find, and how to resume

**The session ended with everything stopped.** Nothing is running: no engine, no containers, no
background jobs.

- The stray Signal Engine (PID 62368, running since 2026-09-06) was **killed**. No engine JVM remains.
- The Docker stack was stopped with `docker compose stop` — **not** `down`, and emphatically not
  `down -v`. All four volumes survive: `data-stack_timescaledb-data` and `data-stack_kafka-{1,2,3}-data`.

**Verified immediately before shutdown**, so this is what should come back:

| | |
|---|---|
| registry | 83 instruments · 128 listings · 222 members · **112 gating** · 1 version |
| `enriched_klines_backtest` | **640,826** rows |
| `enriched_klines` | 0 rows (no realtime producers have ever run) |
| `config.instruments` | offset **222** |

### Resuming

```bash
cd devops/docker
docker compose -f full-stack.yaml up -d kafka-1 kafka-2 kafka-3 schema-registry-local kafka-connect timescaledb
```

Grafana is deliberately excluded — it binds host `:3000` and collides with the frontend dev server.
Then re-verify the four numbers above before trusting anything; if they differ, stop and find out why
rather than re-seeding.

Everything registry-related needs the DSN exported (see §6). The sinks restore themselves on startup
and their upsert path is idempotent — Connect re-consuming `enriched.klines*` after a restart left the
row count unchanged, which was checked.

**`docker compose down -v` destroys the 640,826-row backfill.** It is never the right command here.
