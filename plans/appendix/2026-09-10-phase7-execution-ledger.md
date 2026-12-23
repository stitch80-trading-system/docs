# Phase 7 — execution ledger (appendix)

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](../../reports/2026-12-22-ema-wave-go-no-go-review.md).

The rulings, deferred findings and mid-flight corrections recorded while executing
`docs/plans/2026-09-09-phase7-implementation-plan.md`. The outcome handoff distils the
decisions; this preserves the reasoning and the stated cost-if-wrong behind each.

---

# SDD ledger — plan: docs/plans/2026-09-09-phase7-implementation-plan.md

Spec: `docs/plans/2026-09-08-phase7-universe-backtest-design.md` (read; binding authority)
Started: 2026-09-09

## Workspace / branch ruling

Ruling: **no git worktrees; work directly on each component's `develop` branch** — This is a
four-repo project (`docs` on `main`, `devops`/`backtest-analyzer`/`trading-data-processing-core` on
`develop`), and the work drives a live Docker stack, TimescaleDB and Kafka through **absolute**
paths (`~/TradingSystem/...` for the engine binary, the exports and the migrations).
A worktree would relocate those paths and break the engine invocation, the export scripts and the
migration application. Six prior phases all worked directly on `develop`. Task 1 touches `devops`,
which is on `develop`, not a main branch. — Cost if wrong: implementation lands on `develop`
without an isolating branch; recoverable with `git branch` + reset, and nothing is pushed by this
plan.

## Pre-flight conflict scan

### Cross-task pairs sharing a file or interface

| pair | shared surface | produces → consumes | finding |
|---|---|---|---|
| 1 ↔ 11 | `backtest_result` DDL ↔ `sweep._row()` | DDL has 17 cols; `_row()` returns 13 | `tier`/`filter_mode`/`filter_threshold`/`entry_toggles` filled by caller — plan states this explicitly. OK |
| 1 ↔ 11 | `may_gate_capital` value | `_row()` sets it to `listing.costs_modelled` alone | **CONFLICT — see Ruling 1** |
| 1 ↔ 12 | `instrument_best_config` DDL ↔ `select_best` output | DDL cols ⊇ selection output + run_selection fills train/test figures | OK |
| 1 ↔ (only T1) | `devops/scripts/tests/conftest.py` | T1 alone modifies `MIGRATIONS` | no second writer. OK |
| 2 ↔ 11 | `load_signals(filepath, stop_column)` | T11 calls `load_signals(p, stop_column=column)` | signatures match. OK |
| 3 ↔ 4 | `atr_series(candles, period=14)` | T4 calls `atr_series(candles)` | OK |
| 4 ↔ 9 | `filter_signals(signals, candles, mode, threshold=None, atr_sma_period=20)` | T9 calls `(sigs, candles, 'ADX', threshold=25.0)` | OK |
| 5 ↔ 11 | `window_stats(trades, split_date, label, costs_modelled)` | T11 calls `(trades, split_date, vname, listing.costs_modelled)` | OK |
| 6 ↔ 11 | `attribute_by_signal_type(trades, costs_modelled)` | T11 calls with `listing.costs_modelled` | OK |
| 7 ↔ 8 | `replay_sweep.py` CLI | T8 runs `--out-dir --skip-baseline` | flags exist in T7's argparse. OK |
| 7 ↔ 9, 11 | export CSV column set | T7 exports 10 analyzer columns; T9 and T11 read `r['symbol']`, `r['interval']` | **CONFLICT — see Ruling 2** |
| 7 ↔ 11 | `parse_config_key(key)` | T11's `run_sweep.py` consumes | OK |
| 10 ↔ 13 | `run_portfolio(..., variant_by_symbol=)` | T13 builds the map per level | OK |
| 12 ↔ 14 | `instrument_best_config` L5 rows | T14 reads and publishes | OK |
| 12 ↔ (join) | `family`, `cluster_id` in `select_best` rows | not `backtest_result` columns; T12 Step 4 joins `active_universe` | consistent. OK |

### Per-task self-consistency

| task | tests vs code it specifies | files created vs later touched | finding |
|---|---|---|---|
| 1 | assertions match DDL column names incl. `eval_window`; module-scoped autocommit fixture, distinct `run_uid` per test so no cross-test collision | creates 007 + test, modifies conftest | OK |
| 2 | `test_missing_column_in_file_is_refused` builds a 7-field row against a 7-field header | modifies `analyze.py` only | OK |
| 3 | uses `bar()` from conftest; conftest provides it | appends to `indicators.py` | OK |
| 4 | uses `bar()`/`signal()`; signal times are ints matching bar times | creates `regime.py` | OK |
| 5 | ISO strings compare lexicographically; fixture uses ISO | creates `windows.py` | OK |
| 6 | groups on `t['type']`, which is a real trade-dict key | appends to `report_json.py` | OK |
| 7 | pure-function tests only; I/O exercised by running | creates `replay_sweep.py` | OK |
| 10 | `test_symbol_absent_from_the_map_falls_back` asserts `X or len(trades) > 0` | modifies `portfolio.py` | **CONFLICT — see Ruling 3** |
| 11 | `sweep_one(*paths, symbol=…)` matches the definition's positional order | creates `sweep.py`, `run_sweep.py` | OK |
| 12 | `select_best` guards tested incl. inf-PF and min_trades | creates `selection.py`, `run_selection.py` | OK |
| 8, 9, 13, 14, 15, 16 | operational; commands checked against verified Stage A facts | reports + publisher | OK |

### Rulings from the scan

**Ruling 1 — `sweep._row()` must take `tier`.** The plan's `_row()` sets
`may_gate_capital = listing.costs_modelled`, dropping the tier half of the registry's derivation
(`tier='A' AND costs_modelled`), and `capital_eligible` then inherits the error. The plan says
"tier is applied by the caller", but the caller is only documented as filling the `tier` *column* —
nothing corrects the two booleans, and no test catches it because the fixture listing has
`costs_modelled=False`, making `capital_eligible` False either way. Decision: `sweep_one` and
`_row` take a `tier` argument; `may_gate_capital = (tier == 'A' and listing.costs_modelled)` and
`capital_eligible = may_gate_capital and interval == '1d'`. Task 11's dispatch carries this.
— Cost if wrong: one parameter added to two function signatures; trivial to revise. Cost of *not*
ruling: every Tier B and Tier C row is marked capital-gating, which is the exact failure
`capital_eligible` was introduced to prevent.

**Ruling 2 — the export CSV carries `symbol` and `interval`.** Task 7 Step 5 specifies ten
analyzer columns and no identity columns, but each `signals.csv` holds **all 222 series** for one
config, and both Task 9's calibration script and Task 11's `run_sweep.py` group by
`r['symbol']`/`r['interval']`. Decision: the export leads with `symbol,interval` before the ten
analyzer columns. `load_signals` uses `csv.DictReader` and reads columns by name, so extra columns
are ignored and Task 2 is unaffected. — Cost if wrong: nothing at plan time; cost of *not* ruling
is discovering it after the 89-replay sweep and re-exporting, ~2.4 hours.

