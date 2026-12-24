# `RECENT_SWING` on the shipped configuration, out of sample, at the portfolio level

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-12-18 · Phase 7 follow-up (handoff §5, §9.3) · Handoff: [`2026-09-10-phase7-outcome-handoff.md`](../plans/2026-09-10-phase7-outcome-handoff.md)
Consumes: `enriched_klines_backtest` (the shipped baseline, 640,826 rows) · `backtest_result` (`run_uid='phase7-20260910-d'`, `run_id=5`) · `portfolio.run_portfolio`
Driver: `devops/scripts/stop_swap_ladder.py` (kept, with tests) · Full output: [`data/2026-12-18-recent-swing-portfolio.json`](data/2026-12-18-recent-swing-portfolio.json) · Reproduction: §7

**The gate is not passed.** The shipped configuration with the stop strategy switched to
`RECENT_SWING` clears profit factor 1.5 on the test window in **28 of 40** random admission orders;
the gate needs 30 (p25 ≥ 1.5), and p25 is **1.291**. The near miss is not a near miss: 27 of those 28
runs hold one trade, a ZECUSDT long opened on 2025-08-29 at 40.1 and closed on 2025-11-22 at 517.7,
and ZECUSDT supplies **45.6%** of the arm's test gross profit. With ZECUSDT removed from the universe
and the portfolio re-run, `RECENT_SWING` clears 1.5 in **4 of 40** runs with p25 **1.139**. What
survives is a small, consistent edge over the shipped `ATR_OFFSET` (median test PF 1.253 against
1.106, better in 31 of 40 paired seeds) that itself rests on one underlying, ARB, and comes with a
median test-window return of 20% against 54%.

Same simulation as the granularity ladder: 33 capital-eligible series (Tier A venue, `interval =
'1d'`), one shared account, `Caps(10, 2)`, exit variant V1-SL, 40 random admission seeds plus the
four deterministic orderings, split at 2025-03-28, judged on the test window only. The control arm
reproduces the ladder's published L0 row to every printed digit (§7).

---

## 1. The three stops on the shipped configuration

Only `stop_strategy` differs between arms. Filter (`NONE`) and entry triggers (`E,M,R`) are the
shipped ones, so all three arms read the same signals from the same export and differ in which
stop-price column they read.

