# Verdicts on the six unverified `:1d` ADX overrides

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-09-10 · Phase 7, Task 15 · Plan: [`2026-09-09-phase7-implementation-plan.md`](../plans/2026-09-09-phase7-implementation-plan.md)
Consumes: `backtest_result` (`run_uid='phase7-20260910-d'`, `run_id=5`, 1,860,822 rows, `split_date='2025-03-28'`)
Config under review: `trading-data-processing-core/src/main/resources/application.conf`, `ema-wave.overrides` block — **not modified by this report.**

**Two of the six survive on 4h evidence (`XYZ:GOLD`, `XYZ:SILVER`), three do not (`XYZ:CL`,
`XYZ:COPPER`, `XYZ:NVDA`), and one has too little data at either interval to judge
(`XYZ:BRENTOIL`).** None of the three `application.conf` comments that quote a specific PF jump —
GOLD's "1.02 → 2.01", CL's "1.68 → 2.43", NVDA's "1.95 → 3.69" — survive at their claimed magnitude;
CL's and NVDA's don't survive even directionally, because their *baseline* (unfiltered) PF today is
below 1.0, not the 1.68/1.95 the comments assert. Where an override does show a real edge, it is
stable across all four swept ADX thresholds (GOLD, SILVER); where it doesn't, the apparent edge
shows up only at the single thinnest, most extreme threshold in the sweep — the curve-fit signature
the task brief asked me to watch for. And because every verdict below is measured at 4h while the
override lives at `:1d`, none of it verifies the override that is actually live — see §5.

---

## 1. Why 4h, and what's held fixed

The six overrides (`XYZ:GOLD`, `XYZ:SILVER`, `XYZ:CL`, `XYZ:BRENTOIL`, `XYZ:COPPER`, `XYZ:NVDA`)
set `regime-filter.mode = "ADX"` at `:1d` only. Phase 4 carried all six with
`overrides_verified = false` and assigned Phase 7 to re-derive or drop them. At `:1d` they carry
**12 signals in total** (3+3+1+2+1+2) — not re-derivable by any method. At 4h, five of the six clear
the sweep's Tier-A floor (`data_source='venue' AND signals >= 30`,
`devops/scripts/coverage_report.py::assign_tier`), for **244 signals between them**:

| symbol | 1d signals (ADX@25, the config actually live) | 4h signals (NONE) | 4h tier |
|---|---:|---:|---|
| XYZ:GOLD | 3 | 43 | A |
| XYZ:SILVER | 3 | 40 | A |
| XYZ:CL | 1 | 34 | A |
| XYZ:BRENTOIL | 2 | 28 | **C** |
| XYZ:COPPER | 1 | 46 | A |
| XYZ:NVDA | 2 | 53 | A |

Every table below holds fixed: `variant = 'V1-SL'` — per `backtest-analyzer/ema_wave/EXECUTION_MODEL.md`
§C2, *"Only one variant is engine-expressible... the only variant the engine could implement without
new strategy code"* (V3/V5/V6's breakeven and multi-position logic is research-only, python
post-hoc); `entry_toggles = 'E,M,R'`, the shipped entry-signal set (`NONE·E,M,R` is L0, per Task 11's
Finding A); `signal_type IS NULL` (all signal types pooled); `eval_window = 'full'`.

**`stop_strategy = 'ATR_OFFSET'`** is the primary comparison, because that is what
`application.conf` actually ships (`ema-wave.stop-loss.strategy = "ATR_OFFSET"`). `RECENT_SWING`
and `RIBBON_OFFSET` are pulled as a stability cross-check per symbol (§2), in the same spirit as the
brief's warning about threshold instability — a result that only holds under one of three stop
strategies is exactly as suspect as one that only holds at one of four thresholds.

