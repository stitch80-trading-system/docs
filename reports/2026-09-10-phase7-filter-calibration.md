# Filter-fidelity calibration: engine ADX@25 replay vs. Python post-hoc filtering

Date: 2026-09-10 · Phase 7, Task 9 (Stage C) · Plan: [`2026-09-09-phase7-implementation-plan.md`](../plans/2026-09-09-phase7-implementation-plan.md)
Consumes: `ema_wave.regime.filter_signals` (Task 4) · exports from Task 8

Phase 6 flagged Python post-hoc regime filtering as a caveat and never measured it. This report
measures it. **Nothing in the Phase 7 sweep depends on the answer** — every swept row comes from
its own engine replay — so this is not a gate. Its value is telling a future session whether the
cheap path (filter an already-computed signal list in Python instead of replaying the engine) is
ever legitimate, and by how much it is wrong when it isn't.

---

## 1. Why post-hoc filtering can only ever be a lower bound

The engine evaluates the regime filter and returns before updating cooldown state:

```
EmaWaveSignalDetector.kt
  189   if (!isRegimeFilterPassed(state)) return null        // <- suppression exits HERE
  195   if (!isCooldownExpired(state.emaWaveLastBuyBar, ...)) return null
  196   if (!isCooldownExpired(state.emaWaveLastSignalBar, ...)) return null
  ...
  199   state.emaWaveLastBuyBar = state.barIndex              // <- only reached if the signal fires
  200   state.emaWaveLastSignalBar = state.barIndex
```

`isRegimeFilterPassed` (`:430`) is `!adxValue.isNaN() && adxValue > adxThreshold` for ADX mode —
`ema_wave/regime.py` ports this arm exactly. When a candidate bar fails the regime check, the
function returns at `:189`, before `:199`/`:200` ever run. `emaWaveLastSignalBar` — the cooldown
clock — is left wherever it was. A later bar that would have been blocked by cooldown under an
unfiltered run can now fire, because the regime-filtered run's cooldown clock is stale relative to
it. Filtering an *already-computed*, already-cooled-down signal list in Python happens after the
fact: it can only **remove** rows from that list, never add the ones a live regime-filtered replay
would have produced from a different, filter-shaped cooldown trajectory. That is why Python
post-hoc filtering is structurally a **lower bound** on the engine's own filtered signal count, not
a reproduction of it — and, as §7 shows, that same path-dependence occasionally reverses the sign of
the error for an individual low-signal-count series, so "lower bound" is not the same as "guaranteed
conservative row by row."

---

## 2. Method

Two exports (Task 8). **Only the engine-filtered one is an engine replay** over the full 222-series
universe; the unfiltered base is not — see the table below. (Provenance note: the export directory
that is a replay doesn't stamp a commit SHA in itself or its `.engine.log`. `trading-data-processing-core`'s
`develop` HEAD is `ed5056f`, and that export's file mtime — 2026-09-09 — postdates it; that is the best
available evidence of what was built, not a verified pin.)

| Export | Path | Config |
|---|---|---|
| Engine-filtered | `/tmp/p7-exports/ADX-25p0__EMR/signals.csv` | engine replayed with `-Dapp.ema-wave.regime-filter.mode=ADX`, threshold 25.0 |
| Unfiltered base | `/tmp/p7-exports/NONE-x__EMR/signals.csv` | **not a replay** — `\COPY`'d out of `enriched_klines_backtest` (`replay_sweep.py`'s own module docstring: `--skip-baseline` drops this cell because it is "already materialised as the 640,826-row `enriched_klines_backtest` dataset"). Confirms directly: 89 `.engine.log` files exist for 90 swept config directories, and this is the one missing one. No number in this report changes — the stored baseline *is* the shipped `NONE` configuration — but a reader trying to reproduce this export by re-running the engine will not find a replay that ran |

