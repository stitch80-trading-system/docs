# Phase 2 handoff — chart viewer

Date: 2026-09-05
For: a fresh session picking up the universe scale-up at Phase 2.
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md` — read its **Status** section first,
then the **Phase 2** section. This document is the delta: what is true *now*, what the plan does
not tell you, and what you must decide before writing code.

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

Every repo is committed and clean. `trading-data-processing-core/develop` is at `1538265`;
`docs/main` is at `d74acb4`. Nothing is half-finished anywhere.

Phase 2 has **no dependency on any other phase**. It reads TimescaleDB and nothing else.

## 2. Why Phase 2 is next

Phase 1 deleted the four Grafana candle dashboards and removed Grafana's TimescaleDB datasource,
by decision D7 (one tool, one job — Grafana monitors infrastructure). **There is currently no way
to look at a candle in this system.** That gap is deliberate and Phase 2 closes it.

The second reason matters more, and it is the one to keep in mind while building: **this is a
data-quality tool.** Phase 5 backfills 94 listings. A bar-count report will happily pass a series
containing flat candles, duplicated bars, or a hole in the middle. Looking at the chart catches
those. Task 5.8 spot-checks every listing visually using what you build. If the chart is
unpleasant to scrub through, that check will not actually happen.

## 3. Ground truth you will need

### The database is not running

```bash
cd /Users/stitch80/TradingSystem/devops/docker
docker compose -f full-stack.yaml up -d timescaledb
```

`timescaledb` (image `timescale/timescaledb:latest-pg16`) publishes **5432**. Credentials come
from `devops/docker/.env` as `TIMESCALEDB_USER` / `TIMESCALEDB_PASSWORD` / `TIMESCALEDB_DB` — the
compose file uses `${VAR:?set in .env}`, so it refuses to start rather than defaulting. Historic
values in project notes are user `trading`, db `trading_data`; **confirm against `.env`, do not
assume.**

**I could not verify what data is actually in there** — the container did not exist during Phase 3,
so it has never been checked this session. Before building anything, run:

```sql
SELECT symbol, interval, count(*), min(open_time)::date, max(open_time)::date
FROM enriched_klines_backtest GROUP BY 1,2 ORDER BY 1,2;
```

and the same for `enriched_klines`. If the tables are thin, that changes what you can usefully
render, and it is worth telling the user before you build a viewer for data that is not there.

### Two tables, same shape

`enriched_klines` (live) and `enriched_klines_backtest` (backtest). The live/backtest toggle in
task 2.4 is just which table you select from.

Columns that matter for charting — from `devops/docker/init-scripts/001-schema.sql` and
`003-ema-wave-columns.sql`:

```
symbol, interval, open_time, close_time          -- keys
open, high, low, close, base_volume              -- candles
ema_34_high, ema_34_close, ema_34_low            -- the ribbon (EMA Wave)
ema_8, ema_21                                    -- signal EMAs
adx                                              -- second pane
ew_signal, ew_signal_type                        -- EMA Wave markers
ew_sl_price, ew_sl_pct, ew_sl_strategy           -- stop level on signal bars
ew_tp1_price, ew_tp2_price, ew_tp3_price
rsi, stoch_k, stoch_d, ao, ema_20, ema_50, atr   -- Divergence+Momentum indicators
signal, signal_type, sl_price, tp1_price…        -- Divergence+Momentum signals
```

`open_time` is `TIMESTAMPTZ`; OHLC are `NUMERIC` (parse carefully in JS — `NUMERIC` arrives as a
string over most Postgres drivers, and silently becoming `NaN` in a chart series is a bad
afternoon). Indicators are `DOUBLE PRECISION`.

Note there are **two strategies** in one table — unprefixed columns are Divergence+Momentum,
`ew_`-prefixed are EMA Wave. Phase 2 only needs the EMA Wave set per task 2.3, but the columns
are right there if a toggle is cheap.

### The frontend is greenfield

There is no `package.json` anywhere in the tree. Nothing to extend, no conventions to match, no
existing lint or tsconfig. You are choosing everything.

### Charting library is already decided

Decision **D6**: **TradingView Lightweight Charts v5**, Apache-2.0. Multi-pane for the ADX
subchart, native markers for signals. The paid Charting Library is explicitly not needed. Do not
re-evaluate this; if you hit a v5 API wall, say so rather than quietly switching libraries.

## 4. The work

From the plan, unchanged:

| # | Task | Model |
|---|---|---|
| 2.1 | Scaffold the Next.js app and the read API over TimescaleDB. **This shell is reused unchanged by Phase 8.** | Sonnet |
| 2.2 | API: candles and indicators for a symbol, interval and date range, from both tables. | Sonnet |
| 2.3 | `/charts` with Lightweight Charts v5: candles, EMA(34) ribbon, EMA(8/21) overlay, ADX in a second pane, signal markers. | Sonnet |
| 2.4 | Symbol and interval picker, live-versus-backtest toggle, and a gap indicator marking missing bars. | Sonnet |
| 2.5 | Review. | Opus (reviewer) |

**Done when:** a BTCUSDT 4h chart renders with ribbon, ADX pane and signal markers; switching
between live and backtest tables works; and a series with a deliberately deleted bar shows the gap.

### Scope guards — the plan is explicit about these

- **The symbol list comes from `SELECT DISTINCT` on the table, not from a registry.** The registry
  does not exist until Phase 4. Phase 8 replaces this picker. **Do not build a registry dependency.**
- **No auth work.** Named in the plan's risk table as the way this phase grows out of control.
- Read-only. No writes, no mutations, no admin views — those are Phase 8.
- The listed risk is "Phase 2 grows into the whole frontend and delays everything." The stated
  mitigation is that the scope is fixed. Hold that line; if you think something extra is genuinely
  required, ask rather than absorb it.

### The gap indicator deserves thought

Task 2.4's gap indicator is the part with real design content, because it is the feature that makes
this a data-quality tool rather than a pretty chart. A gap is a missing bar in an otherwise regular
series — for `4h`, a 4-hour step that is absent. Worth deciding deliberately: how you detect it
(expected step from the interval string vs. observed deltas), how you show it, and how you handle
instruments that gap *legitimately*. That last one matters more than it sounds: the ~40
equity/index/commodity perps arriving in Phase 5 close on weekends and holidays. A viewer that
screams "gap" every Saturday on every traditional asset is a viewer people stop looking at.

## 5. Things a fresh session will not otherwise know

### The data in the database was produced by a superseded engine

Phase 3 fixed a bug where True Range was computed from the current bar's close, making
`TR ≡ high − low` on every bar. This changed **every ATR value**, and therefore every `sl_price`,
`sl_pct` and take-profit level the engine emits.

**The rows currently in TimescaleDB were written before that fix.** So the stop levels you render
are stale — computed by an engine version that no longer exists. This does not block Phase 2 (the
candles and EMAs are unaffected; the ribbon and EMA(8/21) are correct), but:

- do not treat rendered `ew_sl_price` as authoritative,
- expect those values to move when the backtest branch is re-run,
- and it is worth a visible note in the UI, or at minimum in the code, so nobody reads a stale stop
  off a chart and trusts it.

Details in `docs/plans/2026-09-04-phase3-test-plan.md`, finding F1.

### The engine emits no exit signals

Finding F6. Under the default config `trailing-sl.strategy = "NONE"`, and the only exit path in the
engine returns before it is reached. `exit.*` config exists but is unimplemented. So `ew_signal` in
the database contains **only `BUY` and `SELL`** — never `EXIT_LONG` or `EXIT_SHORT`, despite
`CONTEXT.md` defining those as valid Signal values. Do not build marker rendering that assumes exit
markers will appear; do not spend time debugging their absence.

### EMA21_CONFLUENCE means something looser than it sounds

`ew_signal_type` is dominated (~85%) by `EMA21_CONFLUENCE`. As of 2026-09-04 the glossary was
corrected: it is a **half-plane** test (`close <= EMA(21)` for a BUY), not a proximity test. If you
render a legend or tooltip explaining trigger types, use the corrected wording in `CONTEXT.md`.

### Conventions

- **Every component is its own git repo** with a remote at
  `https://github.com/stitch80-trading-system/<name>`, checked out as a sibling directory under
  `/Users/stitch80/TradingSystem/`. The frontend will presumably follow — see the open question below.