**`full` ≡ `test` for all six, because `train` is empty.** `backtest_run.split_date = '2025-03-28'`,
and every one of these six instruments' first bar in `enriched_klines_backtest` postdates it by 7.5
to 11 months (NVDA earliest, 2025-11-12; GOLD latest of the six, 2025-12-22). Queried directly:
`eval_window='train'` returns 0 signals for all six across every filter/threshold combination. There
is no pre-split history to hold out, so there is no train→test stability check available for these
six specifically — the `full` figures below are the only figures that exist, not a subset chosen
for convenience.

All rows for these six at 4h carry `filter_fidelity='engine'` — the ADX values are genuine
engine-replayed indicator values, not a python post-hoc reconstruction.

---

## 2. Per-symbol: 4h, ADX vs NONE, `V1-SL`/`E,M,R`/`ATR_OFFSET`, full window

PF = profit factor. Return% and MaxDD% are on the full window. Signals = trades throughout (every
signal in this per-instrument, unconstrained backtest becomes a trade). **ADX@25 is the threshold
actually in force today** — the override sets only `regime-filter.mode`, not the threshold, and the
global default `regime-filter.adx-threshold = 25.0` fills in, so ADX@25 is not one point in a sweep,
it is what `:1d` runs live for all six.

### XYZ:GOLD — Tier A, 43 signals (NONE)

| Config | Signals/Trades | PF | Return % | MaxDD % | Win % |
|---|---:|---:|---:|---:|---:|
| NONE | 43 | 0.947 | -1.81 | 14.41 | 27.9 |
| ADX@15 | 41 | 1.051 | 1.65 | 11.40 | 29.3 |
| ADX@20 | 33 | 1.356 | 8.75 | 5.53 | 33.3 |
| **ADX@25 (live)** | **25** | **1.292** | **5.41** | **5.31** | **32.0** |
| ADX@30 | 19 | 1.677 | 10.18 | 5.81 | 31.6 |

ADX beats NONE at **all four** swept thresholds — threshold-stable. Stop-strategy cross-check at
ADX@25: `RECENT_SWING` 0.971 vs NONE 0.792 (ADX wins, narrowly); `RIBBON_OFFSET` 1.214 vs NONE 0.970
(ADX wins). Direction holds in all three stop strategies.

### XYZ:SILVER — Tier A, 40 signals (NONE)

| Config | Signals/Trades | PF | Return % | MaxDD % | Win % |
|---|---:|---:|---:|---:|---:|
| NONE | 40 | 1.345 | 10.56 | 8.82 | 35.0 |
| ADX@15 | 35 | 1.676 | 16.72 | 6.72 | 40.0 |
| ADX@20 | 33 | 1.768 | 18.16 | 6.72 | 39.4 |
| **ADX@25 (live)** | **27** | **2.018** | **20.36** | **5.33** | **40.7** |
| ADX@30 | 21 | 2.059 | 16.99 | 5.90 | 38.1 |

The cleanest pattern of the six: PF rises **monotonically** with threshold (1.676 → 1.768 → 2.018 →
2.059), all four above NONE's 1.345. But stop-strategy cross-check at ADX@25 reverses under
`RECENT_SWING`: NONE 2.151 beats ADX@25's 1.167 — decisively, not a rounding-level flip. Under
`RIBBON_OFFSET`, ADX@25 (1.634) again beats NONE (1.125). So the effect is real and threshold-stable
under two of three stop strategies, and inverted under the third.

### XYZ:CL — Tier A, 34 signals (NONE)

| Config | Signals/Trades | PF | Return % | MaxDD % | Win % |
|---|---:|---:|---:|---:|---:|
| NONE | 34 | 0.685 | -7.80 | 15.17 | 23.5 |
| ADX@15 | 32 | 0.732 | -6.31 | 14.77 | 25.0 |
| ADX@20 | 26 | 0.838 | -3.21 | 10.91 | 26.9 |
| **ADX@25 (live)** | **25** | **0.857** | **-2.69** | **9.94** | **28.0** |
| ADX@30 | 13 | 2.007 | 12.47 | 6.18 | 23.1 |

