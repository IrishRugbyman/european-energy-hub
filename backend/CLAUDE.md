# CLAUDE.md - energy backend

Assumes `~/quant/energy/CLAUDE.md` (dashboards, data sources, the Corsica/no-price rules,
generation coverage) has been read; this file covers only what is specific to `backend/`.

## Shape of the tree

```
app/          FastAPI service on :8004. main.py (every endpoint) +
              schemas.py (pydantic response models) + db.py (the only
              DuckDB handle) + project_paths.py (ENERGY_DB override).
analytics/    Two different kinds of module living in one directory - see below.
scripts/      refresh.py (the batch job), update_readme.py (README headline numbers from the API,
              run by hand after a refit) + build_us_*.py / calibrate_river_temp.py / replay_*.py
              (fetch_heat_replay.py feeds the heat one), run by hand, which write committed artefacts.
tests/        pytest, TestClient + a session-scoped seeded temp DuckDB. conftest.py
              owns every fixture.
data/         energy_hub.duckdb (+ .ts sidecar) written by refresh.py, never committed;
              us_ng_plants.json and analytics/wm_to_agsi.json ARE committed inputs.
results/      calibration_river_temp.csv and the hub-call replays (*_calls_backtest.csv), written
              by the hand-run scripts above and committed.
```

`app/main.py` is one module by design (single `app`, no routers), mirroring freight. A new
endpoint goes in main.py next to its domain neighbours, its response model in `schemas.py`,
and a method on the `api` object in `frontend/src/lib/api.ts`. Do not split main.py into
routers as a drive-by refactor.

## The two kinds of analytics module

This is the single most important distinction in the backend, and the directory does not
advertise it. Since Wave 3 (2026-12-11) **no model is fitted per request**: a module that
fits anything runs at build time, on the snapshot it is about to be served from.

**Build-time** (`gas`, `lng`, `power`, `spreads`, `flows`, `generation`, `island`,
`imbalance.build_imbalance_tables`, `congestion`, `gas_flows`, `divergence`, `hydro`,
`hydro_balance`, `us_gas`, `us_power`, `us_plants`, `battery`, `heat_risk`, `heat_cuts`, `hedge`, `track_record`, `track_record_gas`): called only by
`refresh.py`. They read the **PostgreSQL `market_data`** DB through the market-data loaders
(`from loaders._base import get_read_conn, _query`) and return `dict[str, DataFrame]` that a
`_write_*` helper in refresh.py persists. They must never touch energy_hub.duckdb.
`heat_risk` and `us_power` are the exceptions that call an external HTTP API (Open-Meteo,
EIA) instead of PostgreSQL.

