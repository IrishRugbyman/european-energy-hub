# European Energy Hub - Build Roadmap

Delivery blueprint for **energy.lbzgiu.xyz**: a standalone live web app with two
co-equal dashboards, **/gas** (EU gas storage choropleth) and **/power** (day-ahead
price choropleth by bidding zone), bridged by spread analytics (spark/dark/fuel-switching).
Sister site to freight.lbzgiu.xyz, built on the exact same stack and conventions.

This file is the single source of truth for the build. Read it at the start of every
session, find the first unchecked task, and execute. Mark tasks `[x]` and phases with
a completion line as you go.

---

## 1. Vision

- **One sentence**: A live European gas + power market dashboard where each side lands
  on a full-screen map (gas storage fill by country, day-ahead power price by bidding
  zone), with the spark/dark spread analytics connecting them.
- **Who**: lbzgiu (portfolio showcase + personal market monitor); secondary: anyone
  evaluating the portfolio (recruiters, traders).
- **Why**: quant-portfolio is a *static precompute* showcase. Gas and power are one
  physical system with daily-refreshing public data; they deserve a *living* app, the
  same way freight got one. Five existing research projects (gas-storage, spark-dark,
  power-spreads, battery-dispatch, p2-imbalance) gain context next to live maps.
- **Constraints**: same stack as freight (React 19/Vite/TS + Leaflet front, FastAPI +
  DuckDB back, systemd + nginx deploy). No GPU. Free data sources only, keys already
  in hand (AGSI_API_KEY, ENTSO_E_TOKEN). **Hard rule: no synthetic data, ever.**
- **Looks like**: dark theme matching freight (Carto dark map tiles, Tailwind), map as
  the first thing you see on each dashboard, side panel drill-down on click.

## 2. Stack (locked)

| Layer | Choice | Why |
|---|---|---|
| Frontend | React 19 + Vite + TypeScript, npm | Identical to freight; consistency across all apps |
| Routing | TanStack Router, file-based `src/routes/` | Freight convention |
| Data fetching | TanStack Query (long staleTime; data is daily, not 60s) | Freight convention, tuned for daily data |
| Maps | react-leaflet + Leaflet `L.geoJSON` choropleths, Carto dark tiles | Freight convention; choropleth needs no plugins |
| Charts | recharts | Already used in freight dispersion charts |
| Styling | Tailwind v4 (`@tailwindcss/vite`) | Freight convention |
| Backend | FastAPI `energy-api` on **:8004**, uvicorn, slowapi rate limit | 8002 = quant-portfolio, 8003 = freight |
| Database | DuckDB: reads precomputed `energy_hub.duckdb` only (read-only, lock-retry) | API never touches commo.duckdb at request time |
| Refresh | `energy-refresh` systemd service + timer, twice daily | Mirrors `freight-analytics.timer` pattern |
| Tests | pytest + `fastapi.testclient` + seeded temp DuckDB fixture; vitest for pure TS logic | Repo-wide convention |
| Venv | `uv sync`, pyproject + uv.lock, `[tool.uv.sources]` editable market-data/quant-lib | Repo-wide convention |
| Deploy | nginx vhost (symlinked) + certbot TLS + Cloudflare A record | Freight convention |
| Lint | pre-commit hooks via `bash ~/quant/setup-hooks.sh`, shared ruff.toml | Repo-wide convention |

## 3. Data inventory (verified 2026-06-12, all in commo.duckdb)

| Table | Coverage today | Needed expansion |
|---|---|---|
| `gas_storage` (gas_day, country, full, trend, injection, withdrawal, working_gas_volume) | AT BE DE FR IT NL, 2019-01 to current, daily | **Expand `AGSI_COUNTRIES` to all countries AGSI exposes** (add ES PT PL CZ SK HU RO BG HR DK SE LV UA at minimum), backfill `--from-date 2016-01-01` so a true 5-year band exists from 2021 |
| `power_prices` (ts, bidding_zone, price_eur_mwh) | AT BE CH DE-LU FR IT-NORD NL, hourly, 2015/2018 to current | **Expand `ENTSO_E_ZONES`** (add ES PT PL CZ SK HU RO BG GR SI HR FI EE LV LT DK1 DK2 SE1-SE4 NO1-NO5 IE-SEM), backfill from 2019-01-01 for new zones |
| `ttf_prices` (price_date, front_month) | 2017-10 to current, daily | none |
| `carbon_prices` (EUA front month) | 2021-10 to current | none (binding constraint on spread history, accepted) |
| `coal_prices` (monthly, USD/t, fwd-filled) | 1990 to current | none |
| `natgas_futures` (product='NG' = Henry Hub) | to current | none (used on /prices only) |
| `cross_border_flows` (24 directed pairs among core 7 zones) | hourly, current | optional extra pairs in Phase 4 |
| `power_generation_actual` (solar/wind, 7 zones), `power_load` (DE-LU) | current | not used in v1 |

Fetchers are config-driven: country/zone lists live in `market-data/config.py`
(`AGSI_COUNTRIES`, `ENTSO_E_ZONES`, `ENTSO_E_BORDERS`). Expansion = edit the list,
run `ingest.py <fetcher> --from-date ...`. Zone EIC codes: take them from the
`entsoe-py` Area enum. All fetchers are idempotent (INSERT OR REPLACE).

