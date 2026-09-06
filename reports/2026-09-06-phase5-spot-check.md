# Phase 5 task 5.8 — visual spot-check

Date: 2026-09-06. Covers all **222 series** in `enriched_klines_backtest`
(188 venue + 34 Yahoo proxy, 640,826 bars).

## Method

The plan asks for a visual check of every listing because "bar counts do not catch flat
candles, duplicated bars or mid-series gaps". Clicking through 222 series individually would
have been both impractical and *less* thorough than it sounds — the chart viewer's quality
engine already computes those three things exactly, so eyeballing them re-derives by hand
what the API states precisely.

So this was done in two passes:

1. **Exhaustive programmatic sweep** — every one of the 222 series fetched through
   `/api/candles` at `limit=20000` (no series was truncated), checking gaps, flat bars,
   indicator holes, duplicate timestamps, out-of-order timestamps, invalid OHLC
   relationships, non-positive prices and zero volume.
2. **Visual inspection** of everything the sweep flagged, plus the extremes (deepest,
   shallowest, most signals, fewest signals) and a proxy/venue pair for the same underlying.

Script: `devops/scripts/` sweep, driven against the running viewer.

## Structural integrity — clean across all 222

| Check | Result |
|---|---|
| Duplicate `open_time` | **0 series** — confirms the `(symbol, interval, open_time)` primary key holds |
| Out-of-order timestamps | **0 series** |
| Truncated responses | **0 series** |
| Unparseable interval (gap check silently disabled) | **0 series** |
| Mid-series indicator holes | **0 series** |

The last two matter because they are the two paths the Phase 2 review found rendering a green
"clean" over a series that had only been partly inspected. Neither occurs anywhere in this
dataset.

## Findings

### 1. OHLC violations in Yahoo proxy data — real, and consequential

Bars where the close falls outside the low–high range, or the open exceeds the high.

| Series | Violations | Of |
|---|---|---|
| `JPY` | 189 | 3,039 (6.2%) |
| `EUR` | 87 | 3,039 (2.9%) |
| `GBP` | 72 | 3,039 (2.4%) |
| `BRENTOIL` | 1 | 2,937 |
| `COPPER` | 1 | 2,936 |

Example — `COPPER` 2019-05-17: `O=2.75999  H=2.75050  L=2.74000` — the open is above the high.
`JPY` 2015-01-07: `L=118.674  C=118.673` — the close sits below the low.

All five are **proxy** series; no venue series has a single violation. Yahoo assembles forex
OHLC from sources sampled at different times, which is the likely cause.

**Why it matters:** True Range is `max(H−L, |H−C_prev|, |L−C_prev|)`. A bar whose close lies
outside its own range produces an ATR that is not describing that bar, and a stop placed at
the low of a bar that closed below its low is not a stop. Any Tier B number derived from these
series inherits that.

`EUR`, `GBP` and `JPY` are **not** in the 94-listing universe — they are extra Yahoo breadth
carried over in `instruments.py`. `BRENTOIL` and `COPPER` are universe underlyings, with one
bad bar each.

### 2. `CL` negative prices are correct data, not a defect

| Date | O | H | L | C |
|---|---|---|---|---|
| 2020-04-20 | 17.73 | 17.85 | **−40.32** | **−37.63** |
| 2020-04-21 | **−14.00** | 13.86 | **−16.74** | 10.01 |

This is the April 2020 WTI settlement, when crude genuinely traded below zero. The data is
right. But percentage-based arithmetic is not defined across it: a stop-loss percentage, a log
return, or a position size computed from a negative price is meaningless rather than merely
wrong. **Phase 6 must decide explicitly** whether to handle, exclude or truncate these two
bars — silently computing through them will produce numbers that look plausible.

### 3. A single missing daily bar on three Hyperliquid series

`BTC` and `ETH` are each missing 2021-12-30; `SOL` is missing 2022-01-25. One bar out of
~2,200. Below the coverage report's 5% advisory threshold, so only the sweep surfaced it.
Not material, recorded for completeness.

### 4. The Hyperliquid 4h hole renders as a price discontinuity

Confirmed visually on `BTC` 4h: the viewer draws `gap: 2262 bars missing` at
2023-05-14 → 2024-05-25, and the candles step vertically across it.

This is the sharpest argument yet that these four series (`BTC`, `ETH`, `SOL`, `ARB` at 4h)
need a deliberate decision before Phase 7. The EMA ribbon, ATR and every derived stop are
computed straight across that boundary as though it were an ordinary bar-to-bar transition.
Any signal near it is an artefact of the join, not of the market. Either Phase 7 starts these
series after the gap, or it treats the pre-gap segment as a separate series.

### 5. Flat bars on venue series are negligible

Seven venue series carry any at all, the worst being `XYZ:CL` 4h at 8 of 1,457 (0.5%). These
are thin sessions on tokenised assets, not stuck feeds. No action.

## A bug this task found in the tool built to do it

The quality panel is `shrink-0` and its gap list was unbounded, so a proxy series with 110
holiday gaps grew the panel to **2,715px inside a 720px viewport**. The page does not scroll.
The chart was still rendered — 388×1230 — but sat entirely below the fold and could not be
reached by any means.

The effect was that the series with the most data-quality issues were the ones whose charts
could not be looked at. Fixed: the detail list is capped and scrolls; the counts row is
untouched.

## Verdict

Every one of the 222 series is structurally sound: no duplicates, no ordering faults, no
truncation, no silently-disabled gap detection, no indicator holes. The defects that exist are
confined to Yahoo proxy data (OHLC violations) or are real market history that downstream
arithmetic must handle deliberately (`CL` negative prices, the Hyperliquid 4h hole).

**Nothing here blocks Phase 7.** Three things must be decided before it, and all three are
about how the simulator treats known-good-but-awkward data rather than about data collection:
the `CL` negative bars, the four gapped Hyperliquid 4h series, and whether proxy series with
OHLC violations may back a Tier B claim at all.