| Arm | Test PF p25 | median | p75 | min–max | Clears ≥1.5 (of 40) | Train PF (median) | Train→test gap |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ATR_OFFSET` (L0, ships) | 1.066 | 1.084 | 1.147 | 1.013–1.675 | 5/40 | 1.384 | 0.300 |
| **`RECENT_SWING`** | **1.291** | 2.553 | 2.802 | 0.893–3.137 | **28/40** | 1.608 | **−0.945** |
| `RIBBON_OFFSET` | 1.081 | 1.123 | 1.175 | 1.038–1.753 | 7/40 | 1.428 | 0.305 |

The gate is profit factor ≥ 1.5 in 75% of runs, which is 30 of 40 and, in the ladder's own terms,
p25 ≥ 1.5. `RECENT_SWING` fails both readings. `RIBBON_OFFSET` is context, not a hypothesis; it was
run because it costs nothing and is indistinguishable from `ATR_OFFSET`.

**The negative gap is the warning, not the good news.** `RECENT_SWING`'s median test PF is 0.945
*above* its median train PF. Every other row in this report and in the ladder has test below train
by 0.30 or more. A configuration does not get better out of sample; one instrument did.

**The distribution is bimodal.** Sorted, the 40 `RECENT_SWING` test PFs are twelve between 0.89 and
1.32, one at 1.58, and twenty-seven between 2.26 and 3.14, with nothing in between. A median of
2.553 describes neither group.

## 2. Concentration: one series, one trade

Largest single-series share of test-window gross profit, per run, over the 40 random seeds. "Ex-top
PF" removes that run's own top series from its trade list after the fact; it is not a re-run (§3 is).

| Arm | Dominant series (pooled over 40 runs) | Its share | Per-run max share, median (min–max) | Top series by run | Ex-top PF p25 / median |
|---|---|---:|---:|---|---:|
| `ATR_OFFSET` | ZECUSDT | 10.8% | 9.2% (8.2–34.1%) | UNIUSDT 33, ZECUSDT 5, ATOMUSDT 2 | 1.005 / 1.023 |
| **`RECENT_SWING`** | **ZECUSDT** | **45.6%** | **50.5%** (15.8–56.6%) | ZECUSDT 27, ARBUSDT 8, ARB 5 | 1.074 / 1.292 |
| `RIBBON_OFFSET` | ZECUSDT | 13.3% | 9.9% (9.4–33.6%) | ARB 33, ZECUSDT 7 | 1.036 / 1.069 |

Against the concentration guard's threshold of 20%, the median `RECENT_SWING` run is two
and a half times over.

**The two modes of §1 are the presence and absence of one trade.** In the 27 high runs ZECUSDT is
the top series, at a median of $164,000 of gross profit. In the 12 runs that do not clear 1.5,
ZECUSDT's test gross profit is between $0 and $5,700. The trade is the same in every run that holds
it: long ZECUSDT, signal bar 2025-08-29, entry 40.1, closed 2025-11-22 at 517.7 by the next
same-direction signal. Whether a run holds it is decided by the random admission order on that one
bar. One run (seed 14, PF 1.579) clears without it. Taking each run's top series out after the fact,
7 of 40 runs still clear 1.5.

**L0's own right tail is the same trade.** The ladder report (§2) described L0's distribution as
bimodal, 35 seeds between 1.01 and 1.20 and five between 1.54 and 1.68, without identifying the
cause. Those five seeds (3, 4, 29, 32, 39) are exactly the five in which ZECUSDT's test gross profit
is $253,000–$461,000; in the other 35 its median is $24,000. Much of the difference between the
`ATR_OFFSET` and `RECENT_SWING` rows of §1 is therefore not what the stop does to trades. It is how
often the admission draw gives that one signal a slot: 5 runs in 40 under one stop, 27 under the other.

## 3. Without ZECUSDT

The same three arms, re-run as portfolios of 32 series with ZECUSDT absent from the universe. This
is a full re-simulation, so the slots ZECUSDT would have taken go to other signals.

| Arm | Test PF p25 | median | p75 | min–max | Clears ≥1.5 (of 40) | Train PF (median) | Train→test gap |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ATR_OFFSET` | 1.085 | 1.106 | 1.151 | 1.008–1.199 | 0/40 | 1.406 | 0.300 |
| **`RECENT_SWING`** | **1.139** | **1.253** | 1.337 | 0.935–1.744 | **4/40** | 1.650 | 0.397 |
| `RIBBON_OFFSET` | 1.100 | 1.133 | 1.163 | 1.047–1.241 | 0/40 | 1.470 | 0.337 |

| Arm | Dominant series | Its share | Per-run max share, median (min–max) | Top series by run | Ex-top PF p25 / median |
|---|---|---:|---:|---|---:|
| `ATR_OFFSET` | UNIUSDT | 9.3% | 9.4% (8.5–10.2%) | UNIUSDT 37, ATOMUSDT 3 | 1.032 / 1.052 |
| `RECENT_SWING` | ARBUSDT | 17.8% | 19.3% (13.0–23.1%) | ARBUSDT 28, ARB 11, WLDUSDT 1 | 0.940 / 1.049 |
| `RIBBON_OFFSET` | ARB | 10.0% | 10.0% (9.7–10.6%) | ARB 40 | 1.068 / 1.093 |

Three things are true of `RECENT_SWING` here, and they pull in different directions.

- **It is still ahead of the shipped stop.** Median test PF 1.253 against 1.106; paired by seed, the
  median difference is +0.158 and `RECENT_SWING` is ahead in 31 of 40. Its train median is also
  higher (1.650 against 1.406). This is the first sign in the whole sweep of a single-axis change
  that helps on both windows without ZECUSDT.
- **It is nowhere near the gate**, it is less stable (IQR 0.199 against 0.066, and the only arm with
  runs below 1.0), and its train→test gap is larger than L0's (0.397 against 0.300).
- **It makes less money.** Median test-window return is 20.2% against `ATR_OFFSET`'s 53.7%. Swing
  stops sit further from entry, so at 1% risk per trade the positions are smaller. Profit factor is
  the gate, and a higher profit factor on a third of the return is not an obvious improvement.

**And the remaining edge has its own concentration.** ARB is listed twice in this universe (Binance
`ARBUSDT` and Hyperliquid `ARB`), the two are the top series in 39 of 40 runs, and together they
supply a median **28.8%** of test gross profit (max 39.4%). Taking both out after the fact leaves a
median PF of **0.927**. That figure is post hoc, not a re-run, and should be read as a direction
rather than a measurement. It also shows a limit of the guard as built: it counts series, so one
underlying listed on two venues passes as two.

## 4. Where the deterministic orderings land

Test PF, single draws.