Both CSVs carry all 222 series with `symbol,interval` as the first two columns. Candles live one
file per series at `/tmp/p7-exports/candles/<symbol>_<interval>.csv`, with `:` in `storage_symbol`
replaced by `_` in the filename only (`XYZ:AAPL` → `XYZ_AAPL.csv`, 19 of 222 series); the `symbol`
column inside every CSV keeps the colon. All timestamps are naive, `%Y-%m-%d %H:%M:%S+00`, and
compare equal as strings across both exports and the candle files, so no datetime parsing was
needed for the matching key itself (`analyze.parse_time` handles this format when the wider
analyzer needs actual `datetime` objects; this comparison only needs string equality on
`open_time`).

For each `(symbol, interval)` group: build the engine-filtered set of `open_time` values directly
from `ADX-25p0__EMR`; build the Python-filtered set by running
`ema_wave.regime.filter_signals(signals, candles, 'ADX', threshold=25.0)` over the group's rows
from `NONE-x__EMR` against that series' candle file. Compare the two sets: count, delta, Jaccard
(`|A∩B| / |A∪B|`, defined as `1.0` when both sets are empty).

Script: `filter_fidelity_calibration.py` (scratchpad, not committed — see §9 for the exact path and
how to rerun it). It also writes a full 216-row per-series CSV alongside itself.

---

## 3. Six series excluded: the export isn't actually unfiltered for them

`application.conf`'s `regime-filter.overrides` block pins `regime-filter.mode = "ADX"` per
`SYMBOL:interval`, and that per-symbol override **is not cleared by the `-D` system property**,
which only sets the global default. Of the eleven `SYMBOL:1d` keys in that block, six correspond to
series that actually exist in this 222-series universe (the other five — `XYZ:NATGAS`, `XYZ:EUR`,
`XYZ:GBP`, `XYZ:JPY`, `XYZ:DXY` — are not part of it). For those six, `NONE-x__EMR` did not run
NONE; it ran ADX@25, same as `ADX-25p0__EMR`. Comparing them would measure ADX@25 against ADX@25 —
nothing. They are excluded from every count and statistic below, and verified two ways:

1. **Config**: `application.conf:197-235`, `overrides { "XYZ:GOLD:1d" { regime-filter.mode = "ADX" } ... }`.
2. **Empirically**: `ADX-25p0__EMR` and `NONE-x__EMR` produce byte-identical `open_time` sets for
   exactly these six series and no others in the universe:

| Series | Engine (ADX-25p0) | "NONE-x" | Identical? |
|---|---:|---:|---|
| `XYZ:GOLD:1d` | 3 | 3 | yes |
| `XYZ:SILVER:1d` | 3 | 3 | yes |
| `XYZ:CL:1d` | 1 | 1 | yes |
| `XYZ:BRENTOIL:1d` | 2 | 2 | yes |
| `XYZ:COPPER:1d` | 1 | 1 | yes |
| `XYZ:NVDA:1d` | 2 | 2 | yes |

As a control, ordinary series are never identical between the two exports — e.g. `XYZ:TSLA:1d`
(4 vs. 8), `BTCUSDT:1d` (34 vs. 73), `XYZ:GOLD:4h` (25 vs. 43, the *4h* listing for the same
underlying instrument, which carries no override and behaves normally).

Note the four bare-symbol series `EUR:1d`, `GBP:1d`, `JPY:1d`, `DXY:1d`, `NATGAS:1d` (no `XYZ:`
prefix — a separate Yahoo/Tier-B data source, not the Hyperliquid HIP-3 listing) are **not**
affected: the override key requires the exact `XYZ:SYMBOL:1d` form, and `application.conf`'s own
comment warns that a bare key "matches nothing and silently falls back to defaults." They ran NONE
correctly in `NONE-x__EMR` and are included in the comparison below.

**216 of 222 series are compared.**

---

## 4. Totals

| | Engine-filtered | Python post-hoc | Delta |
|---|---:|---:|---:|
| Signal count | 8,942 | 8,671 | **-271 (-3.03%)** |

