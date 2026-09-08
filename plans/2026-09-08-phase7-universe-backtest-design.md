# Phase 7 — full-universe backtest: design

Date: 2026-09-08
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md` § Phase 7
Predecessor handoffs: `docs/plans/2026-09-08-phase4-outcome-handoff.md`,
`docs/plans/2026-09-07-phase6-outcome-handoff.md` — both still binding.
Status: **design, awaiting review.** No implementation plan exists yet.

---

## 1. Why this document exists

The parent plan's Phase 7 names one deliverable: a report saying which instruments pass the
PF ≥ 1.5 gate. This design adds a second, and makes it the first: **a per-instrument result table
covering every combination that was swept**, queryable one instrument at a time.

That is not a change of goal. Task 7.3 already runs ~3,384 analyzer configurations; the plan
simply never said where their output lives. Today it would go to stdout and be lost, and task 7.5
would re-derive from memory. Persisting it makes 7.5 a query instead of a re-run, and gives
Phase 8 task 8.2 (`/backtests`) something to read with no re-plumbing.

Four scope decisions were settled in session before this was written (§9).

---

## 2. Deliverables

| # | Deliverable | Consumer |
|---|---|---|
| D1 | `backtest_result` table + CSV export — the full swept matrix | you, ad hoc; Phase 8 |
| D2 | Calibration finding — how far Python post-hoc filtering diverges from the engine | this design's own Stage C gate |
| D3 | Selection rule + live-set recommendation (plan tasks 7.5–7.6) | Phase 8, go-live |
| D4 | Verdict on the six unverified ADX overrides (Phase 4 decision 1) | `application.conf` |
| D5 | Regenerated `ema-wave-backtest-findings.md` (plan task 7.7) | docs |

D1 is the input to D3. Building it first is what makes D3 cheap.

---

## 3. The universe, and why the interval counts differ

Verified against `docs/reports/2026-09-06-phase5-coverage.csv`:

```
distinct symbols : 128
both intervals   : 94
1d only          : 34     <- every one is data_source = proxy
4h only          : 0
```

| | count | note |
|---|---|---|
| instruments | 83 | the underlying assets |
| listings | 128 | asset × venue |
| **members** | **222** | listing × interval — **128 @ 1d + 94 @ 4h** |

The asymmetry is not a data gap to fix. The 34 proxy listings are Yahoo Finance, which serves
**daily bars only**; there is no 4h series for them to have. The 94 venue-sourced listings
(Binance, Hyperliquid) carry both intervals.

### Evidence actually available

| | Tier A series | signals | families |
|---|---|---|---|
| 1d | 33 | 1,798 | crypto only |
| 4h | 79 | 13,955 | crypto 52, equity 16, commodity 7, index 4 |

The 222 table rows break down as:

| rows | class | status |
|---|---|---|
| 33 | Tier A @ 1d | **may gate capital — the only rows that can** |
| 79 | Tier A @ 4h | real evidence, structurally non-gating |
| 61 | Tier C @ 1d | present but thin — 495 signals *between them*, ~8 each |
| 34 | Tier B @ 1d (proxy) | inspectable, never tradeable at any signal count |
| 15 | Tier C @ 4h | thin and non-gating |
| **222** | | |

The proxy set and the 1d Tier B set are the same 34 listings: Tier B is by definition
proxy-sourced, and every proxy listing is 1d-only.

---

## 4. The matrix

| dimension | values | count |
|---|---|---|
| listing-interval | as above | 222 |
| exit variant | V1-SL, V2-NoSL, V3-BE1R, V4-BE2R, V5-Multi, V6-MBE1R | 6 |
| stop strategy | ATR_OFFSET, RECENT_SWING, RIBBON_OFFSET | 3 |
| filter config | NONE, ADX@15, ADX@20, ADX@25, ADX@30, ATR | 6 |
| signal type | aggregate (NULL) + per-type breakdown | ~5 |

**~24,000 aggregate rows; ~120,000 including the signal-type breakdown.** Trivial for Postgres.
The real cost is the number of *engine datasets* required to feed it, which Stage C decides.

### Terminology, fixed

The parent plan's 2026-09-05 amendment stands and is restated because it recurs:

- **Stop strategy** — `ATR_OFFSET` / `RECENT_SWING` / `RIBBON_OFFSET`. Where the *initial* stop is
  placed. Engine-owned under ADR 0001.
- **Exit variant (V1–V6)** — what happens to the stop *after* entry (breakeven at 1R, at 2R,
  multi-position). Analyzer-owned.
- **There is no entry-strategy dimension.** EMA Wave has one entry rule. `signal_type`
  (`EMA21_CONFLUENCE` and siblings) is a *breakdown* of which condition fired, not a variant.

---

## 5. Pipeline

### Stage A — datasets

Verify first, build second. `enriched_klines_backtest` holds 640,826 rows from Phase 5, produced
by an engine that post-dates the commit adding `ew_sl_atr_price` / `ew_sl_swing_price` /
`ew_sl_ribbon_price`. **If those columns are populated, plan task 7.1 is already done** and the
baseline replay is free. Confirm before scheduling any engine time.

### Stage B — analyzer extensions

Three changes in `backtest-analyzer/ema_wave`:

- **B1 `--stop-column`.** `analyze.py:97` reads `sl_price` and nothing else; grep for
  `sl_atr|sl_swing|sl_ribbon` across the whole repo returns zero hits. The engine emits all three;
  no consumer exists. Add selection over the three columns.
- **B2 filter module.** Drop signals by ADX threshold or `atr > SMA(atr, 20)`. The ADX port already
  exists in `indicators.py`, validated exact against the engine's stored `adx` (zero difference,
  721 bars). The new ATR port must be validated the same way against the stored `atr` column —
  same ritual, same standard.
- **B3 signal type as a grouping key.** Today it is a stdout histogram (`analyze.py:1292`). It
  becomes a dimension in the report.

### Stage C — the calibration gate

**This is a hard checkpoint, not a task.**

`EmaWaveSignalDetector.kt:189` returns null when the regime filter rejects a bar. Lines 199–200 —
which set `emaWaveLastBuyBar` and `emaWaveLastSignalBar` — are never reached. **A suppressed
signal therefore leaves the cooldown window open**, and a later signal can fire that the unfiltered
run never produced.

Python post-hoc filtering cannot reproduce this. It starts from a signal set that already had
cooldown applied at full strength and can only remove rows, never add the ones a suppression
unlocks. Under ADR 0001 a post-hoc filter number is not what the engine would do.

So: **one engine replay at `regime-filter.mode = ADX`, threshold 25** — the shipped default —
compared against Python post-hoc ADX@25 on identical data.

| outcome | action |
|---|---|
| divergence small | remaining five filter configs run in Python; all rows tagged `python-posthoc` |
| divergence large | **stop.** Re-decide the filter dimension; do not silently downgrade |

Either outcome is reportable. Phase 6 called this effect "a lower bound on signal count" without
measuring it; this measures it.

### Stage D — the sweep

Run the matrix, writing to `backtest_result`. Measure runtime on one instrument and extrapolate
before committing to all 222.

### Stage E — portfolio, gated on a distribution

Phase 6 §4c: an information-free tie-break moved headline return 7.5× (+130% to +981%), and only
2 of 40 admission orderings cleared PF 1.5. **A single portfolio number is one draw from something
very wide.** The gate is therefore a percentile across N seeded orderings — e.g. "the 25th
percentile across 40 seeds must clear 1.5" — not a point estimate.

Rank on **V1-SL**: it is the only engine-expressible variant (the engine has no breakeven logic,
so V3-BE1R remains unimplementable — Phase 6 decision 3).

### Stage F — the six ADX overrides

Phase 4 decision 1 assigns Phase 7 to re-derive or drop them. At 1d they carry **12 signals
between all six** and cannot be re-derived at all:

| symbol | 1d signals | 4h signals |
|---|---|---|
| XYZ:GOLD | 3 | 43 |
| XYZ:SILVER | 3 | 40 |
| XYZ:CL | 1 | 34 |
| XYZ:BRENTOIL | 2 | 28 |
| XYZ:COPPER | 1 | 46 |
| XYZ:NVDA | 2 | 53 |
| **total** | **12** | **244** |

They are re-derived at **4h**, where all but BRENTOIL are Tier A. Report whether
`application.conf`'s claims ("PF 1.02 → 2.01", "PF 1.68 → 2.43") survive contact with the
post-Phase-6 cost model. Those numbers were computed on 1–3 signals each and predate both the
Phase 3 True Range fix and the Phase 6 cost model.

The five dead override keys (`XYZ:NATGAS/EUR/GBP/JPY/DXY:1d`) are confirmed absent from the
coverage report at **both** intervals — independent corroboration of Phase 4 decision 2. They stay
in `application.conf`; removing them was never authorised.

---

## 6. The table

New migration `devops/docker/init-scripts/007-backtest-results.sql` — additive and idempotent,
applied by hand like 006. `docker compose down -v` remains never the right command.

```
backtest_result (
  run_id, symbol, interval,
  -- dimensions
  variant, stop_strategy, filter_mode, filter_threshold,
  signal_type,                    -- NULL = all types aggregated
  -- provenance
  tier, data_source, may_gate_capital, filter_fidelity, costs_modelled,
  -- results
  signals, <the metric set compute_stats() already produces>
)
```

The result columns are **`compute_stats()`'s existing output, verbatim** — not a hand-picked subset.
`report_json.build_variant_entry:227` embeds that dict unchanged as `metrics`, and the table should
do the same, so the schema cannot drift from what the analyzer computes. `signals` is added
alongside it: `compute_stats` counts *trades*, and a filter's effect shows up in the signal count
first. `costs_modelled` already rides along inside that dict and is promoted to a column because it
gates whether a row's net figures mean anything.

Primary key: `(run_id, symbol, interval, variant, stop_strategy, filter_mode, filter_threshold, signal_type)`.

Three provenance columns carry decisions rather than describing them:

- **`may_gate_capital = false` on every 4h row**, enforced in data. The Phase 6 decision to drop 4h
  survives as a constraint, not a convention, so 4h evidence cannot leak into a live-set
  recommendation via a forgotten `WHERE`.
- **`filter_fidelity` ∈ `engine` | `python-posthoc`** — Stage C's outcome, per row. A reader can
  never mistake exploratory evidence for deployable measurement.
- **`signal_type IS NULL`** yields the aggregate; non-null yields the breakdown. One table answers
  both questions.

Every run also records `run.registry` (`store`, `csv_path`, `universe_version_id`) per the Phase 4
handoff §7. **Check it on every run** — without `REGISTRY_DSN` exported a sweep silently reads the
seed CSV.

CSV export mirrors the table for spreadsheet work.

---

## 7. Explicitly out of scope

**No trailing-SL sweep.** Phase 6 §5 defers engine defects F12 and the gap fill on one non-optional
condition: both are latent only while `trailing-sl.strategy = "NONE"`. Sweeping *initial* stop
strategies is safe — all three are post-processable from columns the engine already emits, with no
engine change. Sweeping trailing modes would require fixing F12 first, and any trailing-SL number
produced before that fix is not measuring the system that would be deployed.

**No engine behaviour changes.** The only engine interaction is config-level replays.
`EmaWaveGoldenFileTest` must stay green throughout; if it goes red, that is a defect in this phase,
not a stale golden file.

**No relaxation of `screener.py --write`.** It refuses today because 19 `XYZ:*` HIP-3 sub-dex
listings would go unevaluated. The fix is enumerating sub-dexes, not loosening the guard. Phase 7
does not need `--write`.

---

## 8. Acceptance

Phase 7 is done when:

1. `backtest_result` holds the full swept matrix, every row carrying tier, data source,
   `may_gate_capital` and `filter_fidelity`.
2. Any single instrument can be inspected across all its swept combinations in one query.
3. The calibration divergence is measured and reported as a number, not an assumption.
4. A live set is recommended, gated on a **distribution** across seeded admission orderings, ranked
   on V1-SL, drawn only from rows where `may_gate_capital` is true.
5. The six ADX overrides are re-derived at 4h. Five are Tier A there and must be kept or dropped
   **with a measured figure**. `XYZ:BRENTOIL` is Tier C at both intervals (28 signals at 4h, 2 at
   1d) and may legitimately end as "insufficient evidence" — but that verdict must be *stated as
   such*, with its signal count, rather than silently inheriting the unverified override.
6. `ema-wave-backtest-findings.md` is regenerated from Tier A results only, every number tagged
   with tier, interval, variant, stop strategy and filter.
7. `EmaWaveGoldenFileTest` is green and the golden CSVs are byte-identical.

---

## 9. Decisions settled in session, 2026-09-08

1. **Signal type is a breakdown dimension.** "Entry strategy" has no referent in EMA Wave; the
   request resolved to splitting each row by which condition fired.
2. **Both intervals, 4h tagged evidence-only.** 1d alone measures 33 instruments, all crypto, and
   makes the six ADX overrides unanswerable (12 signals). 4h carries 79 Tier A series and 13,955
   signals across all four families. 4h is swept for evidence and structurally barred from gating
   capital.
3. **Filter dimension is ADX@15/20/25/30 + ATR + NONE.** ATR was verified live, not dead config:
   `EmaWaveSignalDetector.kt:430-434` branches all three modes, and `isAtrAboveSma` computes exactly
   what `application.conf:165` claims. `atr` is already stored on both tables.
4. **Calibrate before committing to fidelity** — Stage C, above.
5. **Output is Postgres + CSV**, not files alone, so Phase 8 reads it directly.

---

## 10. Risks

| risk | handling |
|---|---|
| Calibration shows large cooldown divergence | Hard stop at Stage C; re-decide rather than downgrade silently |
| 95 of 128 1d rows are statistically empty | Tagged by tier; the selection rule reads `may_gate_capital` only |
| 24k-run sweep runtime unknown | Measure one instrument, extrapolate, then commit |
| A 4h row is later read as tradeable | Enforced false in the schema, not documented in prose |
| A sweep silently reads the seed CSV | `run.registry` checked on every run (Phase 4 handoff §7) |
| An agent reports a plausible but wrong finding | Verify every load-bearing claim in the main loop. This session already caught one — a scout reported the analyzer had no ADX logic; `indicators.py` contains a validated port |

---

## 11. Open questions

- **Sweep runtime** is unmeasured. Stage D resolves it before the full run, not after.
- **Number of admission-ordering seeds** for the Stage E distribution gate. Phase 6 used 40; the
  percentile threshold is not yet fixed.
- **Whether the ADX ladder's four thresholds are the right four.** Inherited from Phase 6's
  portfolio sweep; no per-instrument evidence exists yet to say.
