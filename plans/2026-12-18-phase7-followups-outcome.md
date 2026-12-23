# Phase 7 follow-ups: outcome

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](../reports/2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-12-18
Follows: [`2026-09-10-phase7-outcome-handoff.md`](2026-09-10-phase7-outcome-handoff.md) §9.1 and §9.3
Report: [`../reports/2026-12-18-phase7-recent-swing-portfolio.md`](../reports/2026-12-18-phase7-recent-swing-portfolio.md)
Branches: `feature/phase-7-followups` in `backtest-analyzer`, `devops` and `docs`. Nothing is merged.

Two things were done before Phase 8: the concentration guard the handoff asked for, and the one
experiment it left open. **Neither changes the Phase 7 conclusion. Nothing clears the gate.**

---

## 1. Concentration guard (`backtest-analyzer/ema_wave/selection.py`)

Every pooled profit factor can now carry the largest single-series share of its gross profit, the
series that holds it, and the profit factor with that series removed (`pool_stats`,
`pooled_concentration`). `select_best` applies it as guard 7 and every winner carries the figures.

The rule: a configuration breaches when one series supplies more than `max_series_share` of its
pooled gross profit. A scope too small to satisfy the threshold even at equal shares (fewer than
`ceil(1 / threshold)` series, which includes every single-series L5 scope) is `not_applicable`, not
rejected. A configuration resting on a few series of a wide scope is rejected; that is the DOGEUSDT
case.

**Two values, confirmed by the project owner on 2026-12-18:**

| | Confirmed | Alternative considered |
|---|---|---|
| Threshold | **0.20** | 0.25 |
| On breach, in selection | **reject** the candidate, take the next best | flag only |

Both are single constants at the top of `selection.py`. Reported figures are always flagged, never
dropped, whichever is chosen.

What each threshold does to run 5's selection, measured without writing anything:

| Level / scope | Unguarded pick | Train PF → test PF | At 0.20 | Train → test | At 0.25 | Train → test |
|---|---|---|---|---|---|---|
| L1 `*` | `RECENT_SWING` / ADX 25 / `R,V`, 77.8% DOGEUSDT | 5.887 → 0.289 | `RECENT_SWING` / ADX 15 / `M,R,V`, 19.6% | 2.590 → 1.151 | `ATR_OFFSET` / ATR / `E,M`, 20.9% | 2.605 → 2.213, of which 51.8% ZECUSDT (1.166 without) |
| L4 `crypto-complex` | `RECENT_SWING` / ADX 25 / `M,R,V`, 79.0% DOGEUSDT | 6.842 → 0.336 | `RECENT_SWING` / ADX 15 / `M,V`, 18.1% | 2.692 → 1.098 | `RECENT_SWING` / ATR / `E`, 23.0% | 3.058 → 0.738 |
| L4, nine standalone clusters | unchanged | | not applicable | | not applicable | |
| L5, 27 scopes | unchanged | | not applicable | | not applicable | |

Why 0.20: it catches all four instances the handoff recorded (77.8%, 35.9%, 35.3% and the 22%
pair), where 0.25 lets the 22% pair through, and those two also lose about 0.24 PF when the series
is removed. The test-window columns above were looked at after the fact and are shown as
information; the threshold was not tuned on them, and with three candidates it could not have been
tuned far.

The guard has tests in which it fails: `test_concentrated_winner_is_rejected_and_the_balanced_config_wins`
was written first and failed on the unguarded code with `'E' == 'E,M'`; a reviewer removed and
inverted the rejection on a copy and three tests failed each time.

**What this does not do.**
- `instrument_best_config` is unchanged. Its 41 rows are run 5's unguarded selection. Under the
  confirmed defaults `run_selection.py` would now choose differently at L1 (and so L2, L3) and at
  L4 `crypto-complex`. Re-running it is a database write and was not done.
- The share is not persisted. `instrument_best_config` has no column for it; adding one is a
  migration.
- It counts series, not underlyings. ARB, BTC, ETH and SOL are each listed twice and pass as two.
- It measures share of gross profit, not share of the edge. A series at exactly 20% of gross profit
  passes while the profit factor without it can be 1.0. The shipped baseline's test figure is that
  shape (22% ZECUSDT, 1.305 with, 1.067 without). The ex-top profit factor is reported next to the
  share for this reason and rejects nothing. Whether it should is still open (§6).
- The ladder cannot be re-run for anything but L0: see §3.

## 2. `RECENT_SWING` at the portfolio level

**Gate not passed.** 28 of 40 runs clear profit factor 1.5 on the test window; 30 are needed; p25 is
1.291. 27 of the 28 hold one ZECUSDT trade (long from 2025-08-29 to 2025-11-22, 40.1 to 517.7),
which is 45.6% of the arm's test gross profit. Re-run without ZECUSDT: 4 of 40, p25 1.139, median
1.253 against the shipped stop's 1.106.

| | Test PF p25 | median | Clears 1.5 | Train→test gap | Top series, share |
|---|---:|---:|---:|---:|---|
| Shipped (`ATR_OFFSET`) | 1.066 | 1.084 | 5/40 | 0.300 | ZECUSDT 10.8% |
| `RECENT_SWING` | 1.291 | 2.553 | 28/40 | −0.945 | ZECUSDT 45.6% |
| Shipped, no ZECUSDT | 1.085 | 1.106 | 0/40 | 0.300 | UNIUSDT 9.3% |
| `RECENT_SWING`, no ZECUSDT | 1.139 | 1.253 | 4/40 | 0.397 | ARBUSDT 17.8% |

Also found: the five seeds in which shipped L0 clears the gate are exactly the five that hold the
same ZECUSDT trade. The bimodal tail the ladder report described has that one cause.

## 3. Machine state worth knowing

- **`/tmp/p7-exports` is gone**, as the handoff warned it would be. So is the SDD working directory
  under `docs/.superpowers/`, including `task-13-full-ladder.json`; the execution ledger survives in
  `plans/appendix/`.
- The shipped configuration's export is rebuilt from `enriched_klines_backtest` in seconds by
  `stop_swap_ladder.py --export-baseline`, and reproduces the published L0 row exactly. The other
  89 replays would take about five hours and are not needed by anything currently planned.
- This run's full output is committed (`reports/data/`), so it does not depend on `/tmp`.
- Database verified unchanged: 640,826 baseline rows, run 5 present, 41 `instrument_best_config`
  rows. Only TimescaleDB is up; Kafka is down, so `test_registry_publish.py` and
  `test_replay_sweep.py` were not run.
- Tests: `backtest-analyzer` 372 with `REGISTRY_DSN` (368 + 4 skipped without), up from 351;
  `devops/scripts` 273 passing with those two files deselected.
- Engine flags `registry.enabled`, `enforce-membership` and `forward-signals` are untouched and
  `false`.

## 4. What this argues for

**Phase 8 research views only (8.2 and 8.3). Not 8.1, not the registry switch-on, not a prod
rebuild.** There is still nothing to deploy, and this result adds a reason the views are worth
having: both of this phase's surprises (DOGEUSDT, ZECUSDT) were found by a person checking
composition by hand, and a results view that shows the share next to every pooled figure makes that
check routine.

Beyond Phase 8, the evidence now points away from configuration and toward the sample. The
strategy's test-window profit is one trade, and the gate fails because the portfolio holds that
trade only when the admission draw allows. Questions that could change the answer: how often such a
trade occurs over a longer window or a wider universe, and whether an admission rule can be
justified in advance that does not leave it to chance. Another sweep of stops, filters or entry
triggers cannot.

## 5. Decisions waiting

1. ~~Guard threshold and behaviour~~ **Settled 2026-12-18: 0.20, reject.**
2. **The ADX override verdicts** (keep GOLD and SILVER; drop CL, COPPER, NVDA; BRENTOIL unjudged).
   Not applied. It edits `application.conf` and will move the golden-file test.
3. **Whether to re-run selection under the guard** and add the share columns to
   `instrument_best_config`. Useful before Phase 8.2 shows that table.

## 6. Follow-ups, none done

- Decide whether a floor on the ex-top profit factor should also reject (share of the edge, not
  only share of profit).
- Count concentration by underlying as well as by series.
- Persist `max_series_gross_profit_share` and the ex-top profit factor in `instrument_best_config`.
- A portfolio re-run without ZECUSDT and both ARB listings, if the residual `RECENT_SWING` edge is
  ever to be relied on (report §3 has only a post-hoc figure, 0.927).
