# Phase 8, research half: `/charts` from the registry, and `/backtests`

Date: 2026-12-22 · Approved by the project owner in chat on 2026-12-22
Implements: tasks 8.2 and 8.3 of [`2026-09-02-universe-scale-up-plan.md`](2026-09-02-universe-scale-up-plan.md)
Plan: [`2026-12-22-phase8-research-views-plan.md`](2026-12-22-phase8-research-views-plan.md)

## Why

Nothing clears the proof gate, so an admin UI for live trading has nothing to administer. What is
missing is a way to read run 5 without hand-written SQL, and without repeating the misreadings
Phase 7 documented.

## Goals

- `/charts` lists series from the registry, with venue, cluster and tier.
- `/backtests` answers "what did this configuration do across instruments", "what did selection pick",
  and "what did every configuration do on this instrument".
- The Phase 7 lessons are built into the display, not left to the reader.

**Non-goals:** 8.1 (registry CRUD, pin, exclude), any engine flag, any database write or migration,
re-running selection under the concentration guard, the prod rebuild.

**Anti-goal:** a leaderboard. A page that puts a 5-trade PF of 4.5 at the top has failed even if every
number on it is right.

## Reading rules the UI enforces

1. **Test window is the result.** Train is shown beside it, dimmed. `full` contains train, so it is
   shown only for signal-type attribution, which exists in no other window, and is labelled in-sample.
2. **Fewer than 20 trades is noise.** Every PF carries its trade count. Below 20 the whole result is
   greyed, tagged `noise`, and ranked below every row that has 20 or more. Among themselves noise rows are
   ordered by trade count, never by PF.
3. **A pooled PF names its top series**: that series, its share of gross profit, the PF without it, and
   `pass` / `breach` / `n/a` at 0.20, on the same definitions as `selection.py` guard 7. A pooled PF of
   1.5 or more is highlighted only when that status is `pass`.
4. **Looking through configurations is selection.** The series page says how many configurations are on
   screen and that picking the best test row is choosing on the test window.
5. A missing PF is never blank: `no trades` (metrics null) and `no losses` (gross loss 0) are different.

## Pages

**`/backtests`** (URL state: `run`, `variant`, `stop`, `filter`, `toggles`, `interval`, `tier`, `eligible`)

- *Run header:* run uid, split date, code versions, universe version.
- *One configuration across instruments.* Default is the shipped configuration over capital-eligible
  series. A pooled summary, then one row per series: venue, cluster, tier, train, test, return, max
  drawdown, share of test gross profit.
- *What selection picked:* the 41 `instrument_best_config` rows, with concentration computed on read for
  both windows (the guard acts on train) and a count of the rows it would have rejected. `overrides_verified` is shown as what it is, "test PF ≥ 1.5",
  because it has no trade-count condition: 14 of run 5's 15 flagged rows have fewer than 20 test trades.

**`/backtests/[symbol]/[interval]`** (`run`, `variant`): every configuration for one series, 270 per
variant, train beside test; signal-type attribution for the shipped configuration; link to the chart.

**`/charts`** accepts `?symbol=&interval=`, so the backtest pages can link to it.

### Why two pooled numbers for the shipped configuration are both right

The instruments view pools all 33 eligible series: test PF **1.305**, ZECUSDT 22.0%. The selection
table's L0 row pools the 27 of them with at least 20 *train* trades: **1.404**, top share 24.9%. The page
says so where the numbers appear.

## Approaches considered

| | Trade-off |
|---|---|
| **Server components reading Postgres directly, URL state** (picked) | Linkable, no client fetch code, nothing for a stale response to race |
| Route handlers plus a client explorer, like `/charts` | Consistent with `/charts`, but it earns its complexity from an interactive chart this page does not have |
| Materialized summary table | Faster reads, but a write and a migration for queries that already run in under 200 ms |

Concentration on read rather than persisted: approved. Persisting it means re-running selection, which
changes published winners. Follow-up.

**Equity curves are left out.** `backtest_result` stores aggregates only and the per-trade exports are
gone. The page says so.

## Queries

No new index. Measured on run 5 (1,860,822 rows, 3.7 GB), JIT off:

| View | Access path | Time |
|---|---|---|
| Series list for `/charts` | registry tables only; replaces a `GROUP BY` over 640,826 rows that took 13.3 s | ~1 ms |
| One configuration across series | `backtest_result_cell_uq`, one probe per universe member | 62 ms |
| Selection concentration | same index, L0–L4 configs × members | 183 ms |
| Series page | `backtest_result_cell_uq` prefix `(run_id, symbol, interval, variant)` | 12 ms |
| Attribution | `backtest_result_cell_uq` full key | <1 ms |

**The trap:** filtering `backtest_result` by configuration without a symbol plans as a parallel scan of
the whole table. Every query must start from `universe_member` and probe by symbol. The index's
`COALESCE(filter_threshold, '-1.0'::numeric::double precision)` and `COALESCE(signal_type, '*')` must be
written exactly like that to be used.

Membership comes from the run's own `universe_version_id`, not `active_universe`, so activating a new
universe version cannot silently drop series from an old run.

The connection pool gets `statement_timeout=5000` and `jit=off`. JIT accounted for 12.8 s of the 13.3 s.

## Known limits

- `/charts` bar count and range now come from the loaded candles, not the list. A series with klines but
  no registry row is not listed; today there are none (222 = 222).
- Concentration counts series, not underlyings. The pooled summary shows both counts.
- Status `n/a` uses the number of eligible series in the scope, where `selection.py` uses the number with
  a surviving training cell. In run 5 both give the same status for every row.
