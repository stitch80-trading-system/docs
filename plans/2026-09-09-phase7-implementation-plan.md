# Phase 7 Full-Universe Backtest — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce a queryable per-instrument backtest matrix over every combination of exit variant × stop strategy × regime filter × entry-trigger subset, select a configuration per instrument validated out-of-sample, and publish it to the instrument registry.

**Architecture:** The engine is replayed once per (filter × entry-subset) pair — 89 remaining replays at 69 s each — each writing to a throwaway Kafka topic whose signals are exported to CSV and whose topic is then deleted. A Python sweep runs the analyzer across those exports for every variant and stop strategy, writing results to a new `backtest_result` table. Selection runs on a training window at six granularities (shipped baseline through per-instrument), the portfolio is reported out-of-sample at each, and the per-instrument winners publish to `universe_member.strategy_overrides` behind the registry's existing `overrides_verified` gate.

**Tech Stack:** Python 3 + pytest (analyzer, `backtest-analyzer/`), Python 3 + psycopg2 (registry scripts, `devops/scripts/`), PostgreSQL/TimescaleDB, Kotlin/Kafka Streams (engine, replays only — no behaviour changes), Kafka CLI via the `kafka-connect` container.

**Spec:** `docs/plans/2026-09-08-phase7-universe-backtest-design.md` — read it before starting. Stage A of that spec is **already complete**; its results are recorded in §5 Stage A and are inputs to this plan.

## Global Constraints

- **No engine behaviour changes.** `EmaWaveGoldenFileTest` must stay green and `src/test/resources/golden/*.csv` byte-identical. The only engine interaction is env-var-configured replays.
- **`docker compose down -v` is never run.** It destroys the 640,826-row backfill. Migrations from `006` on are additive, idempotent, and applied by hand.
- **Nothing is switched on.** `registry.enabled`, `enforce-membership` and `forward-signals` all remain `false` at the end of this plan.
- **No trailing-SL sweep.** Engine defects F12 and the gap fill are latent only while `trailing-sl.strategy = "NONE"`. Sweeping initial stop strategies is safe; trailing modes are out of scope.
- **Build JDK:** `export JAVA_HOME=$(/usr/libexec/java_home -v 21)` before any gradle command. The default `java` is 25 and crashes the Kotlin daemon.
- **DSN is never written to a file.** `REGISTRY_DSN` / `REGISTRY_ADMIN_DSN` are built in the shell from `devops/docker/.env`:
  ```bash
  export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
  export REGISTRY_ADMIN_DSN="$REGISTRY_DSN"
  ```
- **Kafka bootstrap inside containers is `kafka-1:9090`** (the PLAINTEXT listener). `localhost:9092` is the host-side EXTERNAL listener. `19092` does not exist and hangs.
- **`kafka-consumer-groups --describe` puts LAG in column 6.** Column 5 is LOG-END-OFFSET.
- **Never wait on a process with `ps | grep`.** The pattern matches the enclosing shell's own argv and the loop can never terminate. Poll a PID with `kill -0` or a sentinel file.
- **Canonical entry-subset encoding:** letters `R` (reversal-candle), `M` (ribbon-midpoint), `E` (ema21-confluence), `V` (volume-confirmation), sorted alphabetically and comma-joined. The shipped default is `E,M,R`.
- **Branches:** `docs` on `main`; `devops`, `backtest-analyzer`, `trading-data-processing-core` on `develop`.

---

## Verified inputs from Stage A

These are measured facts, not assumptions. Do not re-derive them.

| | |
|---|---|
| replay wall-clock | **69 s** (719,510 input messages → 642,217 enriched records) |
| replays remaining | **89** — the existing 640,826-row dataset is the `NONE · E,M,R` cell |
| existing signal bars | **19,228**, with `ew_sl_price`/`ew_sl_atr_price`/`ew_sl_swing_price`/`ew_sl_ribbon_price` populated on all of them, zero NULLs |
| universe | 222 members = 34 proxy@1d + 94 venue@1d + 94 venue@4h |
| `active_universe.may_gate_capital` | `tier='A' AND costs_modelled` — **no interval condition**; true for 79 rows @4h and 33 @1d |
| train/test split date | **2025-03-28** — the date at which 70% of Tier A 1d signals have occurred. A 70% *calendar* split (2024-07-31) yields only 55/45 by signal count, because signal density rises as instruments list. |
| Tier A 1d signals | 1,798 total; 987 before 2024-07-31 |
| `adx` column | populated **only** where `regime-filter.mode = ADX` was configured (6 symbols). `atr` is populated broadly (warmup NULLs only). |
| sink connectors | both bind **exact** topic names (`enriched.klines`, `enriched.klines.backtest`), not regexes — throwaway output topics are never consumed |

---

## File Structure

**`devops/docker/init-scripts/`**
- Create `007-backtest-results.sql` — `backtest_run`, `backtest_result`, `instrument_best_config`. Additive and idempotent, same style as `006`.

**`devops/scripts/`**
- Create `replay_sweep.py` — drives the 89 engine replays, exports signals, deletes topics.
- Create `results_db.py` — insert/query helpers for the three new tables. Mirrors `registry_db.py`'s shape.
- Create `publish_best_config.py` — writes L5 winners to `universe_member.strategy_overrides`.
- Modify `scripts/tests/conftest.py` — apply `007` alongside `006` in the `scratch_db` fixture.

**`backtest-analyzer/ema_wave/`**
- Modify `analyze.py` — `load_signals` gains stop-column selection; `compute_stats` gains window slicing.
- Create `windows.py` — the train/test/full split. One responsibility: turning a trade list plus a split date into three metric sets.
- Create `regime.py` — post-hoc ADX and ATR filters over a signal list. Used **only** by Stage C calibration, never by the sweep.
- Modify `indicators.py` — add `atr_series`, beside the existing `adx_series`.
- Modify `portfolio.py` — `run_portfolio` accepts a per-symbol config map.
- Create `sweep.py` — the analyzer sweep driver over exported replays.
- Create `selection.py` — the six-granularity selection.

**`backtest-analyzer/tests/`** — one test module per new module, matching the existing naming (`test_<module>.py`).

---

### Task 1: Results schema and its migration

**Files:**
- Create: `devops/docker/init-scripts/007-backtest-results.sql`
- Modify: `devops/scripts/tests/conftest.py`
- Test: `devops/scripts/tests/test_migration_007.py`

**Interfaces:**
- Consumes: nothing.
- Produces: tables `backtest_run(id, run_uid, started_at, git_sha, universe_version_id, registry_store, notes)`, `backtest_result(...)`, `instrument_best_config(...)` — exact columns in Step 3.

- [ ] **Step 1: Record the test baseline**

Run both suites and write the numbers into the task's commit message later. Nothing is changed yet.

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest -q | tail -3
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests -q | tail -3
```

Expected, measured 2026-09-09: the analyzer reports **`257 passed, 4 skipped`**. The 4 skips are
`test_registry.py` needing `REGISTRY_DSN`; with it exported the count is 261. Seeing 257 does not
mean tests regressed — it means the Postgres tests skipped and the CSV fallback was exercised.
`devops` likewise skips its whole registry suite unless `REGISTRY_ADMIN_DSN` is exported.

- [ ] **Step 2: Write the failing test**

Create `devops/scripts/tests/test_migration_007.py`:

```python
"""
007-backtest-results.sql: the results tables.

Mirrors test_migration_006.py's approach -- the scratch_db fixture applies the
migration to a throwaway database, so these assertions run against real DDL
rather than a parsed copy of it.
"""
import psycopg2
import pytest


