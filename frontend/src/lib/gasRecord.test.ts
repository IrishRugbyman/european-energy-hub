import { describe, expect, it } from 'vitest'
import type { GasRecordScore, GasRecordWeek } from './api'
import { fmtBcf, gasPairedText, historyPoints, latestRows, scoreRows, yearRows } from './gasRecord'

const week = (o: Partial<GasRecordWeek>): GasRecordWeek => ({
  source: 'live', model: 'ridge', region: 'lower48', week_ending: '2026-12-11',
  issued_at: '2026-12-16T15:45:00Z', release_at: '2026-12-17T15:30:00Z', status: 'pending',
  point: -37, p10: -56, p90: -15, actual: null, ...o,
})
const score = (o: Partial<GasRecordScore>): GasRecordScore => ({
  source: 'backtest', scope: 'all', region: 'lower48', model: 'ridge', first_week: '2016-01-01',
  last_week: '2026-12-04', n_weeks: 571, crps: 9.2, mae: 12.4, bias: 1, cov80: 0.78, cov98: 0.96,
  paired_n: 571, crps_diff: -4.79, dm_p: 1e-17, ...o,
})

describe('fmtBcf', () => {
  it('signs builds and withdrawals, and never prints -0', () => {
    expect([12.4, -36.9, -0.3, 0.2, null].map(fmtBcf)).toEqual(['+12', '-37', '0', '0', '--'])
  })
})

describe('latestRows', () => {
  const base = { regions: ['lower48', 'east'], models: ['ridge', 'dd_ols'], headline: 'ridge' }
  it('puts the rules beside the headline forecast, in region order', () => {
    const rows = latestRows({ ...base, latest: [week({ region: 'east', point: -16 }), week({ model: 'dd_ols', point: -32 }), week({})] })
    expect(rows.map((r) => [r.region, r.main.point, r.others.dd_ols?.point])).toEqual([['lower48', -37, -32], ['east', -16, undefined]])
  })
  it('is empty before the first forecast', () => {
    expect(latestRows({ ...base, latest: [] })).toEqual([])
  })
})

describe('historyPoints', () => {
  it('keeps one region and marks live weeks', () => {
    const pts = historyPoints([week({ source: 'backtest', week_ending: '2026-12-04', actual: -23 }), week({}), week({ region: 'east' })], 'lower48')
    expect(pts.map((p) => [p.week, p.live, p.actual])).toEqual([['2026-12-04', false, -23], ['2026-12-11', true, null]])
  })
})

describe('scores', () => {
  const scores = [
    score({}), score({ source: 'live', n_weeks: 2, paired_n: 2, crps_diff: -1, dm_p: null }),
    score({ scope: '2025' }), score({ scope: '2026' }), score({ scope: '2026', model: 'dd_ols', mae: 18 }), score({ region: 'east' }),
  ]
  it('keeps live and backtest apart', () => {
    const [row, rule] = scoreRows({ scores, models: ['ridge', 'dd_ols'] }, 'lower48')
    expect([row.live?.n_weeks, row.backtest?.n_weeks, rule.backtest]).toEqual([2, 571, undefined])
  })
  it('lists years newest first with the baseline where there is one', () => {
    const rows = yearRows({ scores, headline: 'ridge', baseline: 'dd_ols' }, 'lower48')
    expect(rows.map((y) => [y.year, y.baseline?.mae])).toEqual([['2026', 18], ['2025', undefined]])
  })
  it('says why there is no test', () => {
    expect(gasPairedText(scores[1], false, 20)).toBe('n too small (2 of 20 weeks)')
    expect(gasPairedText(undefined, false, 20)).toBe('n too small (0 of 20 weeks)')
    expect(gasPairedText(scores[0], false, 20)).toBe('-4.8 (p < 0.001)')
    expect(gasPairedText(undefined, true, 20)).toBe('baseline')
  })
})
