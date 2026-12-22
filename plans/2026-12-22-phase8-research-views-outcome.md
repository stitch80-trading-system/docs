# Phase 8, research half: outcome

Date: 2026-12-22
Design: [`2026-12-22-phase8-research-views-design.md`](2026-12-22-phase8-research-views-design.md) ·
Plan: [`2026-12-22-phase8-research-views-plan.md`](2026-12-22-phase8-research-views-plan.md)
Branches: `feature/phase-8-research-views` in `trading-frontend` and `docs`. Nothing is merged.

Tasks 8.2 and 8.3 are done. Task 8.1 was left out on purpose. No engine flag, table, row or index changed.

## What there is now

| Page | What it answers |
|---|---|
| `/charts` | As before, but the list comes from the registry and shows venue, cluster and tier. Accepts `?symbol=&interval=` |
| `/backtests` | One configuration across instruments, pooled and per series; and the 41 configurations selection picked |
| `/backtests/[symbol]/[interval]` | Every configuration on one series, 270 per exit variant, and signal-type attribution |

Run it with `npm run dev` in `trading-frontend`. `/charts` used to spend 13.3 s building its symbol list; it
now reads registry tables only.

## Checked against published figures

Through the pages, on run 5:

| Figure | Page | Published |
|---|---|---|
| Shipped configuration, 33 eligible series, test PF | 1.30 (1.3046), 540 trades | 1.305 |
| Its top series | ZECUSDT 22.0%, PF 1.07 without it | 22.0%, 1.067 |
| L0 row, 27 series | 1.40, 435 trades | 1.404 |
| L1 train share | 77.8% DOGEUSDT | 77.8% |
| All 14 pooled selection rows, recomputed test PF | equal to 3 decimals | stored values |

## What the pages make visible

- **Four of the 40 selected rows would be rejected by the concentration guard**: L1, L2, L3 and L4
  `crypto-complex`, at 77.8% and 79.0% of train gross profit from DOGEUSDT.
- **The shipped configuration breaches on the test window too**, both ways it is pooled (22.0% and 24.9%,
  ZECUSDT). Without that series: 1.07 and 1.12.
- **`overrides_verified` is weaker than its name.** It means test PF ≥ 1.5 with no trade-count condition. 14 of
  the 15 rows that carry it have fewer than 20 test trades. The fifteenth, L4 `standalone:ARB` (4.47 on 27), is
  one coin on two venues, 14 and 13 trades. `publish_best_config.py` reads this flag, so look at it before
  anything is published.
- **Only one of the 33 eligible series has 20 test trades** on the shipped configuration. Per-series test
  results on 1d cannot support a per-series decision.

## Changed during review

The first version showed right numbers in misleading ways, and the design was tightened for it:

- A pooled PF of 1.5 or more was highlighted whenever it had enough trades. Of 24 configurations tried, 12 were
  highlighted and all 12 were concentration breaches (`RECENT_SWING` + ATR: 1.59, and 0.87 without ZECUSDT).
  It now also has to pass concentration.
- Noise rows were ordered by PF, so a series page opened with 71.25 on 13 trades. They are ordered by trade count.
- Selection showed concentration for the test window only, while the guard acts on train. It shows both.

## Not done

- **Equity curves.** `backtest_result` stores aggregates and the per-trade exports are gone. They need a run that
  keeps its trades.
- **Selection re-run under the guard, with the share stored.** It is a database write and changes published
  winners. The page computes the share on read instead.
- **8.1, `registry.enabled`, the prod rebuild.** Deferred until something clears the gate.

## Facts for the next person

- Filtering `backtest_result` by configuration without a symbol scans 3.7 GB. Start from `universe_member` and
  probe by symbol, with the index's `COALESCE` expressions written exactly as in `007-backtest-results.sql`.
- JIT is off for the frontend's connections and queries time out at 5 s. In `psql`, `SET jit = off` first:
  queries over the 610-chunk klines table otherwise spend seconds compiling.
- A `loading.tsx` above a page that calls `notFound()` turns the 404 into a 200, because streaming has started.
  `/backtests` uses `<Suspense>` below the existence checks instead.
- `MIN_TRADES`, the 1.5 gate, the 0.20 limit and the shipped configuration are copied from Python into
  `src/lib/backtests/`. Changing them there means changing them here.
