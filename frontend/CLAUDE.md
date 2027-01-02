# CLAUDE.md - energy frontend

Assumes `~/quant/energy/CLAUDE.md` (dashboards, data sources, the Corsica/no-price rules)
has been read; this file covers only what is specific to `frontend/`.

## Stack

React 19 + Vite + TypeScript, TanStack Router (file-based) + TanStack Query, Tailwind v4,
react-leaflet + Leaflet, recharts, lucide-react. `npm`, not bun or pnpm. No deck.gl here
(unlike freight): the choropleths are 45 polygons, plain `L.geoJSON` is the right tool.

```bash
npm install
npm run dev      # :5173, proxies /api -> :8004
npm test         # vitest run
npm run lint     # eslint . (flat config, eslint.config.js); CI runs lint + vitest + build
npm run build    # tsc -b && vite build -> dist/ (nginx root, no reload needed)
```

`@` aliases `./src`, in both `vite.config.ts` and `vitest.config.ts`.

## Routing

`src/routes/` is scanned by the TanStack Router plugin and `routeTree.gen.ts` is
**generated** - never hand-edit it. Adding a route: create the file, then
`npx vite build --emptyOutDir=false` before `npm run build` to regenerate the tree.

The site map lives in `NAV_ITEMS` in `src/lib/nav.ts` (route, label, group `EU | US | Tools`,
one-line description, search keywords), with `activeItem`, `searchNav` and `cycleIndex`
unit-tested beside it. `components/nav/SiteNav.tsx` renders it four ways from that one list:
Europe inline from `lg`, a dropdown menu per group below that (the trigger shows
"Group / Page" when the current route is inside it; ARIA menu pattern with arrows, Home/End,
Esc and outside-click), a command palette on `⌘K` / `Ctrl K` / `/` (combobox + listbox, focus
returns to the opener only on dismiss), and the grouped mobile sheet. A new page is one entry
in `NAV_ITEMS` plus its icon in `ICONS`. `__root.tsx` keeps the About modal (which lists every
data source and map attribution: update it when a source is added) and the 404 component.

`/brief` and the block of the same name on the landing page share the query `['brief']`; the sentences come finished from the backend, only
dates, counts and call wording are made here (`lib/brief.ts`). A snapshot without a brief: the page says so, the landing page shows nothing.

`/track-record` (Tools) is the forecast desk's live record: latest forecast fan, live metrics next to the stored backtest, cumulative CRPS vs naive, backtest by year, ledger rows, methods. Its logic (labels, metric-row join, cumulative series, fan rows) is `lib/trackRecord.ts`, tested; the endpoints are `api.trackRecordSummary/Latest/Days/Explain/Importance`, staleTime 15 min. `components/track/WhyThisForecast.tsx` draws the SHAP split of one issued forecast and the average over the stored backtest; both are read from the desk's `prediction.explain`, never recomputed here. It renders an explicit empty state (no scored day yet, as on a fresh database): never draw an estimate in its place.

`components/StaleBanner.tsx` says when a page's data is old (`datasetKey` = a key of `DATASETS` in the
backend's `analytics/freshness.py`; wording in `lib/freshness.ts`, tested). Never compute staleness
from an `as_of` that is the refresh time, and never label a value "current" or "today" without its date
when the source lags.

`/map` redirects to `/power`, which is the live unified price + generation dashboard.

Route-level search params are validated in the route definition, not parsed ad hoc in the
component. `/power` keeps its whole view there (`lib/powerSearch.ts`: `date, metric, zone, vs, at`);
return absent keys as explicit `undefined`, or the router keeps the raw value. The hour moves in
local state and is written to the URL once it settles, because browsers limit `replaceState`.

## Data layer

`src/lib/api.ts` is the single API surface: a TypeScript interface per backend
pydantic model, then one `api` object of thunks, all going through one `get<T>()` helper.
Note this is **not** the freight shape: there are no exported `use*` hooks here, components
call `useQuery({ queryKey, queryFn: api.something })` themselves. Keep that shape. Add a
method to `api` and its response interface; never `fetch` from a component and never put a
raw URL in a route file.

`staleTime` tiers, matched to how the data is actually produced (the app refreshes twice
daily, so nothing here polls):

