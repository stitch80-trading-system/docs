# Phase 6 outcome, and handoff to the next session

Date: 2026-09-07
Parent plan: `docs/plans/2026-09-02-universe-scale-up-plan.md`
Previous handoff: `docs/plans/2026-09-06-phase5-outcome-handoff.md` — its §6 environment notes and
§7 gotchas still apply.

---

## 1. Where the project stands

| Phase | State |
|---|---|
| 0–3, 5 | done |
| 4 — instrument registry | **not started — next, and unblocked** |
| **6 — backtest correctness rebuild** | **done 2026-09-07** |
| 7 — full-universe backtest | blocked on 4 |
| 8 — admin + backtest UI | blocked on 4 |

Phase 7 is no longer blocked on 6.

## 2. What Phase 6 delivered

`backtest-analyzer/develop` — fifteen commits. **The test suite went from zero to 213.**

New modules, each reviewed and each the single implementation of its concern:

| module | owns |
|---|---|
| `ema_wave/execution.py` | the intrabar ordering rule — the *only* implementation |
| `ema_wave/costs.py` | fees and funding |
| `ema_wave/registry.py` | the Phase 4 `listing`/`instrument` contract, over the seed CSV for now |
| `ema_wave/dataguards.py` | G1 non-positive prices, G2 series gaps, G3 OHLC repair |
| `ema_wave/portfolio.py` | shared-equity portfolio simulation with caps |
| `ema_wave/report_json.py` | the consolidated machine-readable report |

Binding spec: **`backtest-analyzer/ema_wave/EXECUTION_MODEL.md`**. Read it before changing any of
the above; where code and that document disagree, the code is wrong.

Three reports, all committed:
- `docs/reports/2026-09-06-phase6-regression.md` — task 6.8, the numbers and their seven causes
- `docs/reports/2026-09-06-phase6-adr0001-reconciliation.md` — task 6.7, the engine divergences
- (`analyze_multi.py` and `portfolio.py` emit JSON via `--json-out` for machine consumers)

## 3. The result that matters

**At 4h the strategy's gross edge is smaller than its transaction costs.** BTCUSDT V1-SL is
**+2.9% gross and −17.7% net** — 448 round trips at 10 bps on a compounding notional cost $19,769
against a $100,000 deposit. No variant is profitable at 4h, on any instrument tested.

At 1d the same strategy on the same instrument is **+19.0% net**, PF 1.40, on 73 trades and $1,449
of fees. Aggregated across ten Tier A names, the 1d portfolio returns **+388.5%, PF 1.53, MaxDD
22.7%**; the 4h portfolio returns **−76.1%, PF 0.95, MaxDD 94.0%**.

The interval is what the cost model discriminates between. This was invisible before Phase 6
because no cost model existed.

**Every previously published backtest number is superseded**, for seven distinct reasons listed in
the regression report. The largest is not a code change: the published numbers were computed on
Binance **spot**, and the instrument that would actually trade is the **USDT-M perpetual**, which
did not exist before 2019-09-08.

## 4. Decisions — settled 2026-09-07

1. **The gate applies at portfolio level.** After-cost PF ≥ 1.5, measured on the portfolio rather
   than per instrument. V1-SL at 1d on BTCUSDT scores 1.40 alone; the ten-name 1d portfolio scores
   **1.53 and passes**. Per-instrument PF still ranks candidates for admission — it just no longer
   gates on its own.

2. **4h is dropped — provisionally, and for a narrower reason than first recorded.**

   The original wording here said "nothing at 4h approaches the gate on any variant or any
   instrument, and the costless re-run shows PF 1.01 — there is no edge for a regime filter to
   rescue." **Both halves were wrong**, and the correction matters:

   - The claim generalised from BTCUSDT, which is one of the *worst* names at 4h. Across 11
     instruments, V1-SL is profitable at 4h on 4 of 11 (BCHUSDT +65.5%, LINKUSDT +39.1%,
     BNBUSDT +43.0%), and best-of-six-variants is profitable on 9 of 11. There **is** an edge at
     4h. What there isn't, on any of the 11, is a profit factor reaching 1.5 — they cluster at
     1.0–1.35. At 1d, 4 of 11 clear it.
   - "No edge for a filter to rescue" does not follow from an aggregate PF of 1.01. A filter
     selects a subset rather than scaling the whole; PF 1.01 overall is consistent with PF 1.6 on
     high-ADX bars and 0.7 on low-ADX ones. And because fees dominate at 4h ($19,769 on 448
     BTCUSDT trades), halving trade count roughly halves the drag. **A regime filter is a larger
     lever at 4h than at 1d.**

   So the operative reason to drop 4h is that its edge is too thin to clear the gate *unfiltered*,
   while 1d's is not. **Revisit if the regime-filter sweep changes the picture** — that sweep is
   the one experiment that could legitimately reopen 4h.

