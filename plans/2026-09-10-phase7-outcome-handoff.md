# Phase 7 outcome, and handoff to the next session

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](../reports/2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-09-10
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md`
Design: `docs/plans/2026-09-08-phase7-universe-backtest-design.md`
Execution plan: `docs/plans/2026-09-09-phase7-implementation-plan.md` (16 tasks)
Previous handoffs: `docs/plans/2026-09-08-phase4-outcome-handoff.md` and
`docs/plans/2026-09-07-phase6-outcome-handoff.md` — **both still binding**; their environment
sections and gotchas are not superseded, only extended.

---

## 1. Where the project stands

| Phase | State |
|---|---|
| 0–6 | done |
| **7 — full-universe backtest** | **done 2026-09-10** |
| 8 — admin + backtest UI | unblocked; now the only remaining phase |

**Phase 7 was scoped to answer "which instruments go live." On this evidence, none of them do, and
the sweep found nothing better than what already ships.** That is the finding, it is a real one, and
the design named it in advance as a possible and useful outcome ("flat or below L0"). It arrived.

What the phase actually produced is worth having on two counts, neither of which is a
recommendation to deploy anything:

1. **A negative result established properly** — measured out of sample, at the portfolio level,
   across a distribution rather than a point estimate, on engine-replayed data rather than
   post-hoc approximations.
2. **A proven publication chain.** Selection → jsonb → kebab-case → `RegistryConfigResolver` →
   engine now has an end-to-end verification replay behind it, 27 of 27 instruments matching. That
   chain had never been tested through its whole length, and it is silent by construction when it
   breaks.

**Nothing is live.** `registry.enabled`, `registry.enforce-membership` and
`ema-wave.forward-signals` are all still `false`, and `application.conf` was not modified.

---

## 2. What Phase 7 delivered

| Repo | Range | Commits | Tests |
|---|---|---:|---|
| `docs` | `0059b8a..HEAD` | 10 | design, plan, 3 reports, regenerated findings, this handoff |
| `devops` | `6842add..529b5f9` | 14 | 110 → **332** |
| `backtest-analyzer` | `d707aaf..c5d2c32` | 17 | 261 → **351** |
| `trading-data-processing-core` | `ed5056f` | **0** | 139, unchanged |

**Test totals across the three code repos: 510 → 822.** The engine was not touched at all — no
Kotlin commit exists in this phase, by design: Phase 7 measures what the engine does today, and
changing it first would have invalidated the measurement.

**New in `devops/scripts`:** `replay_sweep.py` (the engine replay driver), `results_db.py`,
`run_sweep.py` (the analyzer sweep), `run_selection.py`, `granularity_ladder.py`,
`publish_best_config.py`, plus eight test modules. Migrations `007-backtest-results.sql` (three
tables) and `008-best-config-series-count.sql`, both applied to the live database by hand.

**New in `backtest-analyzer/ema_wave`:** `regime.py` (ADX/ATR post-hoc filter, calibration only),
`windows.py` (train/test/full splitting and signal-type attribution), `sweep.py` (one export
expanded across variants, stops and windows), `selection.py` (six-granularity selection with six
guards and a deterministic tie-break cascade), plus `indicators.atr_series` and per-symbol
configuration in `portfolio.py`.

**Three reports, committed:**
- `docs/reports/2026-09-10-phase7-granularity-ladder.md` — the headline
- `docs/reports/2026-09-10-phase7-filter-calibration.md` — engine replay vs Python post-hoc filtering
- `docs/reports/2026-09-10-phase7-adx-override-verdicts.md` — the six unverified `:1d` ADX overrides

**Regenerated:** `docs/ema-wave-backtest-findings.md`, from Tier A run-5 results only. Every prior
figure was deleted rather than annotated.

**The data:** 90 engine replays (89 swept + the shipped baseline exported from the existing
dataset), 878,684 signals, 178 MB of exports; a 1,860,822-row `backtest_result` matrix covering
222 series × 15 entry subsets × 6 filter configurations × 6 variants × 3 stop strategies × 3
evaluation windows, plus signal-type attribution.

---

## 3. The result that matters

**No configuration granularity clears the PF ≥ 1.5 gate out of sample — including the one shipping
today.** Portfolio, test window, 33 capital-eligible series, `Caps(10, 2)`, 40 seeded admission
orderings:

```
                     test PF
level                p25     median  clears 1.5   train→test gap   IQR
L0 (ships)           1.066   1.084   5/40         0.300            0.081
L1=L2=L3 (global)    0.693   0.719   0/40         0.501            0.094
L4 (per-cluster)     0.951   1.017   0/40         0.937            0.181
L5 (per-instrument)  1.034   1.089   1/40         1.159            0.201
```

Two measured signatures beyond the headline, both monotone in granularity:

- **The train→test gap grows with granularity** — 0.300 → 0.501 → 0.937 → 1.159.
- **So does the IQR** — 0.081 → 0.201. Finer configuration is not merely no better out of sample, it
  is **less stable**: 2.5× the admission-order sensitivity at L5 for a median that ties L0's.

**No admission ordering is a reliable proxy for the distribution.** `stop-distance` sits at the
83rd–93rd percentile at L0/L4/L5 and the 13th at L1–L3; `alphabetical`, the historical default and
the basis of every previously published portfolio number in this repo, ranges 13th–65th on level
alone. This reproduces Phase 6's 7.5× tie-break finding in a second setting and vindicates gating on
a distribution.

**L1 — the single cheapest possible upgrade over shipping nothing — is the worst level in the
ladder**, and worse than L0 by a wide margin on both the pooled per-instrument reading (0.289) and the
portfolio reading (0.719). Do not ship it.

Two supporting results from the same run, in `docs/ema-wave-backtest-findings.md`:

- **Narrowing the entry-trigger set buys training profit factor and sells it back out of sample.**
  Sorted by test PF, the 15 entry subsets sort almost exactly by signal count in reverse: `M` alone
  carries the highest training PF of any entry subset (4.518) and one of the lowest out of sample
  (0.720).
- **Phase 6's interval finding reproduces exactly** at whole-universe scale — 40/79 profitable and
  6/79 clearing PF 1.5 at 4h, the same six names, from a pipeline rebuilt from engine replay upward.
  BTCUSDT 1d reproduces Phase 6's published PF 1.40 (run 5 reads 1.405).

---

## 4. What was wrong, and would not have been found by testing

Six defects in this phase produced entirely plausible output. Every one of them would have shipped a
number a reader would have believed.

**A guard that could not fail.** `granularity_ladder.verify_provenance` asserted `X == X`: the same
locals fed the signal loader and the provenance record, and the check then re-derived them with the
same pure functions on the same inputs. It never inspected the loaded signals. A reviewer
*demonstrated* the gap rather than arguing it — monkeypatched `get_signals` to return one export for
every series, the exact hazard the check existed for, and **the check passed silently, on numbers
that would have read p25 1.066 / median 1.084.** Plausible, wrong, and identical to the truth by
coincidence of that particular sabotage. The published figures survived only because the same
reviewer verified them independently: rebuilt the whole resolution from scratch and compared actual
loaded signals row for row across 33 series × 6 levels. The rewritten check fingerprints loaded rows
against a fresh independent read, and its acceptance criterion was *a demonstration that it fails
under the sabotage*, not an argument that it should.

**A statistic crowned by one instrument.** L1's train PF of 5.887 is **78% DOGEUSDT** — 21 trades,
+501.8%, clearing the 20-trade guard by exactly one trade, then inverting out of sample to PF 0.068
and carrying 60% of the pooled test loss. **At `min_trades = 22` the L1 winner changes entirely and
5.887 does not exist.** The honest statement is not "global configurations collapse out of sample";
it is "the pooling rule crowned a configuration whose training score is one 21-trade series that
returned +502%, and that series inverted."

**The same failure recurred twice more, and the third instance was found while writing the findings
document.** In §6 of `ema-wave-backtest-findings.md`, the ATR regime filter looks like the one lever
the sweep found: pooled test PF 1.604 against the shipped 1.305, stable across all three stop
strategies. **35.3% of that pooled gross profit is ZECUSDT** (14 test trades, PF 12.244). Remove that
single series and the advantage collapses from +0.30 PF to +0.02 — 1.089 against 1.067. Nothing was
protecting against this; the ratio-of-sums pooling rule is the *correct* rule and is still not immune
to one name carrying it. **Check the composition of any pooled figure before quoting it.** Three
times in one phase is a pattern, not bad luck.

**Contaminated window statistics.** `compute_stats` derives `final_equity` from `trades[-1]['equity']`
and baselines drawdown at the initial deposit, but `equity` is a running total across the *whole*
simulation. Feeding it a subset made a test window that lost $5,000 report **+15%**. `train` was
accidentally correct — a true prefix from the real origin — so a spot check of the obvious case would
have passed. Fixed by rebasing equity inside the subset; PF, win rate and P&L totals were never
affected, which is why ranking on PF was already the right call.

**ATR specified as Wilder-smoothed when the engine computes an SMA of True Range.** The plan's own
brief said Wilder. `AtrCalculator.kt` documents "ATR = SMA of True Range over [length] periods". The
Wilder port diverged to **1291 by bar 2348**. It was caught only by the validate-against-the-engine
step, which the design had demanded for exactly this reason — and which the plan author then wrote a
believed formula against anyway. The corrected port matches the engine's own stored column to
1.8e-12 over 2,543 bars. **The lesson is the step, not the formula: port against the engine's output,
never against a formula someone remembers.**

**`json.dumps` emits a bare `Infinity`,** which is not valid JSON and which Postgres's jsonb parser
rejects — reached legitimately, because `profit_factor` is genuinely infinite on a zero-loss slice.
The first fix chose a *text* token instead, which made `math.isfinite` raise in a consumer already in
the tree. The shipped fix nulls the column; 121,201 rows carry `profit_factor IS NULL` and **all
121,201 have `gross_loss = 0`**, verified with zero disagreement in either direction.

**29 of 41 published rows sat on exact numerical ties,** resolved by whichever row the database
happened to return first. Adding a deterministic tie-break cascade changed **14 winners (3 at L4, 11
at L5), and every single change was a pure `entry_toggles` reduction at an identical pooled PF** —
the cascade preferring the simpler configuration, as designed. L1 never tied (222 candidates, exactly
one at max, runner-up 5.842 against 5.887), so the headline was stable under the change.

**A near miss worth recording because it was averted by the implementer, not the plan.** The Task 2
brief specified `'time': r['open_time']` as a string. `analyze.parse_time` returns a `datetime`, and
signal-to-candle matching is a dict lookup keyed on it. Had the literal brief been implemented,
**every existing backtest would have silently produced zero trades.** The implementer read the source
instead of the brief and deviated.

---

## 5. Decisions settled

1. **Granularity: none of it is worth shipping.** L5 ties L0 at the portfolio median with 2.5× the
   variance; L4 is below both; L1/L2/L3 is decisively worse. The measured cost of per-instrument
   configuration is 27 overrides to maintain and verify; the measured benefit is zero.
2. **The gate is a distribution, and it is p25 ≥ 1.5.** Applied as specified, nothing passes. The gate
   was not relaxed to produce a result.
3. **Pooling across series is a ratio of summed gross profit to summed gross loss** — never a
   trade-count-weighted mean of ratios. Proven to change the answer: under the old rule the winner is
   `E` at PF ≈ 1.576; under pooling it is `E,M` at PF ≈ 1.13. `compute_stats` now returns
   `gross_profit` and `gross_loss` so the correct statistic is computable everywhere.
4. **L0 is defined as "what `application.conf` ships today", overrides included.** The stored
   640,826-row baseline is exactly the deployed system, so exporting the ladder's floor from it is
   correct by definition rather than a compromise.
5. **Selection ranks on V1-SL only** — the sole engine-expressible variant, carried unchanged from
   Phase 6. V3-BE1R has the best out-of-sample figure in the sweep and remains unimplementable.
6. **The engine replay sweep, not Python post-hoc filtering, is the source of truth.** Post-hoc
   filtering undercounts by 3.03% across the universe with 0.946 aggregate Jaccard, and is
   structurally a lower bound because the engine returns before updating its cooldown clock when the
   regime check fails. Usable as a ballpark; never per instrument.
7. **Long-running jobs run from the controller, not a subagent.** Established as a ruling mid-phase
   and then violated twice more before it stuck (see §7).

### What is **not** settled, and is yours to decide

- **Whether to act on the ADX override verdicts.** GOLD and SILVER survive on 4h evidence; CL,
  COPPER and NVDA do not; BRENTOIL cannot be judged. **`application.conf` was deliberately not
  modified** — a configuration change to a live trading system is a separate authorised act. And note
  the verdicts do not fully close the question: the overrides live at `:1d`, the evidence is at 4h
  (at 1d those six carry 12 signals between them), and `capital_eligible` requires `interval == '1d'`
  in code, so **no 4h result can ever gate capital**. A 4h "keep" is a hypothesis check, not a
  verification. The overrides sit in a gap neither interval can currently fill.
- **Whether to enable anything at all, given L5 ≈ L0.** The 27 per-instrument configurations are
  published to `universe_member.strategy_overrides` and 11 carry `overrides_verified = true`, but
  `registry.enabled` is `false` and the portfolio evidence does not support turning it on. Publishing
  them proved the chain; it is not an argument for using them.
- **Whether `RECENT_SWING` deserves a proper test.** It beats the shipped `ATR_OFFSET` on the shipped
  filter on both windows (pooled test PF 1.635 vs 1.305) and 22 of the 27 per-instrument winners
  independently chose it. **Most of the pooled edge is one instrument, though**: ex-ZECUSDT the pooled
  test PF is 1.093 against `ATR_OFFSET`'s 1.067 — the headline +0.330 PF collapses to +0.026, the same
  series and the same magnitude as the §4 ATR-filter artefact. It costs nothing to sweep — the engine
  already emits all three stop prices on every signal bar. It has not been run through the portfolio
  simulation or the seeded-ordering distribution, which is where the gate lives. This is a hypothesis,
  not a finding, and a weaker one than the pooled number alone suggests — the reason to still run it is
  the 22-of-27 independent per-instrument selections (§5, §11), not the pooled PF.
- **The four engine defects from Phase 6 remain deferred**, and their deferral condition is now
  expired in one respect worth noting: the condition was that F12 and the gap fill are latent only
  while `trailing-sl.strategy = "NONE"`. Phase 7 swept *initial* stop strategies, which is
  post-processable and safe. **Any future phase that sweeps trailing-SL modes must fix F12 and the
  gap fill first.**

---

## 6. Environment

Everything in the Phase 4 handoff §6 and the Phase 6 handoff §6 still holds. Additions:

**The results database.** Migrations `007` and `008` are applied. Read anything with:

```bash
cd ~/TradingSystem
export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
export REGISTRY_ADMIN_DSN="$REGISTRY_DSN"     # the devops test fixtures read this one
```

The password is a secret in the gitignored `devops/docker/.env`. **Never write it into a file.**

**The sweep tooling**, in dependency order:

```bash
python3 devops/scripts/replay_sweep.py --out-dir /tmp/p7-exports [--skip-baseline] [--progress-file P]
python3 devops/scripts/run_sweep.py --run-uid UID --exports-dir /tmp/p7-exports --progress-file P
python3 devops/scripts/run_selection.py --run-uid UID
python3 devops/scripts/granularity_ladder.py --levels L0 L1 L2 L3 L4 L5 --seeds 40 --out ladder.json
python3 devops/scripts/publish_best_config.py [--write]      # default dry-run
python3 devops/scripts/registry_publish.py --write           # <- REQUIRED after the above; see §7
```

**Overriding engine config without editing `application.conf`.** `entry.*` and `regime-filter.*`
carry **no** `${?VAR}` substitution, so environment variables do not reach them. `AppConfig.kt:41`
calls `ConfigFactory.load()`, which layers system properties over the file, so `-D` does:

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21)   # default java is 25 and crashes the Kotlin daemon
./gradlew installDist
JAVA_OPTS="-Dapp.ema-wave.regime-filter.mode=ADX -Dapp.ema-wave.entry.reversal-candle=false" \
  ./build/install/trading-data-processing-core/bin/trading-data-processing-core
```

Adding `${?}` lines to `application.conf` would be an engine change and was rejected.

**Test counts by environment, extended.** `backtest-analyzer` is **351 with `REGISTRY_DSN`** and
347 + 4 skipped without it. `devops/scripts` is **332 with `REGISTRY_ADMIN_DSN`**; without it,
`conftest.py` calls `pytest.skip(allow_module_level=True)` and **the suite reports green without
running** — a known Phase 4 deferral this phase extended rather than fixed. Export the DSN before
trusting a green run.

**One test in `devops` failed on a single full-suite run during the sweep:**
`test_registry_publish.py::test_read_current_keys_is_called_when_topic_already_existed`.
**It is not a mock or test-order problem.** The mock (`mock.Mock(wraps=registry_publish._read_current_keys)`)
only spies on the call count; both calls in this test (`test_registry_publish.py:261-277`) are real
`registry_publish.publish(..., write=True)` calls against the live broker at `localhost:9092`,
creating a real topic. The spy misses its one required call only if the *second* `publish()` call
takes the `just_created` branch — a broker/metadata race `_ensure_compacted_topic`'s own docstring
(`registry_publish.py:286-292`) already documents: "a brand-new AdminClient/Consumer's cached metadata
can lag a `create_topics()` that just succeeded." This is a **live-cluster integration race**, not
test-order pollution — confirmed two ways. First, mechanically: both calls hit the same real topic on
the same real broker, and the failure requires a specific metadata-lag branch, not fixture ordering.
Second, empirically, during this fix wave's own verification (§10): six consecutive full-suite runs
against the same broker returned 332/332 four times and a single intermittent failure twice — once
this exact test, once a *different* test in the same file
(`test_members_absent_from_the_new_version_are_tombstoned`, also a real-broker assertion). Two
different tests in the same real-broker-integration file failing intermittently, never together, is
further evidence against a fixture-ordering cause specific to one test, and is consistent with
Phase 7's own Task 7 finding that rapid repeated create/delete cycles against the same topic strings
(exactly what re-running this file's tests back to back does) leave brokers churning. **A future
reader should not go hunting for test-order pollution in this file — there is none to find.** If a fix
is worth writing, it is a retry or a longer settle wait around the
test's second `publish()` call, not a change to fixture ordering.

---

## 7. Things that will otherwise cost you time

**Publishing to Postgres is not enough — the engine reads the Kafka topic, never Postgres.**
`publish_best_config.py --write` writes `universe_member.strategy_overrides`. That is *half* the
operation. **`registry_publish.py --write` must then push those overrides into the
`config.instruments` topic**, which is what `RegistryConfigResolver` actually consumes. Skip it and a
replay silently uses stale overrides, because the engine logs "records loaded" either way. Neither
the design nor the task brief mentioned this; it was found by the verification replay disagreeing.
`publish_best_config.py` now prints the reason on its `--write` path. **Any future phase enabling the
registry needs both steps in its runbook.**

**Six per-symbol ADX overrides contaminate the sweep's `NONE` and `ATR` cells at 1d.**
`application.conf`'s `overrides."XYZ:GOLD:1d".regime-filter.mode = "ADX"` (and five siblings) set the
**mode** only, and **a `-D` property sets the global default without clearing a per-symbol
override.** So those six series ran ADX@25 while labelled `NONE` or `ATR`. Measured, not inferred:
`XYZ:GOLD 1d` returns 4/4/3/3 signals at ADX@15/20/25/30 and 3 at ATR, against `BTCUSDT 1d`'s
69/56/34/22/31. Scope: 6 series × 2 modes × 15 subsets = **180 of 19,758 series-config pairs
(0.9%)**. **4h is clean** — the override keys are `:1d` only — which is where the ADX verdicts were
re-derived. All six are Tier C at 1d and therefore never `capital_eligible`, so this is a labelling
defect on non-eligible thin cells, not a result-changing one. **The ADX-threshold cells are correct
for those six** (mode pinned, threshold flows through); only `NONE` and `ATR` are mislabelled.

**Long-running jobs belong in the controller, not a subagent.** Three subagents in this phase stalled
waiting on background children **their own harness had already killed** — the analyzer sweep's log
ended cleanly at [45/89] with no error and 944,676 rows written, and the agent sat waiting on a dead
process. This is the same class as Phase 4's `ps | grep` self-matching wait loop, which is still live
in this environment: a `pgrep -f 'trading-data-processing-core'` run while writing this handoff
matched **its own enclosing shell** and would have reported the engine running when it was not. Poll
a PID with `kill -0` or a sentinel file. Never poll a pattern that appears in the waiting command's
own argv.

**`git status` is right about the golden files and `md5` is wrong.** `core.autocrlf = input` in
`trading-data-processing-core` means `btcusdt_4h_slice.csv` has CRLF in the working tree and LF in the
blob. Comparing `md5` of the file against `md5` of `git show HEAD:...` reports a false difference of
exactly 401 bytes (one per line). The two `*_expected_signals*.csv` files — the ones that actually pin
the signal set — are byte-identical either way. **Trust `git status`/`git diff`.**

**The richest record of this phase is not in git.** `docs/.gitignore` ignores `.superpowers/`, so the
SDD working-notes directory — the execution ledger (`progress.md`, 706 lines: every ruling, every
deferred finding, every mid-flight correction), all sixteen task reports, and
`task-13-full-ladder.json` (the ladder's full 264-run output) — exists **only on this machine**. If it
matters to you, copy it out before the disk does anything interesting.

**`/tmp` is not durable, and rebuilding is not free.** The 90 engine-replay exports live in
`/tmp/p7-exports` (178 MB, 90 `signals.csv` + 222 candle files + 89 `.engine.log`). A reboot removes
them. **Rebuilding the exports is roughly 5 hours of engine replay; re-running the analyzer sweep
over existing exports is roughly 11 minutes** (run 5 measured 10m49s). `granularity_ladder.py` reads
the exports directly, so without them the ladder cannot be reproduced at any price short of the full
5 hours.

**The published sweep cost figure was wrong by a factor of two, and the correction is the useful
part.** Stage A timed the *replay* half at 69 s per configuration and the plan quoted ~2.4 hours for
89 replays. The real end-to-end figure — replay plus sink convergence plus CSV export — is **113 s per
configuration, about 5 hours.** Time the whole pipeline, not the interesting stage.

**`signal_type IS NULL` is not optional in any query against `backtest_result`.** The table holds both
pooled rows and per-signal-type attribution rows; omitting the predicate double-counts every trade.

**Kafka Connect leaks its own database password.** `GET localhost:8083/connectors/<name>/config`
returns `connection.password` in plaintext to anything that can reach port 8083. This is a Kafka
Connect default, pre-existing, and not caused by this phase; fixable with `config.providers`
externalised secrets. **Do not echo the value into any file or report.**

**Two conventions now coexist in `universe_member.strategy_overrides`.** Phase 4's six seeded
overrides use snake_case (`{"regime_filter": {"mode": "ADX"}}`); Phase 7's 27 published rows use
kebab-case (`{"regime-filter": ..., "stop-loss": ..., "entry": ...}`). Both work, because the engine's
`kebabizeKeys()` rewrites map keys recursively. **Do not "normalise" one to the other** without
re-reading that function first — it is the guard that made Phase 4's overrides work at all.

**Everything from the Phase 4 and Phase 6 handoffs still applies**, in particular: `docker compose
down -v` destroys the 640,826-row backfill and is never the right command; `Listing.wire_symbol`
contradicts its name for 70 of 94 listings (`api_symbol` is the field); `--allow-nonpositive` is
required for any run including `CL`; there are three simulation engines and they must agree.

---

## 8. Deferred findings

None is must-fix. Compiled from the ledger, highest value first.

| Finding | Where |
|---|---|
| `conftest.py` skips the whole module when `REGISTRY_ADMIN_DSN` is unset — a suite that reports green without running | `devops/scripts/tests/conftest.py` (Phase 4 deferral, extended not fixed) |
| `test_registry_publish.py::test_read_current_keys_is_called_when_topic_already_existed` can hit a live-cluster metadata race under broker load (§6) — not test-order dependence, no fix attempted | `devops/scripts/tests/` |
| `main()` has no per-key retry: one transient broker disconnect aborts a 5-hour sweep (mitigated only by resume) | `devops/scripts/replay_sweep.py` |
| `retry_once` retries with no backoff, so it may not outwait a `GroupNotEmptyException` session timeout | `devops/scripts/replay_sweep.py` |
| `SINK_ROW_FLOOR_FRACTION = 0.80` and `MIN_EXPORT_SERIES_FRACTION = 0.45` are judgement calls; the reviewer suggested 0.85 for the former | `devops/scripts/replay_sweep.py` |
| `cleanup_topics`' aggregate raise loses original tracebacks (messages kept) | `devops/scripts/replay_sweep.py` |
| `--exports-dir` makes `EXPORTS_DIR` a mutable global while three module caches are keyed without it — unreachable today, a trap if `main()` is ever made re-entrant | `devops/scripts/granularity_ladder.py` |
| L0's `candidates_considered` still reads 3621 live (the column is `NOT NULL`, established in migration 007 — nulling it needs a schema change, not the single `UPDATE` this fix wave was authorised for). Documented instead with an inline comment on the column's own definition explaining L0 was never selected from those candidates | `instrument_best_config` (`devops/docker/init-scripts/007-backtest-results.sql`) |
| Tie-break cascade stages 1 (series_count) and 3 (lexicographic) are proven by unit test but were never exercised by real data — every real tie resolved at stage 2 | `ema_wave/selection.py` |
| `avg_pnl_pct` is not rebased by `_rebase_equity`; the docstring's grouping of `avg_*` as pure per-trade sums is imprecise for that one field | `ema_wave/windows.py` |
| `test_per_symbol_variant_is_applied` is tautological — its fixture cannot distinguish stop from no-stop; real coverage exists in the rewritten fallback test | `tests/test_portfolio_heterogeneous.py` |
| Dead `.rollback()` calls against an autocommit fixture; harmless now, a footgun for the next test added to the file | `devops/scripts/tests/test_migration_007.py` |
| 16 flake8 E127 warnings reintroduced in test code by a fix pass | `devops/scripts/tests/` |
| `test_signal_type_attribution.py` was never merged into `test_windows.py` after the function moved there | `backtest-analyzer/tests/` |
| Kafka Connect returns `connection.password` in plaintext on port 8083 (pre-existing, not this phase's) | `devops/docker/` |

Everything on the Phase 4 handoff §8 list is still open; Phase 7 closed none of it.

---

## 9. Suggested next move

**Phase 8 (admin + backtest UI)** is the only remaining phase and it is unblocked. It is also the
phase that makes this one legible: `backtest_result` is 1.86 M rows that currently answer questions
only through hand-written SQL, and `instrument_best_config` is a 41-row table nobody can inspect
without a psql session. Phase 8 task 8.2 was designed against exactly this data.

**Before any further backtest work**, four things:

1. **Add the concentration guard before trusting any future pooled figure — this is the top
   recommendation.** `selection.py`'s `_pool` has no way to see that a pooled profit factor is mostly
   one series; see its own docstring for exactly where a `max_series_gross_profit_share` guard would
   go, sitting beside `min_trades`. It would have caught the four measured instances in this phase
   alone: L1's train PF (§4), the ATR regime filter (§4), and two of the three stop strategies compared
   in §5 below and `ema-wave-backtest-findings.md` §8. Do not implement it as part of a fix wave —
   adding it changes selection and requires re-running selection, the ladder, and every published
   figure. Do add it before the next phase that publishes a pooled number.
2. **Do not re-run the sweep hoping for a different answer.** The apparatus is sound and the
   measurement was made properly. If the strategy is to clear the gate, something about the strategy
   or the universe has to change — not the search over its configuration space. The ladder's own
   shape says the search space has been exhausted: finer configuration monotonically increases the
   train→test gap.
3. **If you want one more experiment, make it `RECENT_SWING` at the portfolio level** (see §5). It is
   a single-axis change to the shipped configuration and it is post-processable with no engine replay.
   **An earlier draft of this recommendation claimed it improves the shipped configuration on both
   windows "without being an artefact of one instrument" — that claim was wrong, and item 1 above is
   why.** Ex-ZECUSDT, its pooled test-PF edge over the shipped `ATR_OFFSET` (1.635 vs 1.305, +0.330)
   collapses to 1.093 vs 1.067, +0.026 — the same artefact, the same series, §4 dissects for the ATR
   filter. The honest reason it may still be worth testing is that 22 of 27 per-instrument L5 winners
   independently chose it (§5, §11) — evidence from 27 separate selections, not from one pooled figure,
   and it is not defeated by the concentration check the pooled number is. Run it through the portfolio
   simulation, with a concentration check applied first, before believing either number.
4. **If you sweep trailing SL, fix F12 and the gap fill first.** Carried from Phase 6, still binding.

The four Phase 6 engine defects are now unblocked in the sense that Phase 7 no longer needs the
engine frozen. Whether they are worth the Kotlin work is a separate question: V3-BE1R has the best
out-of-sample figure in this sweep (pooled test PF 1.428 against V1-SL's 1.305), which is a weak
argument for implementing breakeven, and nothing in this phase clears the gate on any variant.

---

## 10. The machine state you will find

**Verified 2026-09-10, not assumed.** Every figure below was queried or measured while writing this
document.

### Database

| | |
|---|---|
| `enriched_klines_backtest` | **640,826** rows — unchanged through 90 engine replays |
| `enriched_klines` | 0 rows (no realtime producers have ever run) |
| `backtest_run` | **1** row: `run_id=5`, `run_uid='phase7-20260910-d'`, `split_date=2025-03-28`, `registry_store=postgres`, `git_sha='analyzer=b0dd8d6 devops=041659d'`, finished |
| `backtest_result` | **1,860,822** rows — 1,167,246 `full` + 346,788 `train` + 346,788 `test` |
| `instrument_best_config` | **41** rows — L0 1, L1 1, L2 1, L3 1, L4 10, L5 27; **verified: L4 4, L5 11**, all others 0 |
| `universe_member` | 222 rows; **33 carry overrides** = 27 Phase 7 L5 publications (11 verified) + 6 Phase 4 `XYZ:*:1d` (0 verified) |
| registry | 83 instruments · 128 listings · 222 members |
| `config.instruments` | offset **444** (Phase 4 left it at 222; Task 14's republish doubled it) |

Superseded runs 3 and 4 were deleted after verification, so one run row remains and no query can
double-count.

### Engine and configuration

- `registry.enabled = false`, `registry.enforce-membership = false`,
  `ema-wave.forward-signals = false` — verified in `application.conf`, which is **unmodified** by
  this phase.
- `EmaWaveGoldenFileTest` **green** (3 tests, 1 skipped, 0 failures). The three golden CSVs are
  content-identical to `HEAD`; see §7 for why `md5` says otherwise about one of them.
- **No engine JVM is running.** Two *loader* JVMs are still up from the Phase 5 session on
  2026-09-06 — `binance-historical-data-loader` (PID 79744) and `hyperliquid-historical-data-loader`
  (PID 38196) — both at **0.0% CPU**, idle for four days. They are harmless with no engine consuming,
  and they were left alone rather than killed. Kill them if you want a clean board.

### Test suites, all run just now

| Suite | Result |
|---|---|
| `backtest-analyzer` (`REGISTRY_DSN` set) | **351 passed** |
| `devops/scripts` (`REGISTRY_ADMIN_DSN` set) | **332 passed** on the run backing this row — see §6: a live-cluster integration race in `test_registry_publish.py` intermittently fails one real-broker test (not always the same one) under repeated runs; it is not test-order pollution, and a single run's failure is not evidence the suite is usually red |
| `trading-data-processing-core` (`./gradlew test`, JDK 21) | **139 tests, 0 failures, 1 skipped** |

### Repositories

| Repo | Branch | HEAD | Uncommitted | vs remote |
|---|---|---|---|---|
| `docs` | `main` | this commit | 0 | **ahead, not pushed** |
| `devops` | `develop` | `529b5f9` | 0 | **13 ahead, not pushed** |
| `backtest-analyzer` | `develop` | `c5d2c32` | 0 | **17 ahead, not pushed** |
| `trading-data-processing-core` | `develop` | `ed5056f` | 0 | in sync — no Phase 7 commits |

**Unlike Phase 4, this phase did not push.** Three repos hold unpushed work. Push them or decide not
to, deliberately.

### Docker and Kafka

**The stack is UP** — `timescaledb`, `kafka-1/2/3`, `schema-registry`, `kafka-connect`, all healthy,
up 29 hours. Grafana is deliberately not running (it binds host `:3000` and collides with the
frontend dev server).

Cleanup after 90 replays is verified complete: **zero** leftover `phase7-*`/`p7-*` topics, **zero**
leftover consumer groups, the staging table dropped, and exactly the two production connectors
registered (`enriched-klines-sink`, `enriched-klines-backtest-sink`).

### On disk, and not durable

| | |
|---|---|
| `/tmp/p7-exports/` | 90 config directories + `candles/` (222 files) + 89 `.engine.log`; **178 MB**; one unique 12-column header across all 90; `NONE-x__EMR/signals.csv` = 19,229 lines = the 19,228-signal shipped baseline + header |
| `docs/.superpowers/sdd/2026-09-09-phase7-implementation-plan/` | the ledger, 16 task reports, and `task-13-full-ladder.json` (177 KB) — **gitignored, machine-only** |

### Resuming

```bash
cd ~/TradingSystem/devops/docker
docker compose -f full-stack.yaml up -d kafka-1 kafka-2 kafka-3 schema-registry-local kafka-connect timescaledb
```

Then re-verify the six database numbers above before trusting anything. If they differ, stop and find
out why rather than re-running a sweep. **`docker compose down -v` destroys the 640,826-row backfill
and every result in this document.**
