/**
 * Vector basemap for every Leaflet map in the app (EU power, EU gas, US gas, US power,
 * US plants). Same fix as freight's `src/lib/basemap.ts` (2026-09-08), adapted to this
 * app's layering.
 *
 * Why vector: CARTO watermarks its keyless raster endpoint ("API KEY REQUIRED") and is
 * retiring raster. The watermark arrives as HTTP 200 with a valid PNG, so nothing 4xx'd
 * and nothing reached the console: the maps were defaced silently. Vector is keyless
 * today and still maintained.
 *
 * Why two layers per map: the choropleths here sit BETWEEN the basemap and its place
 * names (labels ride a Leaflet pane at z-index 650 so country names stay readable on top
 * of the fill). One style document is therefore split in two: `base` (every non-symbol
 * layer) under the overlays, `labels` (symbol layers only, no background, so the canvas
 * is transparent) in the label pane. The split is by layer *type*, which the style spec
 * fixes, not by id substrings, which upstream can rename silently.
 *
 * The palette stays CARTO dark-matter, which is what the raster `dark_nolabels` /
 * `dark_only_labels` tiles were: unlike freight (markers on water), these maps colour
 * land, and dark-matter's dark land is the neutral ground the ramps were tuned on.
 */

import type { StyleSpecification } from 'maplibre-gl'

const CARTO_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json'
/** Keyless, unmetered, no signup: the map degrades to another provider, never to blank. */
const FALLBACK_STYLE = 'https://tiles.openfreemap.org/styles/dark'

/**
 * CARTO basemaps key (free tier, 5M tile requests/month). Vector does not require it yet;
 * CARTO has said the requirement is coming with notice. Threaded through now because a
 * harmless param today beats an outage later. A browser basemap key is public by
 * construction: CARTO's own instructions put it in the tile URL.
 */
const CARTO_KEY = import.meta.env.VITE_CARTO_KEY as string | undefined

export type BasemapPart = 'base' | 'labels'

type StyleSource = { url?: string; tiles?: string[]; [k: string]: unknown }
type StyleLayer = { id: string; type: string; [k: string]: unknown }
export type StyleSpec = {
  version?: unknown
  layers: StyleLayer[]
  sources?: Record<string, StyleSource>
  [k: string]: unknown
}

/** Append the key to a cartocdn URL, leaving other hosts (the fallback) alone. */
export function withKey(url: string, key: string | undefined = CARTO_KEY): string {
  if (!key || !url.includes('cartocdn.com')) return url
  return url + (url.includes('?') ? '&' : '?') + `key=${encodeURIComponent(key)}`
}

/**
 * Thread the key through every URL the style will request next: each source's TileJSON
 * and any inline tile templates. The style document alone is not where the volume, or
 * the future key check, lands.
 */
export function keySources(style: StyleSpec, key: string | undefined = CARTO_KEY): StyleSpec {
  if (!key || !style.sources) return style
  for (const source of Object.values(style.sources)) {
    if (typeof source.url === 'string') source.url = withKey(source.url, key)
    if (Array.isArray(source.tiles)) source.tiles = source.tiles.map((t) => withKey(t, key))
  }
  return style
}

/**
 * Reject a 200 that is not a style document (an error page served as success is
 * exactly how the raster watermark failed) so it reaches the fallback instead.
 */
export function assertStyle(style: unknown, origin: string): StyleSpec {
  const s = style as StyleSpec | null
  if (!s || typeof s.version !== 'number' || !Array.isArray(s.layers)) {
    throw new Error(`${origin} did not return a MapLibre style document`)
  }
  return s
}

/**
 * One half of the style, as a fresh object (the cached original is never mutated).
 * `base`: every layer except symbols. `labels`: symbol layers only, no background, so
 * the overlay canvas stays transparent. Throws when a half comes out empty, which
 * would mean the upstream style changed shape and the map would silently lose either
 * its ground or its names.
 */
export function splitStyle(style: StyleSpec, part: BasemapPart): StyleSpec {
  const layers = style.layers.filter((l) => (part === 'labels' ? l.type === 'symbol' : l.type !== 'symbol'))
  if (layers.length === 0) throw new Error(`basemap style has no ${part} layers`)
  return { ...structuredClone(style), layers: structuredClone(layers) }
}

async function fetchStyle(url: string, origin: string): Promise<StyleSpec> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`${origin} style HTTP ${res.status}`)
  return assertStyle(await res.json(), origin)
}

let stylePromise: Promise<StyleSpec> | null = null

/** CARTO dark-matter, keyed; OpenFreeMap if CARTO fails. Fetched once per page load. */
function loadStyle(): Promise<StyleSpec> {
  stylePromise ??= fetchStyle(withKey(CARTO_STYLE), 'CARTO')
    .then((s) => keySources(s))
    .catch((err) => {
      console.warn('[basemap] CARTO style unavailable, falling back to OpenFreeMap', err)
      return fetchStyle(FALLBACK_STYLE, 'OpenFreeMap')
    })
    .catch((err) => {
      stylePromise = null // let the next map mount retry rather than cache the failure
      throw err
    })
  return stylePromise
}

export async function loadBasemapStyle(part: BasemapPart): Promise<StyleSpecification> {
  return splitStyle(await loadStyle(), part) as unknown as StyleSpecification
}
