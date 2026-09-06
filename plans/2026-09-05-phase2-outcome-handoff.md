# Session outcome (Phase 2 + D+M decommission), and handoff to the next session

Date: 2026-09-05 (rev 2 — extended past Phase 2 to cover the Divergence+Momentum removal)
Supersedes: `docs/plans/2026-09-05-phase2-handoff.md` (that document's §3 environment facts and
§5 gotchas are still accurate and still worth reading; its §6 work list is done).
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md`.

---

## 1. Where the project stands

| Phase | State |
|---|---|
| 0 — land the repos | done, pushed |
| 1 — monitoring | done, pushed |
| **2 — chart viewer** | **done, pushed 2026-09-05** |
| 3 — processing core | done, pushed 2026-09-04 |
| 4 — instrument registry | unblocked, not started — **next**, and now smaller than the plan text suggests (§4) |
| 5 — data acquisition | unblocked, not started — long-running, worth starting early |
| 6–8 | not started |

All four repos clean and pushed:
`trading-data-processing-core` `7284639` · `devops` `66e15c7` · `notification-service` `686161f` ·
`trading-frontend` `88454a0`.

**Stack is UP with smoke-test data only** (1,486 rows, BTCUSDT 4h). The full dev dataset was not
reloaded — Phase 5 supersedes it. See §7.

Not a phase, but done this session: the **July decommission list is complete** — Divergence+Momentum
removed from the engine, root-level CSV/tarball leftovers deleted, CoinGecko connector removed.

## 2a. The chart viewer (Phase 2)

A read-only Next.js 16 app over TimescaleDB at `/charts`. Eight commits, from an empty repo.

**Run it:** `npm run dev` in `trading-frontend`, then `http://localhost:3000/charts`.
Needs `.env.local` with `DATABASE_URL` (password from `devops/docker/.env`, never committed).
Containerised: `docker compose -f full-stack.yaml --profile frontend up -d` — **host port 3001**,
because grafana already binds 3000. Profile-gated, so a plain `up -d` still starts infra only.

