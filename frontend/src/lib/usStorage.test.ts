import { describe, expect, it } from 'vitest'
import { transatlanticStorageText } from './usStorage'

const text = (us: number, eu: number | null, day: string | null = '2026-12-11') =>
  transatlanticStorageText({ vs_avg5_pct: us, eu_vs_avg5_pp: eu, eu_gas_day: day })

describe('transatlanticStorageText', () => {
  it('EU short and US long: states both figures and the flow reading', () => {
    expect(text(5.93, -16.6)).toBe(
      'EU storage is 16.6pp below its 5yr average (2026-12-11) while US storage is 5.9% above its own, ' +
        'a gap that favours LNG flowing from the US to Europe.',
    )
  })

  it('both short: no flow reading', () => {
    expect(text(-4.2, -16.6)).toBe(
      'EU storage is 16.6pp below its 5yr average (2026-12-11) while US storage is 4.2% below its own.',
    )
  })

  it('EU long and US short: no flow reading', () => {
    expect(text(-4.2, 3.1)).toBe(
      'EU storage is 3.1pp above its 5yr average (2026-12-11) while US storage is 4.2% below its own.',
    )
  })

  it('a deviation that rounds to zero is in line, not above or below', () => {
    expect(text(0.04, -0.04)).toBe(
      'EU storage is in line with its 5yr average (2026-12-11) while US storage is in line with its own.',
    )
  })

  it('no EU figure: says nothing', () => {
    expect(text(5.93, null, null)).toBe('')
  })
})
