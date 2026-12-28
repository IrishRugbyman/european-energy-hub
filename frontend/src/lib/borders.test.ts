import { describe, expect, it } from 'vitest'
import { widestBorder } from './borders'
import type { DivergenceLatestRow } from './api'

const row = (from_zone: string, to_zone: string, diff: number | null): DivergenceLatestRow => ({
  from_zone, to_zone, price_date: '2026-12-29', from_price: null, to_price: null, diff_eur_mwh: diff,
})

describe('widestBorder', () => {
  it('compares borders between countries, whichever side is dearer', () => {
    const b = widestBorder([row('NO-4', 'NO-3', -83.1), row('FR', 'IT-NORD', -123.1), row('NO-1', 'SE-3', 111.1)])
    expect(b).toEqual({ cheap: 'FR', dear: 'IT-NORD', spread: 123.1, from: 'FR', to: 'IT-NORD' })
  })
  it('names the from zone as the dear one when the difference is positive', () => {
    expect(widestBorder([row('NO-1', 'SE-3', 111.1)])).toMatchObject({ cheap: 'SE-3', dear: 'NO-1' })
  })
  it('is null when prices are missing or have converged', () => {
    expect(widestBorder([])).toBeNull()
    expect(widestBorder([row('AT', 'CH', null), row('DE-LU', 'NL', 1.9)])).toBeNull()
  })
})
