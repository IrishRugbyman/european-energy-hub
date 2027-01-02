// Words and series of the "price now, estimated" card on /imbalance.
import type { ImbalanceEstimateDay, ImbalanceEstimateGap, ImbalanceEstimatePoint } from './api'
import { clockLabel, deliveryTime, parseUtc } from './deliveryTime'

const QUARTER_MS = 15 * 60 * 1000
/** Published within 30 minutes of the quarter-hour's end and read every 15: older than this, something has stopped. */
const LATE_MS = 2 * 60 * 60 * 1000

export interface EstimateView {
  latest: { eur: number; slot: string; day: string; ageMin: number; late: boolean; incomplete: boolean }
  day: { mean: number; min: number; max: number; n: number }
  /** Yesterday and today; a quarter-hour without an estimate is null, so the line breaks there. */
  points: { t: number; est: number | null }[]
}

/** The newest estimate and its delivery day, at the instant `now`. Null without any row. */
export function estimateView(rows: ImbalanceEstimatePoint[], now: number): EstimateView | null {
  if (!rows.length) return null
  const byTime = new Map(rows.map((r) => [parseUtc(r.ts), r]))
  const times = [...byTime.keys()].sort((a, b) => a - b)
  const last = times[times.length - 1]
  const latest = byTime.get(last)!
  const day = deliveryTime(last).day
  const ofDay = times.filter((t) => deliveryTime(t).day === day).map((t) => byTime.get(t)!.est_eur_mwh)
  const points: EstimateView['points'] = []
  for (let t = times[0]; t <= last; t += QUARTER_MS) points.push({ t, est: byTime.get(t)?.est_eur_mwh ?? null })
  const age = now - (last + QUARTER_MS)
  return {
    latest: {
      eur: latest.est_eur_mwh,
      slot: `${clockLabel(last)}-${clockLabel(last + QUARTER_MS)}`,
      day,
      ageMin: Math.max(0, Math.round(age / 60000)),
      late: age > LATE_MS,
      incomplete: latest.status !== 0,
    },
    day: {
      mean: ofDay.reduce((s, x) => s + x, 0) / ofDay.length,
      min: Math.min(...ofDay),
      max: Math.max(...ofDay),
      n: ofDay.length,
    },
    points,
  }
}

/** "35 minutes", "3 hours", "2 days". */
export function ageText(min: number): string {
  const [n, unit] = min < 120 ? [min, 'minute'] : min < 2880 ? [Math.round(min / 60), 'hour'] : [Math.round(min / 1440), 'day']
  return `${n} ${unit}${n === 1 ? '' : 's'}`
}

/** One line per year, newest first, with the year's dearest 1% beside it. */
export function gapRows(gap: ImbalanceEstimateGap[]) {
  return gap
    .filter((g) => g.scope === 'all')
    .sort((a, b) => b.year - a.year)
    .map((all) => ({ all, dear: gap.find((g) => g.scope === 'dear' && g.year === all.year) ?? null }))
}

export interface DailyRow {
  price_date: string
  mean: number | null
  min: number | null
  max: number | null
  est: number | null
}

/** Settled days, then the days that only have an estimate, in their own column: never one line. */
export function withEstimatedDays(settled: Omit<DailyRow, 'est'>[], estimated: ImbalanceEstimateDay[]): DailyRow[] {
  const last = settled.length ? settled[settled.length - 1].price_date : ''
  return [
    ...settled.map((d) => ({ ...d, est: null })),
    ...estimated
      .filter((d) => d.price_date > last)
      .map((d) => ({ price_date: d.price_date, mean: null, min: null, max: null, est: d.mean_eur })),
  ]
}
