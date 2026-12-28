import { isPriceMetric, isZone, type MapMetric } from './scales'

export const MAP_METRICS: MapMetric[] = [
  'price', 'range', 'neg_hours', 'pct_rank',
  'renewable', 'dominant_fuel', 'carbon_intensity', 'wind_cf', 'solar_cf', 'hydro_fill',
]

/** What a /power link carries, so a view can be shared. */
export interface PowerSearch {
  /** Generation day, for the generation maps. */
  date?: string
  metric?: MapMetric
  zone?: string
  /** Second zone drawn in the zone panel. */
  vs?: string
  /** "2026-12-29" (that day's average) or "2026-12-29T17Z" (one UTC hour). */
  at?: string
}

const DAY = /^\d{4}-\d{2}-\d{2}$/
const AT = /^\d{4}-\d{2}-\d{2}(T\d{2}Z)?$/

/**
 * Keys that are absent or invalid come back as an explicit `undefined`: the router keeps the raw
 * value of a key that is left out.
 */
export function powerSearch(raw: Record<string, unknown>): PowerSearch {
  const str = (v: unknown, ok: (s: string) => boolean) => (typeof v === 'string' && ok(v) ? v : undefined)
  const zone = str(raw.zone, isZone)
  const vs = str(raw.vs, isZone)
  const metric = MAP_METRICS.find((m) => m === raw.metric)
  return {
    date: str(raw.date, (s) => DAY.test(s)),
    metric: metric === 'price' ? undefined : metric,
    zone,
    vs: zone && vs !== zone ? vs : undefined,
    at: metric && !isPriceMetric(metric) ? undefined : str(raw.at, (s) => AT.test(s)),
  }
}