Direction matches expectation: Python undercounts. Aggregate (micro) Jaccard — `sum(intersections) /
sum(unions)` across all 216 series — is **0.9464**. The unweighted mean of the 216 per-series Jaccard
scores (macro) is 0.9444; the two are close, meaning the aggregate isn't being pulled around by a
handful of huge-union series.

By interval:

| Interval | Series | Engine | Python | Delta | Delta % | Agg. Jaccard |
|---|---:|---:|---:|---:|---:|---:|
| 4h | 94 | 6,991 | 6,787 | -204 | -2.92% | 0.9491 |
| 1d | 122 | 1,951 | 1,884 | -67 | -3.43% | 0.9369 |

4h carries most of the absolute signal volume and most of the absolute delta; 1d is slightly worse
on both relative delta and Jaccard, consistent with 1d series generally having far fewer signals
each (a single mismatch moves the ratio much more — see §5).

---

## 5. Per-instrument distribution

A 3% aggregate delta could mean "every series is off by about 3%" or "one series is off by 60% and
everything else is perfect." It's neither — it's spread across most series in small amounts, with a
long tail of small-count series where a one-signal mismatch is a large percentage.

**Per-series delta (Python count − engine count), raw signals, n=216:**

| min | median | mean | max |
|---:|---:|---:|---:|
| -12 | -1.0 | -1.255 | **+1** |

**Per-series delta, as a percentage of the engine count (n=214 — two series have engine=0, see below):**

| min | median | max |
|---:|---:|---:|
| -50.0% | -1.5% | **+4.2%** |

**Per-series Jaccard, n=216:**

| min | median | max |
|---:|---:|---:|
| 0.5000 | 0.9643 | 1.0000 |

Jaccard distribution:

| Bucket | Series |
|---|---:|
| 1.00 (perfect match) | 86 |
| 0.95–0.99 | 48 |
| 0.90–0.94 | 41 |
| 0.80–0.89 | 34 |
| < 0.80 | 7 |

Two series (`QQQUSDT:1d`, `XYZ:SP500:1d`) have zero signals in both the engine and Python sets —
trivial perfect agreement, excluded from the percentage-delta spread above because the percentage is
undefined at engine=0, not because anything is wrong with them.

### Worst offenders by absolute count delta (all 4h — largest raw signal volume)

| Series | Interval | Engine | Python | Delta | Delta % | Jaccard |
|---|---|---:|---:|---:|---:|---:|
| BTCUSDT | 4h | 229 | 217 | -12 | -5.2% | 0.9307 |
| LINKUSDT | 4h | 226 | 217 | -9 | -4.0% | 0.9345 |
| BCHUSDT | 4h | 231 | 223 | -8 | -3.5% | 0.9569 |
| BNBUSDT | 4h | 207 | 199 | -8 | -3.9% | 0.9061 |
| UNIUSDT | 4h | 197 | 189 | -8 | -4.1% | 0.9397 |
| ADAUSDT | 4h | 207 | 200 | -7 | -3.4% | 0.9381 |
| DOGEUSDT | 4h | 222 | 215 | -7 | -3.2% | 0.9083 |
| XRPUSDT | 4h | 238 | 231 | -7 | -2.9% | 0.9461 |
| 1000SHIBUSDT | 4h | 176 | 170 | -6 | -3.4% | 0.9548 |
| BTC | 4h | 92 | 86 | -6 | -6.5% | 0.9348 |

### Worst offenders by Jaccard (lowest set overlap — dominated by small-N 1d series)

