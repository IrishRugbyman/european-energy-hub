// Pure logic of the paper battery tab of /track-record. No React, so vitest runs it in node.
import type { BatteryRecordPair, BatteryRecordPoint, BatteryRecordResponse, BatteryRecordScore } from './api'

export const STRATEGY_INFO: Record<string, { label: string; desc: string }> = {
  quantile: { label: 'Forecast, full range', desc: "Pairs chosen on the whole range of prices the desk's forecast gives." },
  median: { label: 'Forecast, middle only', desc: "Pairs chosen on the forecast's middle price." },
  mean7_full: { label: '7-day average, three pairs', desc: "Last week's average price of each hour, always three pairs. The one to beat." },
  mean7: { label: '7-day average', desc: 'The same, only the pairs that would have paid.' },
  yesterday: { label: "Yesterday's prices", desc: 'The day before, repeated.' },
}

export const strategyLabel = (s: string): string => STRATEGY_INFO[s]?.label ?? s

/** "€1,234" / "-€12"; a rounded zero carries no sign. */
export function fmtEur(v: number | null | undefined, digits = 0): string {
  if (v == null) return '-'
  const body = Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
  const zero = Number(Math.abs(v).toFixed(digits)) === 0
  return `${v < 0 && !zero ? '-' : ''}€${body}`
}

export const signedEur = (v: number | null | undefined, digits = 0): string =>
  v != null && Number(v.toFixed(digits)) > 0 ? `+${fmtEur(v, digits)}` : fmtEur(v, digits)

type Counts = Pick<BatteryRecordResponse, 'n_settled' | 'n_pending' | 'n_missed' | 'first_day' | 'verdict_days'>

export function batteryStatus(r: Counts): string {
  if (r.first_day === null) return 'No bid logged yet. Bids go out each morning before the auction closes at noon.'
  const parts = [`${r.n_settled} of ${r.verdict_days} days settled since ${r.first_day}`]
  if (r.n_pending) parts.push(`${r.n_pending} waiting for prices`)
  parts.push(r.n_missed ? `${r.n_missed} without bids` : 'none missed')
  return parts.join(' · ')
}

export interface GapPoint {
  day: string
  gap: number
}

/** Running total of what the forecast's bids earned above the opponent's, one source at a time. */
export function cumulativeGap(curve: BatteryRecordPoint[], source: BatteryRecordPoint['source']): GapPoint[] {
  let sum = 0
  return curve
    .filter((p) => p.source === source)
    .map((p) => {
      sum += p.eur - p.opponent
      return { day: p.day, gap: Math.round(sum * 100) / 100 }
    })
}

export interface StrategyRow {
  strategy: string
  live?: BatteryRecordScore
  backtest?: BatteryRecordScore
}

export const strategyRows = (r: Pick<BatteryRecordResponse, 'strategies' | 'scores'>): StrategyRow[] =>
  r.strategies.map((strategy) => ({
    strategy,
    live: r.scores.find((s) => s.source === 'live' && s.strategy === strategy),
    backtest: r.scores.find((s) => s.source === 'backtest' && s.strategy === strategy),
  }))

/** The gap to the opponent, with its interval once there are enough days. */
export function gapText(s: BatteryRecordScore | undefined, isOpponent: boolean): string {
  if (isOpponent) return 'reference'
  if (!s || s.gap_day === null) return '-'
  const gap = signedEur(s.gap_day, 1)
  return s.gap_lo === null || s.gap_hi === null ? gap : `${gap} [${s.gap_lo.toFixed(1)}, ${s.gap_hi.toFixed(1)}]`
}

export function pairOutcome(p: BatteryRecordPair): string {
  if (p.filled === null) return 'waiting'
  return p.filled ? signedEur(p.margin_eur, 1) : 'not filled'
}