### What decision 2 costs, and it is not small

**The capital-gating universe shrinks from 79 series to 33, all crypto.**

| | Tier A venue series | families |
|---|---|---|
| 4h | 79 | crypto 52, equity 16, commodity 7, index 4 |
| **1d** | **33** | **crypto 33** |

46 symbols are Tier A at 4h and not at 1d — including **every** equity (16), commodity (7) and
index (4) listing in the universe. At 1d those carry 140–529 bars and median signal counts of 3–5,
so they are Tier C: signal-only, may not gate capital. Their daily evidence exists only as Tier B
Yahoo proxy data, which may never gate capital at any signal count.

So Phase 7 answers "does EMA Wave work?" **for crypto perpetuals only.** The TradFi half of the
universe is not rejected — it is unmeasurable at 1d today. Those listings dated 2025-11 → 2026-04
and auto-promote to Tier A as bars accumulate, at roughly 30 signals, so **re-run
`coverage_report.py` before each Phase 7 session** rather than trusting this table.

If the TradFi families matter sooner, the options are to re-open 4h for those ~27 listings
specifically, or to accept Tier B proxy evidence for family-level triage only. Both are later
decisions; neither is needed for Phase 7 to start.

3. **V3-BE1R is not implementable.** The July decision named it as the go-live policy. The engine
   has no breakeven logic. Either implement breakeven in the engine or choose V1-SL, which is the
   only engine-expressible variant. Phase 7 must rank on V1-SL regardless.

4. **The per-instrument stop-loss config question is still open** — carried from the Phase 2
   handoff. Zero per-symbol SL overrides exist; `stop-loss` and `trailing-sl` are global. Phase 4
   must be able to hold it.

## 5. Engine defects this phase filed — none are Phase 6's to fix

From `docs/reports/2026-09-06-phase6-adr0001-reconciliation.md`, in priority order:

1. **F12, still present** (`IndicatorProcessor.updateEmaWavePosition:430-438`). A BUY/SELL signal
   unconditionally overwrites the active position, entry price and both stop fields, then returns
   before the stop block. So a reversal flips the position with **no exit emitted**, a
   same-direction signal silently re-bases an open position, and **the stop is never checked on a
   signal bar**. That third consequence is the same defect Phase 6 fixed in the simulator as task
   6.2. **Fix this before enabling trailing SL** — that is when the lost stop events start costing
   money.
2. **The gap fill** (`IndicatorProcessor.kt:484`) sets the exit to the stop price unconditionally.
   Latent while `trailing-sl = NONE`; live the moment it is switched on.
3. **`ema-crossover-exit` and `ribbon-close-exit` are dead config.** Read into `AppConfig.kt:361,363`
   and referenced nowhere in `src/main/`. `updateExitTracking` writes a counter no code reads.
   Either implement them or delete the keys — ADR 0001 blamed the simulator for not modelling
   exits the engine does not implement either.
4. **No breakeven logic**, which is what makes V3-BE1R unimplementable.

## 6. Environment

Unchanged from the Phase 5 handoff §6. Additions:

**Running the analyzers.** From `backtest-analyzer/ema_wave`:
```
python3 analyze.py [--symbol S] [--data-source venue|proxy] [--segment longest|all] [--json-out P]
python3 analyze_multi.py --allow-nonpositive
python3 portfolio.py --symbols A,B,C --interval 4h|1d [--max-concurrent-positions N] [--json-out P]
```
`analyze.py` reads the legacy generic `{signals,candles}_{interval}.csv` for BTCUSDT and
`{signals,candles}_{symbol}_{interval}.csv` for every other symbol. Input CSVs are git-ignored.

