# Phase 4 — Instrument Registry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended)
> or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`)
> syntax for tracking.

**Goal:** Move the instrument set from an emergent property of which Kafka topics happen to exist
into a declared, versioned registry in Postgres, published over a compacted Kafka topic and
consumed by the Signal Engine.

**Architecture:** Postgres holds five tables (`instrument`, `listing`, `screener_run`,
`universe_version`, `universe_member`). A Python publisher reads the one `active` universe version
and writes one Avro record per `(storage_symbol, interval)` to the compacted topic
`config.instruments`. The engine adds a **global store** over that topic and resolves per-instrument
config through a new `ConfigResolver` seam, with HOCON as the default-parameter source underneath.
The registry becomes authoritative for *which instruments exist*; HOCON stays authoritative for
*strategy defaults*, preserving the ADR 0001 boundary.

**Tech Stack:** PostgreSQL 16 / TimescaleDB, Python 3 (stdlib + `psycopg2` where already present),
Kotlin 21 / Kafka Streams (Processor API), Confluent Schema Registry + Avro, `pytest` for the
Python side, JUnit 5 for the Kotlin side.

**Spec:** `docs/plans/2026-09-02-universe-scale-up-plan.md` § "Phase 4 — Instrument registry
(control plane)", as amended by `docs/plans/2026-09-07-phase6-outcome-handoff.md` §4.4 and §8.

---

## Global Constraints

- **JDK.** `export JAVA_HOME=$(/usr/libexec/java_home -v 21)` before *every* gradle invocation.
  The default `java` is 25 and crashes the Kotlin daemon.
- **Branch.** All work on `develop` in each repo. Never commit to `main`/`master`.
- **The Phase 3 golden-file test is the safety net.** `EmaWaveGoldenFileTest` must pass unchanged
  through Tasks 1–8. If it fails, that is the test working — stop and diagnose; do **not**
  regenerate the golden files unless a signal change is intended and explained.
- **Additive migrations only.** Init scripts `001`–`005` run only on an empty volume. Phase 5's
  640,826 rows live in that volume. `docker compose down -v` is forbidden for the whole of Phase 4.
- **No silent defaults.** Every lookup that cannot resolve raises. This is the rule
  `backtest-analyzer/ema_wave/registry.py` was written to enforce and the failure mode that produced
  the four Phase 5 defects.
- **Symbol namespaces are three, not one.** `seed_symbol` (`BTC`), `api_symbol` (`BTCUSDT`,
  `xyz:CL`), `storage_symbol` (`BTCUSDT`, `XYZ:CL`). Never collapse them. `storage_symbol` is what
  appears in `enriched_klines.symbol` and what config override keys match against.
- **Repos touched:** `docs`, `devops`, `backtest-analyzer`, `trading-data-processing-core`. Each has
  its own git history; commit in the repo you changed.

---

## Seed data facts (verified 2026-09-07 — do not re-derive)

| Quantity | Value | Source |
|---|---|---|
| `instrument` rows | 72 distinct `underlying` | `docs/data/universe-2026-09-02-resolved.csv` |
| `listing` rows | 94 venue + 34 yahoo = **128** | resolved CSV + coverage report `data_source='proxy'` |
| `universe_member` rows | **222** | `docs/reports/2026-09-06-phase5-coverage.csv` (one row per symbol×interval) |
| clusters | 40 (`crypto-complex` holds 27) | resolved CSV `cluster` |
| families | crypto 52, equity 24, commodity 12, index 6 | resolved CSV `family` |
| contract types | `PERPETUAL` 49, `TRADIFI_PERPETUAL` 21, `HIP3_PERP` 19, `HL_PERP` 5 | resolved CSV |
| venues | Binance 70, Hyperliquid 24, Yahoo 34 | as above |

Verified invariants the schema encodes as constraints:

- The resolved CSV's 94 `storage_symbol` values match the coverage report's 94 `data_source='venue'`
  symbols **exactly** — zero unmatched in either direction.
- `storage_symbol` is **globally unique** across venue and proxy listings (zero collisions). This is
  the invariant the Phase 5 handoff warns about: `data_source` sits outside the `enriched_klines`
  primary key and that is only safe while symbol spaces stay disjoint. A global `UNIQUE` makes the
  database refuse the state that would silently corrupt the klines table.
- 22 underlyings carry more than one listing; `dual_listed=True` appears on exactly those 44 rows,
  with zero rows flagged dual whose underlying appears once. `underlying` is therefore already
  venue-normalised (Binance `XAU` and Hyperliquid `XYZ:GOLD` share underlying `XAU`).

### The ADX override situation (verified 2026-09-07)

`application.conf:197-239` carries 11 per-symbol overrides, every one setting only
`regime-filter.mode = "ADX"`, every one at `:1d`. Their state:

| Override key | In universe | 1d coverage |
|---|---|---|
| `XYZ:GOLD:1d` | yes | Tier C, 259 bars, **3 signals** |
| `XYZ:SILVER:1d` | yes | Tier C, 255 bars, **3 signals** |
| `XYZ:CL:1d` | yes | Tier C, 244 bars, **1 signal** |
| `XYZ:BRENTOIL:1d` | yes | Tier C, 187 bars, **2 signals** |
| `XYZ:COPPER:1d` | yes | Tier C, 236 bars, **1 signal** |
| `XYZ:NVDA:1d` | yes | Tier C, 299 bars, **2 signals** |
| `XYZ:NATGAS:1d` | **no** | none |
| `XYZ:EUR:1d` | **no** | none |
| `XYZ:GBP:1d` | **no** | none |
| `XYZ:JPY:1d` | **no** | none |
| `XYZ:DXY:1d` | **no** | none |

**Five are dead config** — no listing, no bars anywhere in the pipeline. They have no
`universe_member` row to attach to and cannot be seeded. **Six are live**, and their config comments
cite profit factors ("PF 1.02 → 2.01", "PF 1.95 → 3.69") computed on one to three signals.

Decision taken 2026-09-07: **carry the six, flagged unverified.** `universe_member.overrides_verified`
is the flag. Engine behaviour stays byte-identical for the six; the five dead keys stay in
`application.conf` (so HOCON behaviour is unchanged) and are reported by `OverrideKeyValidator` in
Task 8. ADR 0002 records why five vanish from the registry.

---

## File Structure

### `docs` (repo: `docs`, branch `main`)
- Create: `docs/adr/0002-instrument-registry-is-the-control-plane.md` — the decision record.

### `devops` (branch `develop`)
- Create: `docker/init-scripts/006-instrument-registry.sql` — DDL for five tables + one view.
- Create: `scripts/registry_seed.py` — loads the 2026-09-02 universe into the tables.
- Create: `scripts/registry_publish.py` — active version → compacted `config.instruments`.
- Create: `scripts/screener.py` — venue APIs → seven filters → new `draft` universe version.
- Create: `scripts/registry_db.py` — shared connection + query helpers for the three above.
- Create: `scripts/tests/` — `pytest` suite for the four modules above.
- Create: `scripts/requirements.txt` — `psycopg2-binary`, `confluent-kafka`, `fastavro`, `pytest`.

### `backtest-analyzer` (branch `develop`)
- Modify: `ema_wave/registry.py` — add a Postgres backing store behind the existing `lookup()`.
- Create: `ema_wave/registry_store.py` — the two backing stores (CSV, Postgres) behind one protocol.
- Modify: `tests/test_registry.py` — cover both stores; keep every existing assertion.

### `trading-data-processing-core` (branch `develop`)
- Create: `src/main/resources/avro/InstrumentConfig.avsc` — the `config.instruments` value schema.
- Create: `src/main/kotlin/com/stitch80/processing/config/ConfigResolver.kt` — the seam.
- Create: `src/main/kotlin/com/stitch80/processing/config/RegistryConfigResolver.kt` — global-store-backed.
- Create: `src/main/kotlin/com/stitch80/processing/kafka/RegistryStoreProcessor.kt` — global store writer.
- Modify: `src/main/kotlin/com/stitch80/processing/topology/IndicatorProcessor.kt` — take a
  `ConfigResolver` instead of `AppConfig` for EMA Wave config; add cache invalidation.
- Modify: `src/main/kotlin/com/stitch80/processing/Main.kt` — add the global store to the topology.
- Modify: `src/main/kotlin/com/stitch80/processing/kafka/TopicManager.kt` — support compacted topics.
- Modify: `src/main/kotlin/com/stitch80/processing/kafka/OverrideKeyValidator.kt` — validate against
  the registry when it is enabled.
- Modify: `src/main/resources/application.conf` — add the `registry` block.
- Modify: `src/main/kotlin/com/stitch80/processing/config/AppConfig.kt` — parse the `registry` block.
- Create: tests under `src/test/kotlin/com/stitch80/processing/config/` and `.../kafka/`.

---

## Task 1: ADR 0002 — the registry is the control plane

**Files:**
- Create: `docs/adr/0002-instrument-registry-is-the-control-plane.md`

**Interfaces:**
- Consumes: nothing.
- Produces: the vocabulary every later task cites — the three symbol namespaces, `may_gate_capital`
  as a derived property, and the `overrides_verified` flag.

- [ ] **Step 1: Write the ADR**

Follow the house style of `docs/adr/0001-signal-engine-is-source-of-truth.md`: a prose statement of
the problem and the decision, then a `## Consequences` bullet list. No template headings
("Status/Context/Decision") — 0001 does not use them.

The ADR must state, in prose:

1. **The problem.** The engine has never had an instrument list. `application.conf:12-13` carries
   two topic-pattern arrays (`raw.binance.klines.*`, `hist.*`, `proxy.yahoo.klines.*`) and the
   engine processes whatever topics match, discovered on Kafka metadata refresh. The instrument set
   is therefore *emergent* — a property of which producer last ran — and there is no way to express
   "this listing is retired, stop trading it." Phase 5 demonstrated the upside (94 listings needed
   no engine change) and the downside in the same breath (nothing declared what should have arrived,
   so four ingestion failures were silent).

2. **The decision.** A registry in Postgres owns *which instruments exist, where they trade, and
   what they cost*. It is published to the compacted topic `config.instruments` and consumed by the
   engine as a global store. The engine keeps owning *strategy semantics* (ADR 0001 is unchanged and
   unweakened): HOCON remains the source of default strategy parameters, and the registry supplies
   only per-instrument *overrides* of those defaults, layered by the same HOCON `withFallback`
   merge that exists today. A registry that could not be reached leaves the engine running on HOCON
   defaults rather than stopping.

3. **Three symbol namespaces, not one.** Record all three with an example, and record *why*: task
   5.1b existed because the research short name (`BTC`), the venue API symbol (`BTCUSDT`, and
   lowercase `xyz:CL` on Hyperliquid) and the storage symbol (`BTCUSDT`, uppercase `XYZ:CL`) are
   three different strings, and 70 of 94 listings differ between seed and storage while 24 differ
   between API and storage by case alone. A wrong one produces an empty backfill, not an error.

4. **Tier is a property of `(listing, interval)`,** which is why `universe_member` is one row per
   interval rather than an `intervals[]` array. `XYZ:GOLD` is Tier A at 4h with 1,547 bars and
   Tier C at 1d with 259.