**Ruling 3 — Task 10's fallback test is tautological and must assert behaviour.**
`assert 'BBB' in symbols or len(out['trades']) > 0` is satisfied by the second clause whenever any
trade exists, so it cannot fail for the reason it names. Decision: rewrite it to give `AAA` a
genuinely different variant (`V2-NoSL`, no stop) and assert that `BBB`'s trades still show
stop-loss exits while `AAA`'s do not — proving the fallback resolved to `variant_cfg` rather than
merely that the call returned. — Cost if wrong: one test rewritten; it is a test-quality fix, no
production code changes.

---

## Task log

Task 1: complete (commits 93376c7..fc93942, review clean — spec ✅, quality ✅)
Task 1: minor (deferred): dead `.rollback()` calls in test_migration_007.py — the scratch_db fixture
  is autocommit, so rollback is a no-op that reads as cleanup. Currently harmless (each test uses a
  distinct run_uid and every constraint is run_id-scoped) but a footgun for the next test added to
  that file. Note: this came verbatim from the brief, i.e. from my own plan text, not from the
  implementer. test_migration_006.py uses a real `clean`/TRUNCATE fixture instead — but that
  fixture's TRUNCATE list does not cover the three new 007 tables, so it was not a drop-in.
Task 1: minor (deferred): full-suite count discrepancy. Implementer reported 118 passed / 0 failed;
  reviewer measured 117 passed / 1 failed. The failure is
  test_registry_publish.py::test_read_current_keys_is_called_when_topic_already_existed, a Kafka-mock
  assertion in a file this diff never touches; it passes 10/10 in isolation. Pre-existing
  test-order-dependent flake, not a regression. Flagged to the final review.

**Ruling 4 (from Task 2 implementation) — times are `datetime`, and the wire format is not ISO-T.**
The Task 2 implementer deviated from the brief's literal snippet and was correct to. Verified at
source: `analyze.parse_time` (analyze.py:77) returns a `datetime`, and both `load_signals` (:106)
and `load_candles` (:124) apply it, so signal-to-candle matching is a dict lookup keyed by
`datetime`. The brief's `'time': r['open_time']` would have made signal times `str` against
`datetime` candle keys — every lookup missing, silently, with zero trades produced. `parse_time`
also accepts only `%Y-%m-%d %H:%M:%S+00`-style strings, never the ISO-`T` form the brief's fixtures
used; real exports in the repo confirm `2023-10-31 16:00:00+00`.
Decision: accept the implementer's deviation as the correct reading. — Cost if wrong: none
observed; the alternative was a silent total failure of signal matching.

**Ruling 5 (propagated) — Task 5 and Task 11 inherit the same defect.** `windows.split_trades` as
written in the plan compares `t['time'] >= split_date` where `t['time']` is a `datetime` and the
plan's `SPLIT` is an ISO string — a `TypeError`, not a wrong answer, so it would fail loudly rather
than silently. Decision: Task 5's `split_trades` takes a `datetime` split date and its fixtures use
`datetime` (or the `%Y-%m-%d %H:%M:%S+00` form); Task 11's `run_sweep.py` parses `--split-date`
into a `datetime` before passing it down. Both dispatches carry this. — Cost if wrong: a type
change in one comparison and its fixtures.

Task 2: complete (commits d707aaf..4394151, review clean — spec ✅, quality ✅)
Task 2: minor (deferred): `test_defaults_to_sl_price` cannot distinguish "reads sl_price" from
  "reads sl_atr_price" — both are 95.0 in the fixture. Inherited from my brief's fixture design.
Task 2: minor (deferred): unused `import pathlib` in test_stop_column.py, inherited verbatim from
  the brief. No pytest warning.
Note: the reviewer independently confirmed Ruling 4's severity — with the brief's literal snippet,
  every dict-keyed signal↔candle lookup would have missed and **every existing backtest would have
  silently produced zero trades**. Averted by the implementer, not by my plan.

**Ruling 6 — batch Tasks 3, 5 and 6 into one dispatch.** All three are the same shape: add one
pure function plus its own test module to `backtest-analyzer/ema_wave`, with complete code and
complete tests already in the plan. They touch three different files (`indicators.py`,
`windows.py`, `report_json.py`), share no surface with each other, and none consumes another's
output — Task 4 consumes Task 3, but Task 4 is dispatched separately afterwards. Reviewing the
combined diff as one unit loses little because the three are independent. — Cost if wrong: a
combined review is less focused than three separate ones; if the reviewer flags anything ambiguous
across the three, I split the fix loop by file.

**Ruling 7 — the engine's ATR is an SMA of True Range, not Wilder-smoothed.** My Task 3 brief
specified Wilder smoothing (`atr = (atr*(period-1) + tr)/period`). Verified at source:
`AtrCalculator.kt` documents "ATR = SMA of True Range over [length] periods" and computes
`state.atrValue = state.atrTrBuffer.average()` over a rolling window. The implementer read the
Kotlin, rewrote the port to match, and re-validated: max abs difference **1.81898940355e-12** over
2,543 BTCUSDT 1d bars, cross-checked at 1.70530256582e-13 on ETHUSDT 4h. Decision: accept the
correction. — Cost if wrong: none; the Wilder version diverged to 1291 by bar 2348, so it would
have mis-stated every ATR-based stop price and every ATR regime-filter decision in the sweep.
Note against myself: the spec's own words were "validated the same way against the engine's own
column rather than against a formula someone believed", and I then wrote a formula I believed. The
validation step is what caught it, which is the argument for keeping that step in every port.

**Ruling 8 — this repo uses bare imports, not package-relative ones.** My briefs used
`from .analyze import compute_stats` inside `report_json.py` and `from ema_wave.x import` /
`from tests.conftest import` in the tests. The implementer verified that the relative form raises
`ImportError` through the real production load path, because `analyze.py` and `portfolio.py` both
do bare `import report_json`. Decision: bare imports throughout, matching the repo's existing
near-universal convention. — Cost if wrong: an import style inconsistent with the rest of the
package; trivially revisable, and the alternative was a module that fails to load in production.

Task 3/5/6: review found 1 Critical + 1 Important + 1 Minor. Entering fix loop.

**Ruling 9 — window/group stats must rebase equity; the defect is in my brief, not the code.**
`compute_stats` derives `final_equity` from `trades[-1]['equity']` and baselines `max_dd` at
`INITIAL_DEPOSIT`, but `equity` is a running total across the WHOLE simulation. Feeding it a subset
— a test window, or one signal type's trades — yields `return_pct`/`final_equity`/`max_dd` that can
carry the wrong sign: reviewer reproduced a test window with `total_pnl -5000` reporting
`return_pct +15.0`. `train` is accidentally correct (a true prefix from the real origin); `test` and
every per-type group are not. `profit_factor`, `win_rate`, `total_pnl`, `avg_*`, fees and funding
are pure per-trade sums and unaffected.
Decision: rebase within the subset — recompute each subset's equity as
`INITIAL_DEPOSIT + cumulative pnl` before calling `compute_stats`. Rejected re-simulating each
window from the split (more correct semantically — "deploy fresh capital at the split date" — but it
changes `window_stats`' interface to need signals+candles, and triples simulation cost across
~360,000 runs). — Cost if wrong: position sizes inside a rebased window still reflect the original
equity path, so a window's return magnitude carries that approximation. It does not affect PF, which
is what selection ranks on, so the selection result is unchanged either way; only reported return and
drawdown magnitudes are approximate, and the function must say so.

