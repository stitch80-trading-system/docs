# Phase 8 Research Views Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Registry-driven `/charts` symbol list, and a read-only `/backtests` over run 5.

**Architecture:** `/charts` keeps its client explorer but its list comes from the registry. `/backtests` is server components calling query functions directly, with state in the URL. All judgement about a number lives in pure, tested functions in `src/lib/backtests/`.

**Tech Stack:** Next.js 16.3.4, React 19, TypeScript strict, Tailwind v4, `pg`, vitest. No new dependencies.

**Spec:** [`2026-12-22-phase8-research-views-design.md`](2026-12-22-phase8-research-views-design.md)

## Global Constraints

- Repo `trading-frontend`, branch `feature/phase-8-research-views`. Never push, switch branch or stash.
- Read `AGENTS.md`, then the relevant guide in `node_modules/next/dist/docs/01-app/`, before writing Next.js code.
- Database is read-only: `SELECT` only. Never query `backtest_result` without `run_id` and `symbol` (a join key counts); never `GROUP BY` over it.
- User input reaches SQL only as `$n` parameters.
- `MIN_TRADES = 20`, `GATE_PROFIT_FACTOR = 1.5`, `MAX_SERIES_GROSS_PROFIT_SHARE = 0.20`.
- Gate for every task: `npm test`, `npm run lint`, `npx tsc --noEmit`.
- Commit messages carry no attribution lines.

## Review Focus

1. Symbols containing a colon (`XYZ:GOLD`) must work in `/backtests/[symbol]/[interval]` and in links.
2. Null metrics (0 trades in a window, e.g. `XYZ:GOLD` 4h train) must render `no trades`, not crash or show 0.
3. Unknown or repeated query params (`?variant=x`, `?tier=A&tier=B`, `?run=abc`) must fall back or 404, never 500.
4. A PF on 5 trades must never rank above one on 20.
5. A filter combination matching no series (`tier=B&eligible=yes`) must say so, not pool an empty set.

---

### Task 1: `/charts` list from the registry (8.3)

**Files:** Modify `src/lib/db.ts`, `src/lib/queries.ts`, `src/lib/types.ts`, `src/app/api/series/route.ts`, `src/app/charts/page.tsx`, `src/components/charts/{ChartsExplorer,ControlsBar}.tsx`, `src/components/charts/utils.ts`; test `src/components/charts/utils.test.ts`. Create `src/components/SiteNav.tsx`.

**Produces:**
```ts
export type Venue = 'binance' | 'hyperliquid' | 'yahoo';
export interface SeriesSummary { symbol: string; interval: string; venue: Venue; clusterId: string; displayName: string; tier: 'A' | 'B' | 'C'; mayGateCapital: boolean; barCount: number }
export async function fetchSeriesSummary(): Promise<SeriesSummary[]>   // no source argument
export function SiteNav({ active }: { active: 'charts' | 'backtests' }): JSX.Element
export function symbolOptionLabel(series: SeriesSummary[], symbol: string): string
```

- [ ] Tests first in `utils.test.ts`: `symbolOptionLabel` gives `BTCUSDT · binance · crypto-complex`, and `AAPL · yahoo (proxy) · standalone:AAPL` for venue `yahoo`; an unknown symbol returns the symbol. Update fixtures to the new `SeriesSummary`; `symbolHasProxyData` now keys on `venue === 'yahoo'`.
- [ ] `fetchSeriesSummary` selects from `active_universe WHERE enabled ORDER BY storage_symbol, "interval"`. It must not touch the klines tables. Remove code this leaves unused.
- [ ] `/api/series` takes no parameters. The explorer fetches it once, not on source change. Switching source keeps the selection; an empty candles response still shows `EmptyState`.
- [ ] `ControlsBar`: option labels from `symbolOptionLabel`; add Venue, Cluster and Tier fields from `currentSeries`; Bars and Range come from the loaded candles response (`totalBars`, first and last candle time), `—` until loaded. The provenance badge stays driven by the candles response.
- [ ] `/charts` page reads `searchParams.symbol` and `.interval` (first value if repeated) and passes `initialSelection`; an unknown pair falls through `resolveSelection` as today.
- [ ] `createPool` passes `options: '-c statement_timeout=5000 -c jit=off'`, with a comment giving the reason: JIT was 12.8 s of a 13.3 s query, and this database has crashed on heavy queries.
- [ ] `SiteNav`: `next/link` links to `/charts` and `/backtests`, `aria-current="page"` on the active one; placed in the explorer header.
- [ ] Gate, commit.

### Task 2: Reading rules as pure functions

**Files:** Create `src/lib/backtests/config.ts`, `src/lib/backtests/stats.ts` and a `.test.ts` for each.