**Frozen** (`frozen.py`, `imbalance.build_rebap_signal`, and the `da_fair_value` package
at `~/quant/power/da-fair-value`): the second pass of the refresh. They take a `query_fn`
over the **just-written** energy_hub snapshot (not market_data), fit the models once, and
store each endpoint's JSON payload in a `frozen_*` table (columns `key, payload, as_of,
built_at, model_version, data_end`). Endpoints read those tables with `_frozen(table, key)`
in main.py and rebuild their response model from the payload, so what is served is
byte-for-byte what the build computed. A model change therefore deploys with a **refresh**,
not just a restart.

**Request-time** (`nuclear.py`): the only module left that computes per request. It runs
SQL aggregations (no model fit) over energy_hub.duckdb through `db.query`.

## Hard rules

1. **The API never writes.** `db.query()` opens `read_only=True` thread-local connections.
   The sole writer of energy_hub.duckdb is `scripts/refresh.py`.
2. **All DB access goes through `app/db.py`.** Never `duckdb.connect` in an endpoint: db.py
   is what honours the `ENERGY_DB` env var, and that override is what makes the test suite
   possible.
3. **Market data is read through the market-data `loaders/` package** (quant-wide rule),
   not a raw psycopg2 connection.
4. **Placeholder styles differ**: DuckDB uses `?`, PostgreSQL uses `%s` and `= ANY(%s)` with
   a Python list. Mixing them is the easiest bug to write here.
5. **`db.query()` returns an empty DataFrame on failure**, including a missing DB file and a
   missing table or column (the latter logged); any other error raises and answers 500. Every endpoint must handle
   `df.empty` explicitly, and choose deliberately between an empty-but-valid body (a normal
   state on a fresh machine) and an explicit `HTTPException(404)` (as `/api/island/{zone}`
   does for a zone that is not an island).

## The snapshot swap

`refresh.py` builds every table in memory, writes them into a fresh `energy_hub_new.duckdb`
inside one transaction, `os.replace()`s it over the live file, then writes the
`energy_hub.duckdb.ts` sidecar. `db.py` stats that sidecar before each query and reopens its
thread-local connection when the mtime moves, so the API serves a fully consistent snapshot
throughout a ~10 minute rebuild without ever contending on the file.

All four properties are load-bearing: temp file, single transaction with rollback + unlink on
failure, atomic rename, sidecar bump. Keep them in any change to the write path.

Between the commit and the rename sits the second pass (`analytics/frozen.py`, see "Frozen
model results"): it writes the `frozen_*` tables into the same temp file in its own
transaction, so a snapshot is never swapped in without frozen tables built from its own
market tables.

## The ingest step

`INGEST_FETCHERS` in refresh.py is a list of bare strings shelled out to market-data's
`ingest.py` in a subprocess. A failed, timed out or skipped fetcher is a warning and the rebuild
continues. The unit exits 1, which emails, when the rebuild fails, or after a good rebuild when a
source has failed four runs in a row or a quarter of them failed at once (`ingest_alert`, state in
`market-data/data/health/energy-refresh.json`). Two silent outages came from this step, so `tests/test_refresh_fetchers.py` now guards the
list: no duplicates, no disabled fetchers (`smard-imbalance-de` raises on call), `rebap-de`
and `entso-e-hydro` present, every timeout override attached to a fetcher that actually runs
and no smaller than the 600 s default, and every name a real `ingest.py` command. Add a
fetcher and the guards apply automatically; remove one and expect a red test.

`INGEST_TIMEOUTS` overrides exist because ENTSO-E answers 429 with a [60, 120, 240, 480]s
backoff ladder, so a rate-limited fetcher can legitimately sit for ~15 min per chunk. Every
value must stay under the unit's `TimeoutStartSec=3600` or it can never fire.

**Lanes.** `INGEST_LANES` run at the same time (threads, one `ingest.py` process each), in order inside a
lane; `INGEST_FETCHERS` is all of them. Each lane has the whole time budget (`INGEST_BUDGET_S`), and what
does not fit is skipped. A lane is one service, so a slow one delays only itself: put a new fetcher in the
lane of its server, or in `_OTHER`. No more than two ENTSO-E lanes, each asks for 8 series at once.
Options of a fetcher that is not run bare go in `INGEST_ARGS`.

**Rebuild.** The track record and the generation tables, its two longest steps, are built in processes of
their own while the rest runs; `rebuild()` collects them where they used to run.

## Data age

`analytics/freshness.py` is the only judge of "is this data old". `DATASETS` maps each page to its
sources, each with the newest-date query and the age it normally stays within (`max_lag_days`, plus
`zone_lag_days` when single zones publish later). refresh.py writes `data_freshness` after the market
tables are committed; `/api/meta` runs `assess` against today, and `StaleBanner` words it. A new page
or source gets an entry there. Never judge freshness on `refreshed_at_*`: that is when the job ran. A
series that `_build_prices` carries forward must be dated with `db="market"`.

## Frozen model results and the TTL cache

`refresh.py` calls `analytics.frozen.freeze_snapshot(ENERGY_DB_TMP)` after the market tables
are committed and BEFORE the atomic swap. It opens the new file, runs
`da_fair_value.build.build_frozen` (22 tables) and `imbalance.build_rebap_signal`
(`frozen_rebap_signal`) with a `query_fn` over that file, and writes all 23 `frozen_*` tables
in a second transaction. About 10 s and 300 MB peak on the 26 MB snapshot.

Tables: one per endpoint, `key` = zone for per-zone endpoints and `''` for single-payload
ones. A key with no row (not enough data) gives the same 503 the endpoint always gave.
`as_of` is the last date the result covers, `built_at` the refresh time, `model_version`
`da-fair-value <ver>+<hash of fundamental.py>`, `data_end` the last power_daily date.
Every served response carries `as_of` and `built_at`; `/api/market-pulse` carries
`signal_built_at`.

**Failure policy.** The rebuilt market tables are never lost to a model bug. If the build or
its write raises, the second transaction rolls back, all 23 frozen tables are created EMPTY,
`meta` gets `frozen_build_status='failed'` and `frozen_build_error`, and the swap still
happens. The endpoints then answer 503 naming the error until the next good refresh
(`meta.frozen_build_status='ok'`). Only a failure to write that marker raises, which unlinks
the temp file and exits 1 like any rebuild failure. The previous snapshot's frozen results are
not carried over (decided by the lead; carrying them over is the alternative).

Add a frozen endpoint: add the compute function to `PER_ZONE_TABLES`/`SINGLE_TABLES` in
`da_fair_value/build.py`, read it in main.py with `_frozen`, give the response model
`FrozenStamp` as its base (`as_of`, `built_at`), and rely on the seeded fixture: conftest
runs `freeze_snapshot` on the seeded DB and asserts it succeeded.

`_cached_compute(key, fn, ttl)` still exists for the SQL-aggregation endpoints (3600 s for
`gas_storage_analogs`, `ttf_winter_premium`, `re_merit_order`, ...). Its key must include
every parameter. It is no longer used for any model fit.

## The models: `~/quant/power/da-fair-value`

`fundamental.py` (3.4k lines, the whole `/spreads` signal stack) moved to the
`da_fair_value` package on 2026-12-11, verbatim; its own CLAUDE.md describes the stack and
its conventions (walk-forward only, explicit costs, fixed bootstrap seed, `query_fn` first).
Energy depends on it as an editable path (`[tool.uv.sources]`), as it does on
`~/quant/power-balancing/imbalance` for the reBAP signal (`imbalance.models.tc_ols`).
Editing a model means editing that repo, then running a refresh.

## Middleware and serving

- `app/ratelimit.py`: 300 requests a minute per visitor on `/api`, 60 on `/api/pricing`, 429 JSON body. The
  visitor is `CF-Connecting-IP`, believed only when nginx saw a Cloudflare address. Off in tests (conftest).
- GZip above 1024 bytes.
- CORS is an explicit allow-list: `https://energy.lbzgiu.xyz` + `http://localhost:5173`,
  GET only.