| Universe | Arm | alphabetical | adx | trailing-pf | stop-distance |
|---|---|---:|---:|---:|---:|
| all 33 | `ATR_OFFSET` | 1.038 | 1.060 | 1.014 | 1.186 |
| all 33 | `RECENT_SWING` | 2.641 | 2.737 | 1.329 | 3.000 |
| all 33 | `RIBBON_OFFSET` | 1.107 | 1.052 | 1.046 | 1.717 |
| ex-ZECUSDT | `ATR_OFFSET` | 1.105 | 1.084 | 1.008 | 1.193 |
| ex-ZECUSDT | `RECENT_SWING` | 1.314 | 1.374 | 1.317 | 1.578 |
| ex-ZECUSDT | `RIBBON_OFFSET` | 1.170 | 1.091 | 1.010 | 1.138 |

`alphabetical`, the historical default, puts `RECENT_SWING` at 2.641. Quoted alone, as every
portfolio number before Phase 7 was, that is a pass by a wide margin. It is one of the 27 draws that
happen to hold the ZECUSDT trade.

## 5. The isolated-account reading, for comparison

One $100,000 account per series, pooled as a ratio of summed gross profit to summed gross loss, from
`backtest_result` run 5. These are the figures the handoff quoted; they now carry their
concentration.

| Stop | Window | Pooled PF | Max series share | Series | Ex-top PF | Guard at 20% |
|---|---|---:|---:|---|---:|---|
| `ATR_OFFSET` | train | 1.763 | 10.0% | DOGEUSDT | 1.684 | pass |
| `ATR_OFFSET` | test | 1.305 | 22.0% | ZECUSDT | 1.067 | breach |
| `RECENT_SWING` | train | 1.872 | 7.3% | DOGEUSDT | 1.829 | pass |
| `RECENT_SWING` | test | 1.635 | 35.9% | ZECUSDT | 1.093 | breach |
| `RIBBON_OFFSET` | train | 1.803 | 9.5% | DOGEUSDT | 1.729 | pass |
| `RIBBON_OFFSET` | test | 1.323 | 22.4% | ZECUSDT | 1.082 | breach |

Every test-window pooled figure for this universe breaches, the shipped configuration's included.
The portfolio reading makes the concentration worse for `RECENT_SWING` (45.6% against 35.9%), not
better: shared caps do not dilute a single outsized trade, they make its admission a coin toss.

## 6. The shape, plainly

**`RECENT_SWING` does not clear the gate, and the reason it came close is one trade in one
instrument.** The hypothesis rested on 22 of 27 per-instrument selections choosing it; at the
portfolio level that preference shows up as a real but small edge (+0.15 PF at the median without
ZECUSDT), wider dispersion, a third of the return, and a dependence on ARB. It is the only
single-axis change so far that helps on both windows at the portfolio level without ZECUSDT, and
it is not a reason to change what ships.

The more useful finding is about the strategy rather than the stop. A trend-following system earns
on a few outsized trades by design. In this universe and this 17-month test window there was one,
and whether the portfolio held it was decided by admission order. A gate that asks for profit factor
1.5 in three runs out of four is, on this evidence, asking whether the portfolio reliably catches
the outlier, and with caps of 10 positions and 2 per cluster across 33 series it does not. No stop
choice changes that. More instruments, a longer out-of-sample window, or a different admission rule
could; further search over the existing configuration space cannot.

---

## 7. Methodology and reproducibility

**An arm is the L0 row with one field changed.** `stop_swap_ladder.py` builds each arm by handing
`granularity_ladder.build_series_inputs_for_level('L0', …)` a single `('L0', '*')` row equal to
`selection.SHIPPED_CONFIG` with `stop_strategy` replaced, then calls
`granularity_ladder.verify_provenance` on the result. Signal loading, candle guards (G3 → G1 → G2),
the export-directory naming, the stop-column map, the percentile and the fingerprint check against
an independent read of the export are the ladder's own code, imported, not reimplemented. Runs use
`run_portfolio(…, VARIANTS['V1-SL'], caps=Caps(), admission_order=…, admission_seed=…)` and
`windows.window_stats(trades, split_date, …, costs_modelled=True)`, the same calls the ladder makes;
a test asserts the shared keys are identical for identical inputs.

**The export was rebuilt, because the original is gone.** `/tmp/p7-exports` did not survive the
project pause. Only the shipped configuration's export is needed here, and that one is the
`enriched_klines_backtest` table itself (handoff decision 4), so `--export-baseline` regenerates
`NONE-x__EMR/signals.csv` and the 33 candle files from it with the same column list
(`replay_sweep.SIGNAL_SELECT`). The rebuilt file has 19,228 signal rows, the count the handoff
recorded for the original (sha256 `1f5e3a0f…094683f4`). The other 89 engine-replay exports still do
not exist; nothing in this report needs them.