**Produces:**
```ts
// config.ts
export interface StrategyConfig { variant: string; stopStrategy: string; filterMode: string; filterThreshold: number | null; entryToggles: string }
export const SHIPPED_CONFIG: StrategyConfig  // V1-SL, ATR_OFFSET, NONE, null, 'E,M,R'
export const VARIANTS, STOP_STRATEGIES, FILTER_KEYS, ENTRY_TOGGLES  // readonly string arrays
export type RawParams = Record<string, string | string[] | undefined>
export function firstParam(v: string | string[] | undefined): string | undefined
export function filterKey(c: Pick<StrategyConfig, 'filterMode' | 'filterThreshold'>): string  // 'ADX-25'
export function parseConfig(p: RawParams): StrategyConfig   // keys variant, stop, filter, toggles
export function isShipped(c: StrategyConfig): boolean
export interface Scope { interval: 'all' | '1d' | '4h'; tier: 'all' | 'A' | 'B' | 'C'; eligible: 'yes' | 'all' }
export function parseScope(p: RawParams): Scope   // defaults all, all, yes
export function parseRunId(v: string | string[] | undefined): number | null | 'invalid'

// stats.ts
export const MIN_TRADES = 20, GATE_PROFIT_FACTOR = 1.5, MAX_SERIES_GROSS_PROFIT_SHARE = 0.2
export interface WindowStats { trades: number; profitFactor: number | null; grossProfit: number; grossLoss: number; returnPct: number | null; maxDdPct: number | null; winRate: number | null }
export function parseMetrics(metrics: unknown): WindowStats | null   // null or non-object -> null
export type PfKind = 'no-trades' | 'no-losses' | 'noise' | 'usable'
export function classifyPf(s: WindowStats | null): PfKind
export function compareByTest(a: { key: string; test: WindowStats | null }, b: same): number
export interface Contribution { series: string; trades: number; grossProfit: number; grossLoss: number }
export interface PooledStats { trades: number; seriesCount: number; profitFactor: number | null; grossProfit: number; grossLoss: number; topShare: number | null; topSeries: string | null; exTopProfitFactor: number | null }
export function pool(c: Contribution[]): PooledStats | null   // null when empty
export type ConcentrationStatus = 'not_applicable' | 'pass' | 'breach'
export function concentrationStatus(share: number | null, scopeSeriesCount: number): ConcentrationStatus
```

- `VARIANTS`: V1-SL, V2-NoSL, V3-BE1R, V4-BE2R, V5-Multi, V6-MBE1R. `STOP_STRATEGIES`: ATR_OFFSET, RECENT_SWING, RIBBON_OFFSET. `FILTER_KEYS`: NONE, ATR, ADX-15, ADX-20, ADX-25, ADX-30. `ENTRY_TOGGLES`: the 15 non-empty subsets of E,M,R,V, letters in that order, comma-joined.
- `parseRunId`: absent → `null`; positive integer that fits int4 → the number; anything else → `'invalid'`.
- `parseMetrics`: missing or non-finite numbers become `null` (PF, return, DD, win rate) or 0 (trades, gross figures).
- `classifyPf`: null or 0 trades → `no-trades`; fewer than 20 → `noise`; PF null → `no-losses`; else `usable`.
- `compareByTest`: `usable` and `no-losses` first, then `noise`, then `no-trades`; within a group PF descending with null (no losses) after every number; ties by `key`.
- `pool` mirrors `pooled_concentration` in `backtest-analyzer/ema_wave/selection.py`: ratio of sums, repeated series summed first, top-series ties take the smallest key, infinite PFs become `null`, share is `null` when gross profit is 0, ex-top is `null` for one series.
- `concentrationStatus`: `not_applicable` below 5 series (`ceil(1/0.2)`), else `pass` when share is null or ≤ 0.2, else `breach`.

- [ ] Tests first. Must include: a 5-trade PF 9.0 sorts below a 20-trade PF 0.5; 19 trades is noise and 20 is not; `pool` of A(200/20) plus five of 160/160 has share exactly 0.2, status `pass`, ex-top 1.0; share 0.2001 breaches; 4 series is `not_applicable`; a repeated series sums; an empty pool is null; `parseConfig({variant:'__proto__'})` and `{filter:'ADX-99'}` give shipped values; array params use the first; `parseRunId` for `'5'`, `'abc'`, `'0'`, `'99999999999'`, undefined.
- [ ] Implement, gate, commit.

### Task 3: `/backtests`

**Files:** Create `src/lib/backtests/queries.ts`, `src/app/backtests/{page,error,loading}.tsx`, `src/components/backtests/{RunHeader,ReadingRules,ConfigForm,PfCell,PooledSummary,InstrumentTable,SelectionTable}.tsx`.

**Consumes:** everything in Task 2, `getPool`, `SiteNav`.

**Produces** (`queries.ts`):
```ts
export interface RunSummary { id: number; runUid: string; startedAt: string; splitDate: string | null; gitSha: string | null; universeVersionId: number | null; registryStore: string }
export async function fetchRuns(): Promise<RunSummary[]>   // newest first
export interface InstrumentRow { symbol: string; interval: string; venue: string; clusterId: string; underlying: string; tier: string; capitalEligible: boolean; costsModelled: boolean; train: WindowStats | null; test: WindowStats | null }
export async function fetchConfigAcrossSeries(run: RunSummary, config: StrategyConfig, scope: Scope): Promise<InstrumentRow[]>
export interface SelectionRow { level: string; scopeKey: string; config: StrategyConfig; train: { trades: number; profitFactor: number | null; series: number | null }; test: same; gap: number | null; candidates: number; testPfAtLeastGate: boolean; trainPool: PooledStats | null; testPool: PooledStats | null; scopeSeriesCount: number }
export async function fetchSelection(run: RunSummary): Promise<SelectionRow[]>
```