**Ruling 10 — `attribute_by_signal_type` moves from `report_json.py` to `windows.py`.**
`report_json.py:11` documents the module as "deliberately free of any dependency on analyze.py or
portfolio.py", and `indicators.py:27-29` states the same repo-wide layering rule. My brief put a
function needing `compute_stats` into it, breaking that invariant, and the reviewer named a concrete
hazard: wired into `analyze.py`'s own `--json-out` path, `analyze.py` binds as `__main__`, so a
deferred `import analyze` would execute the whole module body a second time under a different name.
Decision: move it to `windows.py`, which already imports `analyze` legitimately and whose
responsibility — computing stats over subsets of a trade list — covers slicing by signal type
exactly as it covers slicing by date. Both functions then share one rebasing helper. Restore
`report_json.py` to its documented state. — Cost if wrong: an import path changes in Task 11's
dispatch, which has not run yet.

Task 3/5/6: fix round 1/5 (3 addressed, 0 open — Critical equity rebasing, Important layering move,
  Minor docstring; commits 2afaf69..42e08d6)
Task 3: complete (commit 84eedc9, review clean — ATR matches engine to 1.8e-12 over 2,543 bars)
Task 5: complete (commits c3c16a8..42e08d6, review clean)
Task 6: complete (commits 2afaf69..42e08d6, review clean — attribution moved to windows.py)
Task 3/5/6: minor (deferred): `avg_pnl_pct` is not rebased by `_rebase_equity` (only `equity` is).
  Pre-existing behaviour, arguably correct — rebasing it would fabricate a percentage against a
  position size never actually taken. The helper docstring's grouping of `avg_*` as "pure per-trade
  sums" is slightly imprecise for this one field.
Task 3/5/6: minor (deferred): `test_signal_type_attribution.py` kept as its own file rather than
  merged into `test_windows.py` after the function moved. Substance satisfied (retargeted import,
  new regression test); physical merge is a five-minute follow-up if wanted.

Task 4: fix round 1/5 (1 addressed, 0 open — NONE-mode copy semantics pinned; commits 43ee6a8..23fac9a)
Task 4: complete (commits 42e08d6..23fac9a, review clean — spec ✅, quality ✅)
Task 4: minor (deferred): the two ATR warmup branches are mutually redundant in both the Python and
  the Kotlin (the NaN region is a strict contiguous prefix, so a NaN bar always also has a short
  window). Removing the redundancy would reduce fidelity to the engine, so it stays.

**Ruling 11 — the replay driver needs TWO override mechanisms, not one.** Task 7 Step 3 asked
whether `entry.*` and `regime-filter.*` are env-overridable. Verified: they carry **no `${?...}`
substitution**, so they are not. But `AppConfig.kt:41` calls `ConfigFactory.load()`, which layers
system properties over the file, so `JAVA_OPTS="-Dapp.ema-wave.entry.reversal-candle=false"` does
reach them — the mechanism the Phase 2 handoff already recorded. Decision: `replay_env` keeps env
vars for the Kafka and port keys (which do have `${?}`) and additionally builds a `JAVA_OPTS`
string of `-Dapp.ema-wave.*` properties for the four entry toggles and the regime filter. Adding
`${?}` lines to `application.conf` was rejected — that is an engine change, which this plan forbids.
— Cost if wrong: the sweep's 89 replays would all run the shipped config and produce 89 identical
datasets. Task 7's smoke step must therefore assert the signal count CHANGES between two different
configs, not merely that a replay completes.

**Ruling 12 — export path is Option A (a JDBC sink onto each throwaway topic).** Confirmed
tractable: the existing `enriched-klines-backtest-sink` config is clonable via the Connect REST
API, needing only `topics` and `table.name.format` changed. It already carries the full Avro
field-rename map including all six `ew_sl_*_price`/`_pct` columns, which Option B would have had to
re-implement by hand — and a mismatch there would be silent. — Cost if wrong: per-replay connector
registration adds a few seconds to each of 89 replays.

SECURITY (deferred, pre-existing, not caused by this plan): `GET
localhost:8083/connectors/<name>/config` returns `connection.password` in plaintext to anything
that can reach port 8083. Kafka Connect default; fixable with `config.providers` externalized
secrets. Surfaced to the user. Do not echo the value into any file or report.

Task 7: implemented (commit fc93942..657e351), DONE_WITH_CONCERNS, review dispatched.
  Smoke run at ADX@25 · E,M produced **8,894 signals vs the 19,228 baseline**, with zero
  reversal-candle signal types — proof the `-D` system properties reach the engine, which was the
  single highest-risk unknown in the whole sweep. Real table unchanged at 640826. No leaked topics
  or connectors after the run (verified independently).
  Open concern carried into review: a replay identity stalled repeatedly — input fully consumed,
  zero output, no broker error — reproducible outside the driver; a fresh identity succeeded
  immediately. Matters because the sweep is 89 sequential replays.
Task 7: review returned spec ✅ / quality ❌ — 2 Critical, 3 Important, 9 Minor. Entering fix loop.
  CRITICAL-1: the stall's real cause is **stale broker-side consumer-group offsets**, not cluster
    churn. Kafka Streams uses `application.id` as its consumer group id; the stalled identity holds
    committed offsets at end-of-log for all 222 input topics (719,510/719,510, lag 0, no consumer).
    Those live in `__consumer_offsets` and survive `rm -rf state_dir` (local only) and
    `cleanup_topics` (deletes the OUTPUT topic and `{app_id}-*` internals — the offsets are on the
    INPUT topics). So the implementer's "each identity used once, won't recur" conclusion is unsafe:
    `main()`'s finally always shuts down gracefully, which COMMITS; the resume logic then re-runs
    exactly the keys that just failed, i.e. the ones just poisoned. A failure at run 43 is permanent
    and self-reinforcing until someone deletes the group by hand.
  CRITICAL-2: a partial-consumption failure yields a short-but-plausible export recorded as success.
    Streams commits every 100ms, so a mid-replay failure leaves offsets mid-input; on resume the
    engine reads only the tail with cold indicators. `wait_for_replay` asserts no floor;
    `wait_for_sink` has only a ceiling (a SMALLER count passes); the resume check is bare
    `Path.exists()`. This is the silent-wrong-data path.
Task 7: fix round 1/5 (5 addressed, 1 new Important opened by the fix itself; commits 657e351..d6ac459)
Task 7: fix round 2/5 (all addressed, 0 open; commits d6ac459..89f0ad7)
Task 7: complete (commits fc93942..89f0ad7, review clean — 12 → 68 unit tests)
Task 7: minor (deferred): cleanup_topics' aggregate raise loses original tracebacks (messages kept).
Task 7: minor (deferred): retry_once retries with no backoff, so it may not outwait a
  GroupNotEmptyException's session timeout. Low probability, and strictly better than round 1's zero
  tolerance.
Task 7: minor (deferred): SINK_ROW_FLOOR_FRACTION=0.80 and MIN_EXPORT_SERIES_FRACTION=0.45 are loose
  judgement calls; the reviewer suggested 0.85 is safe for the former.

**Ruling 13 — Task 8 runs from the controller, not a subagent.** Task 8 writes no code: it starts
the sweep, polls it, and verifies integrity. Dispatching an agent to babysit a ~5-hour background
process would consume a seat for `nohup` plus polling, and a subagent polling badly is precisely the
`ps | grep` trap this project already lost three subagents to. — Cost if wrong: the controller holds
the sweep's progress in its own context rather than a report file; mitigated because the driver
writes its own log and the ledger records the run.