5. **`may_gate_capital` is derived, never asserted:** `tier = 'A' AND listing.costs_modelled`. A
   Yahoo listing carries `costs_modelled = false` unconditionally, at any bar count, so Tier B can
   never gate capital by construction rather than by convention. This mirrors
   `backtest-analyzer/ema_wave/registry.py` and the `may_gate_capital` field already emitted in the
   Phase 6 JSON report.

6. **The ADX overrides are carried unverified, and five of eleven are dropped.** Reproduce the table
   from this plan's "ADX override situation" section. State plainly: five keys reference symbols
   absent from the 94-listing universe with zero bars anywhere, so they have no row to live in; the
   six that survive rest on one to three signals each, and their `application.conf` comments cite
   profit factors that Phase 3's True Range fix and Phase 6's cost model have each superseded.
   `universe_member.overrides_verified = false` marks all six. Phase 7 must re-derive or drop them.
   The five dead keys remain in `application.conf` so HOCON behaviour is unchanged; Task 8 makes
   `OverrideKeyValidator` report them.

7. **What this does not do.** It does not enable `ema-wave.forward-signals`. It does not change any
   strategy parameter. It does not fix F12 or the gap fill (Phase 6 handoff §5) — those remain
   deferred until after Phase 7, and the condition attached to that deferral still holds: if Phase 7
   sweeps trailing-SL modes, F12 and the gap fill must be fixed first.

`## Consequences` must include, at minimum:

- Adding an instrument becomes a registry edit rather than a producer deployment; the engine's
  topic-pattern subscription stays as the *data* path, and the registry becomes the *authority* on
  which of those symbols is processed.
- Every backtest can record `universe_version_id`, so any Phase 7 run is reproducible against the
  exact instrument set and override set that was live — which D1 required and nothing enforced.
- A new failure mode is created: a symbol producing bars but absent from the active universe version
  is now dropped rather than processed. This must be observable, so the engine counts it
  (`registry_unknown_symbol_total`, Task 7) rather than dropping silently.
- Strategy tuning gains an audit trail it did not have. The six carried overrides enter the registry
  already marked unverified, which is the first time the system has recorded that a live tuning
  parameter is unsupported by current evidence.

- [ ] **Step 2: Verify the ADR against the facts**

Run each check and confirm the ADR's claim matches:

```bash
cd /Users/stitch80/TradingSystem
grep -n "topic-patterns" trading-data-processing-core/src/main/resources/application.conf
grep -c "" docs/reports/2026-09-06-phase5-coverage.csv   # expect 223 (222 rows + header)
```

Expected: two `*-topic-patterns` lines and no `symbols = [...]` list anywhere; `223`.

- [ ] **Step 3: Commit**

```bash
cd /Users/stitch80/TradingSystem/docs
git add adr/0002-instrument-registry-is-the-control-plane.md
git commit -m "ADR 0002: the instrument registry is the control plane

Records the boundary with ADR 0001, the three symbol namespaces, tier as a
property of (listing, interval), may_gate_capital as derived, and the decision
to carry six ADX overrides unverified while five dead keys are dropped."
```

---

## Task 2: Migration 006 — the registry schema

**Files:**
- Create: `devops/docker/init-scripts/006-instrument-registry.sql`
- Create: `devops/scripts/tests/test_migration_006.py`
- Create: `devops/scripts/requirements.txt`

**Interfaces:**
- Consumes: nothing.
- Produces: tables `instrument`, `listing`, `screener_run`, `universe_version`, `universe_member`
  and view `active_universe`. Column names below are relied on verbatim by Tasks 3–7.

- [ ] **Step 1: Write the migration**

Create `devops/docker/init-scripts/006-instrument-registry.sql`. Follow the house style of
`005-add-data-source.sql`: a header comment explaining *why*, then idempotent DDL
(`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`).

```sql
-- 006-instrument-registry.sql
--
-- The instrument registry (control plane). See docs/adr/0002.
--
-- Until now the engine's instrument set has been emergent: application.conf carries
-- topic PATTERNS, not a symbol list, so the engine processed whatever topics existed.
-- These tables make the set declared and versioned, so a backtest can record exactly
-- which instruments and which strategy overrides were live when it ran.
--
-- Additive and idempotent: safe to apply by hand to a running stack. It creates only
-- new objects and alters nothing that exists. Init scripts 001-005 run only on an empty
-- volume, and the volume currently holds Phase 5's 640,826 rows -- so this script is
-- applied manually (see devops/README.md) rather than by recreating the container.

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- instrument: the asset itself, independent of where it trades. 72 rows.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS instrument (
    id           SERIAL PRIMARY KEY,
    underlying   TEXT NOT NULL UNIQUE,
    family       TEXT NOT NULL,
    cluster_id   TEXT NOT NULL,
    display_name TEXT NOT NULL,
    -- Five families, not the four CONTEXT.md lists. The venue universe has four;
    -- 'forex' exists only among the Yahoo proxies (DXY, EUR, GBP, JPY -- ~3,000 daily
    -- bars each, Tier B, no venue listing anywhere). The constraint describes the data
    -- rather than the aspiration; those four can never gate capital regardless, because
    -- their listings carry costs_modelled = false.
    CONSTRAINT instrument_family_ck
        CHECK (family IN ('crypto', 'equity', 'commodity', 'index', 'forex'))
);

COMMENT ON COLUMN instrument.underlying IS
    'Venue-normalised asset name: BTC, XAU, NVDA. Binance XAUUSDT and Hyperliquid '
    'XYZ:GOLD share underlying XAU.';
COMMENT ON COLUMN instrument.cluster_id IS
    'Correlation group at rho >= 0.7 over 136 days. 40 distinct; crypto-complex holds 27. '
    'Standalone names use the form standalone:NVDA.';

-- ─────────────────────────────────────────────────────────────────────────────
-- listing: one underlying on one venue. 94 venue + 34 yahoo = 128 rows.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS listing (
    id             SERIAL PRIMARY KEY,
    instrument_id  INTEGER NOT NULL REFERENCES instrument(id),
    venue          TEXT NOT NULL,
    seed_symbol    TEXT,
    api_symbol     TEXT NOT NULL,
    storage_symbol TEXT NOT NULL,
    contract_type  TEXT,
    hip3_dex       TEXT,
    fee_bps        NUMERIC(8,3),
    funding_apr    NUMERIC(8,3),
    funding_sd     NUMERIC(8,3),
    is_primary     BOOLEAN NOT NULL DEFAULT FALSE,
    costs_modelled BOOLEAN NOT NULL,
    CONSTRAINT listing_venue_ck
        CHECK (venue IN ('binance', 'hyperliquid', 'yahoo')),
    -- storage_symbol is globally unique, not unique per venue. enriched_klines has
    -- primary key (symbol, interval, open_time) with data_source OUTSIDE it, so two
    -- listings sharing a storage symbol would silently overwrite each other's bars.
    -- Verified disjoint 2026-09-07: zero collisions across all 128 listings.
    CONSTRAINT listing_storage_symbol_uq UNIQUE (storage_symbol),
    -- A listing either has a full cost model or none at all. Yahoo proxies carry
    -- costs_modelled = false and null costs, which is what makes Tier B unable to
    -- gate capital by construction rather than by convention.
    CONSTRAINT listing_costs_ck CHECK (
        (costs_modelled
             AND fee_bps IS NOT NULL
             AND funding_apr IS NOT NULL
             AND funding_sd IS NOT NULL)
        OR
        (NOT costs_modelled
             AND fee_bps IS NULL
             AND funding_apr IS NULL
             AND funding_sd IS NULL)
    ),
    CONSTRAINT listing_yahoo_costs_ck
        CHECK (venue <> 'yahoo' OR costs_modelled = FALSE)
);

CREATE INDEX IF NOT EXISTS listing_instrument_idx ON listing (instrument_id);

COMMENT ON COLUMN listing.seed_symbol IS
    'The research short name: BTC, GOLD. Null for yahoo listings, which have no seed row. '
    'Differs from storage_symbol on 70 of 94 venue listings.';
COMMENT ON COLUMN listing.api_symbol IS
    'What the venue API expects: BTCUSDT for Binance, lowercase xyz:CL for Hyperliquid, '
    'GC=F for Yahoo. Differs from storage_symbol by case on all 24 Hyperliquid listings.';
COMMENT ON COLUMN listing.storage_symbol IS
    'What lands in enriched_klines.symbol and what config override keys match against: '
    'BTCUSDT, uppercase XYZ:CL, GOLD. The only one of the three that is globally unique.';

-- ─────────────────────────────────────────────────────────────────────────────
-- screener_run: one monthly screening job.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS screener_run (
    id       TEXT PRIMARY KEY,
    run_at   TIMESTAMPTZ NOT NULL,
    filters  JSONB NOT NULL,
    screened INTEGER NOT NULL,
    passed   INTEGER NOT NULL
);

-- ─────────────────────────────────────────────────────────────────────────────
-- universe_version: an immutable snapshot. Exactly one is active.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS universe_version (
    id              SERIAL PRIMARY KEY,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    screener_run_id TEXT REFERENCES screener_run(id),
    status          TEXT NOT NULL,
    notes           TEXT,
    CONSTRAINT universe_version_status_ck
        CHECK (status IN ('draft', 'active', 'retired'))
);

-- At most one active version, enforced by the database rather than by the publisher.
-- The publisher reads "the active version"; two of them is not a state it can resolve.
CREATE UNIQUE INDEX IF NOT EXISTS universe_version_one_active_uq
    ON universe_version ((status)) WHERE status = 'active';

-- ─────────────────────────────────────────────────────────────────────────────
-- universe_member: one row per (version, listing, interval). 222 rows for v1.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS universe_member (
    version_id         INTEGER NOT NULL REFERENCES universe_version(id) ON DELETE CASCADE,
    listing_id         INTEGER NOT NULL REFERENCES listing(id),
    interval           TEXT NOT NULL,
    tier               CHAR(1) NOT NULL,
    bar_count          INTEGER NOT NULL,
    first_bar_at       TIMESTAMPTZ,
    signal_count       INTEGER,
    strategy_overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
    overrides_verified BOOLEAN NOT NULL DEFAULT FALSE,
    enabled            BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (version_id, listing_id, interval),
    CONSTRAINT universe_member_tier_ck CHECK (tier IN ('A', 'B', 'C')),
    CONSTRAINT universe_member_bar_count_ck CHECK (bar_count >= 0)
);

CREATE INDEX IF NOT EXISTS universe_member_version_idx
    ON universe_member (version_id) WHERE enabled;

COMMENT ON TABLE universe_member IS
    'One row per interval, never an intervals[] array: tier is a property of '
    '(listing, interval). XYZ:GOLD is Tier A at 4h with 1547 bars and Tier C at 1d '
    'with 259.';
COMMENT ON COLUMN universe_member.bar_count IS
    'Stored, not derived at read time. Comes from the Phase 5 coverage report, which '
    'makes the tier auditable rather than asserted and turns Tier C -> A promotion '
    'into a query.';
COMMENT ON COLUMN universe_member.overrides_verified IS
    'FALSE means strategy_overrides is carried forward without current supporting '
    'evidence. All six overrides seeded in v1 are unverified: their application.conf '
    'profit factors were computed on 1-3 signals and predate both the Phase 3 True '
    'Range fix and the Phase 6 cost model. See docs/adr/0002.';

-- ─────────────────────────────────────────────────────────────────────────────
-- active_universe: the publisher's and the frontend's read model.
-- may_gate_capital is DERIVED here and nowhere else.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW active_universe AS
SELECT
    uv.id                AS version_id,
    i.underlying,
    i.family,
    i.cluster_id,
    i.display_name,
    l.id                 AS listing_id,
    l.venue,
    l.seed_symbol,
    l.api_symbol,
    l.storage_symbol,
    l.contract_type,
    l.hip3_dex,
    l.fee_bps,
    l.funding_apr,
    l.funding_sd,
    l.is_primary,
    l.costs_modelled,
    um.interval,
    um.tier,
    um.bar_count,
    um.first_bar_at,
    um.signal_count,
    um.strategy_overrides,
    um.overrides_verified,
    um.enabled,
    (um.tier = 'A' AND l.costs_modelled) AS may_gate_capital
FROM universe_version uv
JOIN universe_member um ON um.version_id = uv.id
JOIN listing         l  ON l.id = um.listing_id
JOIN instrument      i  ON i.id = l.instrument_id
WHERE uv.status = 'active';

COMMIT;
```

