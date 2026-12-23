# The granularity ladder, out of sample, at the portfolio level

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-09-10 · Phase 7, Task 13 · Plan: [`2026-09-09-phase7-implementation-plan.md`](../plans/2026-09-09-phase7-implementation-plan.md)
Consumes: `instrument_best_config` (Task 12/12b, `run_uid='phase7-20260910-d'`, `run_id=5`) · `portfolio.run_portfolio` (Task 10)
Driver: `devops/scripts/granularity_ladder.py` (kept, with tests) · Reproduction command and full output: see §7

**No granularity level clears the gate, including the level running in production today.** Every
number up to this task has been a per-instrument mean or a pooled-across-series ratio — a
convenient fiction, since the system trades one shared account, not 33 independent $100,000
accounts. This task runs the actual portfolio: 33 capital-eligible series, one shared equity curve,
`Caps(max_concurrent_positions=10, max_positions_per_cluster=2)`, 44 admission orderings per level
(40 random seeds + 4 deterministic), sliced into train/test at `backtest_run.split_date` =
2025-03-28. At the portfolio level, **L5 (27 per-instrument configs) is statistically indistinguishable
from L0 (today's shipped config, zero configs)**, L4 sits slightly below both, and **L1/L2/L3 — the
single global override — is a clear, decisive regression**: a typical admission draw loses money
out of sample. The sweep found nothing the shipped config does not already have.

---

## 1. The six-level table

| Level | Configs published | Train series count | Test PF p25 | median | p75 | min–max | Clears ≥1.5 (of 40) | Train PF (median) | Train→test gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L0 | 1 | 27 | 1.066 | 1.084 | 1.147 | 1.013–1.675 | 5/40 | 1.384 | 0.300 |
| L1 | 1 | 9 | 0.693 | 0.719 | 0.787 | 0.535–0.889 | 0/40 | 1.220 | 0.501 |
| L2 | 1 | 9 (= L1, identical scope) | 0.693 | 0.719 | 0.787 | 0.535–0.889 | 0/40 | 1.220 | 0.501 |
| L3 | 1 | 9 (= L1, identical scope) | 0.693 | 0.719 | 0.787 | 0.535–0.889 | 0/40 | 1.220 | 0.501 |
| L4 | 10 | 17 (sum across 10 scopes) | 0.951 | 1.017 | 1.132 | 0.850–1.401 | 0/40 | 1.954 | 0.937 |
| L5 | 27 | 27 (sum; always 1/scope by construction) | **1.034** | **1.089** | 1.235 | 0.807–1.561 | 1/40 | 2.247 | 1.159 |

**The gate (p25 ≥ 1.5) is not cleared at any level — not even L0.** Test-PF percentiles are the
40-random-seed distribution only (`admission_order='random'`, seeds 1–40); the four deterministic
orderings are reported separately in §2, since they are single draws, not part of the distribution
being percentiled. "Train→test gap" is `median(train PF, same 40 seeds) − median(test PF, same 40
seeds)` — both computed on the exact same portfolio runs, never taken from `instrument_best_config`'s
own stored (single-name, pooled) figures. `IQR` (p75−p25) grows with granularity — 0.081 (L0), 0.094
(L1-3), 0.181 (L4), 0.201 (L5) — finer levels are not just no better on the median seed, they are
**more sensitive** to which admission order happens to run, which is a cost of the added complexity,
not a benefit.

**L2 and L3 are byte-identical to L1** because every one of the 33 capital-eligible series is
`family='crypto'` at `interval='1d'` — there is no other family or interval anywhere in the eligible
population (verified directly: `SELECT DISTINCT tier, data_source, interval FROM backtest_result
WHERE run_id=5 AND capital_eligible` returns exactly one row, `A|venue|1d`). L2's one scope (`'1d'`)
and L3's one scope (`'crypto'`) therefore pool the identical set of guard-surviving cells as L1's one
scope (`'*'`), and `select_best` lands on the identical winner all three times: `RECENT_SWING` stop /
`ADX@25.0` filter / `R,V` entry toggles (2 of 4 triggers, a strict regime filter).

## 2. Where the deterministic orderings land

| Level | alphabetical | adx | trailing-pf | stop-distance |
|---|---|---|---|---|
| L0 | 1.038 (13th pct, below p25) | 1.061 (23rd pct, below p25) | 1.014 (3rd pct, near the min) | 1.186 (83rd pct, above p75) |
| L1=L2=L3 | 0.694 (28th pct) | 0.544 (3rd pct, near the min) | 0.676 (23rd pct, below p25) | 0.642 (13th pct, below p25) |
| L4 | 1.078 (65th pct) | 1.047 (58th pct) | 1.126 (73rd pct) | 1.205 (93rd pct, near the max) |
| L5 | 1.086 (48th pct, at the median) | 1.308 (88th pct) | 1.143 (60th pct) | 1.427 (93rd pct, near the max, still short of 1.5) |

Percentile = the fraction of the 40 random draws at or below that value. **No deterministic ordering
is a stable stand-in for the distribution — each swings from near-bottom to near-top depending on
level alone, nothing else changed.** `alphabetical` — the long-standing default, and the ordering
every previously-published portfolio number in this repo used — sits at the 13th percentile for L0
but the 65th for L4. `stop-distance` is the strongest deterministic ordering at L0, L4 and L5 (83rd,
93rd and 93rd percentile respectively) but one of the *weakest* at L1/L2/L3 (13th percentile — only
`adx`'s 3rd is lower there). `adx` itself mirrors that swing in the other direction: worst at L0/L1
(23rd/3rd) but second-best at L5 (88th). None of the four is a reliable proxy for where a level's
real distribution sits, and none of them, at any level, clears 1.5.

L0's own 40-seed distribution is visibly **bimodal**: 35 of 40 seeds cluster between 1.01 and 1.20,
then jump to a fat right tail of 5 seeds between 1.54 and 1.68 (the same 5 that clear the gate). L4
and L5's distributions are smooth by comparison — no comparable gap anywhere in either sorted list.
This is the in-data version of the exact warning Phase 6 §4c raised in the abstract: a small,
information-free subset of admission orderings can land in a qualitatively different outcome from
the rest, which is why this task gates on p25 of the distribution and not on `alphabetical`'s single
draw (which, for L0, happens to be an unlucky one — 13th percentile — that would have *understated*
L0 had it been taken as the number).

## 3. Coverage: who used their own level, who fell back

| Level | Own-scope symbols | Fell back | To |
|---|---|---|---|
| L0 | 33/33 | — | — |
| L1 | 33/33 | — | — |
| L2 | 33/33 | — | — |
| L3 | 33/33 | — | — |
| L4 | 30/33 | JUPUSDT, PYTHUSDT, WLDUSDT | L3, scope `crypto` (each is the lone member of a standalone cluster with no published L4 row, but `family='crypto'` does have a published L3 row) |
| L5 | 27/33 | JUPUSDT, PYTHUSDT, WLDUSDT | L3, scope `crypto` (no L4 row either — see above) |
| | | SUIUSDT, TAOUSDT, TIAUSDT | L4 `crypto-complex` (individually too thin for their own L5 row, but their cluster has a published L4 row) |

`train_series_count` in §1 is a **selection-time evidence count** — how many series individually
cleared `min_trades=20` under the exact winning config at that scope — not a "how many symbols use
this level" count, and the two diverge sharply at L4: `crypto-complex` covers **20** of the 33
eligible symbols in this portfolio run (every crypto-complex member, all using the same winning
config), but only 7 of those 20 individually contributed a guard-surviving cell to the specific
combination that won during selection. The other 9 published L4 scopes are single- or double-member
"standalone" clusters (`standalone:AAVE`, `standalone:ARB` — which holds both the Binance `ARBUSDT`
and the Hyperliquid `ARB` listings of the same underlying — `standalone:ATOM`, `standalone:INJ`,
`standalone:LDO`, `standalone:NEAR`, `standalone:PENDLE`, `standalone:UNI`, `standalone:ZEC`).

**A methodological choice, not the engine's own chain.** The `L5 → L4 → L3 → L2 → L1` cascade above
is this script's own generalisation, built for this task's six-level research design — it is not what
the production engine actually does. `AppConfig.emaWaveConfigFor` resolves
`overrides["SYMBOL:interval"] ?: overrides[interval] ?: global`: three rungs (symbol-specific,
interval-specific, global), with no concept of a family or cluster override at all. Mapped onto this
task's levels, the engine-literal equivalent of "give every symbol the richest override available" is
`L5 → L2 → L1`, skipping L4 and L3 entirely — they aren't things the engine's own config format can
express. This matters for exactly the three symbols with no bespoke L5 row that DO have a published L4
row: SUIUSDT, TAOUSDT, TIAUSDT (above). Under the six-rung cascade they draw `crypto-complex`'s L4
config when "L5" is tested; under the engine-literal three-rung chain they would draw L2's config
instead — byte-identical to L1 (§1) — a materially different config for these three symbols
specifically. (JUPUSDT/PYTHUSDT/WLDUSDT are unaffected either way: they resolve at L3, whose content
is already byte-identical to L1/L2, so which of the two chains is used makes no difference for them.)

This was measured rather than just asserted not to matter: re-running L5 with SUIUSDT/TAOUSDT/TIAUSDT
forced onto the engine-literal L2 config instead of `crypto-complex`'s L4 config gives test PF **p25 =
1.0224, median = 1.1054** — versus the shipped six-rung L5's **1.0340 / 1.0886** (§1). Both are inside
seed-to-seed noise of each other, and both land in the same place relative to the gate: **1/40 seeds
clear 1.5 either way.** The six-rung generalisation is a reasonable research choice — it asks a
broader question than the engine can currently answer (would clustering symbols by shared
characteristics help, even where the engine has no such override today) — but it is a choice, not a
restatement of engine behaviour, and this report's conclusion (nothing clears the gate; L5 does not
meaningfully beat L0) is unchanged under the stricter, engine-literal alternative.

## 4. L1's train PF is a concentration artefact — read it with this attached

**Whenever L1's figures appear above (and L2/L3, which are identical to it), the following applies.**
`instrument_best_config`'s own stored `train_profit_factor` for L1 is 5.887 — a single-name,
per-series-pooled figure computed independently of this task's portfolio simulation. That figure is
**78% one instrument**: DOGEUSDT contributed 77.8% of pooled gross profit from 21 trades (+501.8%),
cleared the 20-trade guard by exactly one trade, and inverted out of sample (PF 0.068, −27.9%, 60%
of the pooled test loss). At `min_trades=22` the L1 winner changes entirely and 5.887 does not exist.
This is not a portfolio-level number and is not reported as one anywhere in this document.

This task's own, independently-computed portfolio-level figures for L1 (train PF **1.220**, test PF
**0.719**, both medians over 40 seeds) are a different, lower number than 5.887 — for a reason worth
stating plainly: **the portfolio's shared caps dilute the DOGEUSDT concentration, they do not rescue
it.** DOGEUSDT sits in `crypto-complex` (20 members) and can hold at most 1 of that cluster's 2
concurrent slots, competing against 19 other series for it — a completely different exposure than
the single-name reading, which gives DOGEUSDT an uncontested, dedicated $100,000. Diluting a
concentrated winner should, if anything, help a train-window figure built on that concentration
survive into the test window. It does not: **L1's portfolio test PF is 0.719 at the median — a
book that loses money on the typical admission draw** — confirming, through an entirely different
mechanism (shared caps and competition for admission, not single-instrument concentration), the same
verdict the per-instrument reading already reached: **do not ship L1.** Two independent
methodologies, two different failure mechanisms, one conclusion.