**CORRECTION to a published figure — the sweep is ~5 hours, not 2.4.** Stage A timed only the replay
half (69 s). It did not include sink convergence or the CSV export, which the verification replay
measured at 113 s end-to-end per config. I reported 2.4 h to the user based on the replay figure
alone; the real number is roughly double. The module docstring now says so.

Task 8: sweep run 1 aborted at 64/89 — `TimeoutError: phase7-sink-ADX-30p0__EM sink did not settle
  within 600s (last count 640677, topic held 642349 messages over 3 partitions)`.
  Diagnosis: **a transient broker disconnect, not a defect.** kafka-connect's log shows
  `Cancelled in-flight FETCH request ... elapsed time since creation: 700002ms` with
  `DisconnectException` against nodes 1 and 3 — a ~700 s hung fetch spanning the 600 s ceiling. All
  containers healthy after 22 h (Connect 1.4% CPU, 767 MiB/7.7 GiB), no OOM. The 1,672-message gap
  between topic and table is ordinary upsert dedup (the verification replay showed 1,828 on the same
  ratio), so the table had almost certainly converged; it was the consumer lag that never cleared.
  **Cleanup on the failure path worked exactly as designed** — zero leftover topics, connectors,
  groups or staging table, and `enriched_klines_backtest` still 640826.