- [ ] **Step 2: Write the failing test**

Create `devops/scripts/requirements.txt`:

```
psycopg2-binary>=2.9
confluent-kafka>=2.3
fastavro>=1.9
pytest>=8.0
```

Create `devops/scripts/tests/test_migration_006.py`. It applies the migration to a scratch
**database** (not a scratch container — the running stack must not be disturbed) and asserts the
constraints actually bite. Every constraint test must use a fixture that is non-degenerate in the
dimension it pins.

```python
"""
Applies 006-instrument-registry.sql to a throwaway database inside the running
TimescaleDB container and asserts each constraint refuses the state it exists to
refuse. A constraint with no test that violates it is an assertion, not a constraint.
"""
import os
import pathlib
import subprocess
import uuid

import psycopg2
import pytest

MIGRATION = pathlib.Path(__file__).resolve().parents[2] / 'docker' / 'init-scripts' / '006-instrument-registry.sql'
ADMIN_DSN = os.environ.get(
    'REGISTRY_ADMIN_DSN',
    'postgresql://trading:trading@localhost:5432/trading_data',
)


@pytest.fixture(scope='module')
def scratch_db():
    """A fresh database per test module. Never touches trading_data's own tables."""
    name = f'registry_test_{uuid.uuid4().hex[:12]}'
    admin = psycopg2.connect(ADMIN_DSN)
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(f'CREATE DATABASE {name}')
    dsn = ADMIN_DSN.rsplit('/', 1)[0] + '/' + name
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(MIGRATION.read_text())
    yield conn
    conn.close()
    with admin.cursor() as cur:
        cur.execute(f'DROP DATABASE {name}')
    admin.close()


@pytest.fixture
def clean(scratch_db):
    with scratch_db.cursor() as cur:
        cur.execute('TRUNCATE universe_member, universe_version, screener_run, listing, instrument RESTART IDENTITY CASCADE')
    return scratch_db


def _instrument(conn, underlying='BTC', family='crypto'):
    with conn.cursor() as cur:
        cur.execute(
            'INSERT INTO instrument (underlying, family, cluster_id, display_name) '
            'VALUES (%s, %s, %s, %s) RETURNING id',
            (underlying, family, 'crypto-complex', underlying),
        )
        return cur.fetchone()[0]


def _listing(conn, instrument_id, storage_symbol, venue='binance', costs=True):
    with conn.cursor() as cur:
        cur.execute(
            'INSERT INTO listing (instrument_id, venue, seed_symbol, api_symbol, '
            'storage_symbol, contract_type, fee_bps, funding_apr, funding_sd, '
            'is_primary, costs_modelled) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id',
            (instrument_id, venue, 'BTC', storage_symbol, storage_symbol, 'PERPETUAL',
             10 if costs else None, 9.3 if costs else None, 2 if costs else None,
             True, costs),
        )
        return cur.fetchone()[0]


def test_migration_is_idempotent(scratch_db):
    """Applied twice, it must not raise -- it is hand-applied to a live database."""
    with scratch_db.cursor() as cur:
        cur.execute(MIGRATION.read_text())


def test_storage_symbol_is_globally_unique_across_venues(clean):
    """
    Not unique-per-venue. enriched_klines keys on (symbol, interval, open_time) with
    data_source outside the key, so two venues sharing a storage symbol silently
    overwrite each other. The fixture deliberately uses two DIFFERENT venues and two
    DIFFERENT instruments -- a same-venue fixture would pass under a weaker constraint.
    """
    btc = _instrument(clean, 'BTC')
    eth = _instrument(clean, 'ETH')
    _listing(clean, btc, 'SHARED', venue='binance')
    with pytest.raises(psycopg2.errors.UniqueViolation):
        _listing(clean, eth, 'SHARED', venue='hyperliquid')


def test_costs_modelled_true_requires_all_three_costs(clean):
    btc = _instrument(clean, 'BTC')
    with clean.cursor() as cur:
        with pytest.raises(psycopg2.errors.CheckViolation):
            cur.execute(
                'INSERT INTO listing (instrument_id, venue, api_symbol, storage_symbol, '
                'costs_modelled, fee_bps, funding_apr, funding_sd) '
                "VALUES (%s, 'binance', 'X', 'X', TRUE, 10, 9.3, NULL)",
                (btc,),
            )


def test_costs_modelled_false_forbids_any_cost(clean):
    btc = _instrument(clean, 'BTC')
    with clean.cursor() as cur:
        with pytest.raises(psycopg2.errors.CheckViolation):
            cur.execute(
                'INSERT INTO listing (instrument_id, venue, api_symbol, storage_symbol, '
                'costs_modelled, fee_bps, funding_apr, funding_sd) '
                "VALUES (%s, 'yahoo', 'GC=F', 'GOLD', FALSE, 10, NULL, NULL)",
                (btc,),
            )


def test_yahoo_may_never_carry_costs(clean):
    """Tier B cannot gate capital by construction, not by convention."""
    btc = _instrument(clean, 'BTC')
    with clean.cursor() as cur:
        with pytest.raises(psycopg2.errors.CheckViolation):
            cur.execute(
                'INSERT INTO listing (instrument_id, venue, api_symbol, storage_symbol, '
                'costs_modelled, fee_bps, funding_apr, funding_sd) '
                "VALUES (%s, 'yahoo', 'GC=F', 'GOLD', TRUE, 10, 9.3, 2)",
                (btc,),
            )


def test_only_one_active_universe_version(clean):
    with clean.cursor() as cur:
        cur.execute("INSERT INTO universe_version (status) VALUES ('active')")
        with pytest.raises(psycopg2.errors.UniqueViolation):
            cur.execute("INSERT INTO universe_version (status) VALUES ('active')")


def test_many_drafts_and_retired_are_allowed(clean):
    """The partial index must constrain 'active' only -- a fixture with one row each
    would pass even if the index were unconditional."""
    with clean.cursor() as cur:
        cur.execute("INSERT INTO universe_version (status) VALUES ('draft'), ('draft'), ('retired'), ('retired')")
        cur.execute("SELECT count(*) FROM universe_version")
        assert cur.fetchone()[0] == 4


def test_may_gate_capital_is_tier_a_and_costs_modelled(clean):
    """
    Four combinations, not one: the view's AND must be exercised on both sides.
    A Tier A proxy must be false -- that is the whole point of the derivation.
    """
    btc = _instrument(clean, 'BTC')
    venue_l = _listing(clean, btc, 'BTCUSDT', venue='binance', costs=True)
    proxy_l = _listing(clean, btc, 'BTC', venue='yahoo', costs=False)
    with clean.cursor() as cur:
        cur.execute("INSERT INTO universe_version (status) VALUES ('active') RETURNING id")
        vid = cur.fetchone()[0]
        cur.executemany(
            'INSERT INTO universe_member (version_id, listing_id, interval, tier, bar_count) '
            'VALUES (%s, %s, %s, %s, %s)',
            [(vid, venue_l, '1d', 'A', 2554), (vid, venue_l, '4h', 'C', 300),
             (vid, proxy_l, '1d', 'A', 2690), (vid, proxy_l, '4h', 'B', 100)],
        )
        cur.execute(
            'SELECT storage_symbol, interval, may_gate_capital FROM active_universe '
            'ORDER BY storage_symbol, interval'
        )
        assert cur.fetchall() == [
            ('BTC', '1d', False),      # Tier A but proxy -> false
            ('BTC', '4h', False),
            ('BTCUSDT', '1d', True),   # the only true case
            ('BTCUSDT', '4h', False),  # venue but Tier C -> false
        ]


def test_active_universe_excludes_non_active_versions(clean):
    btc = _instrument(clean, 'BTC')
    lid = _listing(clean, btc, 'BTCUSDT')
    with clean.cursor() as cur:
        cur.execute("INSERT INTO universe_version (status) VALUES ('draft') RETURNING id")
        draft = cur.fetchone()[0]
        cur.execute(
            'INSERT INTO universe_member (version_id, listing_id, interval, tier, bar_count) '
            'VALUES (%s, %s, %s, %s, %s)', (draft, lid, '1d', 'A', 2554))
        cur.execute('SELECT count(*) FROM active_universe')
        assert cur.fetchone()[0] == 0
```

- [ ] **Step 3: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_migration_006.py -v
```

Expected: collection succeeds, every test FAILS or ERRORs — the migration file does not exist yet if
you are doing this in strict order, or the constraints are missing if the SQL is incomplete.

- [ ] **Step 4: Apply the migration and run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pip install -r scripts/requirements.txt
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_migration_006.py -v
```

Expected: 9 passed.

- [ ] **Step 5: Apply the migration to the real database**

The stack is running with Phase 5's 640,826 rows. Apply by hand — do not recreate the container.

```bash
docker exec -i timescaledb psql -U trading -d trading_data < /Users/stitch80/TradingSystem/devops/docker/init-scripts/006-instrument-registry.sql
```

Verify, and confirm nothing existing was touched:

```bash
docker exec timescaledb psql -U trading -d trading_data -c "\dt" -c "SELECT count(*) FROM enriched_klines_backtest"
```

Expected: the five new tables listed alongside the existing ones, and the backtest row count
unchanged at 640,826.

- [ ] **Step 6: Document the hand-apply procedure**

Add a section to `devops/README.md` near the existing init-scripts guidance:

```markdown
### Applying a migration to a running stack

Init scripts `001`–`005` run only on an empty volume. From `006` onward, scripts are
additive and idempotent, and are applied by hand so the volume's data survives:

    docker exec -i timescaledb psql -U trading -d trading_data < docker/init-scripts/006-instrument-registry.sql

`docker compose down -v` destroys the backfill (640,826 rows as of Phase 5) and is not
a migration strategy. Every script from `006` on must be safe to run twice.
```

- [ ] **Step 7: Commit**

```bash
cd /Users/stitch80/TradingSystem/devops
git add docker/init-scripts/006-instrument-registry.sql scripts/tests/test_migration_006.py scripts/requirements.txt README.md
git commit -m "Add the instrument registry schema

Five tables and one view. storage_symbol is globally unique because
enriched_klines keeps data_source outside its primary key; may_gate_capital is
derived in the active_universe view as (tier = 'A' AND costs_modelled) so a
proxy listing can never gate capital at any bar count.

Additive and idempotent: applied by hand to the running stack, since the volume
holds Phase 5's backfill."
```

---

## Task 3: Seed loader — the 2026-09-02 universe