**Known data gap: NBP (UK gas).** Not ingested, no fetcher. Per the no-synthetic-data
hard rule it is OUT of v1. Log it in `~/quant/ideas.md` as a data gap during Phase 1.

**GeoJSON assets (static, vendored into `frontend/public/geo/`):**
- `countries.geojson`: eurostat GISCO countries, 1:20m, EPSG:4326
  (https://gisco-services.ec.europa.eu/distribution/v2/countries/, file like
  `CNTR_RG_20M_2024_4326.geojson`), filtered to Europe. Attribution "© EuroGeographics"
  in the About section.
- `bidding_zones.geojson`: from electricitymaps-contrib `web/geo/world.geojson`
  (https://github.com/electricitymaps/electricitymaps-contrib), filter to European
  zone keys, simplify with `npx mapshaper -simplify 12% keep-shapes`. Target < 600 KB.
  ODbL attribution in the About section.
- Write a one-off `scripts/build_geojson.py` (or mapshaper one-liners documented in a
  README) so the assets are reproducible. Commit the outputs.

## 4. Architecture and data flow

> **Note (2026-06-14):** the diagram below is the original v1 design. After the repo-wide
> DuckDB -> PostgreSQL migration, the source DB is now `market_data` (PostgreSQL), read via
> the market-data `loaders/` package. Mentally substitute "commo.duckdb (read-only)" with
> "market_data PostgreSQL". `energy_hub.duckdb` (the precomputed serving DB) is unchanged.

```
                       (writer: commo.duckdb)
ingest.py agsi|entso_e|ttf|eua_carbon|coal_api2     [market-data venv, subprocess]
        │
        ▼
scripts/refresh.py  ──reads commo.duckdb (read-only)──►  writes data/energy_hub.duckdb
  [energy backend venv; systemd energy-refresh.timer, twice daily 13:45 + 20:15 Europe/Berlin]
        │
        ▼
backend/app (FastAPI :8004)  ──reads ONLY energy_hub.duckdb (read-only, lock-retry)
        │
        ▼
frontend (TanStack Query, staleTime 15 min)  ──nginx──►  https://energy.lbzgiu.xyz
```

Why two timer firings: ENTSO-E publishes next-day DA prices ~13:00 CET; AGSI publishes
the previous gas day ~19:30 CET. One idempotent job, run after each.

Refresh job contract (`scripts/refresh.py`):
1. Step 1 (optional per run, `--skip-ingest` flag for tests): subprocess the
   market-data venv's `ingest.py` for `agsi entso_e ttf eua_carbon coal_api2`. If
   commo.duckdb is write-locked, log and continue with existing data (stale > broken).
2. Step 2: open commo.duckdb read-only, rebuild every table in energy_hub.duckdb via
   `CREATE OR REPLACE TABLE` inside one transaction, stamp `meta`.
3. Exit non-zero only if Step 2 fails. Step 1 failures are logged warnings.

## 5. Data model: `backend/data/energy_hub.duckdb` (complete, designed upfront)

```sql
-- Phase 1 (gas)
storage_history   (country VARCHAR, gas_day DATE, full_pct REAL,
                   injection REAL, withdrawal REAL, working_gas_volume REAL)
storage_seasonal  (country VARCHAR, doy SMALLINT,          -- 1..366
                   avg5 REAL, min5 REAL, max5 REAL)        -- trailing 5 full calendar years
storage_latest    (country VARCHAR, gas_day DATE, full_pct REAL,
                   d7_pct REAL,                            -- change vs 7 days ago
                   vs_avg5_pct REAL,                       -- current minus 5yr avg at same doy
                   yoy_pct REAL,                           -- current minus same doy last year
                   injection REAL, withdrawal REAL, working_gas_volume REAL)
-- 'EU' aggregate row included in all three (working-gas-volume-weighted fill %)

-- Phase 2 (power)
power_daily         (zone VARCHAR, price_date DATE, base_eur REAL,   -- mean of 24h
                     peak_eur REAL, offpeak_eur REAL)                -- peak = 08-20 local
power_hourly_recent (zone VARCHAR, ts TIMESTAMP, price_eur_mwh REAL) -- trailing 8 days
power_latest        (zone VARCHAR, price_date DATE, base_eur REAL, peak_eur REAL,
                     vs_30d_pct REAL)                                -- base vs trailing 30d mean

-- Phase 3 (spreads + prices)
spreads_daily (price_date DATE, power_de REAL, ttf REAL, eua REAL, coal_eur_mwh REAL,
               css REAL, cds REAL, fss REAL,
               regime_threshold VARCHAR,      -- 'gas' | 'coal' | 'ambiguous'
               hmm_state SMALLINT, hmm_prob REAL,
               pelt_break BOOLEAN)
prices_daily  (price_date DATE, ttf_eur_mwh REAL, eua_eur_t REAL,
               coal_usd_t REAL, hh_usd_mmbtu REAL)

-- Phase 4 (flows)
borders_daily (price_date DATE, from_zone VARCHAR, to_zone VARCHAR, net_flow_mw REAL)

-- All phases
meta (key VARCHAR PRIMARY KEY, value VARCHAR)   -- refreshed_at_gas, refreshed_at_power, ...
```

Spread formulas (constants identical to `market-data/transforms/power.py` and
`power/spark-dark/`; import or copy the constants, do not invent new ones):
- `CSS = power - TTF/0.49 - EUA*0.364`
- `CDS = power - (coal_usd_t*0.92/EURUSD)/6.978/0.36 ... ` use the exact spark-dark
  implementation: `CDS = power - (coal_usd_t*0.92/6.978)/0.36 - EUA*0.96`
- `FSS = CSS - CDS` (>0 gas marginal, <0 coal marginal)

## 6. API surface (complete)

| Route | Phase | Purpose |
|---|---|---|
| `GET /api/health` | 1 | liveness + meta freshness |
| `GET /api/meta` | 1 | refreshed_at per dataset, country/zone lists |
| `GET /api/gas/map` | 1 | storage_latest, all countries + EU row (choropleth payload) |
| `GET /api/gas/country/{cc}` | 1 | seasonal payload: current-year daily series, prior 2 years, 5yr band, inj/wd, wgv |
| `GET /api/power/map?date=` | 2 | power_latest per zone (default latest date with data) |
| `GET /api/power/zone/{zone}` | 2 | hourly recent (8d) + daily history (base/peak, 2y) |
| `GET /api/spreads` | 3 | spreads_daily series + current regime summary |
| `GET /api/prices` | 3 | prices_daily series (TTF, EUA, coal, HH) |
| `GET /api/flows?date=` | 4 | borders_daily for map arrows |

Conventions (mirror freight `app/`): pydantic response models in `schemas.py`,
read-only DuckDB connection with lock-retry in `db.py`, `project_paths.py` for
absolute paths, slowapi rate limiting, no auth (public read-only).

## 7. Frontend pages (complete)

| Route | Phase | Content |
|---|---|---|
| `/` | 1 | redirect to `/gas` |
| `/gas` | 1 | full-screen country choropleth (fill %), stat strip (EU fill %, d7, vs 5yr), click country -> side panel: seasonal fan chart (current year line, 5yr min-max band, 5yr avg, last year dashed), inj/wd bars |
| `/power` | 2 | full-screen bidding-zone choropleth (DA base price), date picker (default: latest), click zone -> side panel: hourly curve (today/yesterday) + 2y daily base/peak chart |
| `/spreads` | 3 | CSS/CDS/FSS time series with HMM regime background shading + PELT break markers, "what is marginal today" cards, methodology note |
| `/prices` | 3 | TTF / EUA / coal / Henry Hub dashboard: level charts + indexed-to-100 comparison toggle |
| About section | 4 | footer or modal: data sources, attributions (GISCO, electricitymaps ODbL, AGSI, ENTSO-E), refresh cadence, links to quant.lbzgiu.xyz + freight.lbzgiu.xyz |

Conventions (mirror freight): pure logic in `src/lib/` with vitest tests, in
particular `lib/scales.ts` (value -> color for both choropleths; colorblind-safe;
gas = red/amber/green by fill %, power = sequential warm scale with domain from data
quantiles). Components per dashboard under `src/components/gas/` and
`src/components/power/`. Nav in `__root.tsx`: Gas | Power | Spreads | Prices.

## 8. Phases (completed - see docs/CHANGELOG.md for details)

- Phase 1 - Gas dashboard MVP [COMPLETE 2026-06-13]
- Phase 2 - Power dashboard [COMPLETE 2026-06-13]
- Phase 3 - Spreads + prices [COMPLETE 2026-06-13]
- Phase 4 - Bridge polish + integration [COMPLETE 2026-06-12]
- Phase 5 - Generation mix dashboard [COMPLETE 2026-06-14]
- Phase 6 - ENTSOG gas flows on /gas [COMPLETE 2026-06-14]
- Phase 7 - Power congestion (NTC vs scheduled) [COMPLETE 2026-06-14]
- Phase 8 - Historical date scrubber for /generation [COMPLETE 2026-06-14]
- Phase 9 - German imbalance / reBAP dashboard (/imbalance) [COMPLETE 2026-06-14]
- Phase 10 - Power map enrichment (intraday range, neg-price hours, 2yr rank) [COMPLETE 2026-06-14]
- Phase 11 - Clickable interconnections layer on /power [COMPLETE 2026-06-14]
- Phase 12 - Full generation mix with nuclear via ENTSO-E A75 [COMPLETE 2026-06-14]
- Phase 13 - Dominant-fuel choropleth + full fuel breakdown on /generation [COMPLETE 2026-06-15]

### Upcoming phases

- Phase 14 - Cross-zone price divergence alerts on /map [COMPLETE 2026-06-15]
- Phase 15 - /prices page enrichment (EUA/coal correlation, TTF-EUA scatter, seasonality) [COMPLETE 2026-06-15]
- Phase 16 - Battery dispatch widget on /imbalance [COMPLETE 2026-06-15]
- Phase 17 - Gas flow volume drill-down panel on /gas [COMPLETE 2026-06-15]
- Phase 18 - NBP / UK gas price on /prices page [COMPLETE 2026-06-16]
- Phase 19 - Wind/solar capacity factor trend on /generation [COMPLETE 2026-06-17]
- Phase 20 - Interconnector utilization % coloring on /map flow arrows [COMPLETE - already implemented in Phase 11/14]
- Phase 21 - Gas storage pace-to-target widget on /gas [COMPLETE 2026-06-17]
- Phase 22 - TTF seasonality strip on /prices (monthly boxplot vs 5yr range) [COMPLETE 2026-06-18]
- Phase 23 - Power price heatmap calendar on zone drill-down panel [COMPLETE 2026-06-18]

- Phase 24 - Pipeline disruption context on /spreads and /gas [COMPLETE 2026-06-19]

- Phase 25 - UGS facilities layer on /gas [COMPLETE 2026-06-22]

---

- Phase 26 - Per-facility fill data from AGSI [COMPLETE 2026-06-22]

---

## 9. Build order summary

| Phase | Goal | New duckdb tables | New routes | Sessions |
|---|---|---|---|---|
| 1 | Gas dashboard live | 4 (storage_*, meta) | 4 | 2-3 |
| 2 | Power dashboard | +3 (power_*) | +2 | 2 |
| 3 | Spreads + prices | +2 (spreads_daily, prices_daily) | +2 | 1-2 |
| 4 | Flows + polish + integration | +1 (borders_daily) | +1 | 1-2 |
| 5 | Generation mix dashboard | +2 (generation_daily, generation_hourly_recent) | +2 | 1-2 |
| 6 | ENTSOG gas flows on /gas | +2 (gas_flows_latest, gas_flows_daily) | +0 (layer on /gas) | 1 |
| 7 | Power congestion (NTC vs scheduled) | +2 (congestion_latest, congestion_daily) | +0 (layer on /power) | 1-2 |
| 8 | Historical date scrubber for /generation | +0 (reuses generation_daily) | +0 (enhances /generation) | 1 |
| 9 | German imbalance / reBAP dashboard | +3 (imbalance_recent, imbalance_daily, imbalance_latest) | +1 (/imbalance) | 1-2 |
| 13 | Generation map: dominant-fuel choropleth + full fuel daily chart | +0 (extend existing tables) | +0 | 1 |
| 14 | Cross-zone price divergence alerts | +1 (divergence_latest) | +0/+1 | 1 |
| 15 | /prices enrichment (correlation, scatter, seasonality) | +1 (prices_correlations) | +0 | 1 |
| 16 | Battery dispatch widget on /imbalance | +1 (battery_dispatch_recent) | +1 | 1-2 |
| 17 | Gas flow volume drill-down panel | +0 | +1 | 1 |
| 18 | NBP / UK gas | +0/+1 col | +0 | 2 (needs fetcher first) |
| 19 | Wind/solar capacity factor trend on /generation | +0 (compute from generation_daily vs installed cap) | +0 | 1 |
| 20 | Interconnector utilization % on /map flow arrows | +0 (derive from congestion + borders tables) | +0 | 1 |
| 21 | Gas storage pace-to-target widget on /gas | +0 (analytics over storage_history) | +0 | 1 |
| 22 | TTF seasonality strip on /prices (monthly boxplot) | +1 (ttf_seasonality) | +0 | 1 |
| 23 | Power price heatmap calendar on zone drill-down | +0 (reuses power_daily) | +0 | 1 |

- Phase 28 - US natural gas storage regional choropleth (/us-gas) [COMPLETE 2026-06-23]
- Phase 30 - US power generation mix dashboard (/us-power) [COMPLETE 2026-06-24]
- Phase 31 - US natural gas power plants layer (/us-plants, cleanview.co + EIA-860) [COMPLETE 2026-06-24]

- Phase 39 - EU LNG terminal tracker on /gas [COMPLETE 2026-06-25]
- Phase 40 - EU nuclear generation tracker on /generation [COMPLETE 2026-06-25]
- Phase 41 - Nuclear thermal curtailment risk tracker (Open-Meteo air temp at 9 FR plants) [COMPLETE 2026-06-25]
- Phase 42 - Nonlinear vs linear fair-value model on /spreads (walk-forward OOS, low-wind hinge) [COMPLETE 2026-06-26]
- Phase 43 - Nonlinear vs linear residual signal P&L backtest on /spreads (walk-forward OOS Sharpe, low-wind split) [COMPLETE 2026-06-26]
- Phase 44 - Transaction-cost robustness of the nonlinear edge on /spreads [COMPLETE 2026-06-27]
- Phase 45 - Cross-zone dose-response of the nonlinear edge on /spreads [COMPLETE 2026-06-27]

---

## Next arc: deepen the /spreads signal research track

Forward-looking only. The nonlinear fair-value arc (P42-45) proved the hinge basis
adds *capturable, cost-robust, wind-scaling* alpha on the windy hubs. This arc pushes
the signal research toward what a power algo desk actually runs: capture the regime
both models still lose in, enrich the fundamental factor set, test whether a real
learner beats the interpretable hinge, and combine the per-zone signals into one book.
Aligns with the EU power signal-analytics focus (see memory: TGP interview).

**Hard-rule reminder:** no synthetic data. Every new factor must come from `market_data`
via the loaders. Where a factor is not yet ingested (e.g. load coverage beyond DE-LU,
FR nuclear unavailability A80), the phase's first task is to verify coverage and either
add a fetcher or restrict the factor to zones that have real data and flag the gap. Never
fabricate a series to "complete" a factor.

### Phase 46 - Regime-aware signal on /spreads [COMPLETE 2026-06-27, partially retracted by P47]

### Phase 47 - No-look-ahead rebuild of the fundamental arc on DA forecasts [COMPLETE 2026-06-27]

### Phase 48 - Expand the fundamental factor set [COMPLETE 2026-06-27]

### Phase 49 - Gradient-boosted fair value vs the hinge OLS [COMPLETE 2026-06-27]

### Phase 50 - Signal ensemble + cross-zone portfolio P&L [COMPLETE 2026-06-27]

### Phase 51 - Harden the portfolio capstone: OOS rolling weights + deflated Sharpe [COMPLETE 2026-06-27]

### Phase 52 - Block-bootstrap Sharpe CI completes the portfolio robustness triad [COMPLETE 2026-06-27]

### Phase 53 - Residual mean-reversion diagnostic (OU half-life / VR / Hurst) on /spreads [COMPLETE 2026-06-27]

### Phase 54 - D-1 nuclear lag factor in enriched + GBM fair-value models on /spreads [COMPLETE 2026-06-27]

### Phase 55 - reBAP renewable forecast-error signal on /imbalance [COMPLETE 2026-06-28]

### Phase 84 - Hydro reservoir levels on /power [COMPLETE 2026-06-28]

### Phase 85 - Hydrological balance as a price fundamental on /spreads [COMPLETE 2026-06-28]

### Phase 86 - Re-frame the /imbalance signal around what survived revalidation [COMPLETE 2026-08-19]

### Phase 87 - Surface the reBAP publication lag, and ingest NRV-Saldo [COMPLETE 2026-08-19]

### Phase 56 - US ISO day-ahead LMP choropleth on /us-power (future)
- Mirrors the EU map's Price/Range/Rank pattern for the US market. Needs a US zone GeoJSON and a choropleth mode on `/us-power`.
- [ ] Start with New York: `us_power_lmp` already holds its zonal day-ahead prices, updated daily, and no page shows them.
- [ ] Then MISO and ISO-NE. ERCOT, CAISO and SPP refused or failed to connect from this server (2027-01-02); PJM forbids
      republishing by non-members. Read each operator's terms before display.

### Phase 57 - Spreads arc: cross-factor interaction term nuclear * wind [COMPLETE 2026-06-28]

### Phase 58 - Live market pulse widget on landing page [COMPLETE 2026-06-28]

### Phase 59 - Fuel cost decomposition chart on /spreads [COMPLETE 2026-06-28]

### Phase 60 - Signal holding period sensitivity on /spreads [COMPLETE 2026-06-28]

### Phase 61 - Nuclear heat risk alert on /power and landing page [COMPLETE 2026-06-28]

### Phase 62 - Z-score signal in market pulse spread cards [COMPLETE 2026-06-28]

### Phase 63 - In-process TTL cache for expensive OLS endpoints [COMPLETE 2026-06-28]

### Phase 64 - Signal posture synthesis endpoint + UI section on /spreads [COMPLETE 2026-06-28]

### Phase 65 - reBAP vs DA z-score cross-signal correlation on /imbalance [COMPLETE 2026-06-28]

### Phase 66 - EU gas storage deviation as a fundamental factor on /spreads [COMPLETE 2026-06-28]

### Phase 67 - D-1 load forecast error as a demand-side fundamental factor on /spreads [COMPLETE 2026-06-28]

### Phase 68 - Zone signal correlation heatmap + portfolio concentration risk on /spreads [COMPLETE 2026-06-28]

### Phase 69 - EU gas storage deviation vs TTF fundamental scatter on /prices [COMPLETE 2026-06-28]

### Phase 70 - Fuel-switching EUA indicator on /prices [COMPLETE 2026-06-28]

### Phase 71 - Regime-conditional signal P&L split on /spreads [COMPLETE 2026-06-28]

### Phase 72 - LNG arbitrage spread (TTF vs Henry Hub) on /prices [COMPLETE 2026-06-28]

### Phase 73 - Rolling gas-to-power pass-through OLS coefficients on /spreads [COMPLETE 2026-06-28]

### Phase 74 - EU ETS surrender calendar seasonality on /prices [COMPLETE 2026-06-28]

### Phase 75 - US natural gas storage (EIA weekly) on /prices [COMPLETE 2026-06-28]

### Phase 76 - EU gas storage historical analog year comparison on /gas [COMPLETE 2026-06-28]

### Phase 77 - EU power price variance decomposition (factor attribution) on /spreads [COMPLETE 2026-06-28]

### Phase 78 - Interconnection congestion premium quantification on /spreads [COMPLETE 2026-06-28]

### Phase 79 - TTF winter premium history (gas-year seasonal spread) on /prices [COMPLETE 2026-06-28]

### Phase 80 - Renewable merit order cannibalization curve on /spreads [COMPLETE 2026-06-28]

### Phase 81 - Annual negative-price hours trend by zone on /spreads [COMPLETE 2026-06-28]

### Phase 82 - Monthly cross-zone price dispersion (market integration metric) on /spreads [COMPLETE 2026-06-28]

### Phase 83 - Peak-offpeak spread inversion (EU duck curve) on /spreads [COMPLETE 2026-06-28]
### Phase 88 - GB onto the map: NESO + Elexon fetchers [COMPLETE 2026-10-29]

### Phase 89 - Drought indices as a hydro and nuclear-cooling fundamental (future)

Drought moves Alpine and Nordic hydro (we already ingest `hydro_reservoir`) and French
river-cooled nuclear (Phase 61 heat alert). `climate-indices` (v3.1.0, 2026-10-26,
monocongo/climate_indices, Python 3.10-3.14) computes SPI/SPEI/PET from precipitation and
temperature. It does no fetching.

- [ ] Data first: ERA5 precipitation (`tp`) does not exist in our store, and the zarr covers DE
      only. Extend the ERA5 ingest to `tp` + `t2m` over the NO/SE/CH/AT/FR hydro catchments at
      monthly resolution (SPI needs 30+ years, so start the backfill in 1991).
- [ ] SPI-3/SPI-6 and SPEI per catchment, computed in a shared module so freight's Rhine/Panama
      signal (freight ROADMAP Phase 6) reuses it.
- [ ] Test before display: does SPI lead the `hydro_reservoir` deviation and the Nordic price
      residual (Phase 85)? Ship a tile only if it adds over the reservoir level itself.

## Next arc: from display to decisions (priority, ahead of every other phase)

Audit of 2026-10-29: the hub is wide (10 pages, 109 endpoints, ~47k LOC) but almost all of it
re-displays public data a desk already has. The decision content (spreads posture, imbalance
call) is buried, stale or unscored, and nothing says what changed or how the models have done.
No new pages until Phases 91-93 land. Freight runs the same arc (freight ROADMAP Phases 7-9).

### Phase 90 - Credibility fixes: no live page may show stale data as current [COMPLETE 2026-12-17]

### Phase 91 - The hub's own calls on the forecast ledger

The ledger exists (`forecast_ledger` in `market_data`, insert-only under a trigger) and the "Hub calls" tab of
`/track-record` shows the three calls built on 2026-12-19: the `/spreads` reading (`docs/PREREG-hub-calls.md`), the
imbalance direction (`docs/PREREG-hub-calls-imbalance.md`) and the nuclear heat alert (`docs/PREREG-hub-calls-heat-v2.md`). The
fourth, p2_d1, was dropped (CHANGELOG). What is left is to read the records and act on them.

- [ ] Heat alert: first calls for 1 May 2027; verdict after 30 September 2027 by the rule in the PREREG file.
- [ ] Imbalance call: verdict at 250 scored days (about September 2027). In the replay it does not beat the weekday: decide
      before then whether `/imbalance` should keep showing the signal, whose 65.6% uses inputs not yet published.
- [ ] Reading call: verdict at 60 target days, by the rule in the PREREG file (about mid-March 2027). In the
      replay a rule with no model beats the reading in four zones of five: decide before then whether
      `/spreads` should keep showing it as a signal.

### Phase 92 - Daily brief: what is left

- [ ] Put an API key in `backend/.env.refresh`, run `scripts/replay_brief.py` (20 past days, template, Haiku and Sonnet
      side by side), read the texts and keep the best writer. Until then the brief is the template.
- [ ] Email digest via Resend after the 13:45 refresh (DA auction results are in by then),
      with threshold alerts: spread residual |z| > 2, storage pace off target, heat-risk level, and tests for the thresholds.

### Phase 93 - Usability basics

- [ ] CSV export on every chart-backing endpoint.
- [ ] Arbitrary date range on the time-series pages (`/prices`, `/spreads`, `/imbalance`).
- [ ] Split `spreads.tsx` (5,952 lines): the live posture/snapshot as the top section, the
      research arc (Phases 46-85) collapsed below as documented research.

### Tooling - entsoemcp.com as an ad-hoc query tool (not a pipeline source)

- [ ] `claude mcp add --transport http entsoe https://entsoemcp.com/mcp`. Free and keyless,
      exposes ENTSO-E + Elexon + NESO series and derived metrics (capture price, TB spreads)
      for one-off questions. Never a dependency of `refresh.py`: it is run by one person, with
      no SLA, and ENTSO-E prices/generation carry no onward re-use licence. Useful to
      cross-check our own ingests, and GB numbers before Phase 88 lands.

## Next arc: what the tech watch found (2027-01-02)

Sources and ideas found outside on 2 January 2027, in build order. Each was queried or read that day, so "checked" below means
checked. Every phase opens with the doubt that could kill it: settle it first, and drop the phase (one line in the CHANGELOG) if it
fails. All extend an existing page: the rule "no new pages until Phases 91-93 land" holds, and what is left there mostly waits for dates.

Every new source follows the same path: fetcher, table, loader and `ingest.py` command in `market-data`, an entry in `refresh.py`'s
lanes, then `analytics/`, endpoint, panel. Terms are read before anything is displayed, and a required credit goes on the page.

| Phase | Goal | Where | New source | Sessions |
|---|---|---|---|---|
| 94 | An imbalance price half an hour old instead of two weeks | `/imbalance` | Netztransparenz, login in hand | 1-2 |
| 95 | No hole in German and Danish generation | `/generation`, `/power` | Energinet, Energy-Charts | 1 each |
| 96 | New plant outages in the daily brief | `/brief` | none, already recorded | 1 |
| 97 | Gas outages | `/gas`, `/brief` | GIE, ENTSOG | 1-2 |
| 98 | Which grid limit was binding | `/power`, `/brief` | JAO | 2 |
| 99 | Which fuel set the price, and what wind and solar earn | `/power` | none | 2 |
| 100 | German gas demand | `/gas` | Trading Hub Europe | 1-2 |

### Phase 94 - A near-live German imbalance price

*Goal: `/imbalance` shows today's estimated price, marked as an estimate, next to the settled one that is about two weeks behind.*

The four grid operators publish an estimate of the reBAP ("AEP-Schaetzer") within about 30 minutes. Checked: same API and login as `rebap-de`,
history from 13 March 2023, and over November 2026 a median gap to the settled price of 1.24 EUR/MWh (mean 3.42, 95th percentile 10.4),
same sign 99.9% of the time. It also bears on Phase 91: part of the signal's 65.6% uses inputs not published in time.

- [ ] Doubt: read the reuse terms on netztransparenz.de. Not read yet.
- [ ] Fetcher on `GET {_BASE}/NrvSaldo/AepSchaetzer/Betrieblich/{start}/{end}` (`fetchers/netztransparenz.py` has the token and the CSV
      parser). A quarter-hour can be listed before it has a value: store no empty row. Backfill from 2023-03-13.
- [ ] Record when each value is first seen, like `nrv_live.py`: one request every 15 minutes. Without it no later test can say what was known when.
- [ ] Gap to the settled price per year and on the most expensive 1% of quarter-hours: a good median can hide the days that matter.
- [ ] Decide how fresh the page needs to be. Twice a day comes free with the refresh; fresher needs a small file of its own beside the
      snapshot, since the API never reads PostgreSQL.
- [ ] Panel: today's estimate, the settled history, and the gap between them, never joined into one line.
- [ ] Correct `quant/docs/ideas.md` ("A live-capable imbalance signal"), which says no operational price exists.

**Done when:** the page shows a price less than a day old, labelled as an estimate with its time, and the stored gap is on the page.

### Phase 95 - Backups for the holes in generation

*Goal: a country whose data ENTSO-E stops publishing keeps its generation, with the other source named.*

German wind and solar stop at 27 December 2026 and Danish generation at 4 November (still so on 2 January). Two independent parts.

Denmark, [Energinet](https://api.energidataservice.dk/dataset/ElectricityProdex5MinRealtime), no key: 5-minute wind, solar and plant output for
DK1 and DK2, complete on the days checked.

- [ ] Doubt: offshore wind read 592 MW against ENTSO-E's 367 on 3 November. Compare a month when both published, per technology, before
      trusting it. `GenerationProdTypeExchange` has the full fuel mix and may match better.
- [ ] Fill from 4 November 2026 on, in a table of its own and never over an ENTSO-E value (pattern: `power_prices_fallback`).

Germany, [Energy-Charts](https://api.energy-charts.info/), no key, CC BY 4.0 to confirm per series:

- [ ] Doubt: it may be publishing its own estimates where ENTSO-E is silent, and it timed out on 2 January. Compare November and
      December with the ENTSO-E values.
- [ ] If ENTSO-E has filled the gap by then, still build it: the same hole will come back, and SMARD has it too.
- [ ] Mark filled days on the chart and in the zone panel, and hand over to ENTSO-E when it returns.

**Done when:** both holes are filled, the source is named on the page, and a test shows an ENTSO-E value always wins.

### Phase 96 - Power plant outages in the daily brief

*Goal: the brief says which large plants went down since yesterday.*

`entsoe_outage_revision` holds every notice seen since 13 December 2026: 2 to 15 new forced outages of 300 MW or more a day.

- [ ] `outage_facts` in `analytics/brief.py`: new forced outages of 300 MW or more first seen since the last brief, with plant, fuel, MW and
      expected return. Read A80 or A77, never their sum; drop cancelled notices (`A09`).
- [ ] The brief ranks by how unusual a move is against its past, and three weeks of notices is too short for that. Start with a fixed
      threshold and say so; rank once 90 days are stored (mid-March 2027).
- [ ] A hole in the recording must not read as "no outage": `load_outages_as_of` already raises in that case.

**Done when:** replayed on ten past days, each line matches the notices, and a quiet day says nothing.

### Phase 97 - Gas outages on /gas

*Goal: a storage level, an LNG terminal or a pipeline that drops comes with its cause.*

[GIE](https://iip.gie.eu/api) (paged, `?page=N`) and [ENTSOG](https://transparency.entsog.eu/api/v1/urgentmarketmessages) publish the operators' outage
messages, no key. On 2 January GIE listed an unplanned outage at the Adriatic LNG terminal until 5 January.

- [ ] Doubt: GIE's data usage page is empty and ENTSOG's terms were not read. If display is not allowed, stop here.
- [ ] Fetch the whole GIE feed once: how far back it goes, how messages are revised and withdrawn.
- [ ] Table with every revision and its first-seen time, as for power outages.
- [ ] Match operators and sites to the facilities of `/gas` (`agsi-facilities`, `alsi-facilities`), and list what does not match.
- [ ] Panel on `/gas`: current and announced outages with the capacity lost; then a line in the brief.

**Done when:** an outage running today appears on the right site, and an ended one disappears.

### Phase 98 - Which grid limit was binding

*Goal: when two countries' prices part, `/power` names the limit that did it.*

[JAO shadow prices](https://publicationtool.jao.eu/core/api/data/shadowPrices), no key: each binding limit of the Core region with its price in EUR per
MW, hour by hour, and its effect on each zone. `jao_max_net_positions.py` already handles this site's limits (two days a request, one a second).

- [ ] Doubt: can a visitor read it? Take one week and turn `cnecName` into "line from A to B, country": some entries are not lines
      ("External Constraint PL_SE4_SwePol_import"). Stop if most names stay unreadable.
- [ ] Read JAO's data terms.
- [ ] Fetcher and table: binding rows only, zone effects as an array, compressed like `da_auction_curves`.
- [ ] Check: with the published zone effects, the limits must add up to the price gaps between Core zones in `power_prices`. This proves the reading.
- [ ] Zone panel: the limits that moved this zone's price on the day shown, largest first. Brief: the top one when a gap is unusual.

**Done when:** the sum matches the price gaps on a month of hours, and the day of a large FR-DE gap names its cause.

### Phase 99 - Which fuel set the price, and what wind and solar earn

*Goal: per zone and hour, the likely price setter; per month, the average price wind and solar actually sold at.*

Method seen in [Obsyd](https://github.com/jo20ow/Obsyd) (AGPL: take the idea, copy no code). It assumes a fixed fuel order; the hub has gas, carbon and coal prices
and can order plants by running cost (`quant_lib.power.spreads`).

- [ ] The price wind and solar earn needs nothing new: hourly output times hourly price, over output, as a share of the plain average.
      Build it first. Phase 80 shows the curve behind it, not the figure.
- [ ] Doubt on the price setter: imports and hydro set many prices and the method cannot see them, and nobody publishes an accuracy
      figure. Test on one year of DE-LU: the named fuel's running cost must be closer to the price than that of the next fuel either side.
- [ ] Show it only where the test passes, with "imports or hydro" as an answer of its own.

**Done when:** the earned price is on the zone panel, and the price setter is shown with its measured hit rate or dropped.

### Phase 100 - German gas demand

*Goal: `/gas` shows what Germany burns each day, households against large users, next to what it stores.*

Trading Hub Europe publishes it monthly by file, daily inside:
`https://api.tradinghub.eu/api/website/evoq/GetAggregierteVerbrauchsdatenChart?DatumStart=MM/YYYY`, with a `Referer` of its publications page. Checked on December 2026.

- [ ] Doubt: read the data terms. This is the address behind their own chart, not a documented API, so it can change without notice.
- [ ] How far back it goes, how late it is, and whether past days are revised.
- [ ] Demand against the temperature of the day, so that a cold week does not read as a trend.
- [ ] Panel on the German storage view. France (ODRE) and Denmark (Energinet `Gasflow`) only if the German one proves useful.

**Done when:** demand, temperature and storage change can be read side by side for a winter week.

### Small finds, no phase of their own

- [ ] Data checks at refresh: solar output at night, long runs of zeros, sudden jumps. A few plain rules, as in Obsyd's `quality.py`; a library is too heavy.
- [ ] US plants: [PUDL](https://github.com/catalyst-cooperative/pudl) (MIT) instead of the list scraped from cleanview.co, if it has the same plants.
- [ ] Forecast desk, quarter-hours (`quant/docs/ROADMAP-forecast-ml.md`, Phase 20): use a
      [28-day average shape](https://github.com/soentkeblindow/day-ahead-forecast-live-ops) as the first rival of the flat hour.

## 10. Deliberately NOT building (v1)

- **Intraday/live power prices**: ENTSO-E DA only. This is a daily app; no websockets,
  no minute polling.
- **Gas flows map (ENTSOG)**: entsog_flows exists for 6 countries only; a flows layer
  on the gas map is a v2 idea, not v1.
- **Absorbing battery-dispatch / p2-imbalance pages**: they stay on quant-portfolio
  for v1. Migration is a separate decision after v1 ships (same playbook as
  transport-arb -> freight).
- **Auth / users / preferences**: public read-only app, like freight.
- **Forecasts of any kind**: this app reports markets; it does not predict them.
- **Looked at on 2027-01-02 and left out**: gridstatus (its pandas conflicts with ours), PJM prices (no
  republishing by non-members), the Asian LNG price from Yahoo (a CME contract, paid for public display),
  pandera and Great Expectations (too heavy for a few rules), uPlot (no slow chart measured), PriceFM (no
  licence), SMARD as a backup for German generation (same gap as ENTSO-E), and the winter storage outlook
  of eu-gas-balance (biased by 51 TWh by its own figures).
- **Bun, SSR, deck.gl**: npm + client-side Vite + plain Leaflet are enough; the maps
  are ~30 polygons, not 1500 moving points.

## 11. Execution notes for the building agent

- Freight is the reference implementation. When unsure how to structure anything
  (db.py lock-retry, systemd units, nginx vhost, test fixtures, route file layout,
  panel components), open the corresponding freight file and mirror it.
- DuckDB single-writer: never let the API open commo.duckdb. Only refresh.py reads
  it, and only energy_hub.duckdb is served.
- All timestamps: store UTC in duckdb; convert to Europe/Berlin only at the
  presentation layer and in peak/offpeak bucketing.
- After frontend route additions run `npx vite build --emptyOutDir=false` once if
  routeTree.gen.ts is missing entries (quant-portfolio convention, applies here too).
- Steps marked **sudo** need elevated rights; steps marked **USER ACTION** need the
  Cloudflare dashboard. Batch them and ask once per phase.
- Commit at phase boundaries with `Phase N complete: <goal>`. No AI attribution in
  commit messages.
