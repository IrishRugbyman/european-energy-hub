import { describe, expect, it } from 'vitest'
import type { BatteryRecordPair, BatteryRecordPoint, BatteryRecordScore } from './api'
import { batteryStatus, cumulativeGap, fmtEur, gapText, pairOutcome, signedEur, strategyRows } from './batteryRecord'

const score = (o: Partial<BatteryRecordScore>): BatteryRecordScore => ({
  source: 'live', strategy: 'quantile', first_day: '2026-12-25', last_day: '2026-12-26', n_days: 2,
  eur_day: 100, perfect_share: 0.95, gap_day: 4.08, gap_lo: null, gap_hi: null, ...o,
})
const pair = (o: Partial<BatteryRecordPair>): BatteryRecordPair => ({
  strategy: 'quantile', buy_hour: '03:00', sell_hour: '18:00', buy_eur: 10, sell_eur: 150, margin_eur: 93.5, filled: true, ...o,
})

describe('money', () => {
  it('puts the sign before the currency and none on a rounded zero', () => {
    expect([fmtEur(1234.4), fmtEur(-12.34, 1), fmtEur(-0.04, 1), fmtEur(null)]).toEqual(['€1,234', '-€12.3', '€0.0', '-'])
    expect([signedEur(4.08, 1), signedEur(0.04, 1), signedEur(-3)]).toEqual(['+€4.1', '€0.0', '-€3'])
  })
})

describe('batteryStatus', () => {
  const base = { n_settled: 2, n_pending: 1, n_missed: 0, first_day: '2026-12-25', verdict_days: 250 }
  it('says how far the record is and what was missed', () => {
    expect(batteryStatus(base)).toBe('2 of 250 days settled since 2026-12-25 · 1 waiting for prices · none missed')
    expect(batteryStatus({ ...base, n_pending: 0, n_missed: 3 })).toContain('3 without bids')
    expect(batteryStatus({ ...base, first_day: null })).toMatch(/^No bid logged yet/)
  })
})

describe('cumulativeGap', () => {
  const p = (source: 'live' | 'backtest', day: string, eur: number, opponent: number): BatteryRecordPoint => ({ source, day, eur, opponent })
  it('adds up one source and never mixes the two', () => {
    const curve = [p('backtest', '2026-12-01', 500, 0), p('live', '2026-12-25', 100, 90), p('live', '2026-12-26', 80, 95)]
    expect(cumulativeGap(curve, 'live')).toEqual([{ day: '2026-12-25', gap: 10 }, { day: '2026-12-26', gap: -5 }])
  })
})

describe('scores', () => {
  it('keeps live and backtest apart, in the given order', () => {
    const rows = strategyRows({ strategies: ['quantile', 'mean7_full'], scores: [score({ source: 'backtest', n_days: 520 }), score({ strategy: 'mean7_full' })] })
    expect(rows.map((r) => [r.strategy, r.live?.n_days, r.backtest?.n_days])).toEqual([['quantile', undefined, 520], ['mean7_full', 2, undefined]])
  })
  it('shows an interval only when there is one', () => {
    expect(gapText(score({}), false)).toBe('+€4.1')
    expect(gapText(score({ gap_lo: 2.25, gap_hi: 6.1 }), false)).toBe('+€4.1 [2.3, 6.1]')
    expect(gapText(score({}), true)).toBe('reference')
    expect(gapText(undefined, false)).toBe('-')
  })
})

describe('pairOutcome', () => {
  it('tells waiting, filled and not filled apart', () => {
    expect([pair({ filled: null }), pair({}), pair({ filled: false, margin_eur: -4 })].map(pairOutcome)).toEqual(['waiting', '+€93.5', 'not filled'])
  })
})