**Files:**
- Create: `devops/scripts/registry_db.py`
- Create: `devops/scripts/registry_seed.py`
- Create: `devops/scripts/tests/test_registry_seed.py`

**Interfaces:**
- Consumes: the Task 2 schema.
- Produces:
  - `registry_db.connect(dsn: str | None = None) -> psycopg2.extensions.connection` — reads
    `REGISTRY_DSN`, defaulting to `postgresql://trading:trading@localhost:5432/trading_data`.
  - `registry_seed.load_seed_rows(resolved_csv: Path, coverage_csv: Path, instruments_py: Path) -> SeedData`
    where `SeedData` is a frozen dataclass with fields `instruments: list[dict]`,
    `listings: list[dict]`, `members: list[dict]`, `overrides: dict[tuple[str, str], dict]`.
  - `registry_seed.seed(conn, data: SeedData, screener_run_id: str, activate: bool) -> int`
    returning the new `universe_version.id`.

- [ ] **Step 1: Write `registry_db.py`**

```python
"""Shared Postgres access for the registry scripts. Stdlib + psycopg2 only."""
import os

import psycopg2

DEFAULT_DSN = 'postgresql://trading:trading@localhost:5432/trading_data'


def connect(dsn: str | None = None):
    """
    Opens a connection with autocommit OFF: every registry write is a transaction,
    because a half-seeded universe version is worse than none (the publisher would
    read it and the engine would act on it).
    """
    return psycopg2.connect(dsn or os.environ.get('REGISTRY_DSN', DEFAULT_DSN))
```

- [ ] **Step 2: Write the failing tests**

Create `devops/scripts/tests/test_registry_seed.py`. Reuse the `scratch_db` fixture pattern from
Task 2 (extract it into `devops/scripts/tests/conftest.py` so both modules share one copy — this
is the "express the rule once" lesson from the Phase 6 handoff §7).

The tests must pin, at minimum:

```python
def test_seeds_the_verified_row_counts(seeded):
    """72 instruments, 128 listings, 222 members. These are facts, not estimates."""
    counts = seeded['counts']
    assert counts['instrument'] == 72
    assert counts['listing'] == 128
    assert counts['universe_member'] == 222


def test_every_coverage_row_becomes_a_member(seeded):
    """
    Totality, in the direction that matters. A loader that silently skipped rows it
    could not map would produce a smaller, plausible-looking universe -- exactly the
    Phase 5 failure shape. Assert on the SET, not the count.
    """
    assert seeded['unmapped_coverage_rows'] == []


def test_venue_listings_carry_all_three_symbol_namespaces(seeded):
    """70 of 94 differ between seed and storage; 24 differ between api and storage."""
    rows = seeded['listings_by_storage']
    assert rows['BTCUSDT']['seed_symbol'] == 'BTC'
    assert rows['BTCUSDT']['api_symbol'] == 'BTCUSDT'
    assert rows['XYZ:CL']['seed_symbol'] == 'XYZ:CL'   # all 19 HIP3 rows: seed == storage
    assert rows['XYZ:CL']['api_symbol'] == 'xyz:CL'      # lowercase on the wire
    assert rows['XYZ:CL']['storage_symbol'] == 'XYZ:CL'  # uppercase in the database


def test_yahoo_listings_carry_no_costs_and_never_gate_capital(seeded):
    """34 proxy listings. costs_modelled false, all three cost columns null."""
    yahoo = [r for r in seeded['listings'] if r['venue'] == 'yahoo']
    assert len(yahoo) == 34
    assert all(not r['costs_modelled'] for r in yahoo)
    assert all(r['fee_bps'] is None for r in yahoo)
    assert seeded['may_gate_capital_by_venue']['yahoo'] == 0


def test_six_overrides_are_seeded_all_unverified(seeded):
    """
    Six, not eleven: XYZ:NATGAS, XYZ:EUR, XYZ:GBP, XYZ:JPY and XYZ:DXY have no listing
    in the 94-name universe and no bars anywhere, so they have no row to attach to.
    """
    ov = seeded['overrides_seeded']
    assert set(ov) == {
        ('XYZ:GOLD', '1d'), ('XYZ:SILVER', '1d'), ('XYZ:CL', '1d'),
        ('XYZ:BRENTOIL', '1d'), ('XYZ:COPPER', '1d'), ('XYZ:NVDA', '1d'),
    }
    assert all(v['strategy_overrides'] == {'regime_filter': {'mode': 'ADX'}} for v in ov.values())
    assert all(v['overrides_verified'] is False for v in ov.values())


def test_every_other_member_has_empty_overrides(seeded):
    assert seeded['members_with_overrides'] == 6


def test_dead_override_keys_are_reported_not_silently_dropped(seed_result):
    """The loader must NAME what it could not seed. Dropping five keys quietly is the
    silent-failure class this project has hit four times."""
    assert sorted(seed_result.skipped_overrides) == [
        'XYZ:DXY:1d', 'XYZ:EUR:1d', 'XYZ:GBP:1d', 'XYZ:JPY:1d', 'XYZ:NATGAS:1d',
    ]


def test_tier_distribution_matches_the_coverage_report(seeded):
    """4h: A=79 C=15. 1d: A=33 B=34 C=61."""
    assert seeded['tier_counts'] == {
        ('4h', 'A'): 79, ('4h', 'C'): 15,
        ('1d', 'A'): 33, ('1d', 'B'): 34, ('1d', 'C'): 61,
    }


def test_seeding_twice_is_refused_not_duplicated(scratch_db, seed_data):
    """
    A second seed of the same screener_run_id must raise, not create a second active
    version. The one-active index would catch it, but the loader must fail with a
    message that says what to do.
    """
    with pytest.raises(registry_seed.AlreadySeeded):
        registry_seed.seed(scratch_db, seed_data, 'sr_2026_09_02', activate=True)
```

- [ ] **Step 3: Run the tests to verify they fail**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_registry_seed.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'registry_seed'`.

- [ ] **Step 4: Write `registry_seed.py`**

Requirements, in full:

**Inputs.** Three files, all paths overridable by CLI flag:
- `docs/data/universe-2026-09-02-resolved.csv` (94 venue listings, the full resolved columns)
- `docs/reports/2026-09-06-phase5-coverage.csv` (222 rows: symbol, interval, data_source, family,
  bars, first_bar, signals, tier)
- `data-downloader/instruments.py` (the Yahoo mapping — import it with `importlib.util`, do not
  copy the list; a copy is failure shape #1 from the Phase 6 handoff §7)

**`instrument` rows (72 + up to 15 synthesised).** One per distinct `underlying` in the resolved
CSV. `family` and `cluster_id` from the same row. `display_name` from `instruments.py`'s
`description` where the underlying resolves to an entry, else the `underlying` itself. Never guess a
display name.

**Family for proxy rows comes from `instruments.py`, never from the coverage report.** Verified
2026-09-07: the coverage report's `family` column is the **empty string on all 34 proxy rows**. Map
`instruments.py`'s `category` as `stock → equity`, `index → index`, `commodity → commodity`,
`forex → forex`. A loader that read family from the coverage report would insert 34 empty strings and
trip `instrument_family_ck` — or, worse, would have inserted them silently had the constraint been
looser.

**`listing` rows (128).**
- 94 from the resolved CSV: `seed_symbol` ← `seed_wire_symbol`, `api_symbol` ← `api_symbol`,
  `storage_symbol` ← `storage_symbol`, `contract_type`, `hip3_dex` (empty string → `NULL`),
  `fee_bps` ← `fee_bps_roundtrip`, `funding_apr` ← `funding_apr_pct`, `funding_sd`, `is_primary`
  (`'True'` → `True`), `costs_modelled = True`, `venue` lowercased.
- 34 from the coverage report's `data_source='proxy'` symbols. For each, resolve the instrument:
  look up the symbol in `instruments.py` by `hl_coin` to get its `yfinance` ticker, then find the
  underlying by checking whether `XYZ:<hl_coin>` or `<hl_coin>` is a known `storage_symbol` in the
  resolved CSV. **23 of 34 resolve to an existing underlying; only 11 are genuinely new**
  (`AMD`, `BABA`, `DXY`, `EUR`, `GBP`, `JP225`, `JPY`, `NFLX`, `ORCL`, `SMALL2000`, `TSM`).
  Note the resolution must check **three** storage-symbol forms, not two: `XYZ:<hl_coin>`,
  `<hl_coin>`, **and `<hl_coin>USDT`**. `COIN`, `CRCL`, `MSFT` and `NATGAS` exist as Binance
  `TRADIFI_PERPETUAL` listings (`COINUSDT`, `CRCLUSDT`, `MSFTUSDT`, `NATGASUSDT`) and are invisible
  to a two-form check; synthesising them again violates `instrument.underlying`'s UNIQUE constraint.
  Expected `instrument` count is therefore **83**, not 87 — for these, create the `instrument` row from `instruments.py`'s
  `hl_coin` as underlying, `category` mapped to family (`stock` → `equity`), `description` as
  display name, and `cluster_id = f'standalone:{hl_coin}'`. Record every such synthesised
  instrument in the return value so the operator sees it. `seed_symbol = None`,
  `api_symbol` ← the `yfinance` ticker, `storage_symbol` ← `hl_coin`, `contract_type = None`,
  `costs_modelled = False`, all three cost columns `None`.

**`screener_run`.** One row, `id = 'sr_2026_09_02'`, `run_at = '2026-09-02T00:00:00Z'`,
`screened = 254`, `passed = 94`, and `filters` the JSON object from the plan's example row:
`{"min_oi_usd": 10000000, "min_history_days": 120, "max_abs_funding_apr": 12,
"min_efficiency_ratio": 0.20, "min_vol_usd_24h": 10000000, "max_funding_sd": 35,
"max_ann_vol_pct": 160, "exclude_hourly_funding": true}`.

**`universe_version`.** One row, `screener_run_id = 'sr_2026_09_02'`,
`status = 'active'` when `activate=True` else `'draft'`, `notes` naming this plan.

**`universe_member` rows (222).** One per coverage row. `listing_id` by `storage_symbol` —
`data_source='venue'` symbols match venue listings, `data_source='proxy'` symbols match yahoo
listings. `tier` ← the coverage `tier` column with the `'Tier '` prefix stripped (`'Tier A'` →
`'A'`). `bar_count` ← `bars`, `first_bar_at` ← `first_bar`, `signal_count` ← `signals`.
`enabled = True` for all. **If any coverage row fails to map to a listing, raise** — do not skip.

**Overrides.** Parse the live keys out of `application.conf` rather than hardcoding them, so the
loader stays correct if the file changes. HOCON is not JSON and there is no HOCON parser in this
Python environment, but the `overrides` block is regular enough to extract with two regexes. This is
verified working — it returns exactly the eleven keys:

```python
import re
txt = open(app_conf_path).read()
m = re.search(r'\n(\s*)overrides\s*\{\n(.*?)\n\1\}', txt, re.S)
keys = re.findall(r'^\s*"([^"]+)"\s*\{', m.group(2), re.M) if m else []
# -> ['XYZ:GOLD:1d', 'XYZ:SILVER:1d', 'XYZ:CL:1d', 'XYZ:BRENTOIL:1d', 'XYZ:COPPER:1d',
#     'XYZ:NATGAS:1d', 'XYZ:EUR:1d', 'XYZ:GBP:1d', 'XYZ:JPY:1d', 'XYZ:DXY:1d', 'XYZ:NVDA:1d']
```

**Assert the extraction found eleven keys and raise if it did not** — a regex that silently matched
zero would seed zero overrides and look like a successful run.

Split each key on the **last** colon (`key.rsplit(':', 1)`) — `XYZ:GOLD:1d` is symbol `XYZ:GOLD`
and interval `1d`, and splitting on the first colon yields symbol `XYZ`, which matches nothing.
For each key whose `(storage_symbol, interval)` has a `universe_member` row, set
`strategy_overrides = {"regime_filter": {"mode": "ADX"}}` and `overrides_verified = False`. Collect
keys with no matching member into `skipped_overrides` and **print them as a warning** with the
reason. Expect exactly six seeded and five skipped.

**Return value.** A frozen dataclass `SeedResult` with `version_id: int`,
`counts: dict[str, int]`, `skipped_overrides: list[str]`, `synthesised_instruments: list[str]`.

**Idempotence.** Raise `AlreadySeeded` if a `screener_run` with that id already exists, with a
message naming the existing `universe_version.id` and telling the operator to pass `--force` (which
deletes that version's members and the version, then re-seeds inside the same transaction).

**CLI.** `python3 scripts/registry_seed.py [--dsn DSN] [--resolved-csv P] [--coverage-csv P]
[--instruments-py P] [--draft] [--force]`. Print a summary table of counts, every skipped override
with its reason, and every synthesised instrument.

- [ ] **Step 5: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/ -v
```