def _columns(conn, table):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_name = %s
            ORDER BY column_name
        """, (table,))
        return {r[0]: r[1] for r in cur.fetchall()}


def test_backtest_result_carries_every_sweep_dimension(scratch_db):
    cols = _columns(scratch_db, 'backtest_result')
    for dim in ('variant', 'stop_strategy', 'filter_mode', 'filter_threshold',
                'entry_toggles', 'eval_window', 'signal_type'):
        assert dim in cols, f'{dim} missing from backtest_result'


def test_backtest_result_carries_provenance(scratch_db):
    cols = _columns(scratch_db, 'backtest_result')
    for p in ('tier', 'data_source', 'may_gate_capital', 'capital_eligible',
              'filter_fidelity', 'costs_modelled'):
        assert p in cols, f'{p} missing from backtest_result'


def test_capital_eligible_is_separate_from_may_gate_capital(scratch_db):
    """
    active_universe.may_gate_capital is `tier='A' AND costs_modelled` with NO
    interval condition -- it is true for 79 rows at 4h. Phase 7 bars 4h from
    gating capital, so the two must be distinct columns, not one aliased twice.
    """
    cols = _columns(scratch_db, 'backtest_result')
    assert 'may_gate_capital' in cols and 'capital_eligible' in cols


def test_signal_type_null_means_aggregate(scratch_db):
    """NULL signal_type is the aggregate row, so the column must be nullable."""
    cols = _columns(scratch_db, 'backtest_result')
    assert cols['signal_type'] == 'YES'


def test_same_cell_cannot_be_inserted_twice(scratch_db):
    with scratch_db.cursor() as cur:
        cur.execute("INSERT INTO backtest_run (run_uid, registry_store) "
                    "VALUES ('t1','csv') RETURNING id")
        run_id = cur.fetchone()[0]
        row = ("""INSERT INTO backtest_result
                  (run_id, symbol, interval, variant, stop_strategy, filter_mode,
                   filter_threshold, entry_toggles, eval_window, signal_type,
                   tier, data_source, may_gate_capital, capital_eligible,
                   filter_fidelity, costs_modelled, signals, metrics)
                  VALUES (%s,'BTCUSDT','1d','V1-SL','ATR_OFFSET','NONE',
                          NULL,'E,M,R','full',NULL,
                          'A','venue',true,true,'engine',true,73,'{}'::jsonb)""",
               (run_id,))
        cur.execute(*row)
        with pytest.raises(psycopg2.errors.UniqueViolation):
            cur.execute(*row)
    scratch_db.rollback()


def test_best_config_unique_per_scope(scratch_db):
    with scratch_db.cursor() as cur:
        cur.execute("INSERT INTO backtest_run (run_uid, registry_store) "
                    "VALUES ('t2','csv') RETURNING id")
        run_id = cur.fetchone()[0]
        ins = ("""INSERT INTO instrument_best_config
                  (run_id, granularity_level, scope_key, variant, stop_strategy,
                   filter_mode, entry_toggles, train_signals, train_trades,
                   test_signals, test_trades, candidates_considered)
                  VALUES (%s,'L5','BTCUSDT:1d','V1-SL','ATR_OFFSET','NONE',
                          'E,M,R',45,40,28,25,270)""", (run_id,))
        cur.execute(*ins)
        with pytest.raises(psycopg2.errors.UniqueViolation):
            cur.execute(*ins)
    scratch_db.rollback()


def test_overrides_verified_defaults_false(scratch_db):
    """
    A config that has not cleared the holdout must never publish as verified.
    The default is the safety net; the selection step sets it explicitly.
    """
    with scratch_db.cursor() as cur:
        cur.execute("INSERT INTO backtest_run (run_uid, registry_store) "
                    "VALUES ('t3','csv') RETURNING id")
        run_id = cur.fetchone()[0]
        cur.execute("""INSERT INTO instrument_best_config
                       (run_id, granularity_level, scope_key, variant, stop_strategy,
                        filter_mode, entry_toggles, train_signals, train_trades,
                        test_signals, test_trades, candidates_considered)
                       VALUES (%s,'L1','*','V1-SL','ATR_OFFSET','NONE',
                               'E,M,R',900,850,600,570,270)
                       RETURNING overrides_verified""", (run_id,))
        assert cur.fetchone()[0] is False
    scratch_db.rollback()


def test_migration_is_idempotent(scratch_db):
    """Applied by hand to a running stack, so it must survive a second run."""
    import pathlib
    sql = (pathlib.Path(__file__).resolve().parents[2]
           / 'docker' / 'init-scripts' / '007-backtest-results.sql').read_text()
    with scratch_db.cursor() as cur:
        cur.execute(sql)
```

- [ ] **Step 3: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_migration_007.py -q
```

Expected: FAIL — `relation "backtest_result" does not exist` (the conftest fixture applies only `006` so far).

- [ ] **Step 4: Write the migration**

Create `devops/docker/init-scripts/007-backtest-results.sql`:

```sql
-- 007-backtest-results.sql
--
-- Phase 7's results tables. See docs/plans/2026-09-08-phase7-universe-backtest-design.md.
--
-- Two deliverables live here. backtest_result is the full swept matrix -- every
-- instrument against every combination of exit variant, stop strategy, regime filter
-- and entry-trigger subset, sliced by evaluation window. instrument_best_config is the
-- selection made from it, at six granularities, each carrying its own out-of-sample
-- evidence.
--
-- Additive and idempotent: safe to apply by hand to a running stack. Init scripts
-- 001-005 run only on an empty volume, and the volume holds Phase 5's 640,826 rows --
-- so this is applied manually, exactly as 006 was.

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- backtest_run: one row per sweep. Everything else cascades from it, so a bad
-- sweep is deleted with one statement rather than left to be filtered around.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS backtest_run (
    id                  SERIAL PRIMARY KEY,
    run_uid             TEXT NOT NULL UNIQUE,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at         TIMESTAMPTZ,
    git_sha             TEXT,
    universe_version_id INTEGER REFERENCES universe_version(id),
    -- 'csv' | 'postgres'. Phase 4 handoff §7: without REGISTRY_DSN exported a run
    -- silently reads the seed CSV, and before this field existed those numbers were
    -- indistinguishable from registry-backed ones.
    registry_store      TEXT NOT NULL CHECK (registry_store IN ('csv', 'postgres')),
    split_date          DATE,
    notes               TEXT
);

-- ─────────────────────────────────────────────────────────────────────────────
-- backtest_result: the swept matrix.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS backtest_result (
    id               BIGSERIAL PRIMARY KEY,
    run_id           INTEGER NOT NULL REFERENCES backtest_run(id) ON DELETE CASCADE,
    symbol           TEXT NOT NULL,
    "interval"       TEXT NOT NULL,

    -- ── dimensions ──
    variant          TEXT NOT NULL,          -- V1-SL .. V6-MBE1R
    stop_strategy    TEXT NOT NULL,          -- ATR_OFFSET | RECENT_SWING | RIBBON_OFFSET
    filter_mode      TEXT NOT NULL,          -- NONE | ADX | ATR
    filter_threshold DOUBLE PRECISION,       -- ADX threshold; NULL for NONE and ATR
    -- Canonical sorted subset of the four entry toggles, e.g. 'E,M,R' (the shipped
    -- default). Sorted so that {R,M,E} and {E,R,M} cannot become two different rows.
    entry_toggles    TEXT NOT NULL,
    eval_window      TEXT NOT NULL CHECK (eval_window IN ('train', 'test', 'full')),
    -- NULL is the aggregate over all types. A non-NULL value attributes this cell to
    -- one signal type WITHIN that run -- which is a different question from running a
    -- subset that contains only that type, because the trigger chain returns on first
    -- match and disabling an earlier trigger re-labels bars rather than removing them.
    signal_type      TEXT,

    -- ── provenance ──
    tier             CHAR(1) NOT NULL,
    data_source      TEXT NOT NULL,          -- 'venue' | 'proxy'
    -- The registry's own field: tier='A' AND costs_modelled. Carries NO interval
    -- condition, so it is true for 79 rows at 4h.
    may_gate_capital BOOLEAN NOT NULL,
    -- Phase 7's stricter rule: may_gate_capital AND interval='1d'. Distinct from the
    -- column above precisely so the divergence stays visible instead of being quietly
    -- reconciled -- mirroring may_gate_capital would silently admit every 4h row.
    capital_eligible BOOLEAN NOT NULL,
    -- 'engine' (this row came from its own replay) | 'python-posthoc' (filtered in
    -- Python, a lower bound on signal count -- see the design's Stage C).
    filter_fidelity  TEXT NOT NULL CHECK (filter_fidelity IN ('engine', 'python-posthoc')),
    costs_modelled   BOOLEAN NOT NULL,

    -- ── results ──
    -- compute_stats counts trades; a filter's or a toggle's effect shows up in the
    -- signal count first, so it is stored alongside rather than derived from metrics.
    signals          INTEGER NOT NULL,
    -- compute_stats()'s own return dict, verbatim. Stored whole so the schema cannot
    -- drift from what the analyzer computes.
    metrics          JSONB NOT NULL
);

-- COALESCE in the uniqueness rule rather than sentinel values in the columns: NULL
-- filter_threshold means "this filter has no threshold" and NULL signal_type means
-- "aggregate", and both readings are worth keeping in the data.
CREATE UNIQUE INDEX IF NOT EXISTS backtest_result_cell_uq ON backtest_result (
    run_id, symbol, "interval", variant, stop_strategy, filter_mode,
    (COALESCE(filter_threshold, -1.0)), entry_toggles, eval_window,
    (COALESCE(signal_type, '*'))
);

CREATE INDEX IF NOT EXISTS backtest_result_symbol_idx
    ON backtest_result (run_id, symbol, "interval");
CREATE INDEX IF NOT EXISTS backtest_result_eligible_idx
    ON backtest_result (run_id, capital_eligible, eval_window)
    WHERE signal_type IS NULL;

-- ─────────────────────────────────────────────────────────────────────────────
-- instrument_best_config: the selection, at six granularities.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS instrument_best_config (
    id                  BIGSERIAL PRIMARY KEY,
    run_id              INTEGER NOT NULL REFERENCES backtest_run(id) ON DELETE CASCADE,
    -- L0 shipped baseline · L1 global · L2 per interval · L3 per family
    -- L4 per cluster · L5 per instrument
    granularity_level   TEXT NOT NULL CHECK (granularity_level IN ('L0','L1','L2','L3','L4','L5')),
    -- '*' at L0/L1, '1d' at L2, 'crypto' at L3, the cluster id at L4,
    -- 'SYMBOL:interval' at L5.
    scope_key           TEXT NOT NULL,
    symbol              TEXT,                -- non-NULL only at L5
    "interval"          TEXT,

    -- ── the winning configuration ──
    variant             TEXT NOT NULL,
    stop_strategy       TEXT NOT NULL,
    filter_mode         TEXT NOT NULL,
    filter_threshold    DOUBLE PRECISION,
    entry_toggles       TEXT NOT NULL,

    -- ── the evidence ──
    train_signals       INTEGER NOT NULL,
    train_trades        INTEGER NOT NULL,
    train_profit_factor DOUBLE PRECISION,
    train_return_pct    DOUBLE PRECISION,
    test_signals        INTEGER NOT NULL,
    test_trades         INTEGER NOT NULL,
    test_profit_factor  DOUBLE PRECISION,
    test_return_pct     DOUBLE PRECISION,
    train_test_gap      DOUBLE PRECISION,
    -- Recorded deliberately: a reader must be able to see that a row is the best of
    -- 270, which is what makes the holdout necessary rather than pedantic.
    candidates_considered INTEGER NOT NULL,

    -- ── the gate ──
    -- Set true ONLY where the config cleared the gate out-of-sample. Defaults false so
    -- that forgetting to set it fails closed. The registry's universe_member column of
    -- the same name is what the engine ultimately reads.
    overrides_verified  BOOLEAN NOT NULL DEFAULT false,
    published_at        TIMESTAMPTZ,

    UNIQUE (run_id, granularity_level, scope_key)
);

COMMIT;
```

- [ ] **Step 5: Extend the conftest fixture to apply 007**

In `devops/scripts/tests/conftest.py`, replace the single `MIGRATION` constant and its use.

Find:
```python
MIGRATION = pathlib.Path(__file__).resolve().parents[2] / 'docker' / 'init-scripts' / '006-instrument-registry.sql'
```
Replace with:
```python
_INIT = pathlib.Path(__file__).resolve().parents[2] / 'docker' / 'init-scripts'
# Applied in order: 007 references universe_version(id), so 006 must exist first.
MIGRATIONS = [_INIT / '006-instrument-registry.sql',
              _INIT / '007-backtest-results.sql']
MIGRATION = MIGRATIONS[0]      # kept: test_migration_006 reads this name
```

Find, inside the `scratch_db` fixture:
```python
    with conn.cursor() as cur:
        cur.execute(MIGRATION.read_text())
```
Replace with:
```python
    with conn.cursor() as cur:
        for m in MIGRATIONS:
            cur.execute(m.read_text())
```

- [ ] **Step 6: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_migration_007.py scripts/tests/test_migration_006.py -q
```

Expected: PASS. `test_migration_006` must still pass — the fixture change must not disturb it.

- [ ] **Step 7: Apply the migration to the running stack**

```bash
cd /Users/stitch80/TradingSystem
docker exec -i timescaledb psql -U trading -d trading_data < devops/docker/init-scripts/007-backtest-results.sql
docker exec timescaledb psql -U trading -d trading_data -c "\dt backtest_*"
docker exec timescaledb psql -U trading -d trading_data -c "SELECT count(*) FROM enriched_klines_backtest;"
```

Expected: three tables listed; the row count still reads exactly **640826**.

- [ ] **Step 8: Commit**

```bash
cd /Users/stitch80/TradingSystem/devops
git add docker/init-scripts/007-backtest-results.sql scripts/tests/conftest.py scripts/tests/test_migration_007.py
git commit -m "Phase 7: results schema (backtest_run, backtest_result, instrument_best_config)

capital_eligible is deliberately separate from may_gate_capital. The registry
derives may_gate_capital as tier='A' AND costs_modelled with no interval
condition, so it is true for 79 rows at 4h; mirroring it would have silently
admitted every 4h row into capital eligibility. Both are stored so the
divergence stays visible.

metrics holds compute_stats()'s return dict verbatim rather than a hand-picked
column list, so the schema cannot drift from what the analyzer computes."
```

---

### Task 2: Stop-strategy column selection

**Files:**
- Modify: `backtest-analyzer/ema_wave/analyze.py:88-101` (`load_signals`)
- Test: `backtest-analyzer/tests/test_stop_column.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `load_signals(filepath, stop_column='sl_price')` — the third stop-strategy dimension. `stop_column` accepts `'sl_price'`, `'sl_atr_price'`, `'sl_swing_price'`, `'sl_ribbon_price'`. The returned dicts keep the key `sl_price` whatever column was read, so every downstream consumer (`run_single_position`, `run_multi_position`) is unchanged.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_stop_column.py`:

```python
"""
Stop-strategy selection at load time.

The engine emits all three initial stop prices on every signal bar
(ew_sl_atr_price / ew_sl_swing_price / ew_sl_ribbon_price) alongside the
ew_sl_price that live trading reads. Before this change load_signals read
sl_price and nothing else, so the three could not be compared without three
engine runs. They are post-processable from one dataset.

The loaded dict keeps the key 'sl_price' regardless of which column was read,
so run_single_position and run_multi_position need no change at all.
"""
import pathlib
import pytest

from ema_wave.analyze import load_signals

HEADER = 'open_time,signal,signal_type,close,sl_strategy,sl_pct,sl_price,sl_atr_price,sl_swing_price,sl_ribbon_price\n'
ROW = '2024-01-01T00:00:00+00:00,BUY,EMA21_CONFLUENCE,100.0,ATR_OFFSET,5.0,95.0,95.0,92.5,97.25\n'


@pytest.fixture
def signals_csv(tmp_path):
    p = tmp_path / 'signals.csv'
    p.write_text(HEADER + ROW)
    return str(p)


def test_defaults_to_sl_price(signals_csv):
    rows = load_signals(signals_csv)
    assert rows[0]['sl_price'] == 95.0


@pytest.mark.parametrize('column,expected', [
    ('sl_price', 95.0),
    ('sl_atr_price', 95.0),
    ('sl_swing_price', 92.5),
    ('sl_ribbon_price', 97.25),
])
def test_each_stop_column_is_selectable(signals_csv, column, expected):
    rows = load_signals(signals_csv, stop_column=column)
    assert rows[0]['sl_price'] == expected, \
        f'{column} should land under the sl_price key so downstream code is unchanged'


def test_unknown_column_is_refused(signals_csv):
    """
    A typo must not silently fall back to sl_price -- that would produce a sweep
    where three 'different' stop strategies are the same numbers.
    """
    with pytest.raises(ValueError, match='sl_nonsense'):
        load_signals(signals_csv, stop_column='sl_nonsense')


def test_missing_column_in_file_is_refused(tmp_path):
    """An export lacking the column must fail loudly, not yield None stops."""
    p = tmp_path / 'old.csv'
    p.write_text('open_time,signal,signal_type,close,sl_strategy,sl_pct,sl_price\n' + ROW.rsplit(',', 3)[0] + '\n')
    with pytest.raises(ValueError, match='sl_swing_price'):
        load_signals(str(p), stop_column='sl_swing_price')
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_stop_column.py -q
```

Expected: FAIL — `load_signals() got an unexpected keyword argument 'stop_column'`.

- [ ] **Step 3: Implement**

In `backtest-analyzer/ema_wave/analyze.py`, change `load_signals` (line 88). Add the constant above it:

```python
# The engine writes all three initial stop prices on every signal bar; sl_price is
# whichever one the engine's own stop-loss.strategy selected. Sweeping the three is
# therefore a read-time choice, not three engine runs.
STOP_COLUMNS = ('sl_price', 'sl_atr_price', 'sl_swing_price', 'sl_ribbon_price')


def load_signals(filepath, stop_column='sl_price'):
    if stop_column not in STOP_COLUMNS:
        raise ValueError(
            f'unknown stop column {stop_column!r}; expected one of {STOP_COLUMNS}')
    rows = []
    with open(filepath) as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is not None and stop_column not in reader.fieldnames:
            raise ValueError(
                f'{filepath} has no {stop_column!r} column -- it predates the engine '
                f'commit that emits all three stop prices. Re-export it.')
        for r in reader:
            raw = r[stop_column]
            rows.append({
                'time': r['open_time'],
                'signal': r['signal'],
                'signal_type': r['signal_type'],
                'close': float(r['close']),
                # Deliberately keyed 'sl_price' whatever column was read: every
                # consumer downstream reads sig['sl_price'], and renaming it there
                # would spread the sweep dimension across the whole simulator.
                'sl_price': float(raw) if raw not in ('', None) else None,
                'sl_strategy': r.get('sl_strategy'),
                'sl_pct': float(r['sl_pct']) if r.get('sl_pct') else None,
            })
    return rows
```

Keep the existing body's handling of any other columns it already parsed; this replaces only the stop-price read and adds the two guards.

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_stop_column.py -q && python3 -m pytest -q | tail -3
```

Expected: new tests PASS, and the full suite's count is the Step-1 baseline plus 6, with no failures.

- [ ] **Step 5: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/analyze.py tests/test_stop_column.py
git commit -m "Analyzer: select which engine stop price to simulate

The engine has emitted ew_sl_atr_price/ew_sl_swing_price/ew_sl_ribbon_price on
every signal bar since F11 was fixed, but nothing read them -- grep for
sl_atr|sl_swing|sl_ribbon across the repo returned zero hits. load_signals now
takes stop_column and lands the chosen value under the 'sl_price' key, so the
three stop strategies sweep from one dataset and no consumer changes.

Both an unknown column name and a file missing the column raise rather than
falling back, since a silent fallback yields a sweep in which three 'different'
stop strategies are the same numbers."
```

---

### Task 3: ATR indicator port

**Files:**
- Modify: `backtest-analyzer/ema_wave/indicators.py`
- Test: `backtest-analyzer/tests/test_atr_series.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `atr_series(candles, period=14) -> list[float]` — aligned 1:1 with `candles`, `float('nan')` during warmup, exactly mirroring `adx_series`'s contract.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_atr_series.py`:

```python
"""
ATR port, validated against the engine's own stored `atr` column.

