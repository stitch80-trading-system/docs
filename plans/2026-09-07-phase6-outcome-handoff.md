# Phase 6 outcome, and handoff to the next session

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](../reports/2026-12-22-ema-wave-go-no-go-review.md).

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

## 4b. Post-decision evidence (2026-09-07): the full 79-instrument sweep and the ADX filter

Everything in §4 was decided on BTCUSDT alone. It has since been re-run across the whole Tier A
4h universe and, for a fair comparison, the same 78 instruments at 1d. **The decision to drop 4h
holds, but almost every supporting claim in §4 was wrong or too narrow.**

### The fair comparison — same 78 instruments, V1-SL, same caps, no selection

| | 4h | 1d |
|---|---|---|
| net return | **−82.7%** | **+252.3%** |
| PF | 0.97 | 1.18 |
| MaxDD | 96.8% | 39.0% |
| trades | 5,182 | 821 |
| fees | $125,080 | $26,243 |
| **gross return** | **+40.7%** | **+287.3%** |

Fees are why 4h collapses, but the gross edge at 1d is **seven times larger before any cost**. It
is not purely a cost story: daily bars capture more signal.

### Per-instrument, V1-SL

| | 4h | 1d (all 78) | 1d (Tier A, 32) |
|---|---|---|---|
| profitable after costs | 40/79 | 44/78 | **26/32** |
| clearing PF 1.5 | 6/79 | 26/78 | **16/32** |

4h is **not** barren — 40 instruments are profitable, and six clear PF 1.5 individually (EWYUSDT
PF 2.50, XYZ:MU 1.92, XYZ:SNDK 1.84, LITUSDT 1.77, XYZ:EWY 1.55, TRUMP 1.53). Five of those six
are equity/index names that are Tier C at 1d. 1d still dominates on every measure.

### Blind portfolio trading clears the gate at neither interval

| 1d portfolio | return | PF | MaxDD |
|---|---|---|---|
| all 78 names | +252.3% | 1.18 | 39.0% |
| Tier A only (32) | +361.0% | 1.28 | 26.3% |
| the 10 hand-picked names | +388.5% | **1.53** | 22.7% |

**This is the finding that should shape Phase 7.** Only a selected subset clears PF 1.5. Phase 7's
deliverable is therefore a **selection rule**, not a ranking. The raw material is good — half of
Tier A 1d instruments clear PF 1.5 individually.

