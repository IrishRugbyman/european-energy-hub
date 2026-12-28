import { describe, expect, it } from 'vitest'
import { powerSearch } from './powerSearch'

describe('powerSearch', () => {
  it('keeps a full, valid view', () => {
    expect(powerSearch({ zone: 'DE-LU', vs: 'FR', at: '2026-12-29T17Z' })).toEqual({
      zone: 'DE-LU', vs: 'FR', at: '2026-12-29T17Z', metric: undefined, date: undefined,
    })
  })
  it('names every key it rejects as undefined, so the router drops the raw value', () => {
    const s = powerSearch({ zone: 'XX', vs: 3, metric: 'nope', at: 'now', date: '29/12' })
    expect(Object.keys(s).sort()).toEqual(['at', 'date', 'metric', 'vs', 'zone'])
    expect(Object.values(s).every((v) => v === undefined)).toBe(true)
  })
  it('drops a comparison with itself or without a zone, and the default metric', () => {
    expect(powerSearch({ zone: 'FR', vs: 'FR' }).vs).toBeUndefined()
    expect(powerSearch({ vs: 'FR' }).vs).toBeUndefined()
    expect(powerSearch({ metric: 'price' }).metric).toBeUndefined()
  })
  it('drops the hour under a generation metric, which has no hours', () => {
    expect(powerSearch({ metric: 'renewable', at: '2026-12-29T17Z' })).toMatchObject({ metric: 'renewable', at: undefined })
  })
})