| Series | Interval | Engine | Python | Delta | Jaccard | Union |
|---|---|---:|---:|---:|---:|---:|
| FFUSDT | 1d | 4 | 2 | -2 | 0.5000 | 4 |
| COINUSDT | 1d | 2 | 1 | -1 | 0.5000 | 2 |
| HOODUSDT | 1d | 2 | 1 | -1 | 0.5000 | 2 |
| METAUSDT | 1d | 3 | 2 | -1 | 0.6667 | 3 |
| XYZ:META | 1d | 3 | 2 | -1 | 0.6667 | 3 |
| XYZ:TSLA | 1d | 4 | 3 | -1 | 0.7500 | 4 |
| JUPUSDT | 1d | 13 | 12 | -1 | 0.7857 | 14 |
| HOOD | 1d | 14 | 13 | -1 | 0.8000 | 15 |
| SNDKUSDT | 4h | 15 | 12 | -3 | 0.8000 | 15 |
| ZROUSDT | 1d | 11 | 9 | -2 | 0.8182 | 11 |

No series has Jaccard 0 (no series loses *every* signal), but the bottom seven (< 0.80 Jaccard) are
all series with an engine count in single digits, where one or two mismatched bars swing the ratio
sharply — a structural property of small-N series, not evidence of a different failure mode there.

### Count matches, but membership doesn't: the case the raw delta hides

100 of 216 series have delta = 0 (Python and engine agree on the count). Of those, **14 still have
Jaccard < 1.0** — the count is a coincidence; the actual signal bars differ:

| Series | Interval | Count (both) | Jaccard |
|---|---|---:|---:|
| CL | 1d | 34 | 0.8378 |
| MSFTUSDT | 4h | 12 | 0.8462 |
| TAOUSDT | 1d | 14 | 0.8667 |
| XYZ:SP500 | 4h | 16 | 0.8824 |
| LDOUSDT | 1d | 19 | 0.9000 |
| SMALL2000 | 1d | 20 | 0.9048 |
| WLDUSDT | 1d | 20 | 0.9048 |
| XYZ:HOOD | 4h | 25 | 0.9231 |
| XYZ100 | 1d | 27 | 0.9286 |
| XYZ:PLTR | 4h | 28 | 0.9310 |
| LINKUSDT | 1d | 29 | 0.9333 |
| NVDA | 1d | 30 | 0.9355 |
| DOGEUSDT | 1d | 35 | 0.9444 |
| TIAUSDT | 4h | 89 | 0.9778 |

`CL:1d` is the sharpest example: 34 signals in both sets, but only a 0.8378 Jaccard — a count match
that would look perfect on the totals-only view in §4, and is not. This is exactly the scenario the
brief called out as worse than a plain count mismatch, and it is real, not hypothetical: 14 series
show it.

---

## 6. Direction check

**215 of 216 series (99.5%) matched the expected direction, Python ≤ engine.** One did not:

| Series | Interval | Engine | Python | Delta | Delta % | Jaccard |
|---|---|---:|---:|---:|---:|---:|
| `COPPER` | 1d | 24 | 25 | **+1** | **+4.2%** | 0.8846 |

(`COPPER`, bare — the Yahoo/Tier-B daily series, not `XYZ:COPPER`, which is one of the six excluded
series from §3 and is unaffected here.)

---

## 7. Why `COPPER:1d` went the other way

Per the task's own instruction, this needed an explanation before the number could be published, not
just a note that it happened.

`filter_signals` only ever *subsets* its input — confirmed directly: every Python-kept signal for
`COPPER:1d` is a member of the unfiltered `NONE-x` signal list (`python_set ⊆ none_set` checked
programmatically, holds). So the three signal times that differ between engine and Python resolve to
two independent questions, both answered from the candle file's own ADX series:

**The one engine-only signal — the textbook case, pushing toward Python < engine, as expected:**

`2016-07-27` fired in the ADX-25p0 replay (ADX = 32.85, comfortably over threshold) but **does not
appear in `NONE-x`'s own signal list at all** — not filtered out, never produced. This is precisely
the mechanism in §1: some earlier candidate bar that `NONE-x`'s own (unfiltered) run fired on was
suppressed under the ADX-25p0 run instead, leaving the ADX run's cooldown clock stale and open by
`07-27` in a way `NONE-x`'s own, differently-timed signal history was not.

