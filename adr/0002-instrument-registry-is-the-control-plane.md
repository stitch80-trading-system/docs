# Instrument registry is the control plane

The engine has never had an instrument list. `application.conf:12-13` carries two
topic-pattern arrays — `realtime-topic-patterns` (`raw.binance.klines.*`,
`raw.hyperliquid.klines.*`) and `backtest-topic-patterns` (`hist.binance.klines.*`,
`hist.hyperliquid.klines.*`, `proxy.yahoo.klines.*`) — and the engine processes whatever
topics happen to match, discovered on Kafka metadata refresh. The instrument set is
therefore emergent: a property of whichever producer last ran, with no way to express
"this listing is retired, stop trading it." Phase 5 demonstrated the upside and the
downside in the same breath — 94 listings onboarded with no engine change, and because
nothing declared what should have arrived, four ingestion failures went silent.

We decided a registry in Postgres owns which listings exist, where they trade, and
what they cost. It is published to the compacted topic `config.instruments` and consumed
by the engine as a global store. The engine keeps owning strategy semantics; ADR 0001 is
unchanged and unweakened by this decision. HOCON remains the source of default strategy
parameters, and the registry supplies only (listing, interval)-scoped overrides of those
defaults, layered by the same HOCON `withFallback` merge that exists today. A registry the
engine cannot reach leaves it running on HOCON defaults rather than stopping.

A listing's symbol is not one string but three, and task 5.1b existed because conflating
them produces an empty backfill, never an error. The `seed_symbol` is the research short
name the screener works from (`BTC`). The `api_symbol` is what the venue's own API
expects — `BTCUSDT` on Binance, lowercase `xyz:CL` on Hyperliquid. The `storage_symbol` is
the key TimescaleDB and the config overrides are written against — `BTCUSDT`, uppercase
`XYZ:CL`; this is the same namespace CONTEXT.md's Wire symbol entry already names, folded
here into the three-way vocabulary the registry needs, though CONTEXT.md's own example
there (`xyz:GOLD`) is written in the API's lowercase casing rather than storage casing, a
mismatch being corrected separately. Seventy of the 94 listings differ between seed and
storage symbol, and 24 differ between API and storage symbol by case alone.

Tier is a property of `(listing, interval)`, not of the listing alone, which is why
`universe_member` is one row per interval rather than an `intervals[]` array on the
listing. `XYZ:GOLD` is Tier A at 4h with 1,547 bars and Tier C at 1d with 259 bars — the
same listing, opposite verdicts, because the verdict belongs to the interval's bar count,
not to the asset.

`may_gate_capital` is derived, never asserted: `tier = 'A' AND listing.costs_modelled`. A
Yahoo listing carries `costs_modelled = false` unconditionally, at any bar count, so a
Tier B listing can never gate capital by construction rather than by convention. This
mirrors `backtest-analyzer/ema_wave/registry.py` and the `may_gate_capital` field the
Phase 6 JSON report already emits.

## The ADX overrides

`application.conf:197-239` carries eleven per-symbol overrides, every one setting only
`regime-filter.mode = "ADX"`, every one at `:1d`. Checked against the 94-listing universe:

| Override key | In universe | 1d coverage |
|---|---|---|
| `XYZ:GOLD:1d` | yes | Tier C, 259 bars, 3 signals |
| `XYZ:SILVER:1d` | yes | Tier C, 255 bars, 3 signals |
| `XYZ:CL:1d` | yes | Tier C, 244 bars, 1 signal |
| `XYZ:BRENTOIL:1d` | yes | Tier C, 187 bars, 2 signals |
| `XYZ:COPPER:1d` | yes | Tier C, 236 bars, 1 signal |
| `XYZ:NVDA:1d` | yes | Tier C, 299 bars, 2 signals |
| `XYZ:NATGAS:1d` | no | none |
| `XYZ:EUR:1d` | no | none |
| `XYZ:GBP:1d` | no | none |
| `XYZ:JPY:1d` | no | none |
| `XYZ:DXY:1d` | no | none |

Five keys — `XYZ:NATGAS`, `XYZ:EUR`, `XYZ:GBP`, `XYZ:JPY`, `XYZ:DXY` — reference symbols
absent from the universe with zero bars anywhere in the pipeline; they have no
`universe_member` row to live in and cannot be seeded, so they are dropped from the
registry. They remain in `application.conf` so HOCON behaviour is unchanged; Task 8 makes
`OverrideKeyValidator` report them. The six that survive rest on one to three signals
each, and their `application.conf` comments cite profit factors that Phase 3's True Range
fix and Phase 6's cost model have each since superseded.
`universe_member.overrides_verified = false` marks all six on entry; Phase 7 must
re-derive or drop them before they inform anything else.

This decision does not enable `ema-wave.forward-signals`. It does not change any strategy
parameter. It does not fix F12 or the gap fill (Phase 6 handoff §5) — both remain
deferred until after Phase 7, and the condition already attached to that deferral still
holds: if Phase 7 sweeps trailing-SL modes, F12 and the gap fill must be fixed first.

## Consequences

- Adding a listing becomes a registry edit rather than a producer deployment; the
  engine's topic-pattern subscription stays the data path, and the registry becomes the
  authority on which of those symbols is processed.
- Every backtest can record `universe_version_id`, so any Phase 7 run is reproducible
  against the exact instrument set and override set that was live — which D1 required and
  nothing enforced until now.
- A new failure mode exists: a symbol producing bars but absent from the active universe
  version is now dropped rather than processed. This must be observable, so the engine
  counts it (`registry_unknown_symbol_total`, Task 7) rather than dropping silently.
- Strategy tuning gains an audit trail it did not have. The six carried overrides enter
  the registry already marked unverified — the first time the system has recorded that a
  live tuning parameter is unsupported by current evidence.