**Stack decisions** (the two questions left open in the previous handoff's §7):
- **npm.** It stays one app through Phase 8, never a workspace, so pnpm's monorepo strengths
  would never be used and it costs a corepack line in every Dockerfile.
- **Docker service now, profile-gated.** Phase 8 inherits a working deploy path instead of
  retrofitting one, and nobody pays for it on a normal `up -d`.

**What it renders:** candles; EMA(34) ribbon as three equal-weight lines — High green, Close blue,
Low red; thinner EMA(8)/EMA(21); ADX in a second pane; BUY/SELL markers; a TradingView-style OHLC
readout; a hover chip with signal type, SL and TP; symbol/interval pickers; a live-vs-backtest
toggle; and the data-quality banner.

## 2b. Divergence+Momentum removed, and the stop-loss sweep prepared

Asked for mid-session, and done in three ordered steps. The order mattered — see the traps in §6.

1. **Documented first.** `docs/strategies/divergence-momentum.md` (~342 lines, matching the house
   style of `ema-wave-strategy.md`) plus a **verbatim source snapshot** at
   `docs/strategies/divergence-momentum/src-snapshot/`: the three Kotlin files, the D+M integration
   test, the `app.signal` config block, the `IndicatorProcessor` excerpts, and the three
   `symbols/*.conf` per-symbol tuning files whose comments carry the backtest evidence behind each
   override. Enough to reimplement as a separate module without git archaeology.
2. **Fixed `F11` and made the engine emit all three stop prices** (engine `3441640`). `RECENT_SWING`
   now uses **confirmed** swing pivots via EMA Wave's own `indicator/EmaWaveSwingPivotDetector`,
   configured by `app.ema-wave.stop-loss.swing-lookback` / `swing-confirm-bars`. Note
   `swing-lookback` now counts **confirmed pivots, not bars** — a deliberate reinterpretation,
   documented in its KDoc.
3. **Removed D+M** (engine `c8e4150`, devops `354f9ff`, notification-service `686161f`) — ~2,870
   lines across 24 files: the strategy code, its config, its Avro fields, its DDL columns, its sink
   mappings, its `MessageFormatter` branch, and its tests.

**EMA Wave behaviour is provably unchanged** — the Phase 3 golden files are byte-identical across
the whole session (`git diff 1538265..HEAD -- src/test/resources/golden/` is empty). Engine tests
went **108 with 1 failing → 99 with zero failing**; the drop is deleted D+M tests, including a
`StopLossBacktestTest` that had been failing against the empty live table all along.

**Resolved by teardown rather than migration.** Rather than run
`004-remove-divergence-momentum-columns.sql` against live data, the stack was torn down with
`docker compose -f full-stack.yaml down -v` on 2026-09-05. **The database is now empty and the
stack is down** — see §7. On the next `up -d` the init scripts run in order: `001` creates the base
schema (still including the D+M columns — deliberately left as history), `003` adds the EMA Wave
columns including the three new stop-price pairs, and `004` drops the D+M columns. Net result is a
clean D+M-free schema. `004` is kept rather than folded into `001` so any other environment is also
handled, and so the removal stays auditable.

## 3. The one invariant you must not weaken

The chart viewer is a **data-quality tool** — Phase 5 task 5.8 spot-checks 94 backfilled listings
through it. The failure that matters is not a crash; it is a **green "Data quality: clean" over a
series nobody actually inspected**. An Opus review found two live paths that did exactly that:

- `barCount` reported *rows returned*, so a series longer than the limit rendered its newest window,
  computed gaps over only that window, and called it clean. There is now `totalBars` (via
  `count(*) OVER ()`, which evaluates before `LIMIT`) and a `truncated` flag.
- An interval the parser rejects (`1D`, `1wk`, `1M`) silently switched gap detection off and still
  showed green. There is now `quality.gapCheck: 'ok' | 'unsupported-interval'`.

**"Clean" now requires five conditions**: no gaps, no flat bars, `gapCheck === 'ok'`,
`truncated === false`, no mid-series indicator holes. Anything that makes one of those cheaper to
satisfy is a regression, however reasonable it looks in a diff.

Related, same spirit: indicator nulls *between* two real values are emitted as whitespace points so
the line visibly breaks. Leading warm-up nulls are still dropped. A partial engine re-run that left
`ema_21` null for a stretch must not read as a calm trend.

## 4. Phase 4 got smaller — resolved, no longer an open question

Earlier in this session this was flagged as a gate on Phase 4 task 4.2. **It is now settled.**

The question was whether `universe_member.strategy_overrides jsonb` could stay as narrow as the
plan's `{"regime_filter":{"mode":"ADX","threshold":25}}` example. It can. With D+M gone, the
per-symbol override surface is **11 blocks, every one of them nothing but `regime-filter.mode`** —
D+M had owned 18 of the 19 keys. Task 4.2 is close to done as drafted.

Still true and still required: the three-level merge (`SYMBOL:interval → interval → default`) must
survive the move into the registry, and the engine must gain no DB dependency — overrides reach it
over the compacted `config.instruments` topic, so ADR 0001 holds.

**One thing genuinely still open:** *stop-loss config is not per-symbol today at all.* Zero
per-symbol SL overrides exist; `stop-loss` and `trailing-sl` are global. So "tie SL to the
instrument" is not a migration — it is *deciding* a per-instrument stop, which needs per-instrument
evidence. Phase 4 must be able to **hold** it; Phase 7 produces the evidence (§5). Do not let that
widen Phase 4's "done when".

## 5. Phase 7 got bigger, but stays cheap — and the engine already emits what it needs

Also resolved this session. The user asked for **V1–V6 across all three stop strategies for every
instrument**. Two findings made that far less costly than it sounds:

- `computeEmaWaveStopLoss` post-processes an **already-detected** signal. The stop strategy sets a
  price; it never changes which signals fire. So all three can be computed in one engine pass.
- The engine now emits `ew_sl_atr_price/pct`, `ew_sl_swing_price/pct`, `ew_sl_ribbon_price/pct` on
  every signal bar, alongside the unchanged `ew_sl_price`/`ew_sl_strategy` that live trading reads.
  `F11` is fixed, so `RECENT_SWING` can be compared fairly.

**Task 7.3 is therefore 94 listings × intervals × 6 variants × 3 stop strategies** — 18
configurations per listing-interval, ~3,384 analyzer runs over **one** engine dataset, which is
Python CPU only rather than three full backfill re-runs. Task 7.5's analysis must handle the 3×
wider matrix, and every reported number must name its **stop strategy** as well as its variant and
tier.

Terminology, because two different things get called "SL strategy" and the plan text is ambiguous:
- **Engine `stop-loss.strategy`** — `ATR_OFFSET` / `RECENT_SWING` / `RIBBON_OFFSET`: where the
  *initial* stop goes. Engine-owned under ADR 0001.
- **Analyzer variants V1–V6** — V1-SL, V2-NoSL, V3-BE1R, V4-BE2R, V5-Multi, V6-MBE1R: what happens
  to the stop *after entry*. This is what task 7.3 originally meant by "variants".

Unchanged and worth restating: **Phase 5 backtests nothing.** It is backfill, the coverage report
that assigns tiers, and the visual spot-check in `/charts`. The session is Phase 7, after Phase 6
rebuilds simulator correctness.

## 6. Things that would otherwise cost you time

### Removing a strategy from this engine

Three traps, each of which a straightforward removal gets wrong. All three were hit:

- **`signal/SignalDetector.kt` held two declarations** — `SignalResult`, shared with EMA Wave and
  both record builders, and the D+M `SignalDetector`. It had to be **split**, not deleted.
- **`PivotDetector` was not deletable until `F11` was fixed.** It was the sole writer of
  `state.pivotCandleBuffer`, which EMA Wave's `RECENT_SWING` read. Deleting it first would have
  degraded RECENT_SWING to its ATR fallback **permanently and silently** — no error, no test
  failure. This is why the F11 fix had to come first.
- **`symbols/{BTCUSDT,ETHUSDT,SOLUSDT}.conf` looked like EMA Wave tuning but were pure D+M**
  (`max-ema-gap-pct`, `stop-loss.{buy,sell}.*` with `FIXED_PCT`/`TIME_DECAY` — shapes EMA Wave does
  not have). They are in the snapshot.

The general lesson: the golden-file test is what made this provable. Run it before and after any
engine change and diff the fixture rather than regenerating it.

### Lightweight Charts v5

**`fitContent()` cannot fit a long series.** `minBarSpacing` defaults to `0.5`, so 5,869 bars need
~2,900px and silently clamp to roughly the newest 200 in a 1,200px container — no error, and the
symptom is viewport-dependent, which reads like a layout bug. Compute `barSpacing`/`minBarSpacing`
from container width ÷ bar count.

**Auto-fitting on every size change destroys the user's zoom.** The obvious fix to the above — re-fit
whenever the chart reports a size change — makes manual zoom impossible to keep, because a resize
also fires when the price-axis label width changes as you zoom. The rule now: fit on load and on a
new series, keep re-fitting only while the user has not taken control, and stop permanently once they
wheel, drag, or click a gap to jump to it (`userControlledRangeRef`, owned by `ChartsExplorer`).

**The crosshair default is `CrosshairMode.Magnet`**, which snaps the horizontal line to the nearest
series value and looks like a stuck crosshair. `/charts` sets `CrosshairMode.Normal` explicitly.

### Data facts that look like bugs

**EMA Wave writes no take-profit values.** 0 of 894 signal bars have `ew_tp1/2/3_price`; all 894 have
`ew_sl_price`. It is trend-following — it exits on an opposite signal or the stop, never a fixed
target. The deleted Grafana dashboard had a TP panel whose query ended `AND ew_tp1_price IS NOT
NULL`, so it drew nothing either. The API carries `tp1/tp2/tp3` and the chip renders `—`, so the
fields light up on their own if the engine ever writes them. **Do not debug their absence.**
(Divergence+Momentum did populate TP1/2/3 on all 663 of its signals — that is now history, and those
columns disappear when migration `004` runs.)

**`next dev` rewrites `AGENTS.md` / `CLAUDE.md`** in `trading-frontend`. Committing them with your
work keeps the tree clean; reverting them just re-creates the diff.

**Duplicate `open_time` is structurally impossible** — primary key is `(symbol, interval, open_time)`.
Do not add duplicate detection. Equally, **no weekday or calendar gap special-casing**: these are
24/7 venue feeds and any missing bar is a real gap. That changes only when Tier B Yahoo proxy data
enters the database, which it has not.

## 7. Environment — stack UP, smoke-test data only

The stack was torn down with `down -v` on 2026-09-05 (deliberate: rebuild clean rather than migrate
the D+M columns out of live data), then **brought back up and validated with a smoke test**. The
full 13-series dev dataset was **not** reloaded, because Phase 5 tasks 5.4/5.5 backfill all of those
underlyings anyway at greater depth, and task 5.2 changes the ingestion schema first — reloading now
would mean loading twice.

**Current state:** `kafka-1/2/3`, `schema-registry`, `kafka-connect`, `timescaledb` running; both
JDBC sinks RUNNING. `enriched_klines_backtest` holds **1,486 rows** — BTCUSDT 4h from 2026-01-01, 41
signals. `enriched_klines` (live) is empty. The processing core and the Binance loader were started
for the smoke test and then **stopped**; restart them when you need them.

**The schema is now D+M-free and carries the new stop prices.** Fresh init ran `001` (base schema),
`003` (EMA Wave columns including the three new stop-price pairs) and `004` (drop D+M columns) in
order — 45 columns before, **33 now** (−18 D+M, +6 stop prices). Verified: all 14 D+M columns gone;
`atr`, `adx` and every `ew_*` intact.

### The smoke test earned its keep — it found a real bug

The six new stop-price columns had only ever been proven by unit tests. End to end they failed:
the sink task died with

```
Table "enriched_klines_backtest" is missing fields ([ewSlRibbonPct, ewSlSwingPct, ewSlAtrPrice,
ewSlSwingPrice, ewSlAtrPct, ewSlRibbonPrice]) and auto-evolution is disabled
```

**Root cause: the connector config existed twice.** `devops/docker/connect/register-sink.sh` had it
inlined, and the `enriched-klines*.json` templates beside it were referenced by *nothing*. The
templates got the six new `renameFields` entries; the script kept the stale list. The script is what
actually runs, so the fields arrived camelCase, matched no column, and the whole sink stopped — not
just the new columns, **every row**. Fixed in `devops` `66e15c7`: the templates are now the single
source of truth, the script substitutes their `{{...}}` placeholders and pipes the result over
stdin (which also stops the password reaching the process list or stdout — the old warning about
`register-sink.sh` echoing the password no longer applies).

**Post-fix verification**, all 41 signal bars: `ew_sl_price`, `ew_sl_atr_price`,
`ew_sl_swing_price`, `ew_sl_ribbon_price` all populated; `ew_sl_price == ew_sl_atr_price` on every
row (configured strategy is `ATR_OFFSET`); stops on the correct side (BUY below close, SELL above);
swing stops consistently wider than ATR/ribbon, as confirmed pivots should be. **The Phase 7 sweep
has the data it needs.**

### Rebuilding, when Phase 5 needs it

Recipe: `docs/plans/2026-09-05-phase2-handoff.md` §3 — still correct. Loader ports are Binance
**8090** and Hyperliquid **8092**; `xyz:NVDA` goes in lowercase and is stored `XYZ:NVDA`, and config
override keys must use the uppercase stored form. Observed here: 1,486 bars took ~13 s from REST
call to Kafka, and rows appeared in TimescaleDB within a minute (Kafka Streams needs a metadata
refresh to notice a newly created topic — wait before concluding something is broken).

The pre-teardown dev dataset was 34,388 rows across 13 series. **Do not treat that as a rebuild
target** — Phase 5.4/5.5 supersede it at greater depth. One detail worth keeping if you ever want a
crypto series carrying ADX: SOLUSDT's ADX columns came from a one-off run with the regime filter
forced on globally, `JAVA_OPTS="-Dapp.ema-wave.regime-filter.mode=ADX"`. A default run gives SOLUSDT
no ADX **and more signals**, because the filter also suppresses entries.

Before any `./gradlew`:
`export JAVA_HOME=…/corretto-21.0.11/Contents/Home` — the default `java` is 25 and crashes the
Kotlin daemon. Unit tests: `./gradlew test -PexcludeTags=integration` (99 tests, all passing).

Deliberately deferred, with reasons, in case they resurface:
- **Zero-volume flat-bar detection.** A new detection category; better decided once Phase 5 shows
  what "bad" actually looks like across 94 instruments.
- **URL-encoding the compose `DATABASE_URL` password.** Latent only — the current password is
  URL-safe. It breaks on a password containing `@ : / %`.
- **Engine leftovers from the D+M removal**: the `app.indicators.{rsi,stochastic,ao,ema}` config
  blocks and a now-dead `htfStateMissingCounter` metric in `Main.kt`. Harmless, compiles, worth a
  tidy when someone is next in that file.

## 8. Suggested next move

Phase 4 and Phase 5 are both unblocked and independent. The plan says Phase 5 is long-running and
should start early; Phase 4 is flagged as the highest-risk phase, with the Phase 3 golden-file test
as its safety net (**when that test fails during Phase 4, that is the test working** — the
regeneration ritual is in its KDoc).

Running Phase 5 first front-loads the thing that makes Phase 4's schema concrete: task 5.7's
coverage report is where `bar_count` and `first_bar_at` come from, and 5.8's visual spot-check is
what `/charts` was built for. Phase 4's own blocker is gone (§4), so it can start whenever.

Before Phase 7, settle the one remaining open item in §4: whether per-instrument stop-loss config is
in scope for the go-live policy, given that Phase 7 will now produce the per-instrument evidence for
it.