**The two Python-only signals — the same mechanism, running in reverse:**

`2015-09-03` (ADX = 25.89) and `2016-08-04` (ADX = 25.34) both **are** present in `NONE-x`'s own
signal list, and both genuinely clear the ADX > 25 bar (neither is a boundary/rounding artifact —
the surrounding bars step smoothly through 29 → 28 → 27 → 25.3–25.9 → 24/23, a normal regime decay,
not a threshold-adjacent tie). Python correctly keeps both. But the ADX-25p0 engine replay's own,
independently-evolving trajectory did not fire on either bar. Since the regime-filter check sits
*before* cooldown bookkeeping (§1), and cooldown state is path-dependent on exactly which earlier
bars fired under each regime, the ADX run's own history by that point already diverged from
`NONE-x`'s — most plausibly because a different nearby bar fired under the ADX regime and consumed
the cooldown window at a moment `NONE-x`'s run, having taken a different signal earlier, did not.

Net for this one series: -1 (engine-only) + 2 (Python-only) = **+1**, on a base of 24-25 signals —
enough to flip the sign on a low-count series without contradicting the mechanism the whole report
rests on. The aggregate (-271, -3.03%) and 215/216 per-series results confirm the *typical* direction
strongly; this one case is the same state-path-dependence producing the opposite sign locally, not a
different phenomenon and not a bug in the comparison (the subset property held throughout). It is
the clearest available evidence that post-hoc filtering is not a guaranteed conservative bound
series-by-series, only in aggregate.

---

## 8. Conclusion

**Post-hoc Python filtering is a usable aggregate approximation, and nothing finer.** At the
222-series universe level it undercounts by 3.0% with 94.6% Jaccard overlap — good enough for an
order-of-magnitude sanity check ("about how many signals would ADX@25 leave"). It is **not** a
substitute for an engine replay wherever a specific instrument or specific signal identity matters:

- Set overlap falls to 50–80% on the smallest-count series (7 of 216), and count agreement is not a
  proxy for membership agreement — 14 series matched on count with materially different Jaccard.
- It is not even a guaranteed *lower* bound per series, only in aggregate: `COPPER:1d` came out one
  signal (+4.2%) over the engine's own replay, from the identical cooldown-path-dependence mechanism
  working in reverse for a low-signal-count series.

Nothing in the Phase 7 sweep changes as a result — every swept row already comes from its own engine
replay, exactly as designed. The number this report leaves behind: if a future session is tempted to
skip a replay and estimate a filtered signal count in Python instead, that's fine for a rough,
whole-universe ballpark, and not reliable for anything that needs a specific instrument's signal list
to be right.

---

## 9. Reproducing this

Analysis script (scratchpad, not committed — throwaway per the task's scope):

```
/private/tmp/claude-501/-Users-stitch80-TradingSystem/70a629f7-cee9-4d66-a19c-a9f3a5f6d158/scratchpad/filter_fidelity_calibration.py
```

It loads both exports and every series' candle file, excludes the six series from §3, runs
`ema_wave.regime.filter_signals(..., 'ADX', threshold=25.0)` per series, and prints every table and
statistic in this report plus the `COPPER:1d` bar-level ADX trace in §7. It also writes a full
216-row per-series CSV (`filter_fidelity_per_series.csv`) next to itself. Rerun with:

```bash
cd /Users/stitch80/TradingSystem
python3 /private/tmp/claude-501/-Users-stitch80-TradingSystem/70a629f7-cee9-4d66-a19c-a9f3a5f6d158/scratchpad/filter_fidelity_calibration.py
```

Both files are session-scoped scratchpad, not durable — anyone re-verifying this later than this
session should treat the script's logic (described above and inlined as comments) as the
reproducible artifact, and regenerate the CSV from the same two Task 8 exports plus
`ema_wave/regime.py`, which **is** committed (`backtest-analyzer/ema_wave/regime.py`).
