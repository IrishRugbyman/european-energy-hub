// Pure logic of the reserve part of the paper battery tab. No React, so vitest runs it in node.
import type { ReserveEnergyDay, ReserveRecordPoint, ReserveRecordResponse, ReserveRecordScore, ReserveStrategy } from './api'
import { signedEur } from './batteryRecord'

export const RESERVE_INFO: Record<ReserveStrategy, { label: string; desc: string }> = {
  forecast_stack: { label: 'Mix on a price forecast', desc: 'The same choice, with bids and prices from a forecast of the reserve auctions.' },
  stack: { label: 'Mix on past prices', desc: 'Each four-hour block goes to FCR, aFRR or day-ahead, chosen on past prices.' },
  fcr_all: { label: 'Always FCR', desc: 'The fast reserve in all six blocks, every day.' },
  day_ahead: { label: 'Day-ahead only', desc: 'The battery above, on the same days.' },
}

/** Start hour of each of the six blocks, German time. */
export const BLOCKS = ['00', '04', '08', '12', '16', '20']

type Counts = Pick<ReserveRecordResponse, 'first_day' | 'n_compared' | 'n_missed' | 'verdict_days'>

export function reserveStatus(r: Counts): string {
  if (r.first_day === null) return 'No offer logged yet. Offers go out each morning before 08:00 German time.'
  const missed = r.n_missed ? `${r.n_missed} without offers` : 'none missed'
  return `${r.n_compared} of ${r.verdict_days} days settled since ${r.first_day} · ${missed}`
}

export interface ReserveGapPoint {
  day: string
  forecast_stack: number
  stack: number
  fcr_all: number
}

/** Running total each reserve strategy earned above the day-ahead battery, one source at a time. */
export function reserveGaps(curve: ReserveRecordPoint[], source: ReserveRecordPoint['source']): ReserveGapPoint[] {
  let forecast = 0
  let stack = 0
  let fcr = 0
  return curve
    .filter((p) => p.source === source)
    .map((p) => {
      forecast += p.forecast_stack - p.day_ahead
      stack += p.stack - p.day_ahead
      fcr += p.fcr_all - p.day_ahead
      return { day: p.day, forecast_stack: Math.round(forecast), stack: Math.round(stack), fcr_all: Math.round(fcr) }
    })
}

export function reserveGapText(s: ReserveRecordScore | undefined, isOpponent: boolean): string {
  if (isOpponent) return 'reference'
  if (!s || s.gap_day === null) return '-'
  const gap = signedEur(s.gap_day)
  return s.gap_lo === null || s.gap_hi === null ? gap : `${gap} [${s.gap_lo.toFixed(0)}, ${s.gap_hi.toFixed(0)}]`
}

/** "-" in a plan is a block kept for day-ahead. */
export const blockLabel = (x: string): string => (x === '-' ? 'day-ahead' : x)

export interface EnergyRow {
  label: string
  days: number
  eur: number
  income: number
  refill: number
  costs: number
  sold: number
}

/** Mean per day of the aFRR energy side: live, then the backtest by year and over its last 90 calendar days. */
export function energyRows(energy: ReserveEnergyDay[]): EnergyRow[] {
  const settled = energy.filter((d) => d.status === 'settled')
  const row = (label: string, days: ReserveEnergyDay[]): EnergyRow => {
    const mean = (k: 'eur' | 'income' | 'refill' | 'costs' | 'sold') => days.reduce((s, d) => s + (d[k] ?? 0), 0) / days.length
    return { label, days: days.length, eur: mean('eur'), income: mean('income'), refill: mean('refill'), costs: mean('costs'), sold: mean('sold') }
  }
  const live = settled.filter((d) => d.source === 'live')
  const test = settled.filter((d) => d.source === 'backtest')
  const rows = [row('Live', live)]
  for (const y of [...new Set(test.map((d) => d.day.slice(0, 4)))].sort()) rows.push(row(`Backtest ${y}`, test.filter((d) => d.day.startsWith(y))))
  if (test.length) {
    const from = new Date(Date.parse(test[test.length - 1].day) - 90 * 86_400_000).toISOString().slice(0, 10)
    rows.push(row('Backtest, last 90 days', test.filter((d) => d.day > from)))
  }
  return rows.filter((r) => r.days > 0)
}

/** Running profit of the energy side, one source at a time. */
export function energyTotal(energy: ReserveEnergyDay[], source: ReserveEnergyDay['source']): { day: string; total: number }[] {
  let sum = 0
  return energy
    .filter((d) => d.source === source && d.status === 'settled')
    .map((d) => ({ day: d.day, total: Math.round((sum += d.eur ?? 0)) }))
}

export function energyStatus(energy: ReserveEnergyDay[], verdictDays: number): string {
  const live = energy.filter((d) => d.source === 'live')
  if (!live.length) return 'No live day yet. The price is fixed at about 11:10 German time the day before.'
  const last = live[live.length - 1]
  const asks = last.margin === null ? 'asks never to be called' : `asks ${last.margin} €/MWh above its costs`
  return `${live.filter((d) => d.status === 'settled').length} of ${verdictDays} days settled · for ${last.day} it ${asks}`
}
