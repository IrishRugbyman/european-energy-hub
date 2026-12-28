import { describe, expect, it } from 'vitest'
import type { GenMapItem, PowerLatestRow } from './api'
import { zoneLabel } from './powerMetrics'

const power = { zone: 'FR', day_range_eur: 74.9, neg_hours: 0, pct_rank_2yr: 6.4 } as PowerLatestRow
const gen = { zone: 'FR', renewable_pct: 74.2, wind_cf: 0.449, solar_cf: 0 } as GenMapItem

describe('zoneLabel', () => {
  it('rounds and adds the unit where the number needs one', () => {
    expect(zoneLabel('price', 46.06, power, gen, null)).toBe('46')
    expect(zoneLabel('renewable', 46, power, gen, null)).toBe('74%')
    expect(zoneLabel('wind_cf', 46, power, gen, null)).toBe('45%')
    expect(zoneLabel('hydro_fill', 46, power, gen, 5.2)).toBe('+5%')
    expect(zoneLabel('hydro_fill', 46, power, gen, -17.8)).toBe('-18%')
  })
  it('writes zero, but never minus zero', () => {
    expect(zoneLabel('solar_cf', null, power, gen, null)).toBe('0%')
    expect(zoneLabel('price', -0.3, power, gen, null)).toBe('0')
  })
  it('writes nothing for a missing value, no negative hour, or a fuel', () => {
    expect(zoneLabel('price', null, power, gen, null)).toBeNull()
    expect(zoneLabel('neg_hours', 46, power, gen, null)).toBeNull()
    expect(zoneLabel('dominant_fuel', 46, power, gen, null)).toBeNull()
    expect(zoneLabel('renewable', 46, undefined, undefined, null)).toBeNull()
  })
})