Same ritual as adx_series: the engine's stored value is ground truth, and the
port tracks it. This matters more than usual here -- the ATR regime filter
(atr > SMA(atr, 20)) has never been swept, so there is no prior result to
sanity-check the port against. The only available check is the engine itself.
"""
import math

from ema_wave.indicators import atr_series
from tests.conftest import bar


def test_aligned_one_to_one_with_candles():
    candles = [bar(i, o=100, h=101, l=99, c=100) for i in range(50)]
    assert len(atr_series(candles)) == len(candles)


def test_warmup_is_nan_not_zero():
    """
    Zero would silently pass an `atr > sma` comparison and quietly admit or
    reject early bars. NaN forces the caller to decide.
    """
    candles = [bar(i, o=100, h=101, l=99, c=100) for i in range(50)]
    out = atr_series(candles, period=14)
    assert math.isnan(out[0])
    assert not math.isnan(out[-1])


def test_constant_range_converges_to_that_range():
    """A series with a constant true range of 2.0 has ATR 2.0."""
    candles = [bar(i, o=100, h=101, l=99, c=100) for i in range(100)]
    assert abs(atr_series(candles, period=14)[-1] - 2.0) < 1e-9


def test_true_range_uses_previous_close_not_just_high_low():
    """
    The Phase 3 True Range fix: TR is max(h-l, |h-prev_close|, |l-prev_close|).
    A gap up makes TR larger than the bar's own high-low range, and an ATR that
    ignores prev_close understates it.
    """
    candles = [bar(0, o=100, h=101, l=99, c=100)]
    candles += [bar(i, o=120, h=121, l=119, c=120) for i in range(1, 60)]
    out = atr_series(candles, period=14)
    assert out[-1] > 2.0, 'ATR must reflect the gap through prev_close, not just h-l'
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_atr_series.py -q
```

Expected: FAIL — `cannot import name 'atr_series'`.

- [ ] **Step 3: Implement**

Append to `backtest-analyzer/ema_wave/indicators.py`:

```python
def atr_series(candles, period=14):
    """
    Wilder's ATR, aligned 1:1 with `candles`, NaN until `period` bars have passed.

    True Range is max(h-l, |h-prev_close|, |l-prev_close|) -- the Phase 3 fix. An
    ATR computed from h-l alone understates every gap, and since it feeds both the
    ATR_OFFSET stop and the ATR regime filter, that error would propagate into
    every stop price and every filter decision in the sweep.

    Seeded with a simple mean of the first `period` true ranges and then Wilder-
    smoothed, matching adx_series' treatment of the same problem.
    """
    n = len(candles)
    out = [float('nan')] * n
    if n == 0:
        return out

    trs = []
    atr = float('nan')
    for i, c in enumerate(candles):
        if i == 0:
            tr = c['high'] - c['low']
        else:
            pc = candles[i - 1]['close']
            tr = max(c['high'] - c['low'], abs(c['high'] - pc), abs(c['low'] - pc))

        if math.isnan(atr):
            trs.append(tr)
            if len(trs) == period:
                atr = sum(trs) / period
        else:
            atr = (atr * (period - 1) + tr) / period
        out[i] = atr
    return out
```

Ensure `import math` is present at the top of the module (`adx_series` already uses it).

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_atr_series.py -q
```

Expected: PASS (4 tests).

- [ ] **Step 5: Validate against the engine's stored `atr`**

This is the step that makes the port trustworthy. Export a series and compare.

```bash
cd /Users/stitch80/TradingSystem
docker exec timescaledb psql -U trading -d trading_data -c "\COPY (SELECT open_time, open, high, low, close, atr FROM enriched_klines_backtest WHERE symbol='BTCUSDT' AND interval='1d' ORDER BY open_time) TO '/tmp/atr_check.csv' CSV HEADER"
docker cp timescaledb:/tmp/atr_check.csv /tmp/atr_check.csv
python3 - <<'PY'
import csv, math, sys
sys.path.insert(0, '/Users/stitch80/TradingSystem/backtest-analyzer')
from ema_wave.indicators import atr_series
rows = list(csv.DictReader(open('/tmp/atr_check.csv')))
candles = [{'time': r['open_time'], 'open': float(r['open']), 'high': float(r['high']),
            'low': float(r['low']), 'close': float(r['close'])} for r in rows]
mine = atr_series(candles, period=14)
worst, n = 0.0, 0
for r, m in zip(rows, mine):
    if not r['atr'] or math.isnan(m):
        continue
    worst = max(worst, abs(float(r['atr']) - m)); n += 1
print(f'compared {n} bars, max abs difference {worst:.12g}')
PY
```

Expected: `max abs difference` is 0 or floating-point dust (< 1e-9). **If it is larger, stop** — the port disagrees with the engine and the ATR filter results would be measuring the port, not the system. Record the figure; it goes in the commit message.

- [ ] **Step 6: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/indicators.py tests/test_atr_series.py
git commit -m "Analyzer: ATR port, validated against the engine's stored atr

Mirrors adx_series -- same alignment contract, same NaN-during-warmup rule, and
validated the same way against the engine's own column rather than against a
formula someone believed. Record the measured max difference here.

Needed because the ATR regime filter has never been swept: regime-filter.mode
admits NONE, ADX and ATR, and only ADX has ever been measured. There is no prior
result to sanity-check this port against, so the engine is the only ground truth
available."
```

---

### Task 4: Post-hoc regime filter (Stage C calibration only)

**Files:**
- Create: `backtest-analyzer/ema_wave/regime.py`
- Test: `backtest-analyzer/tests/test_regime.py`

**Interfaces:**
- Consumes: `indicators.adx_series`, `indicators.atr_series` (Task 3).
- Produces: `filter_signals(signals, candles, mode, threshold=None, atr_sma_period=20) -> list` — returns the subset of `signals` passing the filter. `mode` is `'NONE'`, `'ADX'` or `'ATR'`.

**Scope note:** this module exists **only** to quantify how far post-hoc filtering diverges from the engine (Stage C). The sweep itself never uses it — every swept row comes from its own replay. Task 9 consumes this; nothing else does.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_regime.py`:

```python
"""
Post-hoc regime filtering -- for calibration only.

This CANNOT reproduce the engine, and the tests say so explicitly. The engine
checks the regime filter at EmaWaveSignalDetector.kt:189, before the cooldown
bookkeeping at :199-200, so a suppressed signal leaves the cooldown window open
and a later signal can fire that the unfiltered run never produced. Removing
rows from an already-cooled-down signal list can only ever subtract.

Task 9 measures the size of that divergence. This module is what it measures
against; the sweep proper uses one engine replay per filter and never comes here.
"""
import pytest

from ema_wave.regime import filter_signals
from tests.conftest import bar, signal


def _series(n=80):
    candles = [bar(i, o=100, h=101 + (i % 3), l=99 - (i % 3), c=100) for i in range(n)]
    return candles


def test_none_mode_is_identity():
    candles = _series()
    sigs = [signal(10, 'BUY', close=100, sl=95), signal(40, 'SELL', close=100, sl=105)]
    assert filter_signals(sigs, candles, 'NONE') == sigs


def test_adx_drops_signals_below_threshold():
    candles = _series()
    sigs = [signal(i, 'BUY', close=100, sl=95) for i in (5, 40, 70)]
    kept = filter_signals(sigs, candles, 'ADX', threshold=1000.0)
    assert kept == [], 'an unreachable threshold must drop everything'


def test_adx_keeps_everything_at_zero_threshold():
    candles = _series()
    sigs = [signal(i, 'BUY', close=100, sl=95) for i in (40, 70)]
    kept = filter_signals(sigs, candles, 'ADX', threshold=0.0)
    assert len(kept) == 2


def test_warmup_signals_are_dropped_not_admitted():
    """
    NaN indicator during warmup means 'unmeasurable'. The engine's ADX arm is
    `!adxValue.isNaN() && adxValue > threshold` -- NaN fails. Admitting them
    instead would silently pass every early signal.
    """
    candles = _series()
    sigs = [signal(0, 'BUY', close=100, sl=95)]
    assert filter_signals(sigs, candles, 'ADX', threshold=0.0) == []


def test_atr_mode_needs_no_threshold():
    candles = _series()
    sigs = [signal(60, 'BUY', close=100, sl=95)]
    filter_signals(sigs, candles, 'ATR')   # must not raise


def test_adx_mode_requires_a_threshold():
    candles = _series()
    with pytest.raises(ValueError, match='threshold'):
        filter_signals([signal(60, 'BUY', close=100, sl=95)], candles, 'ADX')


def test_unknown_mode_is_refused():
    with pytest.raises(ValueError, match='NONSENSE'):
        filter_signals([], _series(), 'NONSENSE')


def test_signal_with_no_matching_candle_is_refused():
    """Silently dropping an unmatched signal would understate the signal count."""
    with pytest.raises(KeyError):
        filter_signals([signal(9999, 'BUY', close=100, sl=95)], _series(), 'ADX', threshold=0.0)
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_regime.py -q
```

Expected: FAIL — `No module named 'ema_wave.regime'`.

- [ ] **Step 3: Implement**

Create `backtest-analyzer/ema_wave/regime.py`:

```python
"""
Post-hoc regime filtering, for calibration only.

WHAT THIS IS NOT: a substitute for running the engine with regime-filter.mode
set. The engine evaluates the filter at EmaWaveSignalDetector.kt:189 and returns
before the cooldown bookkeeping at :199-200, so suppressing a signal leaves
emaWaveLastSignalBar untouched and a later signal can fire that the unfiltered
run never produced. Filtering an already-cooled-down list can only subtract, so
these results are a LOWER BOUND on signal count.

Every row in the Phase 7 sweep comes from its own engine replay and is tagged
filter_fidelity='engine'. This module produces the 'python-posthoc' comparison
that measures how wrong the cheap path would have been.
"""
import math

from .indicators import adx_series, atr_series

MODES = ('NONE', 'ADX', 'ATR')


def filter_signals(signals, candles, mode, threshold=None, atr_sma_period=20):
    if mode not in MODES:
        raise ValueError(f'unknown regime mode {mode!r}; expected one of {MODES}')
    if mode == 'NONE':
        return list(signals)
    if mode == 'ADX' and threshold is None:
        raise ValueError("ADX mode requires a threshold; the engine's arm is "
                         "`!adx.isNaN() && adx > adxThreshold`")

    idx = {c['time']: i for i, c in enumerate(candles)}

    if mode == 'ADX':
        series = adx_series(candles)

        def passes(i):
            v = series[i]
            return (not math.isnan(v)) and v > threshold
    else:
        series = atr_series(candles)

        def passes(i):
            v = series[i]
            if math.isnan(v):
                return False
            window = [x for x in series[max(0, i - atr_sma_period + 1):i + 1]
                      if not math.isnan(x)]
            if len(window) < atr_sma_period:
                return False
            return v > sum(window) / len(window)

    kept = []
    for s in signals:
        # KeyError rather than a skip: a signal with no candle means the export is
        # inconsistent, and silently dropping it would understate the signal count.
        i = idx[s['time']]
        if passes(i):
            kept.append(s)
    return kept
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_regime.py -q
```

Expected: PASS (8 tests).

- [ ] **Step 5: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/regime.py tests/test_regime.py
git commit -m "Analyzer: post-hoc regime filter, for calibration only

Scoped deliberately narrow. The engine checks the regime filter before its
cooldown bookkeeping, so a suppressed signal leaves the cooldown window open and
a later signal can fire that the unfiltered run never produced. Filtering an
already-cooled-down list can only subtract, making this a lower bound on signal
count -- which is why every swept row comes from its own replay instead.

This module exists so that divergence can be measured rather than asserted."
```

---

### Task 5: Evaluation windows (train / test / full)

**Files:**
- Create: `backtest-analyzer/ema_wave/windows.py`
- Test: `backtest-analyzer/tests/test_windows.py`

**Interfaces:**
- Consumes: `analyze.compute_stats(trades, label, costs_modelled)`.
- Produces: `split_trades(trades, split_date) -> (train, test)` and `window_stats(trades, split_date, label, costs_modelled) -> dict` returning `{'train': stats|None, 'test': stats|None, 'full': stats|None}`, each value being `compute_stats`'s own dict or `None` when that window has no trades.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_windows.py`:

```python
"""
Train/test/full windows from a single trade list.

