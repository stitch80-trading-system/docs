# ADR 0001 reconciliation: does the simulator match the engine?

Date: 2026-09-06 · Phase 6, task 6.7 · Plan: `plans/2026-09-02-universe-scale-up-plan.md`
Authority: `adr/0001-signal-engine-is-source-of-truth.md`
Simulator spec: `backtest-analyzer/ema_wave/EXECUTION_MODEL.md`

The plan's task 6.7 reads: *"Confirm the simulator's V3-BE1R matches engine behaviour, including
`ema-crossover-exit` and `ribbon-close-exit`. Report any divergence as a defect in the simulator,
not the engine."*

**That instruction does not survive contact with the code.** The divergences are real, but most of
them are on the engine's side, and the one the plan names by feature — the two exit rules — cannot
be a simulator defect because the engine does not implement either. This report says what is
actually true, with the evidence.

---

## 1. What ADR 0001 assumed

ADR 0001 demoted the Python layer to "an accountant: it replays engine-emitted trade streams into
P&L/PF/drawdown and re-implements nothing." Its stated reason was that the two implementations
disagreed, and that *"the simulator never modeled the engine's `ema-crossover-exit` /
`ribbon-close-exit` (both enabled in config)."*

The premise is that the engine implements those exits and the simulator does not. **The premise is
false.** Both are dead config.

---

## 2. What the engine actually does

Verified 2026-09-06 by reading `trading-data-processing-core` at `19b2d01`, not inferred.

| Claim | Evidence |
|---|---|
| `ema-crossover-exit` is dead config | Read into `AppConfig.kt:361`. `grep` finds no other reference in `src/main/`. |
| `ribbon-close-exit` is dead config | Read into `AppConfig.kt:363`. `updateExitTracking` (`EmaWaveSignalDetector.kt:155`) increments `state.emaWaveBarsInsideRibbon` at `:157`; that field has **no reader anywhere** — only the two writes at `:157`/`:159` and the declaration at `IndicatorState.kt:104`. |
| The only exit emitter is trailing SL | `IndicatorProcessor.kt:482`, and `trailing-sl.strategy = "NONE"` in `application.conf:149`. |
| There is no breakeven logic | No occurrence anywhere in `src/main/`. |

The `application.conf:156` comment reads *"position managed by trailing SL and exit signal —
whichever fires first"*, above the two keys at `:158` and `:160`. Neither mechanism is active in the
shipped configuration.

**So the engine emits `BUY` and `SELL` entries plus three candidate stop prices, and nothing else.**
It has no exits, no position lifecycle, and no way to express the July go-live policy.

### 2.1 And its position state is worse than "absent"

`IndicatorProcessor.updateEmaWavePosition:430-438`. A `BUY`/`SELL` signal unconditionally
overwrites `emaWaveActivePosition`, `emaWaveEntryPrice`, `emaWaveInitialSlPrice` and
`emaWaveCurrentTrailSl`, then returns before the trailing-SL block. Three consequences:

1. **A reversal while long flips the position to short with no `EXIT_LONG` emitted.** Nothing
   downstream — `notification-service` included — ever learns the long closed.
2. **A same-direction signal also re-bases an open position's entry price and stop**, silently.
3. **The stop is never checked on a signal bar**, because the early return skips the stop block.

This is the defect logged as F12 in Phase 3. It is still present, and (3) is the same defect the
simulator carried until this phase fixed it as task 6.2.

`emaWaveActivePosition` is set only at `:431` and cleared only by `resetEmaWavePosition` (`:573`),
reachable only from the trailing-SL hit at `:487`. With `trailing-sl = NONE` the guard at `:453`
(`if (trailConfig.strategy == "NONE") return emaWaveSignal`) returns before `computeTrailingSl` is
ever called — so **in the shipped configuration the reset is unreachable** and the field, once set,
is only ever overwritten by the next signal.

---

## 3. What the simulator does after Phase 6

