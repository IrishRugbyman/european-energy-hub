import { describe, expect, it } from 'vitest'
import { genDayByHour, MIX_FUELS, olderGenZones, stackPoint, unknownFuels, type Mix } from './genMix'

const full: Mix = { wind: 30000, solar: 0, hydro: 2000, nuclear: 0, biomass: 4000, gas: 9000, oil: 100, coal: 8000, geothermal: 20, other: 500 }
const hours = (start: string, n: number, mix: (i: number) => Mix) =>
  Array.from({ length: n }, (_, i) => ({ ts: new Date(Date.parse(start) + i * 3600e3).toISOString(), ...mix(i) }))

describe('stackPoint', () => {
  it('keeps a real zero', () => {
    expect(stackPoint(full).solar).toBe(0)
    expect(unknownFuels(full)).toEqual([])
  })
  it('leaves the whole stack out when one fuel is unknown', () => {
    const p = stackPoint({ ...full, wind: null })
    expect(MIX_FUELS.map((f) => p[f])).toEqual(MIX_FUELS.map(() => null))
  })
})

describe('genDayByHour', () => {
  // 26 Dec complete; 27 Dec without solar, and without wind from 19:00 CET (hour 43)
  const rows = hours('2026-12-25T23:00:00Z', 48, (i) => ({ ...full, solar: i < 24 ? 0 : null, wind: i < 43 ? 30000 : null }))

  it('shows the day of the fuel mix and names what a later day still misses', () => {
    const { points, unpublished } = genDayByHour(rows, '2026-12-26')
    expect(points).toHaveLength(24)
    expect(points.every((p) => p.wind === 30000)).toBe(true)
    expect(unpublished).toEqual(['wind', 'solar'])
  })
  it('breaks the stack inside the day instead of dropping to zero', () => {
    const { points } = genDayByHour(hours('2026-12-25T23:00:00Z', 24, (i) => ({ ...full, wind: i < 20 ? 30000 : null })), '2026-12-26')
    expect(points[19].gas).toBe(9000)
    expect(points[20].gas).toBeNull()
  })
  it('falls back to the last day there is, and is empty without data', () => {
    expect(genDayByHour(rows, null).points[0].t).toBe(Date.parse('2026-12-26T23:00:00Z'))
    expect(genDayByHour([], '2026-12-26')).toEqual({ points: [], unpublished: [] })
  })
})

describe('olderGenZones', () => {
  it('lists the zones behind the day most zones show', () => {
    const zones = [{ zone: 'FR', gen_date: '2026-12-27' }, { zone: 'DE-LU', gen_date: '2026-12-26' }, { zone: 'DK-1', gen_date: '2026-11-04' }, { zone: 'XX', gen_date: null }]
    expect(olderGenZones(zones, '2026-12-27')).toEqual([['DK-1', '2026-11-04'], ['DE-LU', '2026-12-26']])
    expect(olderGenZones(zones, null)).toEqual([])
  })
})
