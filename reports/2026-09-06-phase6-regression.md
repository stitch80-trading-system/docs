# Phase 6 regression: BTCUSDT reproduced, every delta explained

> [!NOTE]
> Superseded. The numbers below predate the 2026-12-22 review, which found no demonstrated edge. See [the review](2026-12-22-ema-wave-go-no-go-review.md).

Date: 2026-09-06 · Phase 6, task 6.8 · Plan: `plans/2026-09-02-universe-scale-up-plan.md`
Simulator spec: `backtest-analyzer/ema_wave/EXECUTION_MODEL.md` · Code: `phase6-backtest-correctness` @ `25f2add`
Companion: `2026-09-06-phase6-adr0001-reconciliation.md`

**The published BTCUSDT numbers are not reproducible, and should not be.** Every one of them was
computed on a different instrument, without costs, with two intrabar defects that biased results
optimistically, and with a drawdown statistic that was not what it claimed to be. This report gives
the current numbers and a named cause for each delta.

---

## 1. Headline

| | published | now | |
|---|---|---|---|
| BTCUSDT **4h** V1-SL | +110.8%, PF 1.19 | **−17.7%**, PF 0.94 | cost-destroyed |
| BTCUSDT **1d** V1-SL | +54.5% | **+19.0%**, PF 1.40 | survives |
| BTCUSDT 1d V3-BE1R | +59.8%, PF 2.13 | +21.7%, PF 1.54 | survives, not engine-expressible |

**On BTCUSDT at 4h the strategy has no edge to pay costs out of.** Re-run with every fee and
funding rate set to zero, V1-SL returns **+2.0% at PF 1.01** — a coin flip over 448 trades. With
real costs it returns **−17.7% at PF 0.94**: those 448 round trips at 10 bps on a compounding
notional consume $19,769 against a $100,000 deposit. No variant is profitable **on this
instrument** at 4h, and only two are even break-even costless. This was invisible before Phase 6
because no cost model existed.

> **Amended 2026-09-07 — do not read this as a claim about 4h in general.** BTCUSDT turns out to be
> among the *worst* 4h names. Swept across all 79 Tier A 4h series, V1-SL is profitable on 40 and
> six clear PF 1.5. See §7.

At 1d the same strategy on the same instrument returns +20.5% costless and **+19.0% net** — 73
trades, $1,449 of fees, PF 1.45 falling to 1.40. The interval, not the strategy, is what the cost
model discriminates between.

### Full BTCUSDT table

| iv | variant | ret% | PF | maxDD% | fees $ | funding $ | costless ret% / PF | may gate capital |
|---|---|---|---|---|---|---|---|---|
| 4h | V1-SL | −17.7 | 0.94 | 36.8 | 19,769 | 861 | +2.0 / 1.01 | yes |
| 4h | V2-NoSL | −15.7 | 0.85 | 23.7 | 4,147 | −344 | −12.1 / 0.88 | no |
| 4h | V3-BE1R | −24.8 | 0.89 | 42.5 | 17,971 | 793 | −6.7 / 0.97 | no |
| 4h | V4-BE2R | −16.9 | 0.94 | 37.7 | 19,986 | 1,122 | +3.2 / 1.01 | no |
| 4h | V5-Multi | −31.3 | 0.90 | 57.4 | 16,775 | 2,967 | −13.2 / 0.96 | no |
| 4h | V6-MBE1R | −41.7 | 0.77 | 57.3 | 14,438 | 1,584 | −26.8 / 0.86 | no |
| 1d | **V1-SL** | **+19.0** | **1.40** | **7.1** | 1,449 | −3 | +20.5 / 1.45 | **yes** |
| 1d | V2-NoSL | −14.0 | 0.74 | 27.7 | 637 | −1,002 | −14.4 / 0.73 | no |
| 1d | V3-BE1R | +21.7 | 1.54 | 5.2 | 1,490 | −238 | +23.0 / 1.58 | no |
| 1d | V4-BE2R | +20.6 | 1.46 | 6.1 | 1,462 | −5 | +22.2 / 1.50 | no |
| 1d | V5-Multi | +23.0 | 1.42 | 10.8 | 1,421 | −543 | +23.8 / 1.43 | no |
| 1d | V6-MBE1R | +20.6 | 1.50 | 8.9 | 1,458 | −1,314 | +20.6 / 1.51 | no |

