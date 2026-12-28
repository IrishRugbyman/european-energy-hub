import type { HourlyProfilePoint, TrackRecordLatest } from './api'
import { deliveryTime, parseUtc, type HeatmapRow } from './deliveryTime'
import { HEADLINE_MODEL } from './trackRecord'

export interface DayCurvePoint {
  hour: number
  price: number | null
  before: number | null
  usual: number | null
  other: number | null
  /** The desk's 80% range, issued before the auction. */
  range: [number, number] | null
}

/** One row per clock hour for the zone panel's main chart. `rows` and `otherRows` come from buildPriceHeatmap. */
export function dayCurve(
  day: string,
  rows: HeatmapRow[],
  profile: HourlyProfilePoint[],
  otherRows: HeatmapRow[] = [],
  range: Map<number, [number, number]> = new Map(),
): DayCurvePoint[] {
  const cells = (r: HeatmapRow[], d: string | undefined) => r.find((x) => x.day === d)?.cells
  const before = rows.map((r) => r.day).filter((d) => d < day).sort().pop()
  const usual = new Map(profile.map((p) => [p.hour, p.avg_eur]))
  return Array.from({ length: 24 }, (_, hour) => ({
    hour,
    price: cells(rows, day)?.[hour] ?? null,
    before: cells(rows, before)?.[hour] ?? null,
    usual: usual.get(hour) ?? null,
    other: cells(otherRows, day)?.[hour] ?? null,
    range: range.get(hour) ?? null,
  }))
}

/** The headline model's p10-p90 for that day by clock hour; empty when it issued none. */
export function forecastRange(latest: TrackRecordLatest | undefined, day: string): Map<number, [number, number]> {
  const m = latest?.models.find((x) => x.model === HEADLINE_MODEL && x.delivery_day === day)
  return new Map((m?.hours ?? []).map((h) => [deliveryTime(parseUtc(h.ts_utc)).hour, [h.p10, h.p90]]))
}