Expected: all tests pass, Task 2's included.

- [ ] **Step 6: Seed the real database and verify against the source data**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 scripts/registry_seed.py
docker exec timescaledb psql -U trading -d trading_data -c "
SELECT interval, tier, count(*) FROM active_universe GROUP BY 1,2 ORDER BY 1,2;
SELECT count(*) FILTER (WHERE may_gate_capital) AS gating, count(*) AS total FROM active_universe;
SELECT storage_symbol, interval, strategy_overrides, overrides_verified
  FROM active_universe WHERE strategy_overrides <> '{}'::jsonb ORDER BY 1;"
```

Expected: the tier table matches `4h: A=79 C=15 / 1d: A=33 B=34 C=61`; `gating = 33`
(Tier A ∧ venue, at 1d) `+ 79` (at 4h) `= 112` of 222; exactly six override rows, all
`overrides_verified = f`.

Cross-check `gating` against the Phase 6 handoff §4: it reports 33 Tier A 1d series and 79 Tier A
4h series. If the numbers disagree, stop — the seed is wrong, not the handoff.

- [ ] **Step 7: Commit**

```bash
cd /Users/stitch80/TradingSystem/devops
git add scripts/registry_db.py scripts/registry_seed.py scripts/tests/
git commit -m "Seed the registry from the 2026-09-02 universe

72 instruments, 128 listings (94 venue + 34 Yahoo proxy), 222 members carrying
the Phase 5 coverage report's tiers and bar counts.

Six ADX overrides are carried with overrides_verified = false. Five more
(XYZ:NATGAS, XYZ:EUR, XYZ:GBP, XYZ:JPY, XYZ:DXY) reference symbols absent from
the universe with zero bars anywhere; the loader names them rather than
dropping them quietly."
```

---

## Task 4: `registry.py` reads Postgres

**Files:**
- Create: `backtest-analyzer/ema_wave/registry_store.py`
- Modify: `backtest-analyzer/ema_wave/registry.py`
- Modify: `backtest-analyzer/tests/test_registry.py`

**Interfaces:**
- Consumes: the Task 2 schema and Task 3's seeded data.
- Produces: `registry.lookup(symbol, data_source) -> Listing` — **signature unchanged**. The
  `Listing` dataclass is unchanged. Callers (`analyze.py`, `analyze_multi.py`, `portfolio.py`,
  `costs.py`) change in no way.

This is the task that unblocks Phase 7. The handoff §8 states the contract: *"Phase 4 swaps the
backing store behind that and no caller changes."*

- [ ] **Step 1: Write the failing tests**

Add to `backtest-analyzer/tests/test_registry.py`. **Keep every existing test** — they now
parametrise over both stores.

```python
@pytest.mark.parametrize('store', ['csv', 'postgres'])
def test_both_stores_agree_on_every_venue_symbol(store, all_venue_symbols):
    """
    The two backing stores must be indistinguishable through lookup(). Compared over
    all 94 venue symbols, not one fixture symbol -- a one-symbol comparison is
    degenerate in exactly the dimension this test means to pin.
    """
    for symbol in all_venue_symbols:
        csv_listing = _lookup_via('csv', symbol, 'venue')
        pg_listing = _lookup_via('postgres', symbol, 'venue')
        assert csv_listing == pg_listing, symbol


def test_postgres_store_raises_unknown_listing_not_a_default():
    with pytest.raises(registry.UnknownListing):
        _lookup_via('postgres', 'NOTAREALSYMBOL', 'venue')


def test_postgres_store_refuses_when_registry_is_empty():
    """An empty registry must raise, never return a plausible default. A backtest run
    against an empty registry priced at zero fees is the Phase 6 failure exactly."""
    with pytest.raises(registry.UnknownListing):
        _lookup_via('postgres', 'BTCUSDT', 'venue', dsn=EMPTY_DB_DSN)


def test_store_selection_defaults_to_csv_when_no_dsn_is_set(monkeypatch):
    """Backwards compatibility: an operator with no REGISTRY_DSN keeps today's behaviour."""
    monkeypatch.delenv('REGISTRY_DSN', raising=False)
    assert isinstance(registry._store(), registry_store.CsvStore)
```

- [ ] **Step 2: Run the tests to verify they fail**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_registry.py -v
```

Expected: FAIL — `registry_store` does not exist.

- [ ] **Step 3: Write `registry_store.py` and rewire `registry.py`**

`registry_store.py` defines a `Store` protocol with one method,
`rows(venue: str, wire_symbol: str) -> list[dict]`, returning rows carrying the keys
`_row_to_listing` already reads. Two implementations:

- `CsvStore` — the current `_load_rows` body, moved verbatim. Same re-read-per-call semantics, same
  `TRADING_REGISTRY_CSV` override, same `FileNotFoundError` with a resolved path.
- `PostgresStore` — queries `active_universe`, selecting `DISTINCT` on the listing columns (the view
  has one row per interval, and `lookup()` is interval-agnostic). Maps
  `venue`/`storage_symbol` → the same keys `CsvStore` produces, so `_row_to_listing` is untouched.

**Do not duplicate `_row_to_listing`, the USDT-suffix rule, the multi-match check or the proxy
branch.** They stay in `registry.py`, above the store, and both stores feed them. This is the
"express the rule once and delegate" lesson — `execution.py` exists for the same reason.

`registry._store()` selects: `PostgresStore` if `REGISTRY_DSN` is set, else `CsvStore`.
`TRADING_REGISTRY_CSV` continues to force `CsvStore`.

**One behavioural difference must be reconciled, not papered over.** `CsvStore` matches Binance rows
on `wire_symbol == symbol[:-4]` (the seed short name, `BTC`). `PostgresStore` must match on
`storage_symbol == symbol` (`BTCUSDT`) — which is *more* correct and does not need the suffix
strip. Keep the suffix rule in `registry.py` for the CSV path only, and have `PostgresStore.rows()`
accept the original symbol. Assert equivalence over all 94 symbols in the parametrised test above;
if any disagree, the Postgres path is right and the CSV path's rule is the approximation.

- [ ] **Step 4: Run the full backtest-analyzer suite**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest -q
```

Expected: 249 existing tests plus the new ones, zero failures. **If any of the 249 fail, stop** —
the contract said no caller changes.

- [ ] **Step 5: Verify a real analysis is unchanged end to end**

Run one analysis both ways and diff the JSON:

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer/ema_wave
python3 analyze.py --symbol BTCUSDT --data-source venue --json-out /tmp/csv.json
REGISTRY_DSN=postgresql://trading:trading@localhost:5432/trading_data \
  python3 analyze.py --symbol BTCUSDT --data-source venue --json-out /tmp/pg.json
diff <(python3 -m json.tool /tmp/csv.json) <(python3 -m json.tool /tmp/pg.json) && echo IDENTICAL
```

Expected: `IDENTICAL`. Any difference means the fee or funding resolved differently, which changes
every net number.

- [ ] **Step 6: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/registry_store.py ema_wave/registry.py tests/test_registry.py
git commit -m "Read the registry from Postgres when REGISTRY_DSN is set

Two backing stores behind one protocol; lookup(), the Listing dataclass and
every caller are unchanged. Falls back to the seed CSV when no DSN is
configured. The two stores are asserted equivalent across all 94 venue symbols,
not one fixture."
```

---

## Task 5: Screener job

**Files:**
- Create: `devops/scripts/screener.py`
- Create: `devops/scripts/tests/test_screener.py`

**Interfaces:**
- Consumes: `registry_db.connect`, the Task 2 schema.
- Produces: `screener.screen(candidates: list[dict], filters: Filters) -> ScreenResult` — a **pure
  function**, no network, so the seven filters are testable without a venue.
  `screener.fetch_binance() -> list[dict]` and `screener.fetch_hyperliquid() -> list[dict]` do the
  I/O and nothing else.

- [ ] **Step 1: Write the failing tests for the seven filters**

The filters, from `screener_run.filters` as seeded in Task 3:

| filter | threshold |
|---|---|
| `min_oi_usd` | 10,000,000 |
| `min_history_days` | 120 |
| `max_abs_funding_apr` | 12 |
| `min_efficiency_ratio` | 0.20 |
| `min_vol_usd_24h` | 10,000,000 |
| `max_funding_sd` | 35 |
| `max_ann_vol_pct` | 160 |
| `exclude_hourly_funding` | true |

Write one test per filter that constructs a candidate passing every filter *except* the one under
test, asserts it is rejected, and asserts the rejection *names that filter*. Then one test with a
candidate on the exact boundary of each threshold (`min_*` inclusive, `max_*` inclusive) — an
off-by-one here silently changes the universe. Then:

```python
def test_a_passing_candidate_passes_all_seven():
    """The negative tests above all share one passing baseline; if the baseline itself
    were rejected they would pass vacuously."""
    assert screener.screen([BASELINE], FILTERS).passed == [BASELINE]


def test_rejections_are_reported_per_filter_not_just_counted():
    result = screener.screen([BASELINE, LOW_OI, HOURLY_FUNDING], FILTERS)
    assert result.rejected_by == {'min_oi_usd': ['LOWOI'], 'exclude_hourly_funding': ['HOURLY']}


def test_screen_is_pure_and_makes_no_network_call(monkeypatch):
    monkeypatch.setattr(screener.urllib.request, 'urlopen', _explode)
    screener.screen([BASELINE], FILTERS)
```

- [ ] **Step 2: Run the tests to verify they fail**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_screener.py -v
```

Expected: FAIL — `No module named 'screener'`.

- [ ] **Step 3: Write `screener.py`**

- `fetch_binance()` — `GET https://fapi.binance.com/fapi/v1/exchangeInfo` for the contract list plus
  `/fapi/v1/ticker/24hr` and `/fapi/v1/premiumIndex`. **The futures weight budget is 2400/min, not
  spot's 6000**; a `limit=1000` call costs 5 weight, so sleep at least 150 ms between calls. Any
  comment citing 6000 is a spot number and is wrong.