- **Model routing** (plan section 6, and the user's global instructions): plan in the main loop,
  execute through subagents, verify in the main loop. Sonnet `implementer` for code against a
  settled spec, Haiku `scout` for bulk reading, Haiku `test-runner` for suites and builds, Opus
  `reviewer` for the finished change-set. Give implementers complete specs — they cannot ask questions.
- **Cap subagent output.** A Phase 3 agent was killed for exceeding the 64k output limit while
  writing one large test file. Tell agents to keep reports under ~40 lines and split large tasks.
- The `JAVA_HOME`/Corretto-21 issue in project memory is **Kotlin-only** and irrelevant here.

## 6. Decide before you start

1. **Where does the app live, and what is it called?** A new sibling directory is implied by task
   2.1 ("scaffold the Next.js app"), and every other component is its own repo with its own remote.
   Nothing in the plan names it. Confirm the name and whether a new GitHub repo should be created —
   do not guess and push.
2. **Node/package manager.** Nothing is installed or pinned in this project. Check what is on the
   machine before choosing.
3. **How the app reaches Postgres in dev.** The container publishes 5432 on the host, so a local
   `next dev` can connect directly — but decide whether the app is also meant to run inside the
   compose stack, since Phase 8 and eventual deployment will want that.

## 7. Do not re-open

Decided, with reasoning in `adr/0001-signal-engine-is-source-of-truth.md`, the plan's Decisions
table, and project memory: engine-as-truth; V3-BE1R as the go-live policy; the three-tier evidence
model; registry in Postgres published over a compacted Kafka topic; Grafana as monitoring-only;
Lightweight Charts v5 as the charting library; one Next.js app delivered in two phases.

## 8. First moves

1. Read the plan's Status and Phase 2 sections.
2. Start TimescaleDB and find out what data actually exists. Report that before building.
3. Settle the three open questions in section 6 with the user.
4. Then scaffold — remembering the shell is Phase 8's too, so it is worth getting the API boundary
   right even though the chart route is all that ships now.