NONE is a **net loser** (PF 0.685) — not the "1.68" `application.conf` implies as a starting point.
ADX filtering reduces the bleeding monotonically (0.685 → 0.732 → 0.838 → 0.857) but stays a net
loser at every threshold through 25; only the thinnest threshold, ADX@30 (13 signals), crosses into
real profit (PF 2.007). MaxDD *does* fall monotonically with threshold (15.17% → 14.77% → 10.91% →
9.94% → 6.18%) — the "lowest MaxDD" half of the comment's claim is directionally real even though
the PF half is not.

### XYZ:COPPER — Tier A, 46 signals (NONE)

| Config | Signals/Trades | PF | Return % | MaxDD % | Win % |
|---|---:|---:|---:|---:|---:|
| NONE | 46 | 0.308 | -23.68 | 23.68 | 21.7 |
| ADX@15 | 39 | 0.321 | -20.01 | 20.01 | 23.1 |
| ADX@20 | 29 | 0.483 | -12.00 | 12.00 | 20.7 |
| **ADX@25 (live)** | **18** | **0.995** | **-0.07** | **6.38** | **27.8** |
| ADX@30 | 10 | 1.114 | 0.97 | 6.57 | 20.0 |

NONE is catastrophic (PF 0.308, -23.68% return — this instrument loses roughly a quarter of tested
capital unfiltered). ADX filtering helps enormously in relative terms and monotonically, but the
live threshold (25) lands at **breakeven** (PF 0.995, return -0.07%) — not a demonstrated edge, only
a much smaller loss. Only the thinnest threshold, ADX@30 (10 signals), crosses above 1.0.

### XYZ:NVDA — Tier A, 53 signals (NONE)

| Config | Signals/Trades | PF | Return % | MaxDD % | Win % |
|---|---:|---:|---:|---:|---:|
| NONE | 53 | 0.711 | -11.20 | 16.16 | 28.3 |
| ADX@15 | 49 | 0.775 | -7.92 | 14.06 | 30.6 |
| ADX@20 | 37 | 0.609 | -11.55 | 15.04 | 24.3 |
| **ADX@25 (live)** | **22** | **0.952** | **-0.95** | **10.80** | **18.2** |
| ADX@30 | 13 | 1.214 | 2.70 | 6.75 | 15.4 |

NONE is a net loser (0.711), not the claimed "1.95" starting point. ADX@25 (live) is *still* a net
loser (0.952) and the sequence is **not monotonic** — ADX@20 (0.609) is worse than NONE. Only the
thinnest threshold, ADX@30 (13 signals), turns positive (1.214). Cross-check under `RECENT_SWING`:
ADX@25 (0.514) is worse than NONE (0.574); under `RIBBON_OFFSET`, ADX@25 (1.023) barely beats NONE
(1.009). This is the weakest and least stable of the six.

### XYZ:BRENTOIL — Tier C, 28 signals (NONE)

| Config | Signals/Trades | PF | Return % | MaxDD % | Win % |
|---|---:|---:|---:|---:|---:|
| NONE | 28 | 0.975 | -0.49 | 9.28 | 32.1 |
| ADX@15 | 25 | 1.037 | 0.66 | 7.26 | 32.0 |
| ADX@20 | 22 | 1.038 | 0.65 | 7.24 | 27.3 |
| **ADX@25 (live)** | **16** | **1.059** | **0.70** | **4.26** | **31.3** |
| ADX@30 | 10 | 0.756 | -1.89 | 5.36 | 30.0 |

28 signals is one below `MIN_SIGNALS_FOR_TIER_A = 30` — Tier C at 4h by one signal, and Tier C at
1d as well (2 signals). Every config here hovers within a few hundredths of PF 1.0 (0.756–1.059);
there is no separation between filtered and unfiltered large enough to read as a real effect rather
than noise on ~20 trades either way.

---

## 3. Does the `application.conf` claim survive?

