/** The /power price map on one delivery day: which hours it has, what each zone costs then, and its colours. */
import type { DivergenceLatestRow, PowerHourlyMapResponse } from './api'
import { deliveryTime, parseUtc } from './deliveryTime'

export interface PriceDay {
  day: string
  /** Positions in `hours` of this day's hours, in order: 24, or 23 and 25 when the clocks change. */
  idx: number[]
}

/** The whole delivery days in the series. One cut off at either end is left out: its average would be wrong. */
export function priceDays(map: PowerHourlyMapResponse): PriceDay[] {
  const byDay = new Map<string, { idx: number[]; clock: number[] }>()
  map.hours.forEach((h, i) => {
    const { day, hour } = deliveryTime(parseUtc(h))
    if (!byDay.has(day)) byDay.set(day, { idx: [], clock: [] })
    byDay.get(day)!.idx.push(i)
    byDay.get(day)!.clock.push(hour)
  })
  return [...byDay]
    .filter(([, d]) => d.clock[0] === 0 && d.clock[d.clock.length - 1] === 23)
    .map(([day, d]) => ({ day, idx: d.idx }))
}

export interface Moment {
  day: PriceDay
  /** Position in `day.idx`, or null for the day's average. */
  step: number | null
}

/** The moment a link's `at` names. Falls back to the latest day's average when it is not (or no longer) there. */
export function parseAt(at: string | undefined, days: PriceDay[], hours: string[]): Moment | null {
  if (!days.length) return null
  const latest = { day: days[days.length - 1], step: null }
  if (!at) return latest
  if (!at.includes('T')) {
    const day = days.find((d) => d.day === at)
    return day ? { day, step: null } : latest
  }
  const t = parseUtc(at.replace('Z', ':00Z'))
  for (const day of days) {
    const step = day.idx.findIndex((i) => parseUtc(hours[i]) === t)
    if (step >= 0) return { day, step }
  }
  return latest
}

/** The `at` of a moment; undefined for the latest day's average, which is the page without `at`. */
export function formatAt(m: Moment, days: PriceDay[], hours: string[]): string | undefined {
  if (m.step != null) return `${hours[m.day.idx[m.step]].slice(0, 13)}Z`
  return m.day.day === days[days.length - 1]?.day ? undefined : m.day.day
}

const mean = (v: number[]) => (v.length ? v.reduce((s, x) => s + x, 0) / v.length : null)

export function median(values: (number | null | undefined)[]): number | null {
  const v = values.filter((x): x is number => x != null).sort((a, b) => a - b)
  if (!v.length) return null
  const mid = v.length >> 1
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2
}

/** Share of a day's hours a zone must have before their mean counts as the day's price. */
const MIN_DAY_SHARE = 0.75

export function pricesAt(map: PowerHourlyMapResponse, m: Moment): Record<string, number | null> {
  const out: Record<string, number | null> = {}
  for (const [zone, v] of Object.entries(map.zones)) {
    if (m.step != null) {
      out[zone] = v[m.day.idx[m.step]] ?? null
      continue
    }
    const known = m.day.idx.map((i) => v[i]).filter((x): x is number => x != null)
    // A day that has only begun (Great Britain's index) has no average yet.
    out[zone] = known.length >= MIN_DAY_SHARE * m.day.idx.length ? mean(known) : null
  }
  return out
}

/** Median zone at each hour of the day: the shape drawn behind the time slider. */
export function medianCurve(map: PowerHourlyMapResponse, day: PriceDay): (number | null)[] {
  const zones = Object.values(map.zones)
  return day.idx.map((i) => median(zones.map((v) => v[i])))
}

/** Border gaps recomputed from other prices, so the map's lines match the hour on screen. */
export function divergenceAt(rows: DivergenceLatestRow[], prices: Record<string, number | null>): DivergenceLatestRow[] {
  return rows.map((r) => {
    const from = prices[r.from_zone] ?? null
    const to = prices[r.to_zone] ?? null
    return { ...r, from_price: from, to_price: to, diff_eur_mwh: from != null && to != null ? from - to : null }
  })
}

// Dark to bright, so dearer always reads brighter, also without colour vision (inferno family).
const RAMP = ['#4a1a7a', '#741b80', '#9c2a6b', '#c13b55', '#de5539', '#f07d1c', '#f9a81b', '#f8dc5e']
/** Below zero is a different kind of price, not just the cheapest one. */
export const NEGATIVE_FILL = '#22b8cf'
const MISSING = '#374151'

export interface PriceScale {
  color: (eur: number | null | undefined) => string
  items: { label: string; color: string }[]
}

/**
 * Classes with an equal share of the given prices, on multiples of 5 EUR. Give it every price of the
 * view (all hours of the day), not the hour on screen: the colours must keep their meaning while the
 * hours play.
 */
export function priceScale(prices: number[]): PriceScale {
  const v = prices.filter((x) => x >= 0).sort((a, b) => a - b)
  const breaks: number[] = []
  if (v.length) {
    for (let i = 1; i < RAMP.length; i++) {
      const b = Math.round(v[Math.floor((i / RAMP.length) * v.length)] / 5) * 5
      if (b > (breaks[breaks.length - 1] ?? 0)) breaks.push(b)
    }
  }
  const n = breaks.length + 1
  // Spread the classes over the whole ramp when equal prices merged some of them.
  const fills = Array.from({ length: n }, (_, i) => RAMP[n === 1 ? 3 : Math.round((i * (RAMP.length - 1)) / (n - 1))])
  const color = (eur: number | null | undefined) => {
    if (eur == null) return MISSING
    if (eur < 0) return NEGATIVE_FILL
    let i = 0
    while (i < breaks.length && eur >= breaks[i]) i++
    return fills[i]
  }
  const items = fills.map((c, i) => ({
    color: c,
    label: n === 1 ? 'all prices' : i === 0 ? `< ${breaks[0]}` : i === n - 1 ? `> ${breaks[i - 1]}` : `${breaks[i - 1]}-${breaks[i]}`,
  }))
  if (prices.some((x) => x < 0)) items.unshift({ label: 'below 0', color: NEGATIVE_FILL })
  return { color, items: [...items, { label: 'no data', color: MISSING }] }
}

export function scaleForDay(map: PowerHourlyMapResponse, day: PriceDay): PriceScale {
  return priceScale(
    Object.values(map.zones).flatMap((v) => day.idx.map((i) => v[i]).filter((x): x is number => x != null)),
  )
}