| Value | Applies to |
|---|---|
| 15 min (global default in `main.tsx`) | anything unspecified |
| 15 min explicit | tables the refresh job rewrites: prices, zone panels, meta |
| 1 h | the backend's frozen model endpoints (`/spreads/*`, correlations, profiles): they change only when the refresh runs |
| 6 h | monthly rollups that move once a month |

Query keys are `['name', ...params]` and must include every parameter that changes the URL,
or the cache will serve one zone's response for another. Use `enabled:` to suppress queries
that would 404 by design (`enabled: !noPrice` for the price queries on an island zone) and
`retry: false` on endpoints that legitimately 404 for some zones, rather than letting a
permanent red line accumulate in the network log on every selection.

## Pure logic lives in `src/lib/` and is unit-tested

`scales.ts` is the design system for data (with `zoneColor.ts`, `usPowerScales.ts` and
`usGasScales.ts` holding the per-map fill functions, moved out of the map components so those
files export only components, which the react-refresh lint rule enforces): every choropleth colour ramp
(`powerPriceColor`, `renewablePctColor`, `carbonIntensityColor`, `utilizationColor`, ...),
the zone and country name maps, `ZONE_SIBLINGS`, `ZONE_TO_HYDRO_COUNTRY`, `FUEL_PALETTE`,
IPCC `EMISSION_FACTORS`, and the `MapMetric` type. `island.ts` holds the gap-preserving
monthly rollup. `utils.ts` holds `cn`, the `DateWindow` cutoff helper and the `fmt*` family.

- **Never hardcode a hex in a component** - import the scale function. The legend arrays in
  `lib/powerMetrics.ts` (`METRIC_CONFIG`) are the one hand-maintained mirror of the ramps: change a
  threshold in `scales.ts` and change the legend in the same commit. The price metric is the
  exception: `priceScale` in `lib/priceView.ts` builds colours and legend together from the day.
- **vitest runs `environment: 'node'`.** A module under test must not import Leaflet or
  recharts, or the run dies on `window is not defined`. That is exactly why `MapMetric` /
  `isPriceMetric` / `noPriceFillFor` live in `scales.ts` rather than in `EuroMap.tsx`, and
  why the island history rollup is in `lib/island.ts` rather than in the panel. New display
  logic with a branch or a formula belongs in `lib/` with a test, not inline in a chart file.
- Tests sit beside the logic (`scales.test.ts`); `components/map/island.test.ts` is the one
  that does not, and it covers `lib/island.ts` + the no-price branch of `lib/scales.ts`.

## The map layer

`components/map/EuroMap.tsx` renders the unified choropleth **imperatively** against the
Leaflet API: the GeoJSON is fetched once into an `L.geoJSON` layer, and live data reaches
the style/tooltip callbacks through refs so a data change re-styles paths in place instead of
rebuilding the layer. Everything outside the map is normal declarative React.

- **All path styling goes through the single `zoneStyle()` helper.** Initial render, the
  data-change re-style and the mouseout restore all call it. They were three inline objects
  once, and the mouseout handler silently dropped the no-price dash.
- Features carry `zone` and an optional `displayAs`; **always resolve `dataZone =
  displayAs ?? zone` and key data lookups and selection on `dataZone`**, not `zone`. No
  polygon currently sets `displayAs` (FR-COR stopped doing so when Corsica got its own
  identity), so a mismatch will not show up in testing.
- **Day-ahead prices reach the map as one `PriceLayer`** (values, colour function, wording of the
  moment), built in `power.tsx` from `/api/power/hourly-map` by `lib/priceView.ts`. The colour
  classes belong to the delivery day, never to the hour, or playing a day would recolour a zone
  whose price did not move. `older` holds zones shown at an earlier day (Great Britain).
- Values printed on zones are markers placed by `lib/mapLabels.ts`, which drops the ones that would
  overlap. Basemap place names show only under "Dominant fuel", which has no value to print.
- Hours are delivery hours in CET for every zone: use `lib/deliveryTime.ts`, never `new Date(ts)` on
  the API's zone-less timestamps.
- No-price zones (`NO_PRICE_ZONES` in `scales.ts`, kept in sync with `ISLAND_ZONES` in
  `backend/analytics/island.py`) get `NO_PRICE_FILL` + a dashed stroke under price metrics
  only, and a tooltip that states the reason rather than the symptom. They must never render
  in the `#374151` missing-data grey: "no market exists" and "the fetch failed" cannot look
  alike.