| Symbol | Claimed | Measured at 4h (ADX@25 vs NONE, live threshold) | Survives? |
|---|---|---|---|
| `XYZ:GOLD` | "PF 1.02 → 2.01, +11.8% return" | PF 0.947 → 1.292 (+36%); best measured PF is 1.677 at ADX@30 (n=19), still short of 2.01. Return: -1.81% → 5.41%; ADX@30's +10.18% return (n=19) comes close to the claimed +11.8 if read as an absolute figure rather than a delta. | **Direction yes, magnitude no.** |
| `XYZ:CL` | "PF 1.68 → 2.43, lowest MaxDD" | PF 0.685 → 0.857 — **both below 1.0**, i.e. both net losers under the shipped stop strategy. MaxDD falls monotonically 15.17% → 6.18% as threshold rises — that half of the claim is directionally real. | **No — the claimed baseline itself (1.68, a winner) doesn't match today's baseline (0.685, a loser).** MaxDD direction survives; PF does not. |
| `XYZ:NVDA` | "PF 1.95 → 3.69" | PF 0.711 → 0.952 — both below 1.0, and non-monotonic across thresholds (ADX@20 < NONE). | **No, on any reading.** |
| `XYZ:SILVER` | (no per-symbol figure; grouped under "ADX filter doubles profit factor") | PF 1.345 → 2.018 (+50%), monotonic across all four thresholds under the shipped stop strategy. | **Partial** — a real, stable effect, short of literally doubling, and reversed under `RECENT_SWING`. |
| `XYZ:COPPER` | (same generic header) | PF 0.308 → 0.995 — more than tripled, but the destination is breakeven, not profit. | **Letter yes, spirit no** — "doubles" undersells the relative move and oversells the result. |
| `XYZ:BRENTOIL` | (same generic header) | PF 0.975 → 1.059 — flat. | **No** — no doubling, no separation from noise. |

The comment block predates the Phase 3 True Range fix (which changes every ATR, hence every
SL/TP/MaxDD figure engine-wide) and the Phase 6 cost model (fees + funding, now included in every
PF above), on top of being computed on 1–3 signals per instrument. All three are sufficient on their
own to explain figures this far from what a 244-signal, cost-modelled, post-fix re-derivation shows;
they do not need to be distinguished from each other for this task's purpose, which is only to check
whether the figures survive — not why they were wrong.

---

## 4. Threshold stability — where the "regime filter" story holds, and where it's a single-point curve-fit

The brief asked specifically: does an override's benefit hold across neighbouring thresholds, or
only at one? Reading the four ADX@{15,20,25,30} rows per symbol under the shipped `ATR_OFFSET`
strategy (§2):

- **`XYZ:GOLD` and `XYZ:SILVER` are threshold-stable.** ADX beats NONE at all four swept
  thresholds for both. SILVER's PF is monotonically increasing in the threshold; GOLD's is positive
  everywhere with a dip at 25 relative to 20 and 30 (1.356 → 1.292 → 1.677), noise-sized, not a sign
  reversal.
- **`XYZ:CL`, `XYZ:COPPER`, and `XYZ:NVDA` show the single-threshold signature.** In every one of
  the three, PF at 15/20/25 stays on the same side of 1.0 the unfiltered baseline was already on
  (CL and COPPER: still losing or breakeven; NVDA: still losing, and non-monotonic through 20), and
  only the most extreme, thinnest threshold in the sweep — ADX@30, 10–13 signals — crosses into
  clear profit. A threshold that only works at the edge of the sweep, on the fewest trades of any
  cell tested, is the curve-fit pattern the task brief named directly: *"a threshold that only works
  at exactly 25 is a curve-fit, not a regime filter"* — here it inverts (only the extreme edge
  works, not the shipped middle value), which is the same failure mode from the other direction.
- **`XYZ:BRENTOIL`** shows no pattern in either direction to call stable or unstable — every
  threshold sits within noise of 1.0.

---

## 5. The `:1d` key versus the 4h evidence — these do not settle each other