**Checks that can fail, and did not.**
- *Control reproduction.* The script refuses to finish a 40-seed run unless the `ATR_OFFSET` arm
  reproduces the ladder's published L0 row to three decimals: p25 1.066, median 1.084, p75 1.147,
  5/40, train median 1.384. It reproduced. This is what shows the rebuilt export and this driver
  measure the same thing Phase 7 measured.
- *Arms differ only in the stop.* Per series, the sequence of (time, side, signal type, close) must
  be identical across arms, and each non-control arm must differ from the control in at least one
  stop price. Both non-control arms differ on 100% of signal rows. A test feeds the check an arm
  loaded from the control's column and asserts it raises.
- *Contributions add up.* In every run, per-symbol gross profit and loss must sum to the window's
  own `gross_profit` and `gross_loss` from `window_stats`, or the run raises.
- *An independent implementation agrees.* Before the driver existed, a throwaway script written
  separately against the same ladder functions produced every figure in §1 and §3; the two agree to
  four decimals.

**Universe.** `SELECT DISTINCT symbol, interval FROM backtest_result WHERE run_id = 5 AND
capital_eligible`, then `interval = '1d'` applied explicitly in the driver, since the registry's
`capital_eligible` does not itself encode the 1d-only rule. 33 kept, 0 dropped. The ex-ZECUSDT
universe is the same list without that symbol, rebuilt and re-verified, not a filtered copy of the
first run's trades.

**Test window.** Trades are assigned by entry time, `time >= 2025-03-28` to test, as in the ladder.
The data ends on 2026-09-06 (the Phase 5 backfill), so the test window is 2025-03-28 to
2026-09-06, a little over 17 months.

**Reproduce.**

```bash
cd ~/TradingSystem
export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
export REGISTRY_ADMIN_DSN="$REGISTRY_DSN"
python3 devops/scripts/stop_swap_ladder.py --exports-dir /tmp/p7-baseline --export-baseline \
  --seeds 40 --out docs/reports/data/2026-12-18-recent-swing-portfolio.json
```

About 20 seconds: 264 `run_portfolio` calls (2 universes × 3 arms × 44 orderings). The JSON holds
every run's train and test PF, trade counts, rejections and per-symbol test gross profit and loss,
so every table above can be recomputed from it without the database.

## 8. Self-review

**Could the arms have read the wrong column?** `verify_provenance` fingerprints each series' loaded
`(time, sl_price)` pairs against a second, independent parse of the export for the column the arm's
configuration names. The stop-difference check then confirms the three arms are not copies of each
other. The control reproducing Phase 7 confirms `sl_atr_price` is the column Phase 7 read.

**Is "ex-ZECUSDT" a fair counterfactual?** It is the fair one of the two on offer. Removing
ZECUSDT's trades after the fact (§2's ex-top column) leaves its slots empty, which understates what
the portfolio would have done. Re-running without it (§3) fills them. The two disagree in level
(median 1.292 against 1.253) and agree on the verdict.

**Was the series to remove chosen after seeing the result?** Yes, necessarily: it is the series with
the largest share of the hypothesis arm's test gross profit, picked by rule in the driver. It is
also the series the handoff named in advance, from the isolated-account figures, as the one carrying
the pooled edge.

**Does `RIBBON_OFFSET` make this a search?** It was run alongside as context and is not a candidate.
The verdict concerns one pre-stated hypothesis.

**What was not written.** `backtest_result`, `instrument_best_config` and the registry were read on
a connection set read-only. `application.conf` and the engine are untouched.

## Concerns

- **The ARB figures in §3 are post hoc.** The driver re-runs the universe without the single
  dominant series only. A re-run without ZECUSDT and both ARB listings would be the proper
  measurement of what is left; it was not done, to avoid removing instruments until a number
  appears.
- **Dual listings count as separate series** everywhere here, as they do in the ladder (ARB, BTC,
  ETH and SOL each appear twice). The concentration guard therefore understates concentration by
  underlying.
- **One 17-month test window, one regime.** One trade dominates it.
  This report cannot say how often such a trade occurs, which is the number the gate turns on.
- **Funding and fee assumptions are the ladder's** (flat 14-day funding snapshot from 2026-09-02, no
  slippage). A position held for three months, as the ZECUSDT trade was, is where a flat funding
  assumption is weakest.