**`--allow-nonpositive` is required for any run including `CL`** — its April 2020 WTI settlement
has two non-positive bars, and G1 refuses by default. That refusal is correct: percentage
arithmetic is undefined across a sign change.

**Registry.** `registry.py` reads `docs/data/universe-2026-09-02.csv` from the sibling repo,
overridable with `TRADING_REGISTRY_CSV`. Phase 4 replaces the backing store behind that interface
and no caller changes. `tests/test_registry.py` hard-fails without the sibling repo present.

**Export recipes** are in the regression report §6. The `allcandles_*_1d.csv` files must include an
`open` column — the pre-Phase-6 exports did not, which is why the second simulator never did gap
detection.

## 7. Things that will otherwise cost you time

**The failure mode this branch kept reproducing — four times.** Each was one of two shapes: a fix
applied to one engine and not its twin, or a fix that reintroduced the class it was fixing. It cost
a Critical, two Importants and a Minor.

| # | what happened |
|---|---|
| 1 | `analyze_multi.py` was a full copy of the engine carrying every defect being fixed in `analyze.py` |
| 2 | the portfolio metrics fix sorted a list whose entries carried values derived from the previous order — the same error it was correcting |
| 3 | that fix's own re-derivation was applied to `portfolio.py` and not to `run_multi_position` |
| 4 | the engine-agreement fix changed a comparison operator instead of adopting the other engines' mechanism, and reintroduced unsorted trades |

And in each case the covering test used the single fixture value where the defect is invisible: a
one-symbol run, a zero-fee listing, a contiguous series. Two lessons, both load-bearing for Phase 7:
**a test whose fixture is degenerate in the dimension it means to pin proves nothing** — check the
fixture, not just the assertion. And **when you fix a rule, check every implementation of it**, or
express the rule once and delegate. `execution.py` exists for exactly that reason.

**There are three engines** — `run_single_position`, `run_multi_position`, `run_portfolio` — and
they must agree. They now express the signal-lookup rule the same way. If you touch one, touch all
three or prove the others delegate.

**`max_dd` and `max_dd_pct` describe different moments in the run, deliberately.** The old code
tracked the maximum *dollar* drawdown and reported the percentage at that instant, which on a
compounding curve understated the real figure by more than half (10.5% reported against 22.7%
actual). They are two statistics; do not "fix" them back into agreement.

**Only `V1-SL` is engine-expressible.** The JSON report emits `engine_expressible` and
`may_gate_capital` per variant, and `may_gate_capital` is `engine_expressible AND venue`. A proxy
series carries `may_gate_capital: false` unconditionally, at any signal count.

**Costs adjust P&L, never fill prices.** Every trade carries `gross_pnl`, `fee_cost`,
`funding_cost` and a net `pnl`. `compute_stats` classifies wins, losses and profit factor off the
**net** number, so every printed PF is already after-cost — except for proxy series, which print an
explicit Tier B disclaimer instead.

**A portfolio run is single-interval and venue-only**, and both are enforced by raising rather than
by convention. Mixing intervals would let one underlying hold two positions from two timeframes,
which the caps do not model.

**The caps are not evidence-backed.** `max_concurrent_positions = 10` and
`max_positions_per_cluster = 2` are conventional ceilings chosen to make the first run
interpretable. Both are CLI flags; Phase 7 should sweep them.

**The regime filter cannot be swept in one engine pass** — carried from the Phase 5 handoff §5.4
and still true. `EmaWaveSignalDetector` decides whether the signal exists at all, so each setting
needs its own full run. The stop-loss sweep *is* cheap; the regime sweep is not.

## 8. Suggested next move

**Phase 4 (instrument registry).** It is the only thing blocking both Phase 7 and Phase 8, and
`registry.py` now defines exactly the interface it has to satisfy — `fee_bps`, `funding_apr`,
`funding_sd`, `cluster_id`, `venue`, `wire_symbol`, `family`, plus a hard error on an unknown
symbol. Phase 4 swaps the backing store behind that and no caller changes.

The Phase 3 golden-file test is Phase 4's safety net. **When it fails during Phase 4, that is the
test working** — the regeneration ritual is in its KDoc.

Before Phase 7 starts, settle §4.1 (which level the gate applies at) and §4.2 (whether 4h is
carried at all). Both change what Phase 7 costs and what it can conclude.