## Tests

```bash
cd backend && uv sync --extra dev
heavy .venv/bin/python -m pytest -q
heavy .venv/bin/python -m pytest tests/test_island.py -q
heavy .venv/bin/python scripts/refresh.py --skip-ingest   # rebuild without the fetch step
```

`tests/conftest.py` seeds one temp DuckDB (`seeded_db`, session-scoped for speed) with DE,
FR and an EU aggregate over ~3 years, and the `client` fixture points `ENERGY_DB` at it
before importing `app.main`. Add tables to `_seed_db` rather than building a DuckDB inside a
test.

**Every new endpoint gets a test** (quant-wide convention for FastAPI services), and it must
assert the degenerate path too: an unknown zone, an empty table, a 404 that is by design.
Pure logic gets ordinary unit tests: `test_island.py` and `test_generation.py` are that.
Small synthetic arrays inside a test are fine; the no-synthetic-data rule governs production
analysis inputs, not fixtures.

## Lint and typecheck

`ruff check backend/` and `ruff format --check backend/` run in CI (`.github/workflows/ci.yml`)
and in the pre-commit hooks. Pyright config lives at the repo root: `typeCheckingMode` is
deliberately `off` (this code is pandas-heavy and untyped; `basic` produced ~770 false
positives), but `reportMissingImports` stays `error`, and `extraPaths` points at the
market-data and quant-lib source trees because pyright cannot follow uv's PEP 660 editable
install hooks. Do not "fix" that config by turning type checking on without dealing with the
noise first.

## Gotchas

- **`energy-refresh.timer` must not declare `Requires=energy-refresh.service`.** It used to,
  which made `systemctl stop energy-refresh.service` (the natural response to a stuck run)
  silently stop the timer too, and started the service at boot. Removed (see
  `~/ops/fix-timer-requires.sh`; the live unit matched the repo copy on 2026-12-04). After
  stopping a stuck run, still confirm a NEXT elapse in `systemctl list-timers`.
