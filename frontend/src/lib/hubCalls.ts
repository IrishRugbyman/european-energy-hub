/** Display logic of the hub-calls tab on /track-record (no React, no recharts: unit-tested). */
import type {
  HubCallBacktestRow,
  HubCallRow,
  HubCallSummaryRow,
  ImbalanceCallBacktestRow,
  ImbalanceCallRow,
} from '@/lib/api'

/** The call a reading makes, in words. FAIR makes none. */
export function callText(direction: HubCallRow['direction']): string {
  if (direction === 'down') return 'price falls'
  if (direction === 'up') return 'price rises'
  return 'no call'
}

/** What the table shows for a call that is not settled, or a settled one. */
export function outcomeText(r: HubCallRow): string {
  if (!r.counted) return 'weekend, not counted'
  if (r.status === 'pending') return 'waiting for the auction'
  if (r.status === 'no_observation') return 'never observed'
  if (r.direction === 'none') return 'no call'
  return r.hit ? 'hit' : 'miss'
}

/** A hit rate is a count until enough calls are scored; then rate and the interval it sits in. */
export function hitText(
  s: Pick<HubCallSummaryRow, 'n_scored' | 'hit_rate' | 'hit_lo' | 'hit_hi'>,
  minScored: number,
): string {
  if (s.n_scored === 0 || s.hit_rate === null) return '-'
  const pct = (x: number) => `${Math.round(x * 100)}%`
  if (s.n_scored < minScored) return `${Math.round(s.hit_rate * s.n_scored)} of ${s.n_scored}`
  const ci = s.hit_lo !== null && s.hit_hi !== null ? ` (${pct(s.hit_lo)}-${pct(s.hit_hi)})` : ''
  return `${pct(s.hit_rate)}${ci}`
}

/** Backtest lag shown before a zone has a live call: a reading three days old, the usual case. */
const DEFAULT_LAG = 3.6

/**
 * One zone's backtest at the lag its live calls have (the nearest mean lag), so the two numbers
 * compared are for the same horizon. Null without a replay for the zone.
 */
export function backtestAtLiveLag(
  zone: string,
  summary: HubCallSummaryRow[],
  backtest: HubCallBacktestRow[],
): HubCallBacktestRow | null {
  const rows = backtest.filter((b) => b.zone === zone)
  if (rows.length === 0) return null
  const lag = summary.find((s) => s.zone === zone && s.strength === 'all')?.mean_lag ?? DEFAULT_LAG
  return rows.reduce((best, b) => (Math.abs(b.mean_lag - lag) < Math.abs(best.mean_lag - lag) ? b : best))
}

/** One sentence: in how many zones the no-model rule beat the reading in the backtest. */
export function referenceText(summary: HubCallSummaryRow[], backtest: HubCallBacktestRow[]): string {
  const zones = [...new Set(backtest.map((b) => b.zone))]
  const rows = zones.map((z) => backtestAtLiveLag(z, summary, backtest)).filter((b) => b !== null)
  if (rows.length === 0) return ''
  const n = rows.filter((b) => b.naive_hit > b.hit_rate).length
  if (n === 0) return 'In the backtest the reading beat that rule in every zone.'
  return `In the backtest that rule was right more often than the reading in ${n} of ${rows.length} zones.`
}

/** Zones in summary order, the pooled row excluded. */
export function zoneList(summary: HubCallSummaryRow[]): string[] {
  return [...new Set(summary.map((s) => s.zone))].filter((z) => z !== 'ALL')
}

/** What the table shows for one imbalance call. */
export function imbalanceOutcomeText(r: Pick<ImbalanceCallRow, 'status' | 'hit'>): string {
  if (r.status === 'pending') return 'waiting for the price'
  if (r.status === 'no_observation') return 'never published'
  return r.hit ? 'hit' : 'miss'
}

/** One sentence: model against weekday over the whole backtest, and whether the gap is clear. */
export function imbalanceReferenceText(backtest: ImbalanceCallBacktestRow[]): string {
  const b = backtest.find((x) => x.period === 'all')
  if (!b || b.hit_rate === null || b.weekday_hit === null) return ''
  const pct = (x: number) => `${Math.round(x * 100)}%`
  const verdict =
    b.diff_lo > 0
      ? 'the model adds to it'
      : b.diff_hi < 0
        ? 'the model does worse'
        : 'the model shows no gain over it'
  return `In the backtest the weekday was right ${pct(b.weekday_hit)} of the time and the model ${pct(b.hit_rate)}: ${verdict}.`
}
