import { describe, expect, it } from 'vitest'
import type { TrackRecordLatest } from './api'
import { dayCurve, forecastRange } from './dayCurve'

const flat = (day: string, v: number) => ({ day, cells: Array.from({ length: 24 }, (_, h) => (h === 5 ? null : v + h)) })

describe('dayCurve', () => {
  const rows = [flat('2026-12-29', 100), flat('2026-12-28', 200), flat('2026-12-27', 300)]
  it('puts the day, the one before it and the usual shape on the same hours', () => {
    const c = dayCurve('2026-12-28', rows, [{ hour: 3, avg_eur: 9, p25_eur: 0, p75_eur: 0, neg_pct: 0 }])
    expect(c).toHaveLength(24)
    expect(c[3]).toEqual({ hour: 3, price: 203, before: 303, usual: 9, other: null, range: null })
    expect(c[5].price).toBeNull()
  })
  it('has no day before the first, and no line for a day the zone lacks', () => {
    expect(dayCurve('2026-12-27', rows, []).every((p) => p.before === null)).toBe(true)
    expect(dayCurve('2026-12-29', [], [], rows)[2]).toMatchObject({ price: null, other: 102 })
  })
})

describe('forecastRange', () => {
  const latest = {
    built_at: null,
    models: ['naive_d1', 'blend_wx_hb'].map((model, i) => ({
      model, model_version: '1', issued_at: '', delivery_day: '2026-12-29', status: 'issued',
      hours: [{ ts_utc: '2026-12-28T23:00:00Z', p10: i, p25: 0, p50: 0, p75: 0, p90: i + 10, actual: null }],
    })),
  } as TrackRecordLatest
  it('takes the headline model, on the delivery clock', () => {
    expect([...forecastRange(latest, '2026-12-29')]).toEqual([[0, [1, 11]]])
  })
  it('is empty for another day or without forecasts', () => {
    expect(forecastRange(latest, '2026-12-28').size).toBe(0)
    expect(forecastRange(undefined, '2026-12-29').size).toBe(0)
  })
})