Related and cheap: when a cap binds, admission is by `(cluster_id, symbol)` **alphabetical order**.
The Tier A 1d run rejected 953 signals that way, admitting `AAVEUSDT` over `ZECUSDT` (the
universe's best name at PF 2.78) for no reason but the letter A. Ranked admission is a free
improvement and a priority sweep dimension.

### The ADX regime filter does not rescue 4h

Swept with a Python port of `AdxCalculator.kt` **validated exact against the engine's own stored
`adx`** — zero difference across 721 bars on XYZ:GOLD, XYZ:NVDA and XYZ:CL.

| ADX ≥ | 1d return / PF | 4h return / PF |
|---|---|---|
| 0 (none) | +252.3% / 1.18 | −72.8% / 0.98 |
| 15 | **+308.7% / 1.22** | −68.1% / 0.98 |
| 20 | +103.8% / 1.15 | −109.2% / 0.95 |
| 25 | +65.3% / 1.12 | −7.0% / 1.00 |
| 30 | +24.4% / 1.07 | +253.9% / 1.08 |

- **1d:** mild filtering (ADX ≥ 15) is a real but modest improvement — +252% → +309%, PF 1.18 →
  1.22, MaxDD 39% → 32%. Tighter thresholds degrade it sharply.
- **4h:** erratic and not a trend. PF never exceeds 1.08. The +253.9% at ADX ≥ 30 carries PF 1.08
  and a 63% drawdown — variance, not edge.
- **Neither interval reaches the PF 1.5 portfolio gate at any threshold.**

**Conclusion: the filter is not the lever that reopens 4h**, and a full engine replay to confirm
this exactly is probably not worth its cost. Mild ADX filtering at 1d is worth testing properly.

Three caveats on this sweep, all making it stage-1 evidence rather than conclusive:
1. Filtering happens in Python, so it does not model the engine's **cooldown interaction** —
   suppressing a signal also changes `emaWaveLastSignalBar`, which could let a later signal
   through. This is a lower bound on signal count.
2. The in-process runs skip **G2 segmentation**, so the unfiltered 4h baseline reads −72.8% here
   against −82.7% from the CLI path. Directional conclusions are unaffected; absolute figures
   differ.
3. Single variant, single sweep, in-sample.

---

## 4c. Admission ordering, and what it revealed about portfolio variance (2026-09-07)

`backtest-analyzer/develop` @ `d4953a0`. **249 tests.**

§4b called ranked admission a "free improvement" and the sweep dimension to prioritise. **That was
wrong, and measuring it produced something more useful than the fix would have.**

`portfolio.py` now takes `--admission-order` with five orderings — `alphabetical` (unchanged
default), `adx`, `trailing-pf`, `stop-distance`, `random` — each constrained to information
available at the admission bar. `trailing-pf`'s closed-trade set is built incrementally at the two
points a trade closes, so the structure cannot see forward rather than relying on a filter a later
edit could drop. ADX lives in `indicators.py` as a port of `AdxCalculator.kt`, validated exact
against the engine's stored `adx` — zero difference over 721 bars.

### No ordering is distinguishable from chance

Tier A 1d, 32 series, V1-SL, caps 10/2. Control = `random` reseeded per bar, 40 seeds.

| | return | PF | percentile of random (ret / PF) |
|---|---|---|---|
| random control | **+130% … +981%** (median 333) | **1.16 … 1.57** | — |
| trailing-pf | +333.2% | 1.28 | 50th / 58th |
| alphabetical | +361.0% | 1.28 | 52nd / 58th |
| adx | +389.6% | 1.27 | 55th / 48th |
| stop-distance | +500.5% | 1.35 | 72nd / 82nd |

All four sit inside the control distribution. `stop-distance` leads, but with four strategies one
landing near the 80th percentile is what chance looks like. **The default stays `alphabetical`
because there is nothing measurably better to change it to.**

### The finding that matters: portfolio results are wildly path-dependent

**A tie-break rule carrying no information moves the headline return by 7.5x** (+130% to +981%),
and **only 2 of 40 orderings clear the PF 1.5 gate.** Whether the Tier A 1d universe "passes"
can therefore be decided by an arbitrary tie-break.

Profit factor is far more stable than return — 1.16–1.57 against a 7.5x return spread — which
retroactively validates gating on PF rather than return.

**Consequence for Phase 7: gate on a distribution, not a point estimate.** A single portfolio
backtest number is one draw from something very wide. Something like "the 25th percentile across
N seeded orderings must clear 1.5" is a gate that means what it says.

The published 10-name portfolio is the stable exception — PF 1.52–1.53 across 30 orderings, 30/30
clearing the gate — because with 10 series against a concurrency cap of 10, only the cluster cap
ever binds. Cap pressure is what makes ordering matter, so this effect **grows as the universe
grows**.

### A methodological note worth carrying

The first version of this sweep used a `random` control that reseeded once per run rather than per
bar, making it a single fixed permutation — bit-identical to `alphabetical` at n=2. The conclusion
happened to survive the correction, but it was unearned until the control was fixed. **A control
that has not itself been tested is not a control.**

---

## 5. Engine defects this phase filed — deferred until after Phase 7

**Sequencing decision (2026-09-07): all four are points to consider *after* the comprehensive
Phase 7 backtest, not before it.** The reasoning is sound — Phase 7 measures what the engine does
today, and changing the engine first would invalidate the measurement it is meant to produce.
Phase 7 also tells you which of these are worth the Kotlin work at all: if V3-BE1R does not win
the sweep, the missing breakeven logic stops mattering.

> **One condition attaches to that deferral, and it is not optional.**
> Defect 1 (F12) and defect 2 (the gap fill) are **latent only while `trailing-sl.strategy = "NONE"`**.
> Both live in the trailing-SL path, which the shipped config never reaches. So the deferral is
> safe for a Phase 7 that sweeps *initial* stop strategies — those are post-processable from the
> three stop prices the engine already emits on every signal bar, with no engine change.
> **If Phase 7 decides to sweep trailing-SL modes, F12 and the gap fill must be fixed first.**
> Turning trailing SL on with F12 present means the engine loses stop events on exactly the bars
> where a reversal and a stop coincide — the bars that matter most — and fills gapped exits at the
> stop price rather than the open. Any trailing-SL number produced before those fixes is not
> measuring the system you would deploy.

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