- **Basemap is vector, not raster.** CARTO watermarks its keyless raster tiles ("API KEY
  REQUIRED", served as HTTP 200 PNGs, so nothing errors) and is retiring raster. Every map
  mounts `components/map/VectorBasemap.tsx` twice: `part="base"` under the overlays and
  `part="labels"` inside a `Pane` at `zIndex: 650` (`pointerEvents: 'none'`) so place names stay
  above the choropleth. `lib/basemap.ts` fetches CARTO dark-matter once per page, splits it by
  layer *type* (symbol vs the rest), threads `VITE_CARTO_KEY` (in `.env`, same key as freight)
  through every CARTO URL, rejects a 200 that is not a style document, and falls back to
  OpenFreeMap. Mirrors freight's `lib/basemap.ts`. maplibre-gl is dynamically imported into its
  own chunk: in `vite.config.ts` the `leaflet` group must match by exact package and outrank
  `maplibre`. `@maplibre/maplibre-gl-leaflet` imports leaflet, so a group that takes one takes the
  other, and every map would load maplibre up front. Never add a `TileLayer` back.
- GeoJSON assets live in `public/geo/` and are vendored, not generated at build time. The
  curl + script recipes and the electricitymaps -> ENTSO-E zone name mapping are in
  `geo-README.md`.

`UnifiedZonePanel.tsx` is the drill-down. Its active tab is **derived, not stored**: the
panel is not remounted when the selected zone changes, so a user sitting on Price who clicks
Corsica would otherwise land on a tab that cannot render. Do not "fix" that with a syncing
`useEffect`.

## Styling

Tailwind v4 with the theme declared in `src/index.css` under `@theme` - a dark, low-chroma
palette (`background`, `card`, `primary`, `muted`, `border`, ...). **Use the semantic tokens**
(`bg-card`, `text-muted-foreground`, `border-border`), never raw hex or `bg-slate-800`, with
the deliberate exception of data colours, which come from `scales.ts`. Fonts are DM Sans
(sans) + JetBrains Mono (mono); `tabular-nums` is already on `body`. The Leaflet dark-mode
overrides at the bottom of `index.css` are what stop popups and controls rendering white.

## Page conventions

Route files are large and single-file by design (`spreads.tsx` ~6k lines, `generation.tsx`
~2.3k): a page is a set of top-level section components plus a tab strip driven by a
`const TABS` array and local state (`SPREAD_TABS` / `SpreadTab` is the pattern to copy).
Section-local chart helpers and tooltip components stay co-located with their section.

- Every panel handles three states: loading, empty, and data. The backend returns
  empty-but-valid bodies routinely, so empty is a normal path, not an error path.
- `StaleBanner` warns on the age of the data (see Routing above). Use `variant="overlay"` on map pages and
  `variant="inline"` on scrollable ones, and pass the page's `datasetKey` (type `DatasetKey` in
  `lib/freshness.ts`). It judges age from the per-source `freshness` list in `/api/meta`.
- A null fuel is not published yet, 0 is a real zero: build stacked generation charts with `stackPoint`
  (`lib/genMix.ts`), never `?? 0`.
- A chart must not draw across a data gap. Emit `null` for absent periods so recharts breaks
  the line; see `buildIslandHistory` for why (19 months EDF never published would otherwise
  render as a clean segment).

## Build and deploy

Each page is its own chunk (`autoCodeSplitting`), and `vite.config.ts` groups the libraries so that
the landing page loads neither recharts nor leaflet. A group also takes what its modules import, so
the shared libraries (react, clsx) need the highest priority. After a change there, open `/` in the
production build and look at the scripts it loads: a wrong order still works, only slower.

`npm run build` runs `tsc -b` first, so a type error fails the build. Fix types, do not `any`
past them. CI (`.github/workflows/ci.yml`) runs backend ruff, then `npm ci --ignore-scripts`, lint,
vitest and the build. On a push to master, `deploy.yml` waits for CI, runs the backend test suite on
the VPS, then builds there; `dist/` is the nginx root, so no reload is needed.

## Frozen model panels

Every `/spreads` signal or research panel and the two /imbalance model panels render
`<FrozenStamp asOf builtAt kind>` (`components/FrozenStamp.tsx`, wording in
`lib/frozenStamp.ts`, tested): signal panels read "as of <date>, fitted <date>", research
panels "frozen research, built <date>, data to <date>". The values are the `as_of` and
`built_at` fields every frozen response carries; a new model panel must show them.