- `fetchConfigAcrossSeries` SQL shape (keep the index expressions verbatim):
```sql
SELECT ... FROM universe_member um JOIN listing l ON l.id = um.listing_id JOIN instrument i ON i.id = l.instrument_id
JOIN LATERAL (SELECT eval_window, metrics, tier, capital_eligible, costs_modelled FROM backtest_result r
  WHERE r.run_id = $1 AND r.symbol = l.storage_symbol AND r."interval" = um."interval" AND r.variant = $3
    AND r.stop_strategy = $4 AND r.filter_mode = $5
    AND COALESCE(r.filter_threshold, '-1.0'::numeric::double precision) = $6 AND r.entry_toggles = $7
    AND r.eval_window IN ('train','test') AND COALESCE(r.signal_type, '*'::text) = '*') r ON true
WHERE um.version_id = $2
```
- Version is `run.universeVersionId`, or the active version when that is null.
- Selection pools reproduce `run_selection.py`: contributors are capital-eligible series in the scope (L0/L1 all, L2 interval, L3 family, L4 cluster) whose *train* cell has ≥ 20 trades and a non-null PF; the test pool uses those same series' test cells. L5 rows get `null` pools. One query for all L0–L4 rows; pooling is done in TypeScript with `pool`.

- [ ] Page order: header with `SiteNav`, run header with a run picker, reading rules, the configuration form, pooled summary, instrument table, selection table, equity-curve note.
- [ ] `ConfigForm` is a plain GET `<form>` with labelled selects and an Apply button; no client JavaScript. It keeps `run`. It has a "Shipped configuration" reset link.
- [ ] `PfCell` renders PF to 2 decimals with `n=<trades>` always visible; `noise` greyed and tagged `noise`; `no trades` and `no losses` as words. A PF at or above 1.5 is highlighted only when `usable` and only in the test column.
- [ ] `PooledSummary`: train and test PF, trades, series count and distinct underlyings, top series with share, PF without it, status with the word and the threshold. When any row has `costsModelled` false, say how many series have no trading costs modelled.
- [ ] `InstrumentTable` sorted by `compareByTest`, symbol linking to `/backtests/<encodeURIComponent(symbol)>/<interval>?run=`.
- [ ] `SelectionTable`: notes that rows predate the guard, that L0 pools 27 series where the summary pools 33, and that "test PF ≥ 1.5" has no trade-count condition. L5 concentration reads `single series`.
- [ ] No runs in the database, unknown `run` id, and an empty scope each get their own message; `run=abc` or an unknown id is `notFound()`.
- [ ] Gate, commit.

### Task 4: `/backtests/[symbol]/[interval]`

**Files:** Create `src/app/backtests/[symbol]/[interval]/page.tsx`, `src/components/backtests/{SeriesConfigTable,AttributionTable}.tsx`; extend `queries.ts`; update `README.md`.

**Produces:**
```ts
export async function fetchSeriesInfo(run: RunSummary, symbol: string, interval: string): Promise<SeriesInfo | null>
export interface SeriesConfigRow { config: StrategyConfig; filterFidelity: string; train: WindowStats | null; test: WindowStats | null }
export async function fetchSeriesConfigs(runId: number, symbol: string, interval: string, variant: string): Promise<SeriesConfigRow[]>
export interface AttributionRow { signalType: string; stats: WindowStats | null }
export async function fetchAttribution(runId: number, symbol: string, interval: string, config: StrategyConfig): Promise<AttributionRow[]>
```

- [ ] Decode the route params per the Next.js 16 dynamic-routes guide, so `XYZ%3AGOLD` resolves; unknown series is `notFound()`.
- [ ] `fetchSeriesConfigs` filters `run_id, symbol, interval, variant`, `eval_window IN ('train','test')`, `signal_type IS NULL`. Sorted by `compareByTest`, the shipped configuration marked.
- [ ] Above the table: the number of configurations shown, how many have at least 20 test trades, and "Picking the best row here is choosing on the test window."
- [ ] Attribution: shipped configuration at the chosen variant, labelled "Full window: includes the training period, so it describes and does not prove."
- [ ] Links to `/charts?symbol=&interval=` and back to `/backtests?run=`.
- [ ] README: the new pages, the query rules, the reading rules, `/api/series` contract, test coverage list.
- [ ] Gate, `npm run build`, commit.

### Task 5: Verify and hand over (main loop)

- [ ] Check in the browser against run 5: 1.305 / 22.0% ZECUSDT, L0 1.404 / 24.9%, `XYZ:GOLD` 4h, an empty scope, bad params, chart deep link. Confirm plans and timings through the app.
- [ ] `reviewer` on Opus over the whole branch; fix; outcome note; push; open PRs in `trading-frontend` and `docs`. No merge.