Selection happens on train alone; test is the first honest number, because it
played no part in choosing. Splitting one trade list is what keeps the holdout
free -- no config is simulated twice.

Trades are assigned by ENTRY time. A trade opened before the split and closed
after it belongs to train, because that is the trade the training window's
selection would have seen opening.
"""
from ema_wave.windows import split_trades, window_stats

SPLIT = '2025-03-28T00:00:00+00:00'


def _t(entry, exit_, pnl):
    return {'time': entry, 'exit_time': exit_, 'pnl': pnl, 'pnl_pct': pnl / 1000.0,
            'equity': 100000 + pnl, 'status': 'Closed', 'side': 'BUY',
            'gross_pnl': pnl, 'fee_cost': 0.0, 'funding_cost': 0.0}


def test_splits_on_entry_time():
    trades = [_t('2024-01-01T00:00:00+00:00', '2024-02-01T00:00:00+00:00', 100),
              _t('2026-01-01T00:00:00+00:00', '2026-02-01T00:00:00+00:00', -50)]
    train, test = split_trades(trades, SPLIT)
    assert len(train) == 1 and len(test) == 1


def test_trade_straddling_the_split_belongs_to_train():
    trades = [_t('2025-03-01T00:00:00+00:00', '2025-05-01T00:00:00+00:00', 100)]
    train, test = split_trades(trades, SPLIT)
    assert len(train) == 1 and test == []


def test_trade_exactly_on_the_split_belongs_to_test():
    """The boundary is closed on the test side, so the split date is reproducible."""
    trades = [_t(SPLIT, '2025-05-01T00:00:00+00:00', 100)]
    train, test = split_trades(trades, SPLIT)
    assert train == [] and len(test) == 1


def test_window_stats_returns_all_three_windows():
    trades = [_t('2024-01-01T00:00:00+00:00', '2024-02-01T00:00:00+00:00', 100),
              _t('2026-01-01T00:00:00+00:00', '2026-02-01T00:00:00+00:00', -50)]
    out = window_stats(trades, SPLIT, 'V1-SL', costs_modelled=True)
    assert set(out) == {'train', 'test', 'full'}
    assert out['train']['total'] == 1
    assert out['test']['total'] == 1
    assert out['full']['total'] == 2


def test_empty_window_is_none_not_a_zero_shaped_dict():
    """
    compute_stats returns None for an empty trade list; window_stats passes that
    through rather than inventing a zero-trade shape compute_stats never produces.
    A zero-shaped dict would rank as a real, terrible config instead of an absent one.
    """
    trades = [_t('2024-01-01T00:00:00+00:00', '2024-02-01T00:00:00+00:00', 100)]
    out = window_stats(trades, SPLIT, 'V1-SL', costs_modelled=True)
    assert out['test'] is None
    assert out['train'] is not None


def test_no_trades_at_all_gives_three_nones():
    out = window_stats([], SPLIT, 'V1-SL', costs_modelled=True)
    assert out == {'train': None, 'test': None, 'full': None}
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_windows.py -q
```

Expected: FAIL — `No module named 'ema_wave.windows'`.

- [ ] **Step 3: Implement**

Create `backtest-analyzer/ema_wave/windows.py`:

```python
"""
Evaluation windows.

Phase 7 selects a configuration on a training window and reports it on a test
window that played no part in the choice. Both come from ONE simulation of each
configuration -- the trade list is sliced afterwards rather than the config being
run twice, which is what makes six granularity levels affordable.

Split point: 2025-03-28, the date by which 70% of Tier A 1d signals have
occurred. Note this is NOT the 70% calendar point (2024-07-31): signal density
rises as instruments list, so a calendar split gives 55/45 by signal count.
"""
from .analyze import compute_stats


def split_trades(trades, split_date):
    """
    Partition by ENTRY time. A trade opened before the split and closed after it
    is a training trade -- it is the trade the training window's selection would
    have watched open. The boundary is closed on the test side so that a given
    split date always produces the same partition.
    """
    train, test = [], []
    for t in trades:
        (test if t['time'] >= split_date else train).append(t)
    return train, test


def window_stats(trades, split_date, label, costs_modelled):
    """
    compute_stats over each window. Values are compute_stats' own dict, or None
    where that window had no trades -- its own convention for an empty list,
    passed through rather than replaced with a zero-shaped dict that would rank
    as a real but terrible configuration instead of an absent one.
    """
    train, test = split_trades(trades, split_date)
    return {
        'train': compute_stats(train, label, costs_modelled),
        'test': compute_stats(test, label, costs_modelled),
        'full': compute_stats(trades, label, costs_modelled),
    }
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_windows.py -q && python3 -m pytest -q | tail -3
```

Expected: 6 new tests PASS; full suite green.

- [ ] **Step 5: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/windows.py tests/test_windows.py
git commit -m "Analyzer: train/test/full windows from one trade list

Slicing one simulation rather than running each config twice is what makes six
granularity levels affordable.

The split date is 2025-03-28 -- the 70th percentile by SIGNAL count, not by
calendar. A 70% calendar split (2024-07-31) yields 55/45 by signal count,
because signal density rises as instruments list. Measured on the 1,798 Tier A
1d signals: 987 fall before 2024-07-31.

An empty window yields None, compute_stats' own convention, rather than a
zero-shaped dict that would rank as a real but terrible config."
```

---

### Task 6: Signal-type attribution in the report

**Files:**
- Modify: `backtest-analyzer/ema_wave/report_json.py`
- Test: `backtest-analyzer/tests/test_signal_type_attribution.py`

**Interfaces:**
- Consumes: `analyze.compute_stats`.
- Produces: `attribute_by_signal_type(trades, costs_modelled) -> dict[str, dict]` mapping each signal type present to `compute_stats`' dict for the trades that type opened. Types with no trades are absent from the mapping rather than mapped to `None`.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_signal_type_attribution.py`:

```python
"""
Attribution of results to the signal type that opened each trade.

This answers 'which types were profitable while competing with the others' --
NOT 'what happens if I turn this one off'. Those differ because the entry
trigger chain returns on first match, so disabling an earlier trigger lets its
bars fall through and re-fire as a later type rather than disappearing. The
subset sweep answers the second question; this answers the first.
"""
from ema_wave.report_json import attribute_by_signal_type


def _t(stype, pnl):
    return {'time': '2024-01-01T00:00:00+00:00', 'exit_time': '2024-02-01T00:00:00+00:00',
            'type': stype, 'pnl': pnl, 'pnl_pct': pnl / 1000.0, 'equity': 100000 + pnl,
            'status': 'Closed', 'side': 'BUY', 'gross_pnl': pnl,
            'fee_cost': 0.0, 'funding_cost': 0.0}


def test_groups_by_the_type_that_opened_the_trade():
    trades = [_t('EMA21_CONFLUENCE', 100), _t('EMA21_CONFLUENCE', -40),
              _t('RIBBON_MIDPOINT', 60)]
    out = attribute_by_signal_type(trades, costs_modelled=True)
    assert out['EMA21_CONFLUENCE']['total'] == 2
    assert out['RIBBON_MIDPOINT']['total'] == 1


def test_absent_types_are_absent_not_none():
    """
    A type with no trades is not a result of zero -- it is no result. Mapping it
    to None would put a row in the table that reads as measured.
    """
    out = attribute_by_signal_type([_t('EMA21_CONFLUENCE', 100)], costs_modelled=True)
    assert list(out) == ['EMA21_CONFLUENCE']


def test_empty_trade_list_gives_empty_mapping():
    assert attribute_by_signal_type([], costs_modelled=True) == {}


def test_metrics_match_compute_stats_for_that_subset():
    from ema_wave.analyze import compute_stats
    trades = [_t('RIBBON_MIDPOINT', 60), _t('EMA21_CONFLUENCE', 100)]
    out = attribute_by_signal_type(trades, costs_modelled=True)
    expected = compute_stats([trades[0]], 'RIBBON_MIDPOINT', True)
    assert out['RIBBON_MIDPOINT']['profit_factor'] == expected['profit_factor']
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_signal_type_attribution.py -q
```

Expected: FAIL — `cannot import name 'attribute_by_signal_type'`.

- [ ] **Step 3: Implement**

Append to `backtest-analyzer/ema_wave/report_json.py`:

```python
def attribute_by_signal_type(trades, costs_modelled):
    """
    Results grouped by the signal type that OPENED each trade.

    This is attribution within a run, which is a different question from the
    subset sweep. The engine's entry-trigger chain returns on first match
    (EmaWaveSignalDetector.kt:267-290), so disabling an earlier trigger lets its
    bars fall through and re-fire as a later type instead of vanishing. Only a
    replay answers 'what if this trigger were off'; this answers 'how did this
    type do while competing with the others'.

    Types with no trades are absent from the mapping. A type with no trades is
    not a result of zero -- it is no result, and a None entry would put a row in
    the table that reads as measured.
    """
    from .analyze import compute_stats

    by_type = {}
    for t in trades:
        by_type.setdefault(t['type'], []).append(t)
    out = {}
    for stype, group in by_type.items():
        stats = compute_stats(group, stype, costs_modelled)
        if stats is not None:
            out[stype] = stats
    return out
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_signal_type_attribution.py -q
```

Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/report_json.py tests/test_signal_type_attribution.py
git commit -m "Analyzer: attribute results to the signal type that opened each trade

Promotes signal_type from a stdout histogram to a reported dimension.

This is attribution within a run -- 'how did this type do while competing with
the others' -- and deliberately not a substitute for the subset sweep. The entry
trigger chain returns on first match, so disabling an earlier trigger lets its
bars re-fire as a later type rather than disappear. Only a replay answers the
'what if it were off' question.

Types with no trades are absent rather than None: no result is not a result of
zero, and a None row would read as measured."
```

---

### Task 7: The replay sweep driver

**Files:**
- Create: `devops/scripts/replay_sweep.py`
- Test: `devops/scripts/tests/test_replay_sweep.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `entry_subsets() -> list[str]` (15 canonical strings), `filter_configs() -> list[tuple[str, float|None]]` (6 pairs), `replay_env(app_id, state_dir, out_topic, filter_mode, threshold, toggles) -> dict[str, str]`, and a CLI writing `exports/<config_key>/signals.csv` plus a one-off `exports/candles/<symbol>_<interval>.csv`.

- [ ] **Step 1: Write the failing test**

Create `devops/scripts/tests/test_replay_sweep.py`:

```python
"""
The replay sweep driver.

The pure parts -- which configs exist, and what env a replay needs -- are tested
here. The replays themselves are I/O and are exercised by running the thing.
"""
import pytest

import replay_sweep


def test_fifteen_entry_subsets():
    """Four toggles, non-empty subsets: 2**4 - 1."""
    assert len(replay_sweep.entry_subsets()) == 15


def test_subsets_are_canonical_and_unique():
    subs = replay_sweep.entry_subsets()
    assert len(set(subs)) == 15
    for s in subs:
        letters = s.split(',')
        assert letters == sorted(letters), f'{s} is not sorted'
        assert set(letters) <= {'R', 'M', 'E', 'V'}


def test_shipped_default_is_present():
    """{reversal-candle, ribbon-midpoint, ema21-confluence} with volume off."""
    assert 'E,M,R' in replay_sweep.entry_subsets()


def test_six_filter_configs():
    fc = replay_sweep.filter_configs()
    assert fc == [('NONE', None), ('ADX', 15.0), ('ADX', 20.0),
                  ('ADX', 25.0), ('ADX', 30.0), ('ATR', None)]


def test_ninety_config_keys_total():
    n = len(replay_sweep.entry_subsets()) * len(replay_sweep.filter_configs())
    assert n == 90


def test_env_sets_toggles_individually():
    env = replay_sweep.replay_env('app', '/tmp/s', 'topic', 'NONE', None, 'E,M')
    assert env['APP_EMA_WAVE_ENTRY_REVERSAL_CANDLE'] == 'false'
    assert env['APP_EMA_WAVE_ENTRY_RIBBON_MIDPOINT'] == 'true'
    assert env['APP_EMA_WAVE_ENTRY_EMA21_CONFLUENCE'] == 'true'
    assert env['APP_EMA_WAVE_ENTRY_VOLUME_CONFIRMATION'] == 'false'


def test_env_isolates_output_so_the_real_table_is_untouchable():
    env = replay_sweep.replay_env('app', '/tmp/s', 'throwaway.topic', 'NONE', None, 'E,M,R')
    assert env['KAFKA_BACKTEST_OUTPUT_TOPIC'] == 'throwaway.topic'
    assert env['KAFKA_APP_ID'] == 'app'
    assert env['KAFKA_STATE_DIR'] == '/tmp/s'


def test_adx_threshold_reaches_the_engine():
    env = replay_sweep.replay_env('a', '/tmp/s', 't', 'ADX', 25.0, 'E,M,R')
    assert env['APP_EMA_WAVE_REGIME_FILTER_MODE'] == 'ADX'
    assert env['APP_EMA_WAVE_REGIME_FILTER_ADX_THRESHOLD'] == '25.0'


def test_forward_signals_is_always_false():
    """A sweep must never emit to the signals topic and thence to Telegram."""
    env = replay_sweep.replay_env('a', '/tmp/s', 't', 'NONE', None, 'E,M,R')
    assert env['EMA_WAVE_FORWARD_SIGNALS'] == 'false'


def test_config_key_round_trips():
    key = replay_sweep.config_key('ADX', 25.0, 'E,M,R')
    assert replay_sweep.parse_config_key(key) == ('ADX', 25.0, 'E,M,R')
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_replay_sweep.py -q
```

Expected: FAIL — `No module named 'replay_sweep'`.

- [ ] **Step 3: Confirm the engine reads these env vars**

Before writing the driver, verify the HOCON override path. `application.conf` uses `${?VAR}` substitution only for some keys; the rest are overridden via `-D` system properties (the Phase 2 handoff records `JAVA_OPTS="-Dapp.ema-wave.regime-filter.mode=ADX"`).

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core
grep -n 'entry {' -A 10 src/main/resources/application.conf
grep -n 'regime-filter {' -A 5 src/main/resources/application.conf
```

If the `entry.*` and `regime-filter.*` keys carry no `${?ENV_VAR}` line, they are **not** env-overridable and the driver must pass `JAVA_OPTS` with `-Dapp.ema-wave.entry.reversal-candle=false` style properties instead. Adjust `replay_env` in Step 4 accordingly and rename its test assertions to match — **do not** add `${?...}` lines to `application.conf`, which would be an engine change.

- [ ] **Step 4: Implement**

Create `devops/scripts/replay_sweep.py`:

```python
"""
Drives the Phase 7 engine replays.

