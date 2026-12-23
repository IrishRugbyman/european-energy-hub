import { describe, expect, it } from 'vitest'
import { computeFuelCosts, euaSwitchThreshold } from './spreadCosts'

// The row /api/spreads served for 2026-12-22, whose css and cds the backend computed.
const row = { ttf: 70.175, eua: 90.1628, coal_eur_mwh: 21.096 }
const power = 182.6655

describe('computeFuelCosts', () => {
  it('gives the CSS and CDS of the backend', () => {
    const c = computeFuelCosts(row)
    expect(power - c.ccgtMC!).toBeCloseTo(6.0056, 2)
    expect(power - c.coalMC!).toBeCloseTo(37.5092, 2)
  })

  it('has no marginal cost when a price is missing', () => {
    expect(computeFuelCosts({ ...row, eua: null }).ccgtMC).toBeNull()
    expect(computeFuelCosts({ ...row, ttf: null }).ccgtMC).toBeNull()
  })
})

describe('euaSwitchThreshold', () => {
  it('is the EUA price at which both plants cost the same', () => {
    const eua = euaSwitchThreshold(row.ttf, row.coal_eur_mwh)!
    const c = computeFuelCosts({ ...row, eua })
    expect(c.ccgtMC!).toBeCloseTo(c.coalMC!, 8)
  })

  it('is null without a fuel price', () => {
    expect(euaSwitchThreshold(null, 20)).toBeNull()
  })
})