- `fetch_hyperliquid()` — `POST https://api.hyperliquid.xyz/info` with `{"type": "metaAndAssetCtxs"}`.
  Respect ~60 requests/minute. Do **not** use the batch endpoint — `submitBatchJobs` launches one
  un-throttled coroutine per coin and blows the budget (Phase 5 handoff §7).
- `screen()` — pure, returns `ScreenResult(passed, rejected_by, screened_count)`.
- `write_draft(conn, result, run_id)` — inserts a `screener_run` and a `universe_version` with
  `status='draft'`, plus `universe_member` rows at both intervals for every passing listing whose
  `storage_symbol` already exists in `listing`. **New listings are reported, not inserted** — a
  screener that silently creates listings would bypass the wire-symbol resolution that task 5.1b
  exists to do, and a wrong wire symbol fails as an empty backfill rather than an error.
- CLI: `python3 scripts/screener.py [--dsn DSN] [--dry-run] [--run-id ID]`. `--dry-run` prints the
  pass/reject table and writes nothing. **Default is `--dry-run`**; writing a draft requires
  `--write`.

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_screener.py -v
```

- [ ] **Step 5: Verify against the known-good 2026-09-02 result**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 scripts/screener.py --dry-run
```

This hits live venue APIs, so the pass count will **not** be 94 — market conditions have moved since
2026-09-02. That is expected. What must hold: the run completes without a rate-limit error, every
rejection names a filter, and the passing set is a plausible neighbour of the seeded universe
(report the symmetric difference against `active_universe`). Record the observed counts in the
commit message.

- [ ] **Step 6: Commit**

```bash
cd /Users/stitch80/TradingSystem/devops
git add scripts/screener.py scripts/tests/test_screener.py
git commit -m "Add the screener job

Seven filters as a pure function over fetched candidates, so each threshold is
tested without a venue, including on its exact boundary. Writes a draft
universe_version only under --write; the default is --dry-run.

New listings are reported rather than inserted: creating one would bypass the
wire-symbol resolution that task 5.1b exists to do, and a wrong wire symbol
fails as an empty backfill rather than an error."
```

---

## Task 6: Publisher — active version to the compacted topic

**Files:**
- Create: `trading-data-processing-core/src/main/resources/avro/InstrumentConfig.avsc`
- Create: `devops/scripts/registry_publish.py`
- Create: `devops/scripts/tests/test_registry_publish.py`
- Modify: `trading-data-processing-core/src/main/kotlin/com/stitch80/processing/kafka/TopicManager.kt`
- Modify: `trading-data-processing-core/src/test/kotlin/com/stitch80/processing/kafka/TopicManagerTest.kt`

**Interfaces:**
- Consumes: Task 2's `active_universe` view.
- Produces: the topic `config.instruments`, key `"<storage_symbol>:<interval>"` (String), value
  `InstrumentConfig` (Avro). This key format is **exactly** the key
  `AppConfig.emaWaveConfigFor(symbol, interval)` builds, so the engine's lookup needs no translation.

- [ ] **Step 1: Write the Avro schema**

`InstrumentConfig.avsc`, following the house style of `SignalEvent.avsc` (namespace
`com.stitch80.processing.avro`, a `doc` on every field):

```json
{
  "namespace": "com.stitch80.processing.avro",
  "type": "record",
  "name": "InstrumentConfig",
  "doc": "One (listing, interval) of the active universe version. Published to the compacted topic config.instruments; a null value is a tombstone meaning the member left the universe.",
  "fields": [
    {"name": "versionId", "type": "int", "doc": "universe_version.id this record was published from -- every backtest records it"},
    {"name": "storageSymbol", "type": "string", "doc": "As it appears in enriched_klines.symbol: BTCUSDT, XYZ:CL, GOLD"},
    {"name": "interval", "type": "string", "doc": "4h or 1d"},
    {"name": "apiSymbol", "type": "string", "doc": "What the venue API expects: BTCUSDT, lowercase xyz:CL, GC=F"},
    {"name": "venue", "type": "string", "doc": "binance | hyperliquid | yahoo"},
    {"name": "underlying", "type": "string", "doc": "Venue-normalised asset: BTC, XAU, NVDA"},
    {"name": "family", "type": "string", "doc": "crypto | equity | commodity | index"},
    {"name": "clusterId", "type": "string", "doc": "Correlation group at rho >= 0.7"},
    {"name": "contractType", "type": ["null", "string"], "default": null, "doc": "PERPETUAL | TRADIFI_PERPETUAL | HIP3_PERP | HL_PERP; null for yahoo"},
    {"name": "tier", "type": "string", "doc": "A | B | C -- a property of (listing, interval), not of the listing"},
    {"name": "barCount", "type": "int", "doc": "From the coverage report, stored rather than derived, so the tier is auditable"},
    {"name": "feeBps", "type": ["null", "double"], "default": null, "doc": "Round trip; null when costs are not modelled"},
    {"name": "fundingApr", "type": ["null", "double"], "default": null, "doc": "Annualised percent; null when costs are not modelled"},
    {"name": "fundingSd", "type": ["null", "double"], "default": null},
    {"name": "costsModelled", "type": "boolean", "doc": "False for every yahoo listing, unconditionally"},
    {"name": "mayGateCapital", "type": "boolean", "doc": "Derived: tier == A AND costsModelled. Never asserted independently"},
    {"name": "enabled", "type": "boolean", "doc": "False means present in the universe but not to be processed"},
    {"name": "strategyOverrides", "type": "string", "doc": "JSON object of engine-default overrides, {} when none. Parsed as HOCON and layered over the ema-wave defaults by the same withFallback merge HOCON overrides use"},
    {"name": "overridesVerified", "type": "boolean", "doc": "False means the overrides are carried without current supporting evidence"}
  ]
}
```

`strategyOverrides` is a **JSON string**, not a nested Avro record, deliberately: the engine parses
it with `ConfigFactory.parseString` and layers it through the identical `withFallback` chain that
HOCON overrides already use. A typed record would need an Avro schema change for every new strategy
parameter and would fork the merge into a second implementation.

- [ ] **Step 2: Write the failing TopicManager test**

`ensureTopicsExist` hardcodes `cleanup.policy=delete` (TopicManager.kt:49). A compacted topic needs
`compact`. Add to `TopicManagerTest.kt`:

```kotlin
@Test
fun `creates a compacted topic with cleanup policy compact and no retention`() {
    // A config topic under cleanup.policy=delete loses instruments after the retention
    // window: the engine restarts and its global store is missing every symbol whose
    // last update aged out. The policy is correctness, not tuning.
    val spec = TopicManager.compactedTopicSpec("config.instruments", partitions = 1)
    assertEquals("compact", spec.configs()[TopicConfig.CLEANUP_POLICY_CONFIG])
    assertNull(spec.configs()[TopicConfig.RETENTION_MS_CONFIG])
    assertEquals(1, spec.numPartitions())
}
```

- [ ] **Step 3: Run to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test --tests '*TopicManagerTest*'
```

Expected: compilation failure — `compactedTopicSpec` unresolved.

- [ ] **Step 4: Extend TopicManager**

Add a `cleanupPolicy` parameter to `ensureTopicsExist` (defaulting to `"delete"`, so no existing
caller changes) and a `compactedTopicSpec(name, partitions)` helper returning the `NewTopic`. When
the policy is `compact`, omit `retention.ms` entirely rather than setting it — the two interact and
a retention on a compacted topic still deletes tombstoned keys early.

- [ ] **Step 5: Run to verify it passes**

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test --tests '*TopicManagerTest*'
```

- [ ] **Step 6: Write the failing publisher tests**

```python
def test_publishes_one_record_per_active_member(seeded_and_published):
    """222 members -> 222 records. Not 94, not 128 -- the unit is (listing, interval)."""
    assert len(seeded_and_published.records) == 222


def test_key_format_matches_the_engine_override_key(seeded_and_published):
    """The engine builds "$symbol:$interval" in AppConfig.emaWaveConfigFor. If the
    publisher's key differs by so much as case, every lookup misses and every
    instrument silently falls back to defaults."""
    keys = {r.key for r in seeded_and_published.records}
    assert 'BTCUSDT:1d' in keys
    assert 'XYZ:GOLD:1d' in keys   # a symbol that itself contains a colon


def test_symbols_containing_colons_round_trip(seeded_and_published):
    """
    HIP-3 symbols carry a colon, so "XYZ:GOLD:1d" has three segments. The engine splits
    on the LAST colon. A test using only BTCUSDT would be degenerate in exactly this
    dimension.
    """
    rec = seeded_and_published.by_key['XYZ:GOLD:1d']
    assert rec.value['storageSymbol'] == 'XYZ:GOLD'
    assert rec.value['interval'] == '1d'


def test_may_gate_capital_is_published_as_derived_never_recomputed(seeded_and_published):
    for r in seeded_and_published.records:
        assert r.value['mayGateCapital'] == (r.value['tier'] == 'A' and r.value['costsModelled'])


def test_the_six_overrides_publish_as_parseable_json(seeded_and_published):
    rec = seeded_and_published.by_key['XYZ:GOLD:1d']
    assert json.loads(rec.value['strategyOverrides']) == {'regime_filter': {'mode': 'ADX'}}
    assert rec.value['overridesVerified'] is False


def test_members_absent_from_the_new_version_are_tombstoned(republished_after_removal):
    """
    A compacted topic keeps a key forever unless tombstoned. Publishing version N+1
    without tombstoning what N had leaves retired instruments live in the engine's
    global store -- the exact failure the registry exists to prevent.
    """
    assert republished_after_removal.tombstones == ['XYZ:COPPER:1d']
```

- [ ] **Step 7: Run to verify they fail, then write `registry_publish.py`**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_registry_publish.py -v
```

`registry_publish.py` requirements:

- Reads `active_universe`. Raises if zero rows (an empty publish would tombstone the whole universe).
- Registers `InstrumentConfig.avsc` with Schema Registry (`http://localhost:8081`, env-overridable)
  and produces with `confluent_kafka.avro` / `fastavro`.
- Ensures the topic exists with `cleanup.policy=compact`, 1 partition, before producing.
- **Tombstones**: reads the topic's current key set first, and produces a `null` value for every key
  present there but absent from the new active version. This is the step a naive publisher omits.
- Produces all records, then flushes, then reports counts: published, tombstoned, unchanged.
- CLI: `python3 scripts/registry_publish.py [--dsn DSN] [--bootstrap S] [--schema-registry URL]
  [--topic config.instruments] [--dry-run]`. Default `--dry-run`.

- [ ] **Step 8: Run the tests, then publish for real and verify from the topic**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/ -v
python3 scripts/registry_publish.py --write
docker exec kafka-1 kafka-topics.sh --bootstrap-server localhost:9092 --describe --topic config.instruments
```

Expected: tests green; the describe output shows `cleanup.policy=compact` and `PartitionCount: 1`;
the publisher reports 222 published, 0 tombstoned.

- [ ] **Step 9: Commit (two repos)**

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core
git add src/main/resources/avro/InstrumentConfig.avsc src/main/kotlin/com/stitch80/processing/kafka/TopicManager.kt src/test/kotlin/com/stitch80/processing/kafka/TopicManagerTest.kt
git commit -m "Add the InstrumentConfig schema and compacted-topic support

strategyOverrides is a JSON string rather than a nested record so the engine can
parse it as HOCON and layer it through the same withFallback merge the HOCON
overrides already use -- a typed record would fork that merge into a second
implementation and need a schema change per strategy parameter."

cd /Users/stitch80/TradingSystem/devops
git add scripts/registry_publish.py scripts/tests/test_registry_publish.py
git commit -m "Publish the active universe to the compacted config.instruments topic

One record per (listing, interval), keyed exactly as the engine's override key so
no translation is needed. Tombstones keys the previous version carried and the new
one does not: without that, a compacted topic keeps retired instruments live in
the engine's global store forever."
```