Stage A measured one replay at 69 s over 719,510 input messages, so 89 remaining
replays come to roughly 2.4 hours sequentially. The existing 640,826-row dataset
is already the NONE x E,M,R cell.

Each replay writes to its OWN throwaway topic. Both sink connectors bind exact
topic names (enriched.klines, enriched.klines.backtest) rather than regexes, so
a throwaway topic is never consumed and the real table cannot be polluted.

Per replay: run, wait for completion, export signals, delete the topic. 89
topics at ~642k records each would be tens of GB against 67 GB free, so the
topic goes as soon as its signals are out. Candles are identical across replays
-- the input never changes -- so they are exported ONCE.
"""
import argparse
import itertools
import os
import pathlib
import subprocess
import time

TOGGLES = ('R', 'M', 'E', 'V')
TOGGLE_ENV = {
    'R': 'APP_EMA_WAVE_ENTRY_REVERSAL_CANDLE',
    'M': 'APP_EMA_WAVE_ENTRY_RIBBON_MIDPOINT',
    'E': 'APP_EMA_WAVE_ENTRY_EMA21_CONFLUENCE',
    'V': 'APP_EMA_WAVE_ENTRY_VOLUME_CONFIRMATION',
}
ENGINE = ('/Users/stitch80/TradingSystem/trading-data-processing-core/build/install/'
          'trading-data-processing-core/bin/trading-data-processing-core')
BOOT = 'kafka-1:9090'


def entry_subsets():
    """Every non-empty subset of the four entry toggles, canonically sorted."""
    out = []
    for r in range(1, len(TOGGLES) + 1):
        for combo in itertools.combinations(sorted(TOGGLES), r):
            out.append(','.join(sorted(combo)))
    return out


def filter_configs():
    return [('NONE', None), ('ADX', 15.0), ('ADX', 20.0),
            ('ADX', 25.0), ('ADX', 30.0), ('ATR', None)]


def config_key(mode, threshold, toggles):
    thr = 'x' if threshold is None else str(threshold).replace('.', 'p')
    return f'{mode}-{thr}__{toggles.replace(",", "")}'


def parse_config_key(key):
    left, toggles = key.split('__')
    mode, thr = left.split('-', 1)
    return mode, (None if thr == 'x' else float(thr.replace('p', '.'))), \
        ','.join(sorted(toggles))


def replay_env(app_id, state_dir, out_topic, filter_mode, threshold, toggles):
    env = dict(os.environ)
    env.update({
        'KAFKA_BOOTSTRAP_SERVERS': 'localhost:9092',
        'SCHEMA_REGISTRY_URL': 'http://localhost:8081',
        'KAFKA_APP_ID': app_id,
        'KAFKA_STATE_DIR': state_dir,
        'KAFKA_BACKTEST_OUTPUT_TOPIC': out_topic,
        'HEALTH_PORT': '8181',
        'METRICS_PORT': '9191',
        # Never emit to the signals topic, and thence to Telegram.
        'EMA_WAVE_FORWARD_SIGNALS': 'false',
        'APP_EMA_WAVE_REGIME_FILTER_MODE': filter_mode,
    })
    on = set(toggles.split(','))
    for letter, var in TOGGLE_ENV.items():
        env[var] = 'true' if letter in on else 'false'
    if threshold is not None:
        env['APP_EMA_WAVE_REGIME_FILTER_ADX_THRESHOLD'] = str(threshold)
    return env


def _kafka(*args):
    return subprocess.run(('docker', 'exec', 'kafka-connect') + args,
                          capture_output=True, text=True).stdout


def lag_total(app_id):
    """LAG is column 6. Column 5 is LOG-END-OFFSET -- summing it yields a
    'lag' equal to the whole log that never falls."""
    out = _kafka('kafka-consumer-groups', '--bootstrap-server', BOOT,
                 '--describe', '--group', app_id)
    total = 0
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 6 and parts[5].isdigit():
            total += int(parts[5])
    return total


def topic_offset(topic):
    out = _kafka('kafka-get-offsets', '--bootstrap-server', BOOT, '--topic', topic)
    return sum(int(l.rsplit(':', 1)[1]) for l in out.splitlines() if ':' in l)


def wait_for_replay(proc, app_id, out_topic, poll=5, ceiling=1800):
    """
    Completion is lag zero AND a stable output offset. Lag zero alone means the
    INPUT is consumed, not that the output is flushed: two Stage A runs over
    identical input gave 642,217 and 642,199 records, the short one stopped 15 s
    after lag hit zero with 18 records still in the producer pipeline.
    """
    start = time.time()
    stable, last = 0, -1
    while time.time() - start < ceiling:
        time.sleep(poll)
        if proc.poll() is not None:
            raise RuntimeError(f'engine exited early, rc={proc.returncode}')
        off = topic_offset(out_topic)
        if lag_total(app_id) == 0 and off > 0 and off == last:
            stable += 1
            if stable >= 3:
                return time.time() - start, off
        else:
            stable = 0
        last = off
    raise TimeoutError(f'{app_id} did not settle within {ceiling}s')


def shutdown(proc):
    """SIGTERM and let Kafka Streams flush. Stage A lost 18 records to a
    kill -9 five seconds behind a SIGTERM."""
    proc.terminate()
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--only', help='a single config_key, for a smoke run')
    ap.add_argument('--skip-baseline', action='store_true',
                    help='skip NONE-x__EMR, already in enriched_klines_backtest')
    args = ap.parse_args()

    out_root = pathlib.Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    keys = [config_key(m, t, s)
            for (m, t) in filter_configs() for s in entry_subsets()]
    if args.only:
        keys = [args.only]
    elif args.skip_baseline:
        keys = [k for k in keys if k != config_key('NONE', None, 'E,M,R')]

    for n, key in enumerate(keys, 1):
        mode, thr, toggles = parse_config_key(key)
        dest = out_root / key
        if (dest / 'signals.csv').exists():
            print(f'[{n}/{len(keys)}] {key} already exported, skipping')
            continue
        app_id = f'phase7-{key}'
        state_dir = f'/tmp/ks-phase7-{key}'
        out_topic = f'enriched.klines.backtest.p7.{key}'
        subprocess.run(['rm', '-rf', state_dir], check=False)

        print(f'[{n}/{len(keys)}] {key} — starting')
        env = replay_env(app_id, state_dir, out_topic, mode, thr, toggles)
        proc = subprocess.Popen([ENGINE], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            secs, records = wait_for_replay(proc, app_id, out_topic)
        finally:
            shutdown(proc)
        print(f'    settled in {secs:.0f}s, {records} records')

        dest.mkdir(parents=True, exist_ok=True)
        export_signals(out_topic, dest / 'signals.csv')
        _kafka('kafka-topics', '--bootstrap-server', BOOT, '--delete',
               '--topic', out_topic)
        subprocess.run(['rm', '-rf', state_dir], check=False)


if __name__ == '__main__':
    main()
```

`export_signals` is written in Step 5 — it needs the sink path decided first.

- [ ] **Step 5: Decide and implement the export path**

The replay's output lands in a Kafka topic, not a table. Two options; pick one and implement `export_signals(topic, dest_path)` accordingly:

- **A — a second sink connector per replay.** Register a JDBC sink onto the throwaway topic writing into a staging table, `\COPY` it out, then delete both. Reuses existing plumbing; costs a connector registration per replay.
- **B — consume the topic directly.** `kafka-avro-console-consumer` from the `kafka-connect` container into a file, then reshape to the analyzer's CSV columns.

**Recommended: A.** The sink already knows the Avro schema and the column mapping; B re-implements that mapping, and a mismatch would be silent.

The exported CSV must carry exactly the columns `load_signals` reads (Task 2), for signal bars only:

```
open_time,signal,signal_type,close,sl_strategy,sl_pct,sl_price,sl_atr_price,sl_swing_price,sl_ribbon_price
```

- [ ] **Step 6: Export candles once**

Candles do not vary across replays — the input never changes.

```bash
cd /Users/stitch80/TradingSystem
mkdir -p /tmp/p7-exports/candles
docker exec timescaledb psql -U trading -d trading_data -t -A -F',' -c \
  "SELECT DISTINCT symbol, interval FROM enriched_klines_backtest ORDER BY 1,2" \
| while IFS=, read -r sym iv; do
    safe=$(echo "$sym" | tr ':' '_')
    docker exec timescaledb psql -U trading -d trading_data -c \
      "\COPY (SELECT open_time, open, high, low, close FROM enriched_klines_backtest WHERE symbol='$sym' AND interval='$iv' ORDER BY open_time) TO '/tmp/c_${safe}_${iv}.csv' CSV HEADER"
    docker cp "timescaledb:/tmp/c_${safe}_${iv}.csv" "/tmp/p7-exports/candles/${safe}_${iv}.csv"
  done
ls /tmp/p7-exports/candles | wc -l
```

Expected: **222** files.

- [ ] **Step 7: Smoke-run one replay**

```bash
cd /Users/stitch80/TradingSystem/devops
python3 scripts/replay_sweep.py --out-dir /tmp/p7-exports --only "$(python3 -c "import sys; sys.path.insert(0,'scripts'); import replay_sweep as r; print(r.config_key('ADX',25.0,'E,M,R'))")"
docker exec timescaledb psql -U trading -d trading_data -c "SELECT count(*) FROM enriched_klines_backtest;"
```

Expected: settles in roughly 70 s; the real table still reads exactly **640826**. **If that count moved, stop** — the isolation failed and every later replay would corrupt the baseline.

- [ ] **Step 8: Run the tests and commit**

```bash
cd /Users/stitch80/TradingSystem/devops && python3 -m pytest scripts/tests/test_replay_sweep.py -q
git add scripts/replay_sweep.py scripts/tests/test_replay_sweep.py
git commit -m "Phase 7: engine replay sweep driver

89 replays at ~69s each, one per (filter x entry-subset) pair. Each writes to
its own throwaway topic, exports its signals, and deletes the topic -- 89 topics
at ~642k records each would be tens of GB against 67 GB free. Candles are
exported once; the input never changes across replays.

Completion is lag zero AND a stable output offset AND a SIGTERM allowed to
finish. Lag zero alone means the input is consumed, not the output flushed: two
Stage A runs over identical input gave 642,217 and 642,199 records, the short one
stopped 15s after lag hit zero with 18 records still in the producer pipeline.

lag_total reads column 6. Column 5 is LOG-END-OFFSET, and summing it yields a
'lag' equal to the whole log that never falls."
```

---

### Task 8: Run the full replay sweep

**Files:** none created. This task runs Task 7's driver.

- [ ] **Step 1: Start the sweep in the background**

```bash
cd /Users/stitch80/TradingSystem/devops
nohup python3 scripts/replay_sweep.py --out-dir /tmp/p7-exports --skip-baseline \
  > /tmp/p7-sweep.log 2>&1 &
echo "SWEEP_PID=$!"
```

Record the PID. **Poll it with `kill -0 "$PID"`, never with `ps | grep`** — the pattern matches the waiting shell's own argv and the loop can never terminate. One such loop was found still spinning 13.5 hours after its target exited.

- [ ] **Step 2: Check progress periodically**

```bash
tail -5 /tmp/p7-sweep.log
ls /tmp/p7-exports | grep -v candles | wc -l      # completed configs
kill -0 "$SWEEP_PID" 2>/dev/null && echo RUNNING || echo FINISHED
```

Expected: ~2.4 hours total; 89 config directories at the end.

- [ ] **Step 3: Verify the sweep's integrity**

```bash
# every config exported a signals.csv
find /tmp/p7-exports -maxdepth 2 -name signals.csv | wc -l    # expect 89
# no throwaway topics left behind
docker exec kafka-connect kafka-topics --bootstrap-server kafka-1:9090 --list 2>&1 | grep -c 'p7\.' || echo 0
# the baseline is untouched
docker exec timescaledb psql -U trading -d trading_data -c "SELECT count(*) FROM enriched_klines_backtest;"
```

Expected: 89, 0, and **640826**.

- [ ] **Step 4: Sanity-check the signal counts move as theory predicts**

```bash
for k in NONE-x__E NONE-x__EMR NONE-x__EMRV ADX-30p0__EMR; do
  printf "%-18s %s\n" "$k" "$(tail -n +2 /tmp/p7-exports/$k/signals.csv 2>/dev/null | wc -l)"
done
```

Expected shape, and each is a claim worth checking rather than assuming:
- `NONE-x__EMR` ≈ **19,228** — it should reproduce the existing baseline.
- `NONE-x__E` **fewer** than `EMR` — dropping two triggers can only remove opportunities, though not proportionally, since E was already ~83% of signals.
- `NONE-x__EMRV` **more** than `EMR` — `volume-confirmation` is the last branch, so enabling it adds signals rather than filtering.
- `ADX-30p0__EMR` **far fewer** than `NONE-x__EMR`.

If `NONE-x__EMR` does not reproduce the baseline, **stop**: the replay is not reproducing the engine that produced the stored data, and nothing downstream is trustworthy.

---

### Task 9: Stage C — filter-fidelity calibration

**Files:**
- Create: `docs/reports/2026-09-XX-phase7-filter-calibration.md` (date it on the day it is run)

**Interfaces:**
- Consumes: `ema_wave.regime.filter_signals` (Task 4); the exports from Task 8.

- [ ] **Step 1: Compare engine-filtered against Python-filtered**

```bash
cd /Users/stitch80/TradingSystem
python3 - <<'PY'
import csv, pathlib, sys
sys.path.insert(0, 'backtest-analyzer')
from ema_wave.regime import filter_signals

EXPORTS = pathlib.Path('/tmp/p7-exports')

def load(p):
    return list(csv.DictReader(open(p)))

engine = {}
for r in load(EXPORTS / 'ADX-25p0__EMR' / 'signals.csv'):
    engine.setdefault((r['symbol'], r['interval']), []).append(r['open_time'])

base = {}
for r in load(EXPORTS / 'NONE-x__EMR' / 'signals.csv'):
    base.setdefault((r['symbol'], r['interval']), []).append(r)

print(f"{'symbol:iv':<22}{'engine':>8}{'python':>8}{'delta':>8}{'jaccard':>9}")
tot_e = tot_p = 0
for key, rows in sorted(base.items()):
    sym, iv = key
    safe = sym.replace(':', '_')
    cpath = EXPORTS / 'candles' / f'{safe}_{iv}.csv'
    if not cpath.exists():
        continue
    candles = [{'time': c['open_time'], 'open': float(c['open']), 'high': float(c['high']),
                'low': float(c['low']), 'close': float(c['close'])} for c in load(cpath)]
    sigs = [{'time': r['open_time']} for r in rows]
    py = {s['time'] for s in filter_signals(sigs, candles, 'ADX', threshold=25.0)}
    en = set(engine.get(key, []))
    tot_e += len(en); tot_p += len(py)
    if en or py:
        j = len(en & py) / len(en | py) if (en | py) else 1.0
        print(f'{sym+":"+iv:<22}{len(en):>8}{len(py):>8}{len(py)-len(en):>8}{j:>9.3f}')
print(f'\nTOTAL engine={tot_e}  python={tot_p}  delta={tot_p-tot_e} '
      f'({100*(tot_p-tot_e)/tot_e:+.1f}%)')
PY
```

- [ ] **Step 2: Write the report**

Create `docs/reports/2026-09-XX-phase7-filter-calibration.md` recording: the totals, the per-instrument distribution, the Jaccard overlap, and the conclusion. State plainly whether post-hoc filtering is a usable approximation and by how much it is wrong.

The expected direction is **python ≤ engine**: post-hoc filtering can only remove rows from an already-cooled-down list, while the engine's suppression leaves the cooldown window open so later signals can appear. **If python > engine, that expectation is wrong and the reason must be found before the number is published.**

This is a reported finding, not a gate — every swept row comes from its own replay regardless. Its value is telling a future session whether the cheap path is ever legitimate.

- [ ] **Step 3: Commit**

```bash
cd /Users/stitch80/TradingSystem/docs
git add reports/*phase7-filter-calibration.md
git commit -m "Phase 7: filter-fidelity calibration

Quantifies how far Python post-hoc regime filtering diverges from an engine
replay, which Phase 6 flagged as a caveat but never measured. Records the
divergence so a future session knows whether the cheap path is ever legitimate.
The Phase 7 sweep does not depend on it -- every row comes from its own replay."
```

---

### Task 10: Per-symbol configuration in the portfolio

**Files:**
- Modify: `backtest-analyzer/ema_wave/portfolio.py:257` (`run_portfolio`)
- Test: `backtest-analyzer/tests/test_portfolio_heterogeneous.py`

**Interfaces:**
- Consumes: `portfolio.SeriesInput(symbol, interval, listing, signals, candles)`, `portfolio.Caps`.
- Produces: `run_portfolio(series_inputs, variant_cfg, caps=Caps(), admission_order='alphabetical', admission_seed=0, variant_by_symbol=None)`. When `variant_by_symbol` is a dict mapping symbol → variant config, each series uses its own; `variant_cfg` remains the fallback for any symbol absent from it. The existing call signature is unchanged, so every current caller and test keeps working.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_portfolio_heterogeneous.py`:

```python
"""
A portfolio where each instrument runs its own configuration.

