import { describe, expect, it } from 'vitest'
import { ageText, estimateView, gapRows, withEstimatedDays } from './imbalanceEstimate'

const p = (ts: string, est_eur_mwh: number, status = 0) => ({ ts, est_eur_mwh, status })
const gap = (scope: string, year: number) => ({
  scope, year, n: 1, median_gap: 1, mean_gap: 1, p95_gap: 1, max_gap: 1, mean_settled: 1,
})

describe('estimateView', () => {
  const rows = [
    p('2027-01-01T22:45:00Z', 900), // 23:45 on 1 January in Berlin
    p('2027-01-01T23:00:00Z', 10),
    p('2027-01-01T23:30:00Z', -40, 16), // 23:15 UTC is missing
  ]
  const v = estimateView(rows, Date.parse('2027-01-02T00:05:00Z'))!

  it('names the newest quarter-hour on the delivery clock and its age from its end', () => {
    expect(v.latest).toEqual({
      eur: -40, slot: '00:30-00:45', day: '2027-01-02', ageMin: 20, late: false, incomplete: true,
    })
  })
  it('sums up the delivery day only', () => {
    expect(v.day).toEqual({ mean: -15, min: -40, max: 10, n: 2 })
  })
  it('breaks the line where a quarter-hour has no estimate', () => {
    expect(v.points.map((x) => x.est)).toEqual([900, 10, null, -40])
  })
  it('is late after two hours', () => {
    expect(estimateView(rows, Date.parse('2027-01-02T01:46:00Z'))!.latest.late).toBe(true)
  })
  it('is null without rows', () => {
    expect(estimateView([], 0)).toBeNull()
  })
})

it('ageText changes unit and number', () => {
  expect([1, 35, 119, 120, 2880].map(ageText)).toEqual(['1 minute', '35 minutes', '119 minutes', '2 hours', '2 days'])
})

it('gapRows pairs each year with its dearest hours, newest first', () => {
  const got = gapRows([gap('all', 2025), gap('dear', 2026), gap('all', 2026)])
  expect(got.map((r) => [r.all.year, r.dear?.year ?? null])).toEqual([[2026, 2026], [2025, null]])
})

it('withEstimatedDays keeps the two prices in separate columns and never overrides a settled day', () => {
  const settled = [{ price_date: '2026-11-30', mean: 100, min: 1, max: 200 }]
  const est = [
    { price_date: '2026-11-30', mean_eur: 99, n: 96 },
    { price_date: '2026-12-01', mean_eur: 80, n: 96 },
  ]
  expect(withEstimatedDays(settled, est)).toEqual([
    { price_date: '2026-11-30', mean: 100, min: 1, max: 200, est: null },
    { price_date: '2026-12-01', mean: null, min: null, max: null, est: 80 },
  ])
})