The costless column is a **real re-run** with every `fee_bps` and `funding_apr` set to zero, not
net P&L with costs added back — those differ, because costs compound along the equity path.

`may gate capital` is `engine_expressible AND data_source == 'venue'`. Only V1-SL is
engine-expressible — the engine has no breakeven logic and no multi-position support
(see the reconciliation report §5).

---

## 2. The seven named causes

**C1 — the instrument changed.** The published numbers were computed on Binance **spot**
(listed 2017-08-17, 18,713 4h bars). Phase 5 fixed the loader to read USDT-M **futures**
(listed 2019-09-08, 15,328 bars). The 2017–2019 history does not exist for the perpetual, and the
perpetual is what would actually be traded. Signals: 542 → **448** (4h), 85 → **73** (1d). This is
the largest single cause and it is not a code change.

**C2 — the True Range fix.** Phase 3 corrected True Range, which moves every ATR and therefore
every ATR-derived stop price on every signal. Direction is per-signal, not systematic.

**C3 — costs are modelled for the first time.** Fees at `fee_bps_roundtrip` (10 bps for Binance,
charged half per leg on each leg's own notional) plus funding accrued per bar held. This is the
dominant cause at 4h and a minor one at 1d; the costless column above isolates it exactly, by
re-running with every rate set to zero.

**C4 — two intrabar defects, both optimistic, both fixed.** The stop is now checked *before* the
opposite-signal branch, so a trade that broke its stop on a reversal bar exits at the stop rather
than at the (better) close. And a bar that opens beyond the stop now fills at the **open** rather
than at the stop. Both corrections can only reduce returns.

**C5 — portfolio and multi-position metrics were computed from a scrambled chronology.** Trades
were sorted into *entry* order before the statistics were computed, while equity compounds in
*exit* order. On a controlled case this reported a +19.0% run as −1.0% and a 1.0% drawdown as
16.8%. It affected `run_multi_position`, so the published **V5-Multi 1d +83.2% / PF 2.02** is a
product of this defect.

**C6 — `max_dd_pct` was not the maximum drawdown percentage.** It reported the percentage at the
moment of the largest *dollar* drawdown. On a compounding curve those diverge systematically: the
10-instrument 1d portfolio reported **10.5%** where the true figure is **22.7%**. Every published
MaxDD% is affected.

**C7 — the traditional-asset series now run to 2026-09**, not the March-2026 export: NVDA 76→80
signals, CL 87→91, EUR 100→104, SP500 71→74, GOLD 81→83, AAPL 83→85, TSLA 81→84, XYZ100 83→87.

---

## 3. The portfolio run

Ten Tier A venue series at 100% contiguity, one shared $100,000, 1% risk per position, V1-SL:
`BCH BNB LINK ZEC ATOM UNI AAVE NEAR INJ LDO` (all USDT perpetuals).

| interval | trades | rejected | final equity | return | PF | maxDD |
|---|---|---|---|---|---|---|
| 4h | 3,768 | 288 | $23,870 | **−76.1%** | 0.95 | 94.0% |
| **1d** | 615 | 45 | **$488,533** | **+388.5%** | **1.53** | 22.7% |

The 4h/1d split survives aggregation, and widens. At 4h, $56,422 of fees against a $100,000
deposit.

Both caps were verified to bind. `max_positions_per_cluster = 2` rejected 288 signals at 4h and 45
at 1d — `crypto-complex` carries three of the ten names, which is why the set was chosen. A control
run at `max_concurrent_positions = 4` took total rejections from 288 to 1,554, of which **1,463
cite `max_concurrent_positions`** and 91 the cluster cap, confirming that cap too.

The equity curve reconciles exactly: `100,000 + Σ pnl = final_equity = equity_curve[-1].equity`
to the cent, the curve is monotonic in time, and it carries one point per trade plus a seed.

---

## 4. What this means for the July gate

The July rule is **after-cost profit factor ≥ 1.5**.

- **V1-SL at 1d on BTCUSDT scores PF 1.40 — it fails.**
- V3-BE1R scores 1.54 and passes, but is not engine-expressible: the engine has no breakeven logic,
  so that number describes behaviour the deployed system cannot produce.
- The 10-name 1d **portfolio** on V1-SL scores **PF 1.53** and passes — and that figure is stable,
  holding at 1.52–1.53 across 30 admission orderings (§7).

So the gate's verdict depends on whether it is applied per-instrument or at portfolio level, and
the plan does not say which. That is a decision to settle before Phase 7, not something the
simulator can resolve.

Nothing at 4h approaches the gate on BTCUSDT, on any variant. **Amended 2026-09-07:** six other
instruments do clear PF 1.5 at 4h — see §7.

---

## 5. Guards fired on real data, at the predicted counts

- **EUR: 87 OHLC repairs** — the 2.9%-of-bars figure `EXECUTION_MODEL` §4 predicted from the Phase 5
  survey, confirmed live.
- **CL: 2 non-positive bars**, the April 2020 WTI settlement, refused by default and run only under
  `--allow-nonpositive`.
- Every proxy series prints its Tier B label: *"no fees or funding are modelled; the P&L above is
  gross, NOT after-cost."*
- BTCUSDT segmented cleanly into one segment at both intervals, 0 out-of-segment signals dropped.

## 6. Reproducing this

```
cd backtest-analyzer/ema_wave
python3 analyze.py --json-out btcusdt.json
python3 analyze_multi.py --allow-nonpositive
python3 portfolio.py --symbols BCHUSDT,BNBUSDT,LINKUSDT,ZECUSDT,ATOMUSDT,UNIUSDT,AAVEUSDT,NEARUSDT,INJUSDT,LDOUSDT --interval 1d --json-out portfolio_1d.json
```

Input CSVs are git-ignored and exported from `enriched_klines_backtest`; the export queries are in
the Phase 6 handoff. `analyze.py` reads the legacy generic names for BTCUSDT and
`{signals,candles}_{symbol}_{interval}.csv` for everything else.


---

## 7. Amendments, 2026-09-07

This report was written from BTCUSDT alone. Three of its claims did not survive being tested
against the rest of the universe. The numbers above are all still correct **for BTCUSDT**; what
follows corrects the generalisations drawn from them. Full detail:
`plans/2026-09-07-phase6-outcome-handoff.md` §4b and §4c.

**A1 · 4h is not barren.** Across all 79 Tier A venue 4h series, V1-SL is profitable after costs on
**40**, and **six clear PF 1.5** — EWYUSDT 2.50, XYZ:MU 1.92, XYZ:SNDK 1.84, LITUSDT 1.77,
XYZ:EWY 1.55, TRUMP 1.53. Five of those six are equity or index names that are Tier C at 1d, i.e.
exactly the instruments with no 1d alternative. Traded blind as a whole universe 4h is still
catastrophic (−82.7%, PF 0.97) — gross **+40.7%** against **$125,080** of fees — but "no edge" was
the wrong description. The edge is real and too thin to clear the gate unfiltered.

**A2 · 1d wins on gross, not only on costs.** Same 78 instruments, same caps, no selection:
4h returns +40.7% gross and −82.7% net; 1d returns **+287.3% gross** and **+252.3% net**. The daily
edge is roughly seven times larger before a single fee is charged.

**A3 · The ADX regime filter does not rescue 4h.** Swept with a port of `AdxCalculator.kt` validated
exact against the engine's stored `adx`. At 1d, mild filtering (ADX ≥ 15) is a modest real gain
(+252% → +309%, PF 1.18 → 1.22). At 4h the response is erratic and PF never exceeds 1.08. Neither
interval reaches PF 1.5 at any threshold.

**A4 · Portfolio point estimates are unreliable; profit factor is not.** Admission tie-break order
carries no information, yet across 40 seeded orderings the Tier A 1d portfolio returns anywhere
from **+130% to +981%**, with PF **1.16–1.57** and only **2 of 40** clearing the gate. Profit factor
is far more stable than return, which is why the July gate was right to use it. **A single
portfolio number in this report is one draw from a wide distribution** — the 10-name figure above
is the stable exception, because with 10 series against a concurrency cap of 10 the cap barely
binds. Phase 7 should gate on a percentile of a distribution, not a point estimate.