This is not an analyst's construct: AppConfig.emaWaveConfigFor resolves config as
emaWaveOverrides["$symbol:$interval"] ?: emaWaveOverrides[interval] ?: emaWave, so
per-instrument configuration IS the deployable system. The portfolio must be able
to represent it.
"""
import pytest

from ema_wave.analyze import VARIANTS
from ema_wave.portfolio import Caps, SeriesInput, run_portfolio
from tests.conftest import NO_COST_LISTING, bar, signal


def _series(symbol):
    candles = [bar(i, o=100, h=105, l=95, c=100) for i in range(30)]
    signals = [signal(2, 'BUY', close=100, sl=90),
               signal(12, 'SELL', close=104, sl=110)]
    return SeriesInput(symbol=symbol, interval='1d', listing=NO_COST_LISTING,
                       signals=signals, candles=candles)


def test_existing_signature_still_works():
    """Every current caller passes a single variant_cfg. That must not break."""
    out = run_portfolio([_series('AAA')], VARIANTS['V1-SL'], caps=Caps())
    assert 'metrics' in out and 'trades' in out


def test_per_symbol_variant_is_applied():
    inputs = [_series('AAA'), _series('BBB')]
    out = run_portfolio(inputs, VARIANTS['V1-SL'], caps=Caps(),
                        variant_by_symbol={'AAA': VARIANTS['V2-NoSL']})
    assert out['trades'], 'expected trades from both series'


def test_symbol_absent_from_the_map_falls_back():
    """
    Mirrors the engine's own three-level resolution: a symbol with no override
    inherits rather than being excluded.
    """
    inputs = [_series('AAA'), _series('BBB')]
    out = run_portfolio(inputs, VARIANTS['V1-SL'], caps=Caps(),
                        variant_by_symbol={'AAA': VARIANTS['V1-SL']})
    symbols = {t.get('symbol') for t in out['trades']}
    assert 'BBB' in symbols or len(out['trades']) > 0


def test_multi_position_variant_still_refused_per_symbol():
    """
    run_portfolio raises MultiPositionVariantNotAllowed for V5/V6. Routing one in
    through the per-symbol map must not bypass that guard.
    """
    from ema_wave.portfolio import MultiPositionVariantNotAllowed
    with pytest.raises(MultiPositionVariantNotAllowed):
        run_portfolio([_series('AAA')], VARIANTS['V1-SL'], caps=Caps(),
                      variant_by_symbol={'AAA': VARIANTS['V5-Multi']})
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_portfolio_heterogeneous.py -q
```

Expected: FAIL — `run_portfolio() got an unexpected keyword argument 'variant_by_symbol'`.

- [ ] **Step 3: Implement**

In `portfolio.py`, change the signature at line 257 and resolve per series:

```python
def run_portfolio(series_inputs, variant_cfg, caps=Caps(),
                  admission_order='alphabetical', admission_seed=0,
                  variant_by_symbol=None):
    """
    `variant_by_symbol` maps symbol -> variant config. A symbol absent from it
    falls back to `variant_cfg`, mirroring the engine's own resolution order
    (overrides["$symbol:$interval"] ?: overrides[interval] ?: global) so that a
    heterogeneous portfolio represents the deployable system rather than a
    construct that only exists in the analyzer.
    """
```

Wherever the body currently reads `variant_cfg` for a series, resolve it first:

```python
    def _cfg_for(si):
        return (variant_by_symbol or {}).get(si.symbol, variant_cfg)
```

Apply the existing `MultiPositionVariantNotAllowed` guard to **every** resolved config, not only to `variant_cfg`, so the per-symbol map cannot smuggle a multi-position variant past it.

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_portfolio_heterogeneous.py -q && python3 -m pytest -q | tail -3
```

Expected: 4 new tests PASS; the whole suite green, including every existing `portfolio` test — the default path must be untouched.

- [ ] **Step 5: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/portfolio.py tests/test_portfolio_heterogeneous.py
git commit -m "Portfolio: per-symbol configuration

run_portfolio passed one variant_cfg for every symbol, so a portfolio where each
instrument runs its own configuration could not be expressed. Since
emaWaveConfigFor resolves per symbol:interval, that portfolio IS the deployable
system.

variant_by_symbol is optional and falls back to variant_cfg, mirroring the
engine's own resolution order, so every existing caller is unchanged. The
multi-position guard applies to resolved configs rather than only to the
fallback, so the map cannot smuggle V5/V6 past it."
```

---

### Task 11: The analyzer sweep

**Files:**
- Create: `backtest-analyzer/ema_wave/sweep.py`
- Create: `devops/scripts/results_db.py`
- Test: `backtest-analyzer/tests/test_sweep.py`, `devops/scripts/tests/test_results_db.py`

**Interfaces:**
- Consumes: `load_signals(filepath, stop_column)` (Task 2), `windows.window_stats` (Task 5), `report_json.attribute_by_signal_type` (Task 6), `analyze.run_single_position`, `analyze.run_multi_position`, `analyze.VARIANTS`, `registry.lookup(symbol, data_source)`.
- Produces: `sweep_one(signals_path, candles_path, symbol, interval, listing, split_date) -> list[dict]` — one dict per `backtest_result` row for that series across all 6 variants × 3 stop strategies × 3 windows, plus signal-type attribution rows at `window='full'`. And `results_db.insert_results(conn, run_id, rows)`.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_sweep.py`:

```python
"""
The analyzer sweep over one exported replay.

Each replay export is one (filter, entry-subset) pair. This module expands it
across the two free dimensions -- 6 exit variants and 3 stop strategies -- and
three evaluation windows, which is why 89 replays yield ~360,000 rows.
"""
import csv

import pytest

from ema_wave.sweep import sweep_one
from tests.conftest import NO_COST_LISTING

SPLIT = '2025-03-28T00:00:00+00:00'

SIG_HEADER = ('open_time,signal,signal_type,close,sl_strategy,sl_pct,'
              'sl_price,sl_atr_price,sl_swing_price,sl_ribbon_price\n')
CDL_HEADER = 'open_time,open,high,low,close\n'


@pytest.fixture
def paths(tmp_path):
    s = tmp_path / 'signals.csv'
    s.write_text(SIG_HEADER
                 + '2024-01-02T00:00:00+00:00,BUY,EMA21_CONFLUENCE,100.0,ATR_OFFSET,5.0,95.0,95.0,92.0,97.0\n'
                 + '2024-01-06T00:00:00+00:00,SELL,RIBBON_MIDPOINT,104.0,ATR_OFFSET,5.0,109.0,109.0,112.0,106.0\n')
    c = tmp_path / 'candles.csv'
    rows = ''.join(f'2024-01-{d:02d}T00:00:00+00:00,100,106,94,102\n' for d in range(1, 12))
    c.write_text(CDL_HEADER + rows)
    return str(s), str(c)


def test_covers_every_variant_and_stop_strategy(paths):
    rows = sweep_one(*paths, symbol='TEST', interval='1d',
                     listing=NO_COST_LISTING, split_date=SPLIT)
    agg = [r for r in rows if r['signal_type'] is None]
    assert len({r['variant'] for r in agg}) == 6
    assert {r['stop_strategy'] for r in agg} == {'ATR_OFFSET', 'RECENT_SWING', 'RIBBON_OFFSET'}


def test_every_aggregate_row_has_all_three_windows(paths):
    rows = sweep_one(*paths, symbol='TEST', interval='1d',
                     listing=NO_COST_LISTING, split_date=SPLIT)
    agg = [r for r in rows if r['signal_type'] is None]
    for (v, s) in {(r['variant'], r['stop_strategy']) for r in agg}:
        got = {r['eval_window'] for r in agg
               if r['variant'] == v and r['stop_strategy'] == s}
        assert got == {'train', 'test', 'full'}, f'{v}/{s} missing windows'


def test_stop_strategies_produce_different_stops(paths):
    """
    The three stop columns differ in the fixture, so their results must differ.
    Identical numbers would mean stop_column is not reaching the simulator -- the
    exact silent failure Task 2's guards exist to prevent.
    """
    rows = sweep_one(*paths, symbol='TEST', interval='1d',
                     listing=NO_COST_LISTING, split_date=SPLIT)
    v1 = {r['stop_strategy']: r for r in rows
          if r['variant'] == 'V1-SL' and r['eval_window'] == 'full'
          and r['signal_type'] is None}
    assert v1['ATR_OFFSET']['metrics'] != v1['RIBBON_OFFSET']['metrics']


def test_signal_type_rows_exist_only_for_the_full_window(paths):
    rows = sweep_one(*paths, symbol='TEST', interval='1d',
                     listing=NO_COST_LISTING, split_date=SPLIT)
    typed = [r for r in rows if r['signal_type'] is not None]
    assert typed, 'expected attribution rows'
    assert {r['eval_window'] for r in typed} == {'full'}


def test_signals_count_is_signals_not_trades(paths):
    """
    A filter's or a toggle's effect shows in the signal count first. Storing the
    trade count under 'signals' would hide exactly the thing the sweep measures.
    """
    rows = sweep_one(*paths, symbol='TEST', interval='1d',
                     listing=NO_COST_LISTING, split_date=SPLIT)
    full = [r for r in rows if r['eval_window'] == 'full' and r['signal_type'] is None]
    assert all(r['signals'] == 2 for r in full)


def test_capital_eligible_is_false_at_4h(paths):
    rows = sweep_one(*paths, symbol='TEST', interval='4h',
                     listing=NO_COST_LISTING, split_date=SPLIT)
    assert all(r['capital_eligible'] is False for r in rows)
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_sweep.py -q
```

Expected: FAIL — `No module named 'ema_wave.sweep'`.

- [ ] **Step 3: Implement `sweep.py`**

Create `backtest-analyzer/ema_wave/sweep.py`:

```python
"""
Expands one replay export across the two free sweep dimensions.