Per `EXECUTION_MODEL.md` §1: entry at the signal bar's close; on each later bar, in order — fill at
the **open** if the bar gapped through the stop, else fill at the **stop** if the stop sits inside
the bar's range, else close at the **close** if a signal fires on that bar. Costs adjust P&L, never
fills. Variants V2–V6 add position-management rules on top.

---

## 4. The divergences, and where each one actually lives

| # | Divergence | Whose defect | Why |
|---|---|---|---|
| D1 | Simulator exits on the opposite signal; engine emits no exit at all | **Neither — an unowned policy** | The engine has no exit. The simulator's rule is a *convention*, not a model of engine behaviour. It is labelled as such in every output as of this phase. |
| D2 | `ema-crossover-exit` / `ribbon-close-exit` modelled by neither | **Engine** | Two config keys documented in `application.conf`, read at startup, and wired to nothing. ADR 0001 blamed the simulator for not modelling them; the engine does not implement them either. |
| D3 | Simulator's V3-BE1R moves the stop to breakeven at 1R; engine has no breakeven | **Neither — not engine-expressible** | The July decision named V3-BE1R as the go-live policy. The engine cannot produce it. See §5. |
| D4 | Simulator V5/V6 hold multiple concurrent positions; engine holds one `emaWaveActivePosition` string | **Neither — not engine-expressible** | Already noted in ADR 0001. |
| D5 | Stop not checked on a signal bar | **Engine** (fixed in the simulator) | Simulator task 6.2 fixed it. The engine's `updateEmaWavePosition:437` early return still carries it. |
| D6 | A bar gapping through the stop fills at the stop, not the open | **Engine** (fixed in the simulator) | Simulator task 6.3 fixed it. `IndicatorProcessor.kt:484` still sets `exitSlPrice = state.emaWaveCurrentTrailSl` unconditionally. Latent while trailing is `NONE`; live the moment it is enabled. |
| D7 | A reversal silently overwrites an open position | **Engine** | F12, §2.1 above. |

**Five of seven divergences are engine defects or engine gaps. One is a policy nobody owns. None
is a simulator defect.** Task 6.7's instruction inverted the direction of the finding.

---

## 5. The consequence for the go-live policy

The July decision selected **V3-BE1R plus exits** as the policy to automate. As of today:

- the engine has no breakeven logic, so V3-BE1R is **not engine-expressible**;
- the engine has no exits, so "plus exits" describes nothing that runs;
- therefore **no published V3-BE1R number is deployment-faithful**, and ADR 0001's own
  consequence — "backtests measure exactly the system that would be deployed" — is not yet met.

`EXECUTION_MODEL.md` §0 records the resulting rule, and the JSON report enforces it per variant:
**`V1-SL` is the only engine-expressible variant.** V2–V6 may rank instruments; they may not gate
capital. `engine_expressible` is emitted as `false` for all of them.

---

## 6. What has to change for ADR 0001 to hold

In priority order. All are engine work, and none belongs to Phase 6.

1. **Fix F12** (`updateEmaWavePosition:430-438`): a reversal must emit an exit and check the stop
   before overwriting the position. Until this lands, enabling trailing SL makes the engine lose
   stop events on exactly the bars that matter most.
2. **Fix the gap fill** (`IndicatorProcessor.kt:484`): if the bar opened through the stop, exit at
   the open. Latent today; live the moment trailing SL is switched on.
3. **Either implement the two exit rules or delete the config keys.** Dead config that reads as an
   enabled feature is how ADR 0001 came to blame the wrong component.
4. **Then decide** whether to implement breakeven in the engine or drop V3-BE1R as the go-live
   policy. That is a product decision, and Phase 7's evidence should inform it — but Phase 7 must
   rank on V1-SL, because that is the only thing the engine could trade.

---

## 7. Method note

Every claim above was checked by `grep` over `src/main/` and by reading the named lines, not by
reasoning from documentation or comments. The comments in `application.conf` are precisely what
made this divergence invisible for so long: they describe intent, and intent was never
implemented.
