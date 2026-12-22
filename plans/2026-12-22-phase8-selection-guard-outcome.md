# Run 5 re-selected under the agreed rules: outcome

Date: 2026-12-22
Follows: [`2026-12-22-phase8-research-views-outcome.md`](2026-12-22-phase8-research-views-outcome.md) ("Not done") and
[`2026-12-18-phase7-followups-outcome.md`](2026-12-18-phase7-followups-outcome.md) §5.3
Branches: `feature/phase-8-selection-guard` in `devops`, `trading-frontend` and `docs`. Nothing is merged.

`instrument_best_config` now matches the rules. **No row is verified, and nothing clears the gate.**

## The rule for `overrides_verified`

Agreed with the project owner on 2026-12-22. True only when both hold:

- test profit factor ≥ 1.5, as before;
- at least 20 **independent** test trades. For each underlying, take the listing with the most test trades, then add
  up the underlyings.

ARB on Binance (13) and on Hyperliquid (14) counts 14, not 27, because both listings see the same moves. The profit
factor itself is still pooled over every listing. A plain sum would have left L4 `standalone:ARB` verified (4.47) on
one coin.

The rule does not look at concentration on the test window. No current row is affected by that.

## What changed in the database

The owner approved the write after seeing the dry run. Migration `009-best-config-concentration.sql` added six nullable
columns: `{train,test}_top_series`, `_top_series_share` and `_ex_top_profit_factor`. Run 5 was then re-selected in one
transaction: 41 rows before, 41 after, 19 changed.

| Row | Old → new configuration (`RECENT_SWING`) | Train PF | Test PF | Test trades | Top train share |
|---|---|---|---|---|---|
| L1 `*`, L2 `1d`, L3 `crypto` | ADX 25 `R,V` → ADX 15 `M,R,V` | 5.887 → 2.590 | 0.289 → 1.151 | 45 → 249 | 77.8% → 19.6% DOGEUSDT |
| L4 `crypto-complex` | ADX 25 `M,R,V` → ADX 15 `M,V` | 6.842 → 2.692 | 0.336 → 1.098 | 34 → 174 | 79.0% DOGEUSDT → 18.1% ETH |

The other 15 changed only in the flag, from true to false: 4 at L4 and 11 at L5. Verified rows: 15 → 0.

- The new L1 and `crypto-complex` figures equal those published on 2026-12-18 for the 0.20 guard.
- They are not an edge. Without their top series the test PFs are 1.071 and 1.026. The shipped configuration (L0,
  unchanged) has 1.404, and 1.117 without ZECUSDT.
- L1 passes the guard narrowly: 19.6% against a limit of 20%.
- A dry run after the write reports 41 unchanged.

Old rows: [`../reports/data/2026-12-22-run5-best-config-before.csv`](../reports/data/2026-12-22-run5-best-config-before.csv),
checked to reload identically. Full diff:
[`../reports/data/2026-12-22-run5-reselection-dry-run.txt`](../reports/data/2026-12-22-run5-reselection-dry-run.txt).
To put the old rows back, delete run 5's rows and `\copy` the CSV in, naming the 25 columns of its header.

## The registry: 27 overrides cleared, Kafka still to follow

`publish_best_config.py` does not filter on the flag. It publishes **all 27** L5 configurations and copies the flag
beside each one. Phase 7 ran it, so `universe_member` held 27 L5 overrides, 11 of them with
`overrides_verified = true` under the old rule. The owner had them cleared on 2026-12-22: `strategy_overrides` is `{}`
and the flag is false on those 27 rows. Only the six ADX overrides from Phase 4 are left, unverified, and no registry row
is verified. The rows as they were:
[`../reports/data/2026-12-22-registry-overrides-before.csv`](../reports/data/2026-12-22-registry-overrides-before.csv).

**The `config.instruments` topic was not updated**, because Kafka is down. The engine reads that topic, not Postgres,
and Phase 7 published the 27 overrides to it. Before `registry.enabled` is ever set to `true`, run
`registry_publish.py --write`. Running `publish_best_config.py --write` again would bring all 27 back.

## Frontend

The selection table still computes concentration on read. The stored columns would not remove that query: the table also
needs the number of series in scope (to tell "not applicable" from "breach") and the number of underlyings, and neither
is stored. The page and the stored columns agree on the L0–L4 rows. The column "Test PF ≥ 1.5" is now "Verified", with
a note stating the rule, because the old label would have been wrong.

## For the next person

- `run_selection.py --dry-run` prints how the stored rows would change. Its session is read-only, and it works before
  009 is applied. Without the flag the script writes, as before.
- Apply 009 before running it for real. Without the columns the insert fails and the old rows stay.
- `granularity_ladder.py` reads this table, so a re-run would no longer reproduce the L1–L4 rows of the September
  report. It could not be re-run anyway: the exports are gone.
- Tests: 67 in `test_run_selection.py` and 4 in `test_migration_009.py`. `test_registry_publish.py` and
  `test_replay_sweep.py` were not run, because Kafka is down.
