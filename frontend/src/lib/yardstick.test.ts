import { describe, expect, it } from 'vitest'
import type { YardstickRow } from './api'
import { standing, verdict } from './yardstick'

const row = (o: Partial<YardstickRow>): YardstickRow => ({
  desk_model: 'blend_wx_hb', model: 'a', n_days: 15, first_day: '2026-12-14', last_day: '2027-01-02',
  desk_mae: 20.64, mae: 13.84, days_closer: 4, p_holm: null, ...o,
})

describe('verdict', () => {
  it('says nothing before the test has enough days', () => {
    expect(verdict(row({}), 20)).toBe('too early (15 of 20 days)')
  })
  it('names the side only when the difference is proven', () => {
    expect(verdict(row({ n_days: 30, p_holm: 0.05 }), 20)).toBe('no proven difference')
    expect(verdict(row({ n_days: 30, p_holm: 0.01 }), 20)).toBe('desk worse, proven')
    expect(verdict(row({ n_days: 30, p_holm: 0.01, mae: 25 }), 20)).toBe('desk better, proven')
  })
  it('tells a missing test from too few days', () => {
    expect(verdict(row({ n_days: 30 }), 20)).toBe('test unavailable')
  })
})

describe('standing', () => {
  it('counts the models beaten and quotes the strongest on its own days', () => {
    const s = standing([row({}), row({ model: 'b', mae: 20.64, n_days: 16 }), row({ model: 'c', mae: 30, n_days: 12, first_day: '2026-12-17' })])
    expect(s).toContain('Since 2026-12-14, 16 days to compare')
    expect(s).toContain('lower average error than 1 of 3')
    expect(s).toContain("a, is at 13.8 €/MWh against the desk's 20.6, on the 15 days both forecast")
  })
  it('is empty without a shared day', () => expect(standing([])).toBe(''))
})