Everything in §2–4 is 4h evidence. The live overrides are `:1d` keys. Two independent facts stop a
favourable 4h reading from settling the `:1d` question, and both come from code already in this
repo, not from this task's judgment call:

**1. `capital_eligible` is defined to require `interval == '1d'`, unconditionally.**
`backtest-analyzer/ema_wave/sweep.py::_row()`:

```python
may_gate_capital = (tier == 'A' and listing.costs_modelled)
capital_eligible = bool(may_gate_capital and interval == '1d')
```

with the comment explaining why: *"`may_gate_capital` carries no interval condition and is true for
79 rows at 4h (every Tier A 4h listing), so mirroring it into `capital_eligible` would silently admit
all of them."* By this rule, no 4h result — however strong, however stable — can ever be
`capital_eligible`. Queried directly against `run_id=5`: all five Tier-A 4h rows for these symbols
carry `capital_eligible = f`. A 4h "keep" in §2 is a statement about the regime-filter hypothesis on
that instrument at that timeframe; it is not, and cannot become, evidence the system's own rule
treats as authorizing anything at `:1d`.

**2. At `:1d`, the interval where `capital_eligible` *could* be true, all six are Tier C.**
`devops/scripts/coverage_report.py::assign_tier`: a venue series needs `signals >= 30` for Tier A.
Queried directly: all six show `tier='C'` at 1d, with 1–3 signals each. So even setting the interval
rule aside, none of the six could be `capital_eligible` at 1d today regardless of what any backtest
says, because the tier floor alone excludes them.

The overrides therefore sit in a gap the system's own rules create on purpose: the interval with
enough signals to measure anything (4h) is defined out of capital-gating by design; the interval
where capital-gating could apply (1d) does not have, and on current signal-accumulation rates will
not soon have, enough signals to clear the tier that gating requires (at roughly 2–3 signals per
~9 months of listing history, Tier A's 30-signal floor is several years away for most of these six).
A 4h "keep" verdict in §2 should be read as: *the regime-filter hypothesis for this instrument is
supported by the best evidence available anywhere in the system right now* — not as: *the `:1d`
override is verified*. It is not, cannot be with data that exists today, and this report does not
claim otherwise.

---

## 6. The five dead override keys

`XYZ:NATGAS:1d`, `XYZ:EUR:1d`, `XYZ:GBP:1d`, `XYZ:JPY:1d`, `XYZ:DXY:1d` are also in
`application.conf`'s `ema-wave.overrides` block (`regime-filter.mode = "ADX"`, EUR carries its own
comment: "PF 1.22 → 1.98"). Queried directly:

```sql
SELECT symbol, interval, count(*) FROM backtest_result WHERE run_id=5
  AND symbol IN ('XYZ:NATGAS','XYZ:EUR','XYZ:GBP','XYZ:JPY','XYZ:DXY') GROUP BY symbol, interval;
-- 0 rows
SELECT symbol, interval, count(*) FROM enriched_klines_backtest
  WHERE symbol IN ('XYZ:NATGAS','XYZ:EUR','XYZ:GBP','XYZ:JPY','XYZ:DXY') GROUP BY symbol, interval;
-- 0 rows
```

All five have **zero bars at either interval** — not thin, absent. Checked one level further: none
of the five appear in the `listing` table at all (the six symbols in scope for this task all do,
all `venue='hyperliquid'`, `costs_modelled=true`). These five were never registered as tradeable
instruments in the current universe, not merely missing data — independent corroboration of Phase 4
decision 2 from a different angle (registry absence) than Task 11's Finding B (which found the bar
data absent). **Per the task's scope, they stay in `application.conf`; removing them was never
authorised, and this report does not touch the file.**

---

## 7. Verdicts