**Ruling 14 — restart the sweep rather than first adding a per-key retry.** The reviewer's
IMPORTANT finding ("one transient at key 60 aborts a 5-hour sweep") was fixed in round 2 for
`cleanup_topics` but NOT for the replay itself: `main()` has no per-key retry, so any transient
aborts the run. That gap is real. But restarting is free and resumable — the resume logic is now
trustworthy (CRITICAL-2's fix) and skips the 64 completed configs — whereas a fix costs a full
dispatch-plus-review cycle. With 25 configs left (~47 min), restarting has a good chance of
finishing outright. — Cost if wrong: another transient aborts again and I lose the in-flight
config's ~2 minutes, then restart again. If it aborts twice more I will add the per-key retry
instead of continuing to restart.
Task 8: sweep run 2 started (PID 90643) — resume correctly skipped all 64 completed configs and
  picked up at [64/89] ADX-30p0__EM, the exact config that failed. 26 remaining.
  Early signal-count evidence from the 64 completed exports matches theory precisely:
  ADX-30p0__R = 711 signals (tightest filter × narrowest trigger) … NONE-x__EMRV = 19,863
  (no filter × all four triggers). NONE-x__EMRV exceeds the shipped baseline's 19,228 by **635**,
  confirming that `volume-confirmation` ADDS signals rather than filtering — it is the last branch
  in the priority chain, so it catches bars no earlier trigger matched.
Task 10 dispatched in parallel — it touches backtest-analyzer/portfolio.py and needs no sweep data.

Task 10: implemented (commits 23fac9a..157344c), 299 passed / 4 skipped, review dispatched.
  The rewritten fallback test was proven load-bearing empirically: breaking `_cfg_for`'s fallback
  made it fail with `assert 'Stopped' in 'Open (EOD)'`, and reverting the multi-position guard to
  fallback-only made its test fail with "DID NOT RAISE". That is the standard the tautological
  version could not meet.
  Deviation accepted: `conftest.NO_COST_LISTING` has `costs_modelled=False`, which trips
  `run_portfolio`'s `ProxySeriesNotAllowed`; a local `_listing()` helper was used instead, mirroring
  test_portfolio.py's existing pattern.
  MY ERROR, corrected by the implementer: my dispatch claimed `analyze_multi.py` calls
  `run_portfolio`. Grep says it does not. Carried to the reviewer to confirm.
  Open concern for the reviewer: the `admission_order='stop-distance'` guard still reads only the
  `variant_cfg` fallback, not every resolved config — the implementer judged it outside scope and
  said so rather than silently widening or silently skipping it.

Task 8: sweep run 2 at 68/89. `ADX-30p0__EM` (the config that aborted run 1) succeeded on retry —
  93 s, 642,415 records, 5,713 signals over 212 series. Transient confirmed.
  Export integrity checked across all completed configs: one unique 12-column header, series
  coverage 155-222 (low end = the most restrictive configs, all above the 0.45 validation floor),
  and **zero rows missing any of the four stop prices**.

**Ruling 15 — fix the stop-distance guard now, overruling the reviewer's "track it" recommendation.**
The Task 10 review found the `stop-distance` admission guard reads only the `variant_cfg` fallback,
not every resolved config, so a per-symbol map giving one symbol `use_sl=False` has its candidates
ranked by a stop price its own config never trades on. The reviewer classified it Important but
recommended a tracked backlog item, reasoning that no current caller combines `stop-distance` with
`variant_by_symbol`. That reasoning is right about today and wrong about this plan: **Task 13 runs
the granularity ladder across the deterministic admission orderings — which include `stop-distance`
— against L5 per-symbol configs.** The combination is reachable in the next stage of work, not
hypothetical. Decision: fix now, mirroring the multi-position guard, in the same loop.
— Cost if wrong: a few lines and two tests spent on a guard that in practice may never fire, since
selection ranks on V1-SL and every L5 config will therefore have `use_sl=True`. Cheap insurance
against a silent mis-ranking in the one place this plan actually combines the two features.

Task 10: fix round 1/5 (1 addressed — stop-distance guard widened; commits 157344c..d5b7e8e)
  301 passed / 4 skipped. New test fails before the change with DID NOT RAISE, passes after; the
  fallback-only case still raises, so the check was widened without being narrowed.
Task 10: minor (deferred): `test_per_symbol_variant_is_applied` is tautological — its fixture cannot
  distinguish stop from no-stop, so it would pass even if `variant_by_symbol` were ignored entirely.
  Real coverage for that scenario exists in the rewritten fallback test, so this is a clarity gap
  rather than missing coverage.
Task 10: complete (commits 23fac9a..d5b7e8e, review clean — spec ✅, quality ✅; 301 tests)
Task 12 dispatched in parallel — selection.py is pure logic over fabricated rows, no sweep data needed.

Task 12: implemented (commits d5b7e8e..b74d9aa), 321 passed / 4 skipped, 20 new tests.
  The implementer caught that **my brief's own `inf` test was confounded with `min_trades`** — it
  could not isolate the guard it named — and added a properly isolating one. All 9 guards verified
  load-bearing by temporary mutation.

**Ruling 16 — return gross profit and loss from `compute_stats`, and pool properly.** Task 12 had to
rank a configuration across many series at L1-L4, and the plan did not say how. It chose a
trade-count-weighted mean of profit factors, because `compute_stats` returns only the *ratio*, never
its numerator and denominator — verified at `analyze.py:766-768`, where `winning`/`losing` are
computed as locals and discarded. That proxy is defensible but it is not the same statistic: the
correct figure for "what would the combined book have done" is the ratio of summed gross profit to
summed gross loss, and a weighted mean of ratios can rank differently.
This matters because the granularity ladder is the phase's headline result, and L1-L4 are exactly
where pooling happens. The fix is ~5 lines: the two values already exist as locals. The window is
open **now** because Task 11 has not yet written any metrics to `backtest_result`, and the schema
stores `compute_stats`' dict verbatim as JSONB — so adding the fields today means they are simply
there, with no migration and no re-run.
— Cost if wrong: two extra keys in a widely-used return dict and a slightly larger JSONB payload.
Cost of not ruling: the phase's headline comparison rests on a documented approximation nobody
would revisit.
Task 12: fix round 1/5 (pooling switched to a true ratio of sums; commits b74d9aa..7b19e5d)
  The discriminating test proves the rule choice changes the answer: under the old weighted-mean
  rule the winner is `E` (PF≈1.576); under pooling it is `E,M` (PF≈1.13). Different configurations
  selected. One existing test's expectation was changed and the reason given — its old expected
  PF 2.0 was a weighted-mean artifact where the two rules happened to coincide numerically.
Task 12: fix round 2/5 (per-row isfinite guard pinned; commits 7b19e5d..879fa95)
  The reviewer found by sandbox mutation that removing the per-row `math.isfinite(pf)` left ALL 23
  tests passing — every existing inf test used a single-row group, where the newer pooled guard is
  mathematically identical and silently subsumes it. The guard is load-bearing (winner flips from
  'E,M' at pooled PF 1.17 to 'E' at 1.61 without it) but nothing pinned it. Now pinned by a
  multi-series L2 scope whose combined gross_loss stays positive, so only the per-row guard can
  exclude the all-winning row.
Task 12: complete (commits d5b7e8e..879fa95, review clean — spec ✅, quality ✅; 326 tests)

Task 8: sweep at 88/89, last config running. Every completed export covers up to 222 series; the
  four-trigger configs (ATR-x__EMV 11,290 · ATR-x__ERV 11,324 · ATR-x__MRV 9,304) all reach full
  222-series coverage.

Task 8: **COMPLETE — 89/89 exports.** Clean exit, no leaks (0 topics, 0 connectors, 0 groups,
  staging table dropped), `enriched_klines_backtest` unchanged at 640826.
  Final integrity pass across all 89: exactly **1 unique header** (the 12 columns), **0 rows**
  missing any of the four stop prices, 878,684 signals total, range 711 (ADX-30p0__R) to 19,863
  (NONE-x__EMRV), mean 9,873 per config, 176 MB on disk.
  Two runs were needed: run 1 aborted at 64/89 on a transient broker disconnect; run 2 resumed
  correctly, re-ran the failed config successfully, and finished the remaining 25.

Task 11: implemented across two repos — backtest-analyzer `8001d15` (sweep.py); devops `c937d5e`
  (results_db.py + run_sweep.py) and `b23fe7a` ("fix two defects the first real sweep config
  surfaced"). Working trees clean.
  The implementing agent stopped without its status contract, saying it was waiting on a background
  job. **That job was already dead** — the analyzer sweep's log ends cleanly at [45/89] with no
  error, i.e. the subagent's harness task ended and took its background child with it. 944,676 rows
  had been written, `registry_store = postgres`, split_date 2025-03-28, `finished_at` NULL.

**Ruling 17 — restart the analyzer sweep clean rather than reconstructing a progress file.**
`run_sweep.py`'s resume is well built (idempotent `open_run` by `--run-uid`; per-export
delete-then-insert in one commit, so a mid-export crash leaves either the previous complete state or
nothing) but the first run was launched **without** `--progress-file`, so nothing recorded which 45
exports were done. I could rebuild that list from the DB, but the key format differs between SQL
(`ADX-15__E`, since Postgres renders 15.0 as "15") and the driver's own `config_key`
(`ADX-15p0__E`). A mis-built key would cause an export to be **skipped** that was never actually
done — a silent hole in the phase's headline dataset. Recomputation costs ~4.5 minutes at ~6-8 s per
config; a wrong skip costs a hole nobody would find. Decision: restart clean, and pass
`--progress-file` so the run is resumable from here on. — Cost if wrong: ~5 minutes of CPU.

**Process lesson: long background jobs belong in the controller, not a subagent.** This is the second
time a subagent's background child was killed when its task ended. Ruling 13 already moved the engine
sweep here for this reason; the analyzer sweep should have moved with it.

Task 11: **analyzer sweep COMPLETE — 1,834,560 rows**, run_id=3 marked finished,
  `registry_store = postgres` (not the CSV fallback). Matrix fully populated: 222 series × 15 entry
  subsets × 6 filter configs × 6 variants × 3 stop strategies, plus signal-type attribution at the
  full window. Progress file holds all 89 config keys, so the run is resumable from here.

  **Ruling 1 verified in the data** — the highest-consequence check of the phase:
    1d A venue  may_gate=t  capital_eligible=t   33 series
    1d B proxy  may_gate=f  capital_eligible=f   34
    1d C venue  may_gate=f  capital_eligible=f   61
    4h A venue  may_gate=t  capital_eligible=f   79   <- the preserved divergence
    4h C venue  may_gate=f  capital_eligible=f   15
  `may_gate_capital` true for 33+79 = **112**, matching the registry's own Phase 4 count exactly.
  `capital_eligible` true for **33 only**. Had the brief's `may_gate_capital = costs_modelled` stood,
  all 188 venue rows would have been marked capital-gating, including every Tier C series.

  Two defects the implementer caught by running one real config before the full run, both silent:
  - `XYZ:AAPL`-style storage_symbols keep their colon in the symbol column and `active_universe` but
    not in `candles/*.csv` filenames — 19 of 222 series would have failed their candle lookup.
  - `json.dumps` emits a bare `Infinity` for the `profit_factor` `compute_stats` legitimately returns
    on a zero-loss slice; that is not valid JSON (RFC 8259) and Postgres's jsonb parser rejects it.

Task 11: fix round 1 (commits: analyzer b0dd8d6, devops 041659d). Re-run `phase7-20260910-c` =
  1,834,560 rows, **0 string-valued profit_factor**, all dimensions correct, old run deleted.
  Independently verified: one run row, postgres, finished, git_sha clean.
  Note: the implementer corrected my stated devops baseline — 186 predates task 11's own
  implementation; the real pre-fix baseline was 219, confirmed via `git stash`. Now 233.

**FINDING A — the shipped configuration is missing from the matrix.** 89 config keys are present;
`NONE · E,M,R` is not. Stage A correctly established that the existing 640,826-row dataset IS that
cell, so `--skip-baseline` rightly skipped the engine replay — but **nothing ever exported its
signals** to `/tmp/p7-exports/NONE-x__EMR/signals.csv`, so the analyzer never saw it. My plan said
"89 replays remain, not 90", which was true of the engine half and false of the export half. L0 is
the floor the entire granularity ladder measures against, so without this cell Task 13 cannot run.

**FINDING B — the six per-symbol ADX overrides contaminate the sweep's NONE and ATR cells.**
`application.conf`'s `overrides."XYZ:GOLD:1d".regime-filter.mode = "ADX"` (and five siblings) set
only the **mode**, not the threshold, and `-D` system properties set the *global* default rather than
clearing a per-symbol override. Measured:
    XYZ:GOLD 1d  ADX@15→4  ADX@20→4  ADX@25→3  ADX@30→3  ATR→3
    XYZ:NVDA 1d  ADX@15→7  ADX@20→2  ADX@25→2  ADX@30→2  ATR→2
    BTCUSDT  1d (no override, control)  69 / 56 / 34 / 22 / 31
  So the ADX-threshold configs are CORRECT for those six (mode pinned to ADX, sweep threshold flows
  through), but the **NONE and ATR configs are not** — those six series ran ADX@25 while labelled
  NONE or ATR. Scope: 6 series × 2 modes × 15 subsets = 180 of 19,758 series-config pairs (0.9%).
  **Impact is contained.** The override keys are `:1d` only, so 4h is clean — which is where Task 15
  re-derives them (at 1d those six carry 12 signals between them and cannot be re-derived at all).
  And all six are Tier C at 1d, hence `capital_eligible = false`, so they can never enter a live-set
  recommendation. Recorded as a labelling defect on non-eligible thin cells, not a result-changing one.

**Ruling 18 — L0 is exported from `enriched_klines_backtest`, and Finding B does not compromise it.**
L0 is defined as "what `application.conf` ships today", and what it ships *includes* those six
overrides. The stored baseline is therefore exactly the deployed system, overrides and all — which is
precisely what the ladder's floor should be. Exporting it is correct by definition, not a compromise.
— Cost if wrong: L0 represents the shipped system rather than a hypothetical clean-NONE system. That
is the comparison the ladder is for.

Finding A fix: baseline exported from `enriched_klines_backtest` to
  `/tmp/p7-exports/NONE-x__EMR/signals.csv` — **19,229 lines = 19,228 signals + header**, exactly the
  figure Stage A established, and its header is byte-identical to the other 89 exports. Run 5
  (`phase7-20260910-d`) now iterates **90** configs, not 89.
  The dispatched agent stalled waiting on its background child for the **third** time in this plan;
  resumed from the controller. Ruling 17 had already drawn this conclusion — long-running jobs belong
  in the controller. I should have applied it to this dispatch and did not.

Task 11: **COMPLETE.** Run 5 (`phase7-20260910-d`) = **90 config keys**, 222 series, 15 subsets,
  6 variants, 3 stops, **1,860,822 rows**, `registry_store=postgres`, finished, git_sha clean.
  Zero string-valued profit_factor. Signals genuinely window-scoped. Superseded run 4 deleted after
  verification (regenerable in ~12 min); one run row remains, so no query can double-count.
  `enriched_klines_backtest` unchanged at 640826 throughout.

  **Cross-validation worth recording:** the shipped cell on BTCUSDT 1d V1-SL/ATR_OFFSET reports
  **full PF 1.40** — exactly the figure the Phase 6 handoff published for that instrument, variant and
  interval. The pipeline independently reproduces a previously known result. Its holdout split reads
  train PF 1.59 (59 signals) → test PF 0.82 (14 signals): a −0.77 gap, with the test window losing
  money. That is the first out-of-sample number the phase has produced, and exactly what the holdout
  exists to expose.

**PRELIMINARY FINDING (controller query, not the deliverable) — the ladder may be flat.**
Tier A 1d, V1-SL, ≥20 train trades, 27 instruments, single split at 2025-03-28:

  train, cherry-picked best cell per instrument   mean PF 3.915
  test,  those same train-selected configs        mean PF 1.400   13/27 profitable  11/27 ≥1.5
  test,  L0 shipped config (NONE·E,M,R·ATR)       mean PF 1.370   15/27 profitable   7/27 ≥1.5

  So selecting the argmax of ~270 candidates per instrument loses ~64% of its apparent edge out of
  sample (3.915 → 1.400) and beats simply shipping the default by **0.03 PF, about 2%** — while making
  *fewer* instruments profitable and more of them clear 1.5. It redistributes rather than improves.
  This is the "flat, or below L0" outcome the spec named as a real and useful result.

  **Do not quote this as the answer.** It is the naive statistic — an unweighted mean of per-instrument
  ratios, which is exactly what Ruling 16 replaced with pooled gross profit/loss inside `selection.py`.
  It is also per-instrument rather than portfolio-level, uses one split rather than a distribution
  across seeded admission orderings, and covers 27 of 222 series. Task 13 produces the real ladder.
  Recorded now because it sets expectations for what that ladder will show, and because a 2% edge
  bought with 270-way selection is the sort of result that gets talked out of existence if it is not
  written down before the machinery that might flatter it runs.
Task 11: fix round 1/5 (all addressed; analyzer 8001d15..b0dd8d6, devops b23fe7a..041659d)
Task 11: complete (review clean — spec ✅, quality ✅; analyzer 342 tests, devops 233)
  Re-reviewer's independent full-scale checks: 121,201 rows have `profit_factor = null` and **all
  121,201** have `gross_loss = 0` (zero disagreement either way, so nothing was lost by nulling);
  across 346,788 aggregate groups, train+test = full **everywhere**, with zero all-equal and zero
  old-bug-signature groups. The baseline correction (219, not my stated 186) traced to a figure
  already on record before the fix pass — my number was the wrong checkpoint, not a wrong count.
Task 11: minor (deferred): the fix diff reintroduced 16 flake8 E127 warnings in the test code it
  added — same class m-5 fixed in the two production files, one layer over. Style-only.

Task 9: **COMPLETE** — `docs` `ae86230`, report at `docs/reports/2026-09-10-phase7-filter-calibration.md`.
  Engine 8,942 signals vs Python post-hoc 8,671, delta **−271 (−3.03%)**, aggregate Jaccard **0.946**.
  Direction held on 215/216 series. The one exception (`COPPER:1d`, engine 24 vs python 25) was
  investigated with bar-level ADX evidence rather than buried: the same cooldown-path-dependence
  running in reverse on a low-signal series, with `python ⊆ NONE-export` holding throughout, so not a
  bug. Six `XYZ:*:1d` series correctly excluded (Finding B — their "NONE" export was already ADX).
  Conclusion: a usable whole-universe ballpark, **not** a per-instrument substitute — overlap falls to
  50-80% on the smallest series, and 14 series match on count with materially different membership.
  This answers a question Phase 6 raised and never measured.

Task 12b (`run_selection.py`): devops `5502f05`, 276 tests (233 → +43). Levels populated:
  L0=1, L1=1, L2=1, L3=1, L4=10, L5=27. L2/L3 collapse to one row each because every capital-eligible
  series is crypto at 1d — verified, not assumed, and consistent with Phase 6's Tier A picture.

**THE HEADLINE RESULT — the ladder is flat at the top and collapses in the middle.**

  level  config                                          train PF   test PF
  L0     V1-SL · ATR_OFFSET · NONE      · E,M,R  (ships)    1.763     1.404
  L5     per-instrument (27 bespoke)                        ~3.9      1.396
  L1/2/3 V1-SL · RECENT_SWING · ADX@25  · R,V               5.887     0.289

  So the globally-best configuration chosen on the training window — pooled across every eligible
  series, best of **3,621** guard-surviving candidates — **collapses from 5.887 to 0.289 out of
  sample**, far worse than simply shipping the default. Per-instrument selection lands at 1.396,
  fractionally *below* the shipped config's 1.404. The shipped config declines mildly and healthily,
  1.763 → 1.404.
  11 of 27 L5 rows cleared PF 1.5 out of sample and carry `overrides_verified = true`.

  Independently re-verified by the controller: pooling that L1 config across ALL eligible series
  (ignoring the per-cell min_trades guard) gives train 3.978 → test 0.550 — different subset, same
  catastrophic direction. The stored figures pool only guard-surviving series, which is the
  guard-consistent statistic; the discrepancy is methodology, not error, and is recorded here because
  it would otherwise read as a bug to a later reader.

Task 12b: minor (deferred): L0's `candidates_considered` reads 3621, the count at that scope — but L0
  is a constant, not selected from anything, so the field is slightly misleading there.

**CORRECTION to my own headline, from the Task 12b review.** I reported "the globally-best config
collapses out of sample". The arithmetic was reproduced to 16 significant digits — but the
interpretation was wrong and I published it before checking the composition.
  L1's train PF of 5.887 is **78% one instrument**: DOGEUSDT contributes 77.8% of pooled gross profit
  from **21 trades** (+501.8%). Drop it and train PF falls 5.887 → 2.029; out of sample it inverts to
  PF 0.068 / −27.9%, carrying 60% of the pooled test loss. **It cleared the 20-trade guard by exactly
  one trade** — at `min_trades=22` the L1 winner changes entirely to `RECENT_SWING · ADX@15 · M,R,V`,
  train PF 2.615 over 736 trades across 20 series. The 5.887 figure does not exist at 22.
  Honest statement: *the dollar-pooling rule crowned a config whose training score is one 21-trade
  series that returned +502%, and that series inverted.* Not "global configs collapse".
  The comparison was also unfair in a way I failed to flag: L0 pools 27 series/1,173 trades, L1 pools
  9/211. `select_best` returned `series_count` and the code discarded it.

Task 12b: fix round 1/5 — analyzer `c5d2c32` (tie-break cascade), devops `eb882cb` (explicit
  MIN_TRADES, self-proof, ORDER BY, series_count + migration 008). devops 287, analyzer 347/4.
  - **14 rows changed winner (3 L4, 11 L5) and every single change is a pure `entry_toggles`
    reduction at an identical pooled PF** — the cascade's fewer-toggles stage doing exactly its job.
    Stop strategy, filter mode and threshold unchanged in all 14. **L1 never tied** (222 candidates,
    exactly one at max PF), so the headline config is stable under the change.
  - Self-proof fired 40× on real data with zero raises, and was proven to raise on a forced mismatch.
  - Determinism: three CLI runs, full 21-column × 41-row diff, zero differences.
  - `train_series_count`: L0 = 27, L1 = 9 — now visible in the table itself.

**THE LADDER, out-of-sample mean test PF:**
    L0 (ships)        1.404   27 series
    L4 (per-cluster)  1.387   10 configs, 4 verified
    L5 (per-instr)    1.385   27 configs, 11 verified
    L1/L2/L3 (global) 0.289   9 series — the DOGEUSDT artefact
  Flat-to-declining. More granular configuration does **not** beat the shipped default out of sample.
  Still a mean of per-scope ratios rather than the portfolio-level ladder Task 13 produces.
Task 12b: minor (deferred): tie-break cascade stages 1 (series_count) and 3 (lexicographic) were not
  exercised by this run's real ties — every real tie resolved at stage 2. Proven by unit tests, not
  yet by production data.
Task 12b: fix round 1/5 — all 4 Importants addressed, review clean. Reviewer independently
  reconstructed the full 222-config L1 ranking (winner 5.887 vs runner-up 5.842 — a real ~0.045 gap,
  not float precision), confirming "L1 never tied"; spot-checked 5 of the 14 changed rows against raw
  `backtest_result` down to bit-identical gross_profit/gross_loss; and verified test counts by grep
  against the diffs rather than from the report. Migration 008 confirmed applied live.
Task 12b: complete (devops 5502f05..eb882cb, analyzer 879fa95..c5d2c32; devops 287, analyzer 347/4)

Task 13: **THE LADDER — the phase's headline deliverable.** devops `a5a2190` + `b6b8dd4`,
  docs `85b2a91` + `78455b3`. Report: `docs/reports/2026-09-10-phase7-granularity-ladder.md`.
  Portfolio, test window, 40 random seeds + 4 deterministic orderings, `capital_eligible` only:

    level              p25     median  p75     min-max        clears 1.5  train->test gap  IQR
    L0 (ships)         1.066   1.084   1.147   1.013-1.675    5/40        0.300            0.081
    L1=L2=L3 (global)  0.693   0.719   0.787   0.535-0.889    0/40        0.501            0.094
    L4 (per-cluster)   0.951   1.017   1.132   0.850-1.401    0/40        0.937            0.181
    L5 (per-instr)     1.034   1.089   1.235   0.807-1.561    1/40        1.159            0.201

  **No level clears the p25 >= 1.5 gate — not even L0.** Shape: flat or below L0. L5's median is a
  dead heat with L0's (1.089 vs 1.084) but with 2.5x the admission-order sensitivity.
  Two measured signatures beyond the headline: the **train->test gap grows monotonically with
  granularity** (0.300 → 0.501 → 0.937 → 1.159), and so does the **IQR** (0.081 → 0.201) — finer
  configuration is not merely no better, it is less stable. No admission ordering is a stable proxy:
  `stop-distance` sits at the 83rd-93rd percentile at L0/L4/L5 and the 13th at L1-L3; `alphabetical`,
  the historical default, ranges 13th-65th by level alone. This reproduces Phase 6's 7.5x tie-break
  finding in a second setting and vindicates gating on a distribution.

**Ruling 19 (from the Task 13 review) — a guard that cannot fail is worse than no guard.**
  `verify_provenance` asserted `X == X`: the same locals fed `get_signals` and the provenance dict,
  and the check re-derived them with the same pure functions on the same inputs. It never inspected
  the loaded signals. The reviewer *demonstrated* the gap rather than arguing it — monkeypatched
  `get_signals` to return one export for every series (the exact hazard the dispatch named) and the
  check passed silently, on numbers that would have read p25 1.066 / median 1.084. Plausible, wrong.
  The published figures survived only because the reviewer verified them independently: rebuilt the
  whole resolution from scratch and compared actual loaded signals row-for-row across 33 series × 6
  levels, then re-ran read-only to 6 dp. Decision: rewrite the check to fingerprint loaded rows
  against a fresh independent read, and **require a demonstration that it fails under the sabotage**.
  It now raises naming symbol, expected export and expected stop column. Every published figure
  unchanged (264 runs, 198 provenance rows diffed field by field).
  — Cost if wrong: none; the alternative was carrying a guard whose passing meant nothing.

Task 13: robustness — the `L5→L4` cascade rung is my methodological choice, not the engine's chain
  (`symbol:interval ?: interval ?: global` has no cluster or family rung). Reviewer measured the
  engine-literal alternative: p25 **1.0224** / median **1.1054** vs the shipped 1.0340 / 1.0886,
  still 1/40 clearing. **Conclusion unchanged either way**, now disclosed in the report as a decision
  with its alternative rather than only as coverage.
Task 13: fix round 1/5 — all addressed (devops a5a2190..b6b8dd4, docs 78455b3). devops 318.
  The re-reviewer reconstructed the OLD `verify_provenance` verbatim from the diff's removed lines
  and ran both against the sabotage: **old did not raise, new raised.** It then reproduced every
  published figure by running the driver live. Proof, not assertion.
Task 13: complete (review clean — spec ✅, quality ✅)
Task 13: minor (deferred): `--exports-dir` makes EXPORTS_DIR a mutable global while three module
  caches are keyed without it; unreachable today (main() only runs under __main__) but a trap if
  main() is ever made re-entrant.

Task 14: **COMPLETE — the publication chain is proven.** devops `6a9f3ae`, 330 tests (318 + 12).
  27/27 L5 rows published to `universe_member.strategy_overrides`; 11 carry
  `overrides_verified = true`, each matching its own row's flag (spot-checked 27/27 against the DB).
  **Verification replay: 27/27 instruments matched** — signal set, timing and stop price at the
  resolved column all identical to the sweep's own per-config export. The comparator was shown to
  have teeth: BTCUSDT's verify export differs from the no-override baseline and matches only its own
  resolved config. This is the first end-to-end proof that selection → jsonb → kebab-case →
  RegistryConfigResolver → engine works; the kebab-case trap it guards against is silent by
  construction and had never been tested through the whole chain.
  All constraints held: `registry.enabled` / `enforce-membership` / `forward-signals` all still
  `false` and the file untouched; `EmaWaveGoldenFileTest` green with golden CSVs byte-identical;
  `enriched_klines_backtest` 640826 before and after; the six Phase 4 `XYZ:*:1d` overrides
  byte-identical and untouched.

**OPERATIONAL FINDING for the handoff — publishing to Postgres is not enough.**
  `registry_publish.py --write` must be re-run to push overrides from Postgres into the
  `config.instruments` Kafka topic: **the engine reads the topic, never Postgres directly.** Without
  that step the verification replay would have silently used stale overrides — and "silently" is the
  operative word, since the engine logs records loaded either way. Neither the plan nor the task
  brief mentioned it. Any future phase enabling the registry needs this in its runbook.

Task 15: **COMPLETE** — docs `2fb1606`, report `docs/reports/2026-09-10-phase7-adx-override-verdicts.md`.
  Re-derived at 4h (ADX@25 vs NONE, V1-SL/ATR_OFFSET/E,M,R), closing Phase 4's decision 1:
    XYZ:GOLD     keep         PF 0.947 → 1.292, positive at all 4 thresholds
    XYZ:SILVER   keep         PF 1.345 → 2.018, monotonic across all 4
    XYZ:CL       drop         PF 0.685 → 0.857 — both still net losers
    XYZ:COPPER   drop         PF 0.308 → 0.995 — breakeven, not profit
    XYZ:NVDA     drop         PF 0.711 → 0.952 — still a loser, non-monotonic
    XYZ:BRENTOIL insufficient Tier C at both intervals (28 @4h, 2 @1d)
  **`application.conf`'s claims do not survive.** GOLD's "1.02 → 2.01": direction right, magnitude
  wrong. CL's "1.68 → 2.43": the *baseline itself* is wrong — measured 0.685, not 1.68. NVDA's
  "1.95 → 3.69": no, on any reading.
  Threshold stability was the discriminator: GOLD/SILVER hold across all four thresholds, while
  CL/COPPER/NVDA's apparent edge appears **only at ADX@30 with n=10-13** — the curve-fit signature.
  The `:1d`-key vs 4h-evidence mismatch answered honestly: `capital_eligible` requires
  `interval=='1d'` in code, so no 4h result can ever gate capital, and at 1d all six are Tier C.
  **The overrides sit in a gap neither interval can currently fill** — a 4h "keep" is a hypothesis
  check, not a verification.
  Five dead keys (`XYZ:NATGAS/EUR/GBP/JPY/DXY:1d`) independently re-confirmed absent at both
  intervals. `application.conf` deliberately NOT modified — a config change to a live trading system
  is a separate authorised act, and the user's to make.
Task 14: review clean — spec ✅ all seven, quality high. The reviewer verified independently rather
  than re-reading: all 27 documents row by row from Postgres; the six Phase 4 overrides against
  `registry_seed.py`'s own seed literal (an independent source, not the report's "before" table);
  the comparator's teeth by hand from raw CSVs (BTCUSDT verify == its resolved config's 33 rows to
  full float precision, != the baseline's 73); and it re-ran the comparison itself for 27/27.
  It also confirmed a subtlety the implementer got right: the verify replay deliberately does NOT
  reuse `replay_env()`, because that sets `-D` system properties which sit above the registry merge
  and would have silently defeated the entire test.