---

## Task 7: The engine consumes the registry

**Files:**
- Create: `trading-data-processing-core/src/main/kotlin/com/stitch80/processing/config/ConfigResolver.kt`
- Create: `.../config/RegistryConfigResolver.kt`
- Create: `.../kafka/RegistryStoreProcessor.kt`
- Modify: `.../topology/IndicatorProcessor.kt:32-40, 76-87`
- Modify: `.../Main.kt:142-262` (topology), `:79-81` (wiring)
- Modify: `.../config/AppConfig.kt:6-36` (add `registry`)
- Modify: `src/main/resources/application.conf`
- Create: `src/test/kotlin/com/stitch80/processing/config/RegistryConfigResolverTest.kt`
- Create: `src/test/kotlin/com/stitch80/processing/topology/RegistryTopologyTest.kt`

**Interfaces:**
- Consumes: the `config.instruments` topic from Task 6.
- Produces:
  ```kotlin
  interface ConfigResolver {
      fun emaWaveConfigFor(symbol: String, interval: String): EmaWaveConfig
      /** null = not in the registry. Always non-null for HoconConfigResolver. */
      fun isKnown(symbol: String, interval: String): Boolean
      /** Monotonic; bumped whenever a registry record changes. Used to invalidate caches. */
      fun generation(): Long
  }
  ```

**This is the highest-risk task in the plan.** The golden-file test is the safety net and must pass
at every step.

- [ ] **Step 1: Write the failing `ConfigResolver` tests**

```kotlin
@Test
fun `hocon resolver reproduces the three-level merge exactly`() {
    // symbol:interval -> interval -> default, unchanged from AppConfig.emaWaveConfigFor
    val resolver = HoconConfigResolver(appConfig)
    assertEquals(appConfig.emaWaveConfigFor("XYZ:GOLD", "1d"), resolver.emaWaveConfigFor("XYZ:GOLD", "1d"))
    assertEquals("ADX", resolver.emaWaveConfigFor("XYZ:GOLD", "1d").regimeFilter.mode)
    assertEquals("NONE", resolver.emaWaveConfigFor("BTCUSDT", "4h").regimeFilter.mode)
}

@Test
fun `hocon resolver treats every symbol as known`() {
    // Without a registry there is nothing to be unknown against; the engine must not
    // start dropping candles the moment this seam is introduced.
    assertTrue(HoconConfigResolver(appConfig).isKnown("ANYTHING", "4h"))
}

@Test
fun `registry overrides layer over hocon defaults, not replace them`() {
    // The registry sends only {"regime_filter":{"mode":"ADX"}}. Every other field --
    // ribbon periods, stop-loss, cooldown -- must still come from application.conf.
    val resolver = registryResolverWith("XYZ:GOLD:1d" to """{"regime_filter":{"mode":"ADX"}}""")
    val cfg = resolver.emaWaveConfigFor("XYZ:GOLD", "1d")
    assertEquals("ADX", cfg.regimeFilter.mode)
    assertEquals(appConfig.emaWave.ribbon, cfg.ribbon)        // untouched
    assertEquals(appConfig.emaWave.stopLoss, cfg.stopLoss)    // untouched
    assertEquals(appConfig.emaWave.cooldown, cfg.cooldown)    // untouched
}

@Test
fun `an empty override object yields exactly the hocon default`() {
    val resolver = registryResolverWith("BTCUSDT:1d" to "{}")
    assertEquals(appConfig.emaWave, resolver.emaWaveConfigFor("BTCUSDT", "1d"))
}

@Test
fun `symbols containing colons resolve correctly`() {
    // "XYZ:GOLD:1d" has three segments. Splitting on the FIRST colon yields symbol
    // "XYZ" and silently resolves every HIP-3 instrument to defaults.
    val resolver = registryResolverWith("XYZ:GOLD:1d" to """{"regime_filter":{"mode":"ADX"}}""")
    assertEquals("ADX", resolver.emaWaveConfigFor("XYZ:GOLD", "1d").regimeFilter.mode)
    assertFalse(resolver.isKnown("XYZ", "GOLD:1d"))
}

@Test
fun `a symbol absent from the registry is not known and falls back to hocon defaults`() {
    val resolver = registryResolverWith("BTCUSDT:1d" to "{}")
    assertFalse(resolver.isKnown("DOGEUSDT", "1d"))
    // Resolution still returns defaults rather than throwing: the drop decision belongs
    // to the processor, which counts it; a throw here would kill the stream thread.
    assertEquals(appConfig.emaWave, resolver.emaWaveConfigFor("DOGEUSDT", "1d"))
}

@Test
fun `a disabled member is not known`() {
    val resolver = registryResolverWith(disabled = setOf("BTCUSDT:1d"))
    assertFalse(resolver.isKnown("BTCUSDT", "1d"))
}

@Test
fun `generation advances when a record changes and is stable when it does not`() {
    val resolver = registryResolverWith("BTCUSDT:1d" to "{}")
    val g0 = resolver.generation()
    resolver.onRecordUnchanged("BTCUSDT:1d")
    assertEquals(g0, resolver.generation())
    resolver.onRecordChanged("BTCUSDT:1d", """{"regime_filter":{"mode":"ADX"}}""")
    assertTrue(resolver.generation() > g0)
}

@Test
fun `malformed override json leaves the instrument on hocon defaults and does not throw`() {
    // A bad registry row must not take down the stream thread for every other symbol.
    val resolver = registryResolverWith("BTCUSDT:1d" to "{not json")
    assertEquals(appConfig.emaWave, resolver.emaWaveConfigFor("BTCUSDT", "1d"))
}
```

- [ ] **Step 2: Run to verify they fail**

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test --tests '*RegistryConfigResolverTest*'
```

Expected: compilation failure.

- [ ] **Step 3: Implement the resolvers**

`ConfigResolver.kt` holds the interface plus `HoconConfigResolver(appConfig)`, which delegates to
`appConfig.emaWaveConfigFor` and returns `true` from `isKnown` and a constant `0L` from
`generation()`.

`RegistryConfigResolver.kt` wraps a `ReadOnlyKeyValueStore<String, GenericRecord>` (the global
store) and the `AppConfig`:

```kotlin
override fun emaWaveConfigFor(symbol: String, interval: String): EmaWaveConfig {
    val record = store.get("$symbol:$interval") ?: return hocon.emaWaveConfigFor(symbol, interval)
    val overridesJson = record.get("strategyOverrides")?.toString() ?: "{}"
    return cache.computeIfAbsent(CacheKey("$symbol:$interval", generation.get())) {
        val overrideConfig = try {
            ConfigFactory.parseString(overridesJson)
        } catch (e: ConfigException) {
            logger.warn(e) { "Malformed strategyOverrides for $symbol:$interval; using HOCON defaults" }
            malformedOverrideCounter?.increment()
            ConfigFactory.empty()
        }
        // Exactly the merge AppConfig.parseEmaWaveOverrides performs, against exactly the
        // same fallback: symbol:interval -> interval -> default. The registry supplies
        // the top layer; HOCON still supplies both layers underneath.
        EmaWaveConfig.from(overrideConfig.withFallback(hoconFallbackFor(interval)))
    }
}
```

`hoconFallbackFor(interval)` returns the `Config` for the interval-level HOCON override if one
exists, else the `ema-wave` section without `overrides`. **Extract that fallback selection out of
`AppConfig.parseEmaWaveOverrides` and call it from both places** — do not reimplement it. Failure
shape #1 and #3 from the Phase 6 handoff §7 are both "the same rule written twice."

- [ ] **Step 4: Run the resolver tests to verify they pass**

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test --tests '*RegistryConfigResolverTest*'
```

- [ ] **Step 5: Write the failing cache-invalidation test**

`IndicatorProcessor.detectorsFor` memoizes in `detectorsByKey` via `computeIfAbsent`
(IndicatorProcessor.kt:76-87). **Once a `(symbol, interval)` has built its detectors, a new registry
record changes nothing** — this is what "hot reload without restart" actually has to overcome, and
it is not obvious from the topology.

```kotlin
@Test
fun `detectors are rebuilt when the resolver generation advances`() {
    val resolver = mutableResolver("BTCUSDT:1d" to "{}")
    val processor = IndicatorProcessor(appConfig, configResolver = resolver, ...)
    processor.init(mockContext)

    processor.process(candle("BTCUSDT", "1d"))
    assertNull(processor.detectorsForTest("BTCUSDT", "1d").adxCalc)   // mode NONE -> no ADX

    resolver.onRecordChanged("BTCUSDT:1d", """{"regime_filter":{"mode":"ADX"}}""")
    processor.process(candle("BTCUSDT", "1d"))
    assertNotNull(processor.detectorsForTest("BTCUSDT", "1d").adxCalc) // rebuilt
}

@Test
fun `detectors are NOT rebuilt when the generation is unchanged`() {
    // Rebuilding on every record would discard warm indicator state each bar --
    // a correctness bug that looks like a performance one.
    val resolver = mutableResolver("BTCUSDT:1d" to "{}")
    val processor = IndicatorProcessor(appConfig, configResolver = resolver, ...)
    processor.init(mockContext)
    processor.process(candle("BTCUSDT", "1d"))
    val first = processor.detectorsForTest("BTCUSDT", "1d")
    processor.process(candle("BTCUSDT", "1d"))
    assertSame(first, processor.detectorsForTest("BTCUSDT", "1d"))
}

@Test
fun `a candle for a symbol absent from the registry is dropped and counted`() {
    val resolver = registryResolverWith("BTCUSDT:1d" to "{}")
    val counter = SimpleCounter()
    val processor = IndicatorProcessor(appConfig, configResolver = resolver,
                                       unknownSymbolCounter = counter, ...)
    processor.init(mockContext)
    processor.process(candle("DOGEUSDT", "1d"))
    assertEquals(0, mockContext.forwarded.size)
    assertEquals(1.0, counter.value())
}

@Test
fun `with the hocon resolver every candle is processed`() {
    // The enforcement must be opt-in. Defaulting it on would mean an unreachable
    // registry silently stops the whole pipeline.
    val processor = IndicatorProcessor(appConfig, configResolver = HoconConfigResolver(appConfig), ...)
    processor.init(mockContext)
    processor.process(candle("DOGEUSDT", "1d"))
    assertEquals(1, mockContext.forwarded.size)
}
```

- [ ] **Step 6: Run to verify they fail, then modify `IndicatorProcessor`**

Changes, minimal and surgical:

1. Add constructor parameters `configResolver: ConfigResolver = HoconConfigResolver(appConfig)` and
   `unknownSymbolCounter: Counter? = null`. **Keep `appConfig`** — `atrCalc` and
   `indicators` still come from it. Defaulting `configResolver` means every existing test and the
   golden-file test construct the processor exactly as before.