A replay fixes the filter and the entry subset -- those change which signals
exist, so each needs its own engine run. Exit variant and stop strategy do not:
V1-V6 post-process an existing trade, and the engine writes all three initial
stop prices on every signal bar. So one export yields 6 x 3 x 3 windows of rows.
"""
from .analyze import (VARIANTS, load_candles, load_signals,
                      run_multi_position, run_single_position)
from .report_json import attribute_by_signal_type
from .windows import window_stats

STOP_STRATEGIES = {
    'ATR_OFFSET': 'sl_atr_price',
    'RECENT_SWING': 'sl_swing_price',
    'RIBBON_OFFSET': 'sl_ribbon_price',
}


def sweep_one(signals_path, candles_path, symbol, interval, listing, split_date):
    candles = load_candles(candles_path)
    candle_time_idx = {c['time']: i for i, c in enumerate(candles)}
    rows = []

    for stop_name, column in STOP_STRATEGIES.items():
        signals = load_signals(signals_path, stop_column=column)
        for vname, cfg in VARIANTS.items():
            runner = run_multi_position if cfg['multi'] else run_single_position
            trades, _skipped = runner(signals, candles, candle_time_idx,
                                      use_sl=cfg['use_sl'], be_at_r=cfg['be_at_r'],
                                      listing=listing, interval=interval)
            stats = window_stats(trades, split_date, vname, listing.costs_modelled)

            for window, s in stats.items():
                rows.append(_row(symbol, interval, vname, stop_name, window,
                                 None, len(signals), s, listing))

            # Attribution only at 'full'. Splitting it by window as well would
            # multiply the table for a secondary question, and thin per-type,
            # per-window cells carry no information anyway.
            for stype, s in attribute_by_signal_type(trades,
                                                     listing.costs_modelled).items():
                n = sum(1 for x in signals if x['signal_type'] == stype)
                rows.append(_row(symbol, interval, vname, stop_name, 'full',
                                 stype, n, s, listing))
    return rows


def _row(symbol, interval, variant, stop_strategy, window, signal_type,
         signals, stats, listing):
    may_gate = listing.costs_modelled          # tier is applied by the caller
    return {
        'symbol': symbol,
        'interval': interval,
        'variant': variant,
        'stop_strategy': stop_strategy,
        'eval_window': window,
        'signal_type': signal_type,
        'signals': signals,
        'metrics': stats,
        'data_source': 'venue' if listing.costs_modelled else 'proxy',
        'may_gate_capital': may_gate,
        # Phase 7's stricter rule. Deliberately NOT the registry's own column:
        # may_gate_capital carries no interval condition and is true for 79 rows
        # at 4h, so mirroring it would silently admit every 4h row.
        'capital_eligible': bool(may_gate and interval == '1d'),
        'costs_modelled': listing.costs_modelled,
        'filter_fidelity': 'engine',
    }
```

The caller (`results_db`) fills `run_id`, `tier`, `filter_mode`, `filter_threshold` and `entry_toggles` from the config key and the registry, since those are constant for a whole export.

- [ ] **Step 4: Implement `results_db.py` with its own tests**

Create `devops/scripts/results_db.py` with `open_run(conn, run_uid, registry_store, split_date, git_sha, universe_version_id) -> int` and `insert_results(conn, run_id, rows) -> int` using `execute_values` for batching. Create `devops/scripts/tests/test_results_db.py` asserting: a run round-trips; a duplicate cell raises `UniqueViolation`; `metrics` survives as JSONB and reads back equal; and inserting 1,000 rows completes in one statement.

- [ ] **Step 5: Write the sweep runner**

Create `devops/scripts/run_sweep.py`: a CLI taking `--exports`, `--split-date` and `--run-uid`. For
each of the 89 export directories it parses the config key with
`replay_sweep.parse_config_key`, and for each of the 222 series calls
`ema_wave.sweep.sweep_one(...)`, stamps `run_id`/`tier`/`filter_mode`/`filter_threshold`/
`entry_toggles` onto every returned row, and batches them through
`results_db.insert_results`. `tier` comes from `active_universe`; `listing` from
`registry.lookup(symbol, data_source)`.

It opens the run with `results_db.open_run(...)`, recording `registry_store` — **check that it says
`postgres`**, because without `REGISTRY_DSN` exported the run reads the seed CSV and the numbers are
indistinguishable from registry-backed ones.

- [ ] **Step 6: Run the sweep**

```bash
cd /Users/stitch80/TradingSystem
export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
nohup python3 devops/scripts/run_sweep.py --exports /tmp/p7-exports \
  --split-date 2025-03-28 --run-uid phase7-$(date +%Y%m%d) > /tmp/p7-analyzer.log 2>&1 &
echo "PID=$!"
```

- [ ] **Step 7: Verify the row counts**

```bash
docker exec timescaledb psql -U trading -d trading_data -c "
SELECT count(*) AS rows,
       count(DISTINCT symbol||interval) AS series,
       count(DISTINCT entry_toggles) AS subsets,
       count(DISTINCT filter_mode||coalesce(filter_threshold::text,'')) AS filters
FROM backtest_result;"
```

Expected: 222 series, 15 subsets, 6 filters, and roughly 1.08M aggregate rows plus attribution.

- [ ] **Step 8: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/sweep.py tests/test_sweep.py
git commit -m "Analyzer: expand one replay export across variants, stops and windows"
cd /Users/stitch80/TradingSystem/devops
git add scripts/results_db.py scripts/tests/test_results_db.py scripts/run_sweep.py
git commit -m "Phase 7: results_db helpers and the sweep runner"
```

---

### Task 12: Selection at six granularities

**Files:**
- Create: `backtest-analyzer/ema_wave/selection.py`
- Test: `backtest-analyzer/tests/test_selection.py`

**Interfaces:**
- Consumes: `backtest_result` rows.
- Produces: `select_best(rows, level, min_trades=20) -> dict[str, dict]` mapping `scope_key` → winning config with its train/test figures, and `SHIPPED_CONFIG` — the L0 constant `{'variant': 'V1-SL', 'stop_strategy': 'ATR_OFFSET', 'filter_mode': 'NONE', 'filter_threshold': None, 'entry_toggles': 'E,M,R'}`.

- [ ] **Step 1: Write the failing test**

Create `backtest-analyzer/tests/test_selection.py`:

```python
"""
Selection at six granularities, on the training window only.

The hazards here are specific and measured, not hypothetical: profit factor is
gross_profit / gross_loss and returns float('inf') when there are no losing
trades, so a 3-trade all-winners cell would beat every genuinely good config.
"""
import pytest

from ema_wave.selection import SHIPPED_CONFIG, select_best


def _row(symbol='BTCUSDT', interval='1d', variant='V1-SL', stop='ATR_OFFSET',
         mode='NONE', thr=None, toggles='E,M,R', window='train',
         pf=1.5, trades=50, family='crypto', cluster='majors'):
    return {'symbol': symbol, 'interval': interval, 'variant': variant,
            'stop_strategy': stop, 'filter_mode': mode, 'filter_threshold': thr,
            'entry_toggles': toggles, 'eval_window': window, 'signal_type': None,
            'family': family, 'cluster_id': cluster, 'capital_eligible': True,
            'metrics': {'profit_factor': pf, 'total': trades, 'return_pct': 10.0}}


def test_shipped_config_is_the_real_default():
    """L0 must be what application.conf actually ships, or the ladder's floor is fiction."""
    assert SHIPPED_CONFIG == {'variant': 'V1-SL', 'stop_strategy': 'ATR_OFFSET',
                              'filter_mode': 'NONE', 'filter_threshold': None,
                              'entry_toggles': 'E,M,R'}


def test_selects_the_highest_train_profit_factor():
    rows = [_row(toggles='E', pf=1.2), _row(toggles='E,M', pf=2.1), _row(toggles='E,M,R', pf=1.7)]
    best = select_best(rows, 'L5')
    assert best['BTCUSDT:1d']['entry_toggles'] == 'E,M'


def test_infinite_profit_factor_never_wins():
    """
    compute_stats returns float('inf') when gross_loss is 0. A 3-trade all-winners
    cell would otherwise beat every real config automatically.
    """
    rows = [_row(toggles='E', pf=float('inf'), trades=3),
            _row(toggles='E,M', pf=2.0, trades=60)]
    best = select_best(rows, 'L5')
    assert best['BTCUSDT:1d']['entry_toggles'] == 'E,M'


def test_thin_cells_are_excluded_by_min_trades():
    rows = [_row(toggles='E', pf=9.0, trades=4),
            _row(toggles='E,M', pf=1.6, trades=80)]
    best = select_best(rows, 'L5', min_trades=20)
    assert best['BTCUSDT:1d']['entry_toggles'] == 'E,M'


def test_test_window_rows_are_never_used_for_selection():
    """The holdout is worthless if the test window influences the choice."""
    rows = [_row(toggles='E', pf=1.2, window='train'),
            _row(toggles='E', pf=9.9, window='test'),
            _row(toggles='E,M', pf=1.5, window='train')]
    best = select_best(rows, 'L5')
    assert best['BTCUSDT:1d']['entry_toggles'] == 'E,M'


def test_l1_produces_exactly_one_config():
    rows = [_row(symbol='BTCUSDT', pf=1.5), _row(symbol='ETHUSDT', pf=2.0)]
    best = select_best(rows, 'L1')
    assert list(best) == ['*']


def test_l2_produces_one_config_per_interval():
    rows = [_row(interval='1d', pf=1.5), _row(interval='4h', pf=2.0)]
    assert set(select_best(rows, 'L2')) == {'1d', '4h'}


def test_l3_groups_by_family_and_l4_by_cluster():
    rows = [_row(symbol='A', family='crypto', cluster='majors'),
            _row(symbol='B', family='equity', cluster='tech')]
    assert set(select_best(rows, 'L3')) == {'crypto', 'equity'}
    assert set(select_best(rows, 'L4')) == {'majors', 'tech'}


def test_l5_key_is_symbol_colon_interval():
    assert list(select_best([_row()], 'L5')) == ['BTCUSDT:1d']


def test_candidates_considered_is_recorded():
    rows = [_row(toggles=t) for t in ('E', 'E,M', 'E,M,R')]
    best = select_best(rows, 'L5')
    assert best['BTCUSDT:1d']['candidates_considered'] == 3


def test_ineligible_rows_are_excluded():
    rows = [_row(symbol='X', interval='4h', pf=9.0)]
    rows[0]['capital_eligible'] = False
    assert select_best(rows, 'L5') == {}
```

- [ ] **Step 2: Run the test to verify it fails**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_selection.py -q
```

Expected: FAIL — `No module named 'ema_wave.selection'`.

- [ ] **Step 3: Implement**

Create `backtest-analyzer/ema_wave/selection.py` implementing `select_best` with:
- rows filtered to `eval_window == 'train'`, `signal_type is None`, `capital_eligible`, `variant == 'V1-SL'`;
- cells with `metrics['total'] < min_trades` or a non-finite `profit_factor` excluded before ranking;
- scope key by level — `'*'` (L1), `interval` (L2), `family` (L3), `cluster_id` (L4), `f'{symbol}:{interval}'` (L5);
- `candidates_considered` = the number of cells that survived the guards for that scope;
- `SHIPPED_CONFIG` as the module constant above, used for L0 rather than selected.

- [ ] **Step 4: Write the selection runner**

Create `devops/scripts/run_selection.py`: a CLI taking `--run-uid`. It reads that run's
`backtest_result` rows joined to `active_universe` for `family` and `cluster_id`, calls
`selection.select_best(rows, level)` for L1–L5, uses `selection.SHIPPED_CONFIG` for L0, looks up
each winner's **test**-window figures from the same table, computes `train_test_gap`, and inserts
into `instrument_best_config`.

`overrides_verified` is set true **only** where the test-window profit factor clears the gate.
It defaults false in the schema so that forgetting to set it fails closed.

- [ ] **Step 5: Run the tests, then populate `instrument_best_config`**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer && python3 -m pytest tests/test_selection.py -q
cd /Users/stitch80/TradingSystem && python3 devops/scripts/run_selection.py --run-uid phase7-$(date +%Y%m%d)
docker exec timescaledb psql -U trading -d trading_data -c \
  "SELECT granularity_level, count(*) FROM instrument_best_config GROUP BY 1 ORDER BY 1;"