Task 14: fix round 1/5 — the Important (the `registry_publish.py` dependency lived only in prose)
  closed by `529b5f9`; the tool now prints, on the `--write` path only, why the second step is
  needed rather than merely naming it. 332 tests.
Task 14: complete (devops b6b8dd4..529b5f9, review clean)
Task 14: minor (deferred): comparator check (b) is described as proving the stop-loss override
  reached the engine; all three stop-price columns are in fact computed unconditionally every run,
  so (b) is a determinism/parity check and (c) — the `sl_strategy` text column — is the actual proof.
  Conclusion unaffected.

Task 16: **COMPLETE** — docs `406bafd`. Regenerated `ema-wave-backtest-findings.md` (every prior
  figure deleted, eight reasons given) and `docs/plans/2026-09-10-phase7-outcome-handoff.md` (504
  lines, Phase 4/6 structure). Machine state verified rather than assumed throughout.
  It adjudicated a ledger-vs-report disagreement correctly: my Task 12b entry quoted L5 mean test PF
  as 1.396, which predates the tie-break cascade; 1.385 (report + DB) is right.
  It also found, unprompted, the ATR-filter concentration: pooled test PF 1.604 vs the shipped 1.305,
  of which **35.3% is ZECUSDT**; ex-ZEC it is 1.089 vs 1.067.