## 5. Comparing to the pre-portfolio reading

The task's own prior context reported, from `instrument_best_config`: L0 1.404, L1/L2/L3 0.289 — both
**pooled as a ratio of summed gross profit to summed gross loss** over that level's guard-surviving
series (the same rule this report's own module docstring uses) — and L4 1.387, L5 1.385 — both **the
mean of that level's own per-scope pooled ratios** (10 scopes for L4, 27 for L5), a different statistic
despite sharing a column with L0/L1's figures in the same prior table. Calling all four "per-instrument
means of ratios" is wrong for L0 and L1/L2/L3: neither is a mean of anything: both are a single pooled
ratio, computed once over every guard-surviving series in the scope, never averaged. **This task's
portfolio numbers agree in shape with either reading — flat-to-declining, L1/L2/L3 clearly the worst —
but disagree in magnitude, and a same-statistic comparison of L0 against L5 reverses direction
depending on which of the two is used:**

- The pre-portfolio figures put L0 narrowly ahead of L4 and L5 (1.404 vs. 1.387/1.385 — a ~1% gap) —
  but L0's figure there is pooled and L4/L5's are means, so that comparison mixes two different
  statistics rather than reading one consistently. Worked over the identical 27 L5 symbols
  (`ema-wave-backtest-findings.md` §11): pooled test PF is **1.4044** for L0 against **0.9751** for L5
  — L5 worse by 0.43 PF — while mean-of-ratios is **1.3697** for L0 against **1.3854** for L5 — L5
  fractionally ahead. **Which level "leads" depends on which statistic is read — pooling and
  mean-of-ratios can rank configurations differently (the outcome handoff's Decision 3) — landing on
  this report's own headline comparison.** The portfolio reading puts **L5 in a statistical dead heat
  with L0** (1.089 vs. 1.084 median — a 0.5% gap, well inside both levels' own seed-to-seed noise) and
  **demotes L4 below both** (1.017), not narrowly behind them — a third reading, and the one this
  report gates on.
- The pre-portfolio L1 figure (0.289) is roughly 2.5× worse than the portfolio's L1 figure (0.719) —
  see §4 for why (dilution, not rescue). This comparison does not have the mixing problem above (both
  are single pooled/portfolio figures for the same level, not a pooled-vs-mean mismatch) — both numbers
  fail decisively, and neither reading disagrees on the verdict for L1.

The most likely explanation for L4's larger-than-pre-portfolio shortfall is the same caps mechanism as
§4: `crypto-complex` alone covers 20 of the 33 eligible series under one shared filter/toggle choice,
and `max_positions_per_cluster=2` throttles a 20-member cluster far harder, proportionally, than it
throttles nine single- or double-member "standalone" clusters or the fully-diversified pool L0/L5
draw from. The pre-portfolio per-scope mean cannot see this at all — it gives every series its own
uncontested account — which is exactly the portfolio effect this task exists to surface. **Per the
task's own instruction, nothing here was tuned toward or away from any reading; all three are reported
as measured.**

## 6. The shape, plainly

**Flat or below L0.** L5, the most expensive level to compute, publish, and maintain (27 distinct
per-instrument overrides, each requiring its own ongoing verification), does not beat the free
baseline by any margin that survives the seed-to-seed noise — and it is *more* sensitive to
admission order while doing so (wider IQR, §1). L4 costs less than L5 (10 scopes) but underperforms
L0 outright. L1/L2/L3 — the cheapest possible upgrade over "ship nothing new," a single global
override — is the worst-performing level in the whole ladder, on both the naive and the portfolio
reading, for two independently-confirmed reasons. **The sweep found nothing the shipped config does
not already have,** and the one thing narrower than "nothing" that it did find (L1) is actively worse.
This is stated as the report's bottom line, not buried under the per-level tables above.

---

## 7. Methodology and reproducibility

**Universe:** 33 `capital_eligible` series (Tier A venue, `interval='1d'` — `SELECT DISTINCT symbol,
interval FROM backtest_result WHERE run_id=5 AND capital_eligible`), the same 33 across every level.
Four underlyings (ARB, BTC, ETH, SOL) are dual-listed — a Binance `*USDT` series and a bare
Hyperliquid series each count separately, matching how `registry.lookup` and `backtest_result` both
already treat them.

**Per-symbol config resolution.** A configuration is `(variant, stop_strategy, filter_mode,
filter_threshold, entry_toggles)`, never just a variant. For level `L0`, every symbol uses the single
published `('L0', '*')` row (cross-checked equal to `selection.SHIPPED_CONFIG` at runtime — see
`granularity_ladder.py`'s `main()`). For `L1`–`L5`, each symbol's scope key is computed the same way
`selection._scope_key` does (`'*'` / `interval` / `family` / `cluster_id` / `'{symbol}:{interval}'`),
and if the target level has no published row for that scope, the search continues through
progressively coarser levels — `L5 → L4 → L3 → L2 → L1` — stopping at the first one that has a row
for that symbol's scope at that coarser level. `L1` is guaranteed present (exactly one global scope,
always published), so the cascade always terminates. This mirrors the engine's own
`AppConfig.emaWaveConfigFor` resolution (`overrides["SYMBOL:interval"] ?: overrides[interval] ?:
global`), generalised from two rungs to six. See `resolve_symbol_config` in
`devops/scripts/granularity_ladder.py`.

**Assembling `SeriesInput`s — the hard part.** `filter_mode`/`filter_threshold`/`entry_toggles`
select which of the 90 engine-replay export directories (`/tmp/p7-exports/<config_key>/signals.csv`)
a series' signals are read from, via `replay_sweep.config_key` (imported, never reimplemented — a
41-row cross-check confirmed every published config resolves to a directory that actually exists on
disk before any portfolio run started). `stop_strategy` selects which column inside that file is read
as the stop price (`ATR_OFFSET→sl_atr_price`, `RECENT_SWING→sl_swing_price`,
`RIBBON_OFFSET→sl_ribbon_price`). Only `variant` (always `V1-SL` in this run) feeds
`run_portfolio`'s `variant_by_symbol`. Candles are guarded once per symbol (G3 repair → G1 positivity
→ G2 segment, longest kept — `analyze._load_and_guard_candles` / `dataguards.segment_series` /
`dataguards.longest_segment`, reused unchanged) and cached across levels, since guarding does not
depend on which configuration is under test.

**The verification.** `verify_provenance` does two things for every symbol at every level, before any
`run_portfolio` call for that level executes. First, bookkeeping: it re-derives, independently, the
expected `(resolved_level, resolved_scope_key, config_key, stop_column)` straight from
`instrument_best_config` and checks the recorded provenance against it. Second — the part that
actually inspects the load, not just the paperwork around it — it fingerprints each symbol's *actual*
`SeriesInput.signals` (a hash over its `(time, sl_price)` pairs) and compares that against a **second,
independent parse** of the export file and stop column the resolved config implies, reading straight
off disk again rather than reusing `get_signals`/its cache (the same function and cache that built the
`SeriesInput` in the first place). Only the second half is capable of catching a `get_signals` bug that
returns the wrong rows while leaving the recorded `config_key`/`stop_column` untouched — an earlier
version of this check did the bookkeeping half only, which cannot: re-deriving `config_key`/
`stop_column` from the same inputs the record was built from and comparing them to that record is
asserting X == X, not an independent check on what was loaded. It ran, and passed, for all six levels
of the real run — see §8 for a sabotage probe that reproduces the exact "every series loaded from one
export" hazard this check exists for and confirms it is now caught, plus the additional hand
cross-checks performed outside the script entirely.

**Simulation.** `run_portfolio(series_inputs, VARIANTS['V1-SL'], caps=Caps(), admission_order=...,
admission_seed=..., variant_by_symbol=...)` — `Caps()` defaults
(`max_concurrent_positions=10, max_positions_per_cluster=2`), one call per ordering: the four
deterministic orderings (`alphabetical`, `adx`, `trailing-pf`, `stop-distance`, each run once — the
seed parameter is inert for these) plus `admission_order='random'` at seeds **1 through 40 inclusive**.
Every run walks the full multi-year history (each series' own longest guarded segment, not truncated
to the test window); `windows.window_stats(trades, split_date, label, costs_modelled=True)` then
slices the resulting trade list into train/test **by entry time** (`windows.split_trades`'s own
convention: `t['time'] >= split_date` goes to test), using `backtest_run.split_date` = 2025-03-28,
read live from the database rather than hardcoded, and confirmed to match the value passed at
`run_selection.py` time.

**Script and tests.** `devops/scripts/granularity_ladder.py` is kept (not throwaway) — it is the
reproducible source of every number in this report. Its pure logic (the fallback cascade,
`config_key`/stop-column derivation, the percentile function, the signal fingerprint, the
percentile-population split `summarize_level` performs, and `verify_provenance` itself, including two
tests that monkeypatch `get_signals` to return one export's rows for a symbol it does not belong to —
the reachable shape of "every series loaded from one export", not a hand-edited provenance dict — and
assert the check catches it) is covered by `devops/scripts/tests/test_granularity_ladder.py`, 31
tests, no database or filesystem access. `EXPORTS_DIR` defaults to `/tmp/p7-exports` but is
overridable with `--exports-dir`. Reproduce with:

```bash
cd ~/TradingSystem
export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
export REGISTRY_ADMIN_DSN="$REGISTRY_DSN"
python3 devops/scripts/granularity_ladder.py --levels L0 L1 L2 L3 L4 L5 --seeds 40 \
  --out docs/.superpowers/sdd/2026-09-09-phase7-implementation-plan/task-13-full-ladder.json
```

Full run: ~16 seconds, 264 `run_portfolio` calls (6 levels × 44 orderings). The full per-(level,
ordering) trade counts, PFs, rejection counts and the complete 33×6 provenance table (which export
and stop column every symbol drew from at every level) are in the `--out` JSON. A copy of this run's
output (`task-13-full-ladder.json`, regenerated alongside this fix and confirmed to reproduce every
figure in this report to the same precision) and the raw `instrument_best_config`/registry dumps used
for the hand cross-checks below live in the working notes directory,
`docs/.superpowers/sdd/2026-09-09-phase7-implementation-plan/` (untracked locally — see
`task-13-report.md` there for the full trail); `/tmp` is not that place — it does not survive a reboot
and should not be treated as a durable destination for either the JSON or the exports it reads.

## 8. Self-review

**Could any series have drawn signals from the wrong export?** Checked four independent ways. Of these,
(1) is the only one that inspects what a `SeriesInput` actually ended up holding at runtime; (2)–(4)
confirm **resolution** — that a config maps to a real export, and that the fallback logic sends the
right symbols to the right scope — which is necessary but is a different question from **loading**,
i.e. whether the bytes that ended up in `SeriesInput.signals` actually came from the export the
resolved config names.

(1) `verify_provenance`'s independent-read half fingerprints each symbol's actual `SeriesInput.signals`
and compares it against a fresh, second parse of the export file and stop column the resolved config
implies — a parse that does not call `get_signals` or share its cache, so it cannot be fooled by a bug
in that function. Ran clean on all 6 real levels. This is a fix made *during* this task's own review
cycle: an earlier version of this check only re-derived `config_key`/`stop_column` from
`instrument_best_config` and compared them to the provenance dict the same build step had written —
bookkeeping, not loading, and blind to a `get_signals` bug that returns the wrong rows while leaving
that bookkeeping untouched. That failure mode was proven reachable by monkeypatching `get_signals` to
return the `NONE-x__EMR`/`sl_atr_price` export for every series regardless of symbol — the "every
series loaded from one export" hazard this whole check exists for — and confirming the *old* check
passed silently on it (the sabotaged L5 would have reported plausible-looking numbers, p25≈1.066/
median≈1.084, and been wrong) while the *fixed* check now raises immediately, on the first symbol,
naming the exact export/column mismatch. See `task-13-report.md` in the working notes for the full
before/after probe output.

(2) All 41 published `(filter_mode, filter_threshold, entry_toggles)` combinations were cross-checked
against the real `/tmp/p7-exports/` directory listing before any portfolio run — zero missing. This
confirms every resolved config names a directory that exists; it says nothing about which bytes a
given run actually read from it. (3) The L4/L5 fallback symbol sets (§3) were hand-predicted from the
live registry's `family`/`cluster_id` columns *before* running the script, and the script's own runtime
log reproduced the identical sets exactly — confirms the cascade resolves the right symbols to the
right scope, not what those symbols' `SeriesInput`s were built from. (4) Two symbols were hand-verified
end to end, outside the script: **BTCUSDT** at L5 (own row: `RIBBON_OFFSET`/`ADX@25`/`E` → export
`ADX-25p0__E`) — `awk`-counting that export's raw `BTCUSDT,1d` rows gives 33, split 28-before/5-on-
or-after 2025-03-28 by hand, exactly matching `instrument_best_config`'s stored
`train_signals=28`/`test_signals=5`; **SUIUSDT** at L5 (fallback to L4's `crypto-complex`:
`RECENT_SWING`/`ADX@25`/`M,R,V` → export `ADX-25p0__MRV`) — 9 raw signal rows, correctly below
`min_trades=20`, which is exactly why SUIUSDT has no bespoke L5 row in the first place. This is the
closest of the three to touching loaded content, but it is two hand-picked symbols checked once, not
the systematic, all-33×6 check (1) now is.

**Is the test window filtered by entry time consistently with `windows.split_trades`?** Yes —
verified by reading `portfolio.py` source: a `_PortfolioPosition`'s `to_trade_dict` sets
`'time': self.sig_time`, and `sig_time` is set to the admission timestamp `t` at the moment a
position opens (`run_portfolio`'s step 2). `windows.split_trades` compares that same `'time'` field
against `split_date`. No separate exit-time-based slicing was used anywhere in this task.

**Are the 40 seeds genuinely reseeded per bar?** Yes — verified by reading `admission.py`'s `_random`
directly: `per_bar_seed = f'{ctx.seed}:{canonical[0].sig["time"]!r}'` is recomputed and
`random.Random(per_bar_seed).shuffle(...)` is called fresh on every admission round, keyed on that
round's own bar timestamp, not once per run. (This is the admission-findings-r1.md HIGH-1 fix Phase 6
required after finding a seed-only RNG collapses to a fixed permutation at n=2 contests.) Confirmatory
evidence in this run's own data: L0's 40 seeds span 1.013–1.675 and are visibly bimodal (§2) — a
single fixed permutation reused every bar could not produce that spread.

**Test suites.** `devops/scripts` (with `REGISTRY_ADMIN_DSN` exported): 318 passed (287 baseline + 31
in `test_granularity_ladder.py`, up from an initial 23 after the provenance-check fix reviewed below
added coverage of its own). `backtest-analyzer`: 351 passed (347 + 4 — the 4 previously
reported as skipped require `REGISTRY_DSN`, which was exported for this task per its own
instructions; not a change to that suite). Neither `backtest_result` nor `instrument_best_config` was
written to — the read path used `registry_db.connect()` with `conn.set_session(readonly=True)` set
immediately after connecting, so any accidental write anywhere in this task's code would have raised
rather than silently committed.

## Concerns

- **`train_series_count` is not directly comparable across L0–L3 vs. L4–L5** — it is a single
  selection-time evidence figure for the former (one scope each) and a sum across many scopes'
  independent evidence counts for the latter (§3 explains why, and gives the real per-scope
  breakdown). Read it as "how much selection-time evidence backed the winner(s)," not as a
  coverage count — coverage is the separate own-scope/fell-back table in §3.
- **The gate as specified (p25 ≥ 1.5) is not cleared by any level, including L0.** This report does
  not have a level to recommend "shipping" on this evidence; its finding is comparative (nothing beats
  L0, L1 is worse) and about the shape of the ladder, not a green light for any specific granularity.
- **`overrides_verified` in `instrument_best_config`** reflects the *selection-time*, single-name gate
  (`test_profit_factor >= 1.5` on that scope's own pooled figure) and was not recomputed here — this
  report's portfolio-level test PFs are a different quantity by construction (shared equity, caps,
  40-seed distribution) and should not be read as a correction to that column, only as an independent
  measurement answering a different question.