| Symbol | Verdict | Deciding figure |
|---|---|---|
| `XYZ:GOLD` | **Keep** (4h-evidenced hypothesis; does not verify the `:1d` key — see §5) | ADX@25 PF 1.292 vs NONE 0.947 (25 vs 43 signals, `ATR_OFFSET`); positive at all four thresholds and 2 of 3 stop strategies |
| `XYZ:SILVER` | **Keep** (same caveat) | ADX@25 PF 2.018 vs NONE 1.345 (27 vs 40 signals, `ATR_OFFSET`); monotonic across all four thresholds, the most stable of the six; reverses under `RECENT_SWING` |
| `XYZ:CL` | **Drop** | ADX@25 PF 0.857 vs NONE 0.685 (25 vs 34 signals) — both net losers; only ADX@30 (n=13) is profitable |
| `XYZ:COPPER` | **Drop** | ADX@25 PF 0.995 vs NONE 0.308 (18 vs 46 signals) — the live threshold lands at breakeven, not an edge |
| `XYZ:NVDA` | **Drop** | ADX@25 PF 0.952 vs NONE 0.711 (22 vs 53 signals) — still a net loser, non-monotonic across thresholds |
| `XYZ:BRENTOIL` | **Insufficient evidence** | 28 signals at 4h (Tier C, one below the 30-signal floor), 2 signals at 1d; no separation from 1.0 at any threshold |

"Keep" and "drop" above are recommendations about the regime-filter hypothesis as measured at 4h —
the only place with enough signals to measure anything for these six. Per §5, none of them verify
the `:1d` override that is actually live, and per the task's scope, **no verdict here has been
applied to `application.conf`** — the file is unmodified (confirmed in §8).

---

## 8. Methodology, reproducibility, and scope confirmation

**Query approach.** All queries were read-only, run via `docker exec timescaledb psql -U trading -d
trading_data -c "..."` (container-local auth; the DSN/password in the task environment was never
read or used). No `UPDATE`/`INSERT`/`DELETE` was issued against `backtest_result`,
`instrument_best_config`, or any other table. No engine, `run_sweep.py`, `run_selection.py`,
`replay_sweep.py`, or `publish_best_config.py` was run. No Docker container was stopped.

**Scripts and raw output**, for reproducing every figure in this report:
- `<scratch>/task15_query_4h_full.sql`
  — the §2 query (4h, `full` window, `ATR_OFFSET`+`RECENT_SWING`+`RIBBON_OFFSET`, ADX all
  thresholds + NONE)
- `task15_result_4h_full.txt` — its raw output (90 rows)
- `task15_result_4h_train_test.txt` — the train/test split check (§1's "train is empty" finding)
- `task15_result_1d_contamination_check.txt` — the 1d contamination re-verification and signal
  counts underlying §1's table and §5's tier claim (independent of, and consistent with, Task 11's
  original Finding B)

Ad hoc single-line queries for §5 (`capital_eligible` at 4h), §6 (the five dead keys, both tables
and the `listing` registry check) were run directly and are reproduced verbatim in §5–6 above; they
are not separately scripted since each is a single `SELECT`.

**Scope confirmation.** `application.conf` was read (to quote the exact override comments) but not
modified. No table was modified. No sweep, selection, replay, or publish script was run. No Docker
container was stopped. This task produces evidence; a config change remains a separate, authorised
act.

## 9. Limitations

- Every figure here is per-instrument, standalone ($100K notional per instrument, no portfolio
  concurrency limits) — consistent with how these six have always been evaluated (they are Tier C
  or newly-Tier-A additions, never part of the Task 13 portfolio ladder's 33-series capital-eligible
  set), but it means these PFs are not directly comparable to Task 13's portfolio-level figures.
- No train/test split exists for these six (§1) — every figure is a single, unpartitioned read.
  There is no way, with today's data, to check whether even the stable-looking GOLD/SILVER pattern
  would hold up out of sample the way Task 13 checked the portfolio ladder; "threshold-stable"
  (§4) is the only stability check this data supports.
- Three stop strategies were checked per symbol at ADX@25 only, not across all four thresholds ×
  three strategies (12 cells × 6 symbols); the full 90-row cross is in
  `task15_result_4h_full.txt` for anyone who wants the complete grid.