**FINDING (controller, for the fix wave) — the concentration artifact is the phase's deepest result,
and it recurred FOUR times.** I applied the ZEC check to the handoff's own suggested next move:

    stop strategy    pooled test PF   ex-ZECUSDT   top symbol share
    RECENT_SWING          1.635          1.093          35.9%
    RIBBON_OFFSET         1.323          1.082          22.4%
    ATR_OFFSET (ships)    1.305          1.067          22.0%

  `RECENT_SWING`'s apparent **+0.33** edge over the shipped stop — which the handoff §5 flags as
  deserving a proper test, on the strength of 21 of 27 per-instrument winners choosing it — collapses
  to **+0.026** ex-ZEC. It is the same artifact the handoff warns about three sections earlier.

  Four instances now: DOGEUSDT at L1 (78% of train gross profit, 21 trades, cleared the 20-trade
  guard by one); ZECUSDT in the ATR comparison (35.3%); ZECUSDT in RECENT_SWING (35.9%).
  **Every promising lead this apparatus produced was one instrument.** The pooling rule is correct
  (ratio of sums, per Ruling 16) and every specified guard fired as designed; none catches this.
  The missing guard is a **concentration limit** — a cap on any single series' share of pooled gross
  profit — belonging in `selection.py` beside `min_trades`. Held for the single fix wave so as not to
  edit documents the final whole-branch review is currently reading.

Full devops suite is **331 passed / 1 failed** (the pre-existing order-dependent
  `test_registry_publish` Kafka-mock flake, green 10/10 in isolation). "332" was only ever true
  per-file; I had been quoting it as a suite total.