2. Change `detectorsByKey` to key on `(key, generation)` — or hold a
   `private var detectorsGeneration = -1L` and clear the map when
   `configResolver.generation() != detectorsGeneration`. The second is simpler and matches the
   cache's actual lifetime.
3. In `process()`, before `detectorsFor(...)`: if `!configResolver.isKnown(symbol, interval)`,
   increment `unknownSymbolCounter`, log at DEBUG (not WARN — an un-registered symbol on a busy
   topic would flood), and return without forwarding.
4. `detectorsFor` calls `configResolver.emaWaveConfigFor` instead of `appConfig.emaWaveConfigFor`.

- [ ] **Step 7: Run the processor tests AND the golden-file test**

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test --tests '*IndicatorProcessor*' --tests '*RegistryConfigResolver*' --tests '*EmaWaveGoldenFileTest*'
```

Expected: all pass. **The golden-file test must pass without regenerating anything.** If it fails,
the seam changed behaviour — stop and diagnose. Do not regenerate.

- [ ] **Step 8: Add the global store to the topology**

`RegistryStoreProcessor.kt` — a trivial `Processor<String, GenericRecord, Void, Void>` that writes
each record into the global store and bumps the resolver's generation on change. Kafka Streams
requires a custom processor for `addGlobalStore` (it does not accept a plain store).

In `Main.kt`, guarded by `config.registry.enabled` so the topology is unchanged when the registry is
off:

```kotlin
if (config.registry.enabled) {
    topology.addGlobalStore(
        Stores.keyValueStoreBuilder(
            Stores.persistentKeyValueStore(RegistryStoreProcessor.STORE_NAME),
            Serdes.String(),
            GenericAvroSerde().apply { configure(serdeConfig, false) }
        ),
        "registry-source",
        Serdes.String().deserializer(),
        GenericAvroSerde().apply { configure(serdeConfig, false) }.deserializer(),
        config.registry.topic,
        "registry-processor",
        ProcessorSupplier { RegistryStoreProcessor(RegistryStoreProcessor.STORE_NAME, generation) }
    )
}
```

A global store reads **all** partitions on **every** instance and is fully populated before
processing starts — which is what makes the registry safe to consult per record.

Add to `application.conf`:

```
  registry {
    # When false the engine resolves config from HOCON alone and processes every
    # symbol that arrives -- the behaviour before Phase 4. Left false until the
    # publisher has run against a real universe version.
    enabled = false
    enabled = ${?APP_REGISTRY_ENABLED}
    topic = "config.instruments"
    # When true, a candle whose (symbol, interval) is absent from the active universe
    # version is dropped. When false it is processed on HOCON defaults and only counted.
    enforce-membership = false
    enforce-membership = ${?APP_REGISTRY_ENFORCE_MEMBERSHIP}
  }
```

Add `RegistryConfig` to `AppConfig` following the shape of `HealthConfig`.

- [ ] **Step 9: Write and run the topology test**

`RegistryTopologyTest.kt`, using `TopologyTestDriver`:

```kotlin
@Test
fun `topology has no global store when the registry is disabled`() {
    val topology = buildTopology(configWith(registryEnabled = false))
    assertFalse(topology.describe().globalStores().any())
}

@Test
fun `a registry record published before a candle changes how that candle is processed`() {
    val driver = TopologyTestDriver(buildTopology(configWith(registryEnabled = true)), props)
    registryTopic(driver).pipeInput("XYZ:GOLD:1d", instrumentConfig(overrides = """{"regime_filter":{"mode":"ADX"}}"""))
    // ... pipe 40 candles, assert the ADX path ran (adx column populated)
}

@Test
fun `a tombstone removes an instrument from the store`() {
    val driver = TopologyTestDriver(buildTopology(configWith(registryEnabled = true)), props)
    registryTopic(driver).pipeInput("XYZ:GOLD:1d", instrumentConfig())
    registryTopic(driver).pipeInput("XYZ:GOLD:1d", null)
    assertNull(driver.getKeyValueStore<String, GenericRecord>(RegistryStoreProcessor.STORE_NAME).get("XYZ:GOLD:1d"))
}
```

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test
```

Expected: the whole suite green — 99 existing plus the new tests, golden file included.

- [ ] **Step 10: Verify hot reload against the real stack**

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew installDist
APP_REGISTRY_ENABLED=true ./build/install/trading-data-processing-core/bin/trading-data-processing-core
```

In a second shell, change one override in the database and republish:

```bash
docker exec timescaledb psql -U trading -d trading_data -c "
UPDATE universe_member SET strategy_overrides = '{\"regime_filter\":{\"mode\":\"ADX\"}}'::jsonb
WHERE listing_id = (SELECT id FROM listing WHERE storage_symbol = 'BTCUSDT')
  AND interval = '1d'"
cd /Users/stitch80/TradingSystem/devops && python3 scripts/registry_publish.py --write
```

Expected: the engine logs the registry record change and the new generation **without restarting**,
and the next BTCUSDT 1d candle is evaluated with the ADX filter active. Revert the UPDATE and
republish afterwards.

- [ ] **Step 11: Commit**

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core
git add src/main/kotlin src/main/resources/application.conf src/test/kotlin
git commit -m "Consume the instrument registry as a global store

A ConfigResolver seam sits where AppConfig.emaWaveConfigFor was called directly.
The HOCON resolver is the default, so every existing test and the Phase 3 golden
file construct the processor unchanged; the registry resolver layers the
published overrides over the same HOCON fallback chain rather than replacing it.

IndicatorProcessor.detectorsByKey memoizes per (symbol, interval), so a new
registry record would otherwise change nothing -- the cache is now keyed on the
resolver generation, which is what hot reload actually required.

Both the registry and membership enforcement are off by default: an unreachable
registry must not silently stop the pipeline."
```

---

## Task 8: `OverrideKeyValidator` validates against the registry

**Files:**
- Modify: `.../kafka/OverrideKeyValidator.kt`
- Modify: `src/test/kotlin/com/stitch80/processing/kafka/OverrideKeyValidatorTest.kt`
- Modify: `Main.kt:68-75`

**Interfaces:**
- Consumes: Task 7's `ConfigResolver`.
- Produces: `OverrideKeyValidator.warnOnUnmatchableKeys(..., resolver: ConfigResolver?)`.

The plan's task 4.7 says to "retire the validator's reason for existing." It does not fully retire:
HOCON still holds defaults and interval-level overrides, and this session found **five HOCON keys
pointing at symbols with no bars anywhere** — precisely what the validator exists to catch. Keep it,
and give it the registry as a second, stronger source of truth.

- [ ] **Step 1: Write the failing tests**

```kotlin
@Test
fun `reports the five dead HOCON keys against the seeded registry`() {
    val resolver = registryResolverWith(/* the 222 seeded members */)
    val unmatched = OverrideKeyValidator.unmatchableKeys(
        sections = mapOf("ema-wave" to elevenLiveKeys), resolver = resolver)
    assertEquals(
        listOf("XYZ:DXY:1d", "XYZ:EUR:1d", "XYZ:GBP:1d", "XYZ:JPY:1d", "XYZ:NATGAS:1d"),
        unmatched.sorted())
}

@Test
fun `the six live keys are not reported`() {
    // The negative half. A test asserting only that five are flagged would pass if all
    // eleven were flagged.
    val resolver = registryResolverWith(/* the 222 seeded members */)
    val unmatched = OverrideKeyValidator.unmatchableKeys(
        sections = mapOf("ema-wave" to elevenLiveKeys), resolver = resolver)
    assertTrue(unmatched.none { it.startsWith("XYZ:GOLD") || it.startsWith("XYZ:NVDA") })
}

@Test
fun `plain interval keys are never reported`() {
    val resolver = registryResolverWith("BTCUSDT:1d" to "{}")
    assertTrue(OverrideKeyValidator.unmatchableKeys(
        sections = mapOf("ema-wave" to setOf("4h", "1d")), resolver = resolver).isEmpty())
}

@Test
fun `falls back to topic matching when no resolver is supplied`() {
    // Registry disabled must keep today's behaviour exactly.
    assertEquals(todaysTopicBasedResult,
        OverrideKeyValidator.unmatchableKeys(sections = sections, resolver = null, topics = topics))
}
```

- [ ] **Step 2: Run to verify they fail, implement, run to verify they pass**

Split the pure decision out of the AdminClient I/O: `unmatchableKeys(sections, resolver, topics)` is
pure and testable; `warnOnUnmatchableKeys` fetches topics and calls it. When `resolver` is non-null,
match keys against `resolver.isKnown(symbol, interval)`; when null, keep the existing
case-folding topic match verbatim.

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test
```

- [ ] **Step 3: Commit**

```bash
git add src/main/kotlin/com/stitch80/processing/kafka/OverrideKeyValidator.kt src/main/kotlin/com/stitch80/processing/Main.kt src/test/kotlin/com/stitch80/processing/kafka/OverrideKeyValidatorTest.kt
git commit -m "Validate override keys against the registry when it is enabled

The validator does not retire: HOCON still holds defaults and interval-level
overrides, and five of the eleven per-symbol keys point at symbols with no bars
anywhere in the pipeline. With the registry enabled it now checks membership
directly instead of inferring it from topic names."
```

---

## Task 9: Review and handoff

- [ ] **Step 1: Run every suite in every touched repo**

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core && export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest -q
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/ -q
```

Record the actual counts. Do not claim green without pasting the output.

- [ ] **Step 2: Dispatch the reviewer**

Use the `reviewer` agent (Opus) against the full diff across all four repos. Direct it
specifically at:
- the two backing stores in `registry_store.py` — do they agree on all 94 symbols, and is the
  USDT-suffix rule expressed once?
- the merge in `RegistryConfigResolver` versus `AppConfig.parseEmaWaveOverrides` — same rule, or two
  implementations of it?
- every new test's fixture — is it non-degenerate in the dimension it pins? (Phase 6 handoff §7:
  four defects, each covered by a test whose fixture was degenerate.)
- the tombstone path in `registry_publish.py`.

- [ ] **Step 3: Write the outcome handoff**

`docs/plans/2026-09-07-phase4-outcome-handoff.md`, in the shape of the Phase 5 and Phase 6 handoffs:
where the project stands, what Phase 4 delivered, the decisions settled, defects filed and deferred,
environment additions, and "things that will otherwise cost you time."

- [ ] **Step 4: Update the parent plan's status block and push all four repos**

---

## Self-review

**Spec coverage.** 4.1 → Task 1. 4.2 → Task 2 (the schema *is* the finalisation; the "alias map" is
the three symbol columns, the "cluster assignment" is `instrument.cluster_id` seeded in Task 3).
4.3 → Tasks 2+3. 4.4 → Task 5. 4.5 → Task 6. 4.6 → Task 7. 4.7 → Task 8. 4.8 → Task 9. The handoff
§8's "swap the backing store and no caller changes" → Task 4, which the parent plan's table omitted.

**Gaps deliberately left.** The plan does not implement breakeven logic (handoff §5 defect 4), does
not fix F12 or the gap fill, and does not enable `forward-signals`. All are out of Phase 4's scope
and recorded as such in Task 1.

**Known risk not eliminated.** Task 7 changes `IndicatorProcessor`'s constructor. Every existing
caller relies on the defaulted `configResolver` parameter to stay behaviourally identical. If the
golden-file test fails at Task 7 Step 7, the seam is wrong — that is the designed detection point.