- `TimeoutStartSec=3600` on the refresh unit exists because the rebuild phase makes unbounded
  HTTP calls (Open-Meteo, EIA) with no per-request timeout; without it a hung external API
  leaves the unit "activating" forever and the timer reports no next elapse.
- `generation_*` and `island_*` tables carry 46 zones, `power_*` carries 45 (Corsica has no
  price). Any code that assumes the two zone lists match is wrong.
- `power_generation_actual` holds **no zeros** (market-data's `_parse_gen_full` drops them), so an absent row is a real zero or an
  hour not published. `analytics/generation.py` decides which (`_find_gaps`, `_is_unpublished`); unknown is NULL in the
  `generation_*` tables and so are the total and share it belongs to. A sum over zones skips NULLs: leave out the hours or days
  where a large zone is unknown, as `/api/generation/eu/*` does. Never `or 0.0` or `COALESCE(x, 0)` a fuel.
  For the same reason `AVG(mw)` over the stored rows is not a daily mean (solar has no night): use `generation_daily`.
- `ISLAND_ZONES` in `analytics/island.py` must stay in sync with `NO_PRICE_ZONES` in
  `frontend/src/lib/scales.ts`.
- `island_daily` is padded with NULL rows across the 2025-01-01 to 2026-07-20 EDF gap on
  purpose. Never filter them out before serving.
- `scripts/build_us_gas_regions.py`, `build_us_power_regions.py`, `build_us_ng_plants.py` and
  `calibrate_river_temp.py` are one-shot: run by hand, write committed JSON/GeoJSON/CSV, not
  part of the refresh.
- `backend/energy_api.egg-info/` is build output from the editable install; ignore it.
  `.gitignore` covers `backend/data/` wholesale with a single `!us_ng_plants.json` negation,
  so a new committed input under `data/` needs its own negation line or it will vanish.
- Nothing in `data/` except the two committed JSON inputs is reproducible from git; it comes
  back by running `refresh.py`.
- `analytics/hedge.py` (the `/hedge` TTF hedging-policy backtest) **raises** on a data hole
  (a missing monthly index or tranche price) rather than shrinking a hedge silently;
  `refresh.py` catches that, logs a warning and writes the four `hedge_*` tables empty, so
  one bad DB.nomics day cannot take the whole refresh down. ICE TTF expiry uses the London
  calendar (`holidays.UK(subdiv="ENG")`): SEP-26 expired 2026-08-27, before the bank holiday.
- `analytics/track_record.py` (the `/track-record` page) reads the forecast desk's
  `forecast_ledger` (`load_scored`, `pending`) and the latest `forecast_backtest` run through the
  loaders and writes the `track_record_*` tables (`TABLE_SCHEMAS`). The tail scores and the
  `scarcity` subset need the gas SRMC known at issue (`issue_srmc`; same constants as the desk's
  `config.py`); never select hours by their realised price to score a model. Scores are derived at build time from the stored
  `(prediction, outcome)` with `quant_lib.forecast` (`score_row`, `score_pairs`), never read from the
  ledger's `score` column (MF-D7). Live and backtest are never mixed; both pool hours over a model's
  own days, and the DM test pairs on shared days vs `naive_d1` once `MIN_PAIRED_DAYS` (20) are paired.
  When the ledger holds no desk row (a fresh database), the endpoints answer empty-but-valid and the page says so.
  A build failure is caught in refresh.py (empty tables, `meta.track_record_build_error` set, shown by
  the page) so it cannot take the refresh down. `models` are the constant `MODELS`; `/days` 404s on
  any other name. Tests: `tests/test_track_record.py`, fixtures in `tests/track_record_fixture.py`
  (known offsets so bias and MAE are checked by hand; `empty_client` is a database with no desk row).
- `analytics/hub_calls.py` (Phase 91, the hub's own calls on the forecast ledger) is the **third pass**
  of the refresh: `finish_snapshot(ENERGY_DB_TMP, power_daily)` runs after `freeze_snapshot` and before
  the swap. It issues the `/spreads` fair-value readings from `frozen_signal_posture` (project `energy`,
  model `fair_value_reading`, target `da_base_direction`, one row per zone and target day `T`, the first
  delivery day whose auction result is unpublished at issue, weekdays only: `first_unobserved_day`,
  `is_counted`; each call carries the model-free reference `naive_directions`), settles the calls
  whose `T` is in `power_daily`, and writes `hub_calls_ledger/summary/backtest`. This is the one
  refresh step that WRITES to PostgreSQL (the ledger, insert-only; an issued call can never be edited
  or removed), so a manual `refresh.py` run logs real calls. Errors are caught inside (empty tables,
  `meta.hub_calls_build_error`). `results/hub_calls_backtest.csv` is the committed replay from
  `scripts/replay_hub_calls.py` (run by hand after a change to the reading rule; ~2 min, refits every
  past day). The claim, scoring and what the live record is held to: `docs/PREREG-hub-calls.md`.
  Tests: `tests/test_hub_calls.py` (the ledger is faked there; the real path was exercised against a
  scratch database holding only `forecast_ledger`, `DATABASE_URL=postgresql:///<scratch>`).
- `analytics/imbalance_calls.py` (Phase 91, call 2) follows it in the same pass, with its own tables, `meta` error key and
  ledger target (`rebap_excess_sign`). One row per Berlin day, for tomorrow, so only the 20:15 UTC refresh issues: the wind
  forecast of D is stored at 18:30 Berlin. It re-reads `market_data` rather than `imbalance_daily` /
  `generation_forecast_daily`, which stop at the last reBAP day and accept half-published days. Never feed it a fresher
  input than `REBAP_LAG` / `NRV_LAG` allow. Replay: `scripts/replay_imbalance_calls.py` (seconds).
- `analytics/heat_cuts.py` is what the `/generation` heat panel shows first, and what drives the badge on the landing page and
  `/power`: the cuts EDF has in force or announced (`nuclear_heat_cuts`, all French nuclear plants, all year), from market-data's
  outage recorder. `meta.heat_cuts_polled_at` is empty when the last poll is older than 12 h or unreadable: the page then says the
  notices were not read, never "no cut". `heat_calls` reads notices through the same functions.
- `analytics/heat_calls.py` (Phase 91, last call) is the third in that pass: the `/generation` heat level of tomorrow per plant, May
  to September only, so it issues nothing in winter. It takes `nuclear_heat_risk_trend` from the same refresh (no second
  Open-Meteo call) and settles on `entsoe_outage_revision` / `recorder_polls`, written by `market-data-outages.timer`: a day without
  a poll after noon is `no_observation`, never "no cut". Changing `RIVER_THRESHOLDS`, the offsets or the plant list in
  `heat_risk.py` changes the claim: bump `MODEL_VERSION` and write a new PREREG (version 2, `docs/PREREG-hub-calls-heat-v2.md`, is
  the plant list of 2026-12-20). Replay: `scripts/fetch_heat_replay.py` (market-data's venv, about 30 min, cached in
  `data/heat_replay/`, only missing plants and summers are asked for) then `scripts/replay_heat_calls.py` (seconds).
- `analytics/brief.py` (Phase 92, `/brief`) is the **last pass** of the refresh, after the calls and before the swap. It reads only the new
  snapshot, writes every fact as a finished sentence and ranks them by `z`, the distance from the usual change. Errors leave `daily_brief`
  empty and go to `meta.brief_build_error`. `analytics/brief_writer.py` may reword the chosen facts through the Claude API: `problems()`
  refuses any text that says more than the facts it cites, and the template is the fallback for everything (no key, API down, refused
  twice). Loosen a check only with a test that shows what it lets through. The key is read from `ANTHROPIC_API_KEY` or `backend/.env.refresh`
  (gitignored), not from `.env`, which the public API process loads. After a change to the facts, the prompt, the checks or the model:
  `scripts/replay_brief.py` (20 past days, template, Haiku and Sonnet side by side; `--template` needs no key).
- EUA everywhere in this app is `load_eua_calibrated_daily` (the CO2.L ETC rescaled to the
  EEX auction level), via `load_spread_inputs(..., eua_calibrated=True)` and `_build_prices`.
  The raw `load_eua_daily` is the ETC and sits 3-5 EUR below the allowance by 2026.