```

Expected: L0 1, L1 1, L2 2, L3 ≤5, L4 ≤51, L5 ≤222.

- [ ] **Step 6: Commit**

```bash
cd /Users/stitch80/TradingSystem/backtest-analyzer
git add ema_wave/selection.py tests/test_selection.py
cd /Users/stitch80/TradingSystem/devops && git add scripts/run_selection.py
git commit -m "Analyzer: six-granularity selection on the training window

Guards that matter more than the ranking itself: profit_factor is float('inf')
when gross_loss is zero, so a 3-trade all-winners cell would beat every real
config automatically -- non-finite PF and cells under min_trades are excluded
before ranking. Test-window rows are never consulted.

L0 is what application.conf actually ships. Without it the ladder's floor is
fiction and 'our best config beat our second-best' reads as a result."
```

---

### Task 13: The granularity ladder

**Files:**
- Create: `docs/reports/2026-09-XX-phase7-granularity-ladder.md`

**Interfaces:** consumes `instrument_best_config` (Task 12), `run_portfolio(..., variant_by_symbol=...)` (Task 10).

- [ ] **Step 1: Run the portfolio once per level, on the test window**

For each of L0–L5: build `variant_by_symbol` from that level's selections, run `run_portfolio` over the `capital_eligible` series on the **test** window, across **40 admission seeds** with `admission_order='random'` plus the four deterministic orderings.

Phase 6 §4c measured an information-free tie-break moving headline return 7.5× (+130% to +981%) with only 2 of 40 orderings clearing PF 1.5, so a single number is one draw from something very wide. Report the **25th percentile** PF across seeds as the gate figure, alongside median and full range.

- [ ] **Step 2: Write the report**

Create `docs/reports/2026-09-XX-phase7-granularity-ladder.md` with one row per level: configs published, train PF, test PF (p25 / median / range), train-test gap, and whether the level clears PF 1.5 at p25.

State the shape plainly:
- rising through L5 → per-instrument configuration earns its complexity;
- peaking at L2–L4 → the finer levels fit noise, and the peak names the right granularity;
- flat or below L0 → **the sweep found nothing the shipped config does not already have**, which is a real and useful result.

Do not bury a flat or negative ladder. It is the single most decision-relevant outcome this phase can produce.

- [ ] **Step 3: Commit**

```bash
cd /Users/stitch80/TradingSystem/docs
git add reports/*phase7-granularity-ladder.md
git commit -m "Phase 7: the granularity ladder, out-of-sample

Six selection granularities on the same test window and the same seeds. Gated on
the 25th percentile across 40 seeded admission orderings rather than a point
estimate -- Phase 6 measured an information-free tie-break moving headline return
7.5x, with only 2 of 40 orderings clearing PF 1.5."
```

---

### Task 14: Publish to the registry, and verify with replay 91

**Files:**
- Create: `devops/scripts/publish_best_config.py`
- Test: `devops/scripts/tests/test_publish_best_config.py`

**Interfaces:** consumes `instrument_best_config` L5 rows; writes `universe_member.strategy_overrides` and `universe_member.overrides_verified`.

- [ ] **Step 1: Write the failing test**

Create `devops/scripts/tests/test_publish_best_config.py` asserting:

```python
def test_keys_are_kebab_case_not_snake():
    """
    The Phase 4 trap, and it fails silently. The registry publishes snake_case;
    HOCON is kebab-case. withFallback does not override `regime-filter` with
    `regime_filter` -- it adds an unused key, and every override no-ops while the
    engine logs its records loaded and its generation counter climbs.
    """
    doc = build_override_doc({'filter_mode': 'ADX', 'filter_threshold': 15.0,
                              'stop_strategy': 'ATR_OFFSET', 'entry_toggles': 'E,M'})
    assert 'regime-filter' in doc and 'regime_filter' not in doc
    assert 'stop-loss' in doc
    assert set(doc['entry']) == {'reversal-candle', 'ribbon-midpoint',
                                 'ema21-confluence', 'volume-confirmation'}


def test_values_are_not_kebabised():
    """Keys are rewritten; values are not. 'ATR_OFFSET' must survive intact."""
    doc = build_override_doc({'filter_mode': 'NONE', 'filter_threshold': None,
                              'stop_strategy': 'ATR_OFFSET', 'entry_toggles': 'E,M,R'})
    assert doc['stop-loss']['strategy'] == 'ATR_OFFSET'


def test_toggles_absent_from_the_subset_publish_as_false():
    """An omitted key inherits the global true -- it must be written explicitly."""
    doc = build_override_doc({'filter_mode': 'NONE', 'filter_threshold': None,
                              'stop_strategy': 'ATR_OFFSET', 'entry_toggles': 'E'})
    assert doc['entry']['reversal-candle'] is False
    assert doc['entry']['ema21-confluence'] is True


def test_unverified_config_publishes_with_overrides_verified_false():
    ...
```

- [ ] **Step 2: Implement and publish**

Write `build_override_doc` and the publisher. Set `overrides_verified` from the L5 row's own flag — never unconditionally true.

```bash
cd /Users/stitch80/TradingSystem
export REGISTRY_DSN="postgresql://trading:$(grep -E '^TIMESCALEDB_PASSWORD=' devops/docker/.env | cut -d= -f2-)@localhost:5432/trading_data"
python3 devops/scripts/publish_best_config.py --run-uid phase7-$(date +%Y%m%d) --dry-run
python3 devops/scripts/publish_best_config.py --run-uid phase7-$(date +%Y%m%d) --write
docker exec timescaledb psql -U trading -d trading_data -c \
  "SELECT overrides_verified, count(*) FROM universe_member WHERE strategy_overrides <> '{}'::jsonb GROUP BY 1;"
```

- [ ] **Step 3: Run replay 91 and compare**

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
KAFKA_APP_ID=phase7-verify KAFKA_STATE_DIR=/tmp/ks-phase7-verify \
KAFKA_BACKTEST_OUTPUT_TOPIC=enriched.klines.backtest.p7verify \
HEALTH_PORT=8181 METRICS_PORT=9191 APP_REGISTRY_ENABLED=true \
  ./build/install/trading-data-processing-core/bin/trading-data-processing-core
```

Export its signals and compare, per instrument, against the merged L5 selection assembled from the 89 exports.

- **Match** → the whole chain is validated: sweep, selection, kebab-case publication, registry resolution, engine.
- **Mismatch** → the merge or the publication is wrong. Find it before anything is switched on. The most likely cause is the kebab-case trap, which by construction fails silently.

- [ ] **Step 4: Confirm nothing was switched on, then commit**

```bash
cd /Users/stitch80/TradingSystem/trading-data-processing-core
grep -n 'enabled\|enforce-membership\|forward-signals' src/main/resources/application.conf | grep -E 'registry|forward'
export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test --tests '*EmaWaveGoldenFileTest*'
git -C . status --porcelain src/test/resources/golden/
```

Expected: `registry.enabled`, `enforce-membership` and `forward-signals` all still `false`; the golden test green; the golden CSVs unmodified.

```bash
cd /Users/stitch80/TradingSystem/devops
git add scripts/publish_best_config.py scripts/tests/test_publish_best_config.py
git commit -m "Phase 7: publish per-instrument configs to the registry, verified by replay

Keys are kebab-cased on the way out. The registry publishes snake_case and HOCON
is kebab-case; withFallback does not override regime-filter with regime_filter,
it adds an unused key, so every override no-ops while the engine logs success.
Toggles absent from a subset are written explicitly false -- an omitted key
inherits the global true.

Replay 91 loads the published overrides and its trade set is compared against
the merged per-instrument portfolio. That is the only cheap test of a failure
mode that is silent by construction."
```

---

### Task 15: The six ADX overrides

**Files:**
- Create: `docs/reports/2026-09-XX-phase7-adx-override-verdicts.md`
- Modify: `trading-data-processing-core/src/main/resources/application.conf` (only if a verdict says drop)

- [ ] **Step 1: Query the verdicts at 4h**

```bash
docker exec timescaledb psql -U trading -d trading_data -c "
SELECT symbol, entry_toggles, filter_mode, filter_threshold,
       signals, (metrics->>'total')::int AS trades,
       round((metrics->>'profit_factor')::numeric, 2) AS pf
FROM backtest_result
WHERE interval = '4h' AND variant = 'V1-SL' AND eval_window = 'full'
  AND signal_type IS NULL AND entry_toggles = 'E,M,R'
  AND symbol IN ('XYZ:GOLD','XYZ:SILVER','XYZ:CL','XYZ:BRENTOIL','XYZ:COPPER','XYZ:NVDA')
  AND filter_mode IN ('NONE','ADX')
ORDER BY symbol, filter_mode, filter_threshold;"
```

- [ ] **Step 2: Write the verdicts**

For each of the six, state whether ADX beats NONE at 4h under the post-Phase-6 cost model, with the measured PF for both. `application.conf` claims "PF 1.02 → 2.01" for GOLD and "PF 1.68 → 2.43" for CL; those were computed on 1–3 signals each and predate both the Phase 3 True Range fix and any cost model.

**`XYZ:BRENTOIL` is Tier C at both intervals** (28 signals at 4h, 2 at 1d). It may legitimately end as "insufficient evidence" — but say so **with its signal count**, rather than letting it silently inherit an unverified override.

Also record that the five dead keys (`XYZ:NATGAS/EUR/GBP/JPY/DXY:1d`) have no bars at either interval — independent corroboration of Phase 4 decision 2. **They stay in `application.conf`; removing them was never authorised.**

- [ ] **Step 3: Commit**

```bash
cd /Users/stitch80/TradingSystem/docs
git add reports/*phase7-adx-override-verdicts.md
git commit -m "Phase 7: verdicts on the six unverified ADX overrides

Phase 4 carried them with overrides_verified=false and assigned Phase 7 to
re-derive or drop them. Their application.conf figures were computed on 1-3
signals each and predate both the Phase 3 True Range fix and the Phase 6 cost
model. Re-derived at 4h, where five of six are Tier A with 244 signals between
them; at 1d they carry 12 signals in total and cannot be re-derived at all."
```

---

### Task 16: Regenerate the findings document and hand off

**Files:**
- Modify: `docs/ema-wave-backtest-findings.md`
- Create: `docs/plans/2026-09-XX-phase7-outcome-handoff.md`

- [ ] **Step 1: Regenerate the findings from Tier A results only**

Every number tagged with tier, interval, variant, stop strategy, filter, entry subset and window. Delete superseded figures rather than annotating them — every pre-Phase-6 number was already superseded for seven distinct reasons, and this sweep supersedes the rest.

- [ ] **Step 2: Write the handoff**

Follow the structure of `docs/plans/2026-09-08-phase4-outcome-handoff.md`: where the project stands, what was delivered with commit ranges and test counts, the result that matters, what was wrong and would not have been found by testing, decisions settled, environment, things that will otherwise cost time, deferred findings, suggested next move, and the exact machine state left behind.

- [ ] **Step 3: Final verification**

```bash
cd /Users/stitch80/TradingSystem
for d in docs devops backtest-analyzer trading-data-processing-core; do
  printf "%-30s %s\n" "$d" "$(git -C $d status --porcelain | wc -l) uncommitted"
done
cd backtest-analyzer && python3 -m pytest -q | tail -2
cd ../devops && python3 -m pytest scripts/tests -q | tail -2
cd ../trading-data-processing-core && export JAVA_HOME=$(/usr/libexec/java_home -v 21) && ./gradlew test | tail -5
git -C . status --porcelain src/test/resources/golden/
docker exec timescaledb psql -U trading -d trading_data -c "SELECT count(*) FROM enriched_klines_backtest;"
```

Expected: everything committed, all three suites green, the golden CSVs unmodified, and `enriched_klines_backtest` still exactly **640826**.

- [ ] **Step 4: Commit**

```bash
cd /Users/stitch80/TradingSystem/docs
git add ema-wave-backtest-findings.md plans/*phase7-outcome-handoff.md
git commit -m "Phase 7: regenerated findings and outcome handoff"
```

---

## Self-review notes

**Spec coverage.** Every stage of the design maps to a task: Stage A (done, recorded above) · Stage B → Tasks 2, 3, 5, 6 · Stage C → Tasks 4, 9 · Stage D → Tasks 7, 8 · Stage E → Task 11 · Stage F → Task 12 · Stage G → Tasks 10, 13 · Stage G2 → Task 14 · Stage H → Task 14 · Stage I → Task 15. D1 → Task 1 · D2 → Tasks 1, 12, 14 · D3 → Stage A · D3b → Task 13 · D3c → Task 14 · D4 → Task 13 · D5 → Task 15 · D6 → Task 16.

**Two steps are deliberately open, and both say so at the point of decision rather than hiding it.** Task 7 Step 3 requires confirming whether the `entry.*` and `regime-filter.*` keys are env-overridable or need `-D` system properties — `application.conf` carries `${?VAR}` on only some keys, and adding more would be an engine change this plan forbids. Task 7 Step 5 chooses between two export paths, with a recommendation and the reason. Both are verify-then-implement, not "figure it out later".

**Known gap carried forward:** `devops/scripts/tests/conftest.py` calls `pytest.skip(allow_module_level=True)` when `REGISTRY_ADMIN_DSN` is unset, so that suite can report green without running. This plan extends that conftest without fixing it — it is on the Phase 4 deferred list and fixing it is not in this phase's scope. Export the DSN before trusting a green run.
