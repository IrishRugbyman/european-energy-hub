import { describe, expect, it } from 'vitest'
import { frozenStampText } from './frozenStamp'

describe('frozenStampText', () => {
  it('signal panels read "as of <date>, fitted <build date>"', () => {
    expect(frozenStampText('signal', '2026-12-10', '2026-12-11T13:50:02Z')).toBe(
      'as of 2026-12-10, fitted 2026-12-11',
    )
  })

  it('research panels are labelled frozen with build date and data end', () => {
    expect(frozenStampText('research', '2026-12-10', '2026-12-11T13:50:02Z')).toBe(
      'frozen research, built 2026-12-11, data to 2026-12-10',
    )
  })

  it('falls back to the other date when one is missing', () => {
    expect(frozenStampText('signal', null, '2026-12-11T00:00:00Z')).toBe(
      'as of 2026-12-11, fitted 2026-12-11',
    )
    expect(frozenStampText('research', '2026-12-10', null)).toBe(
      'frozen research, built 2026-12-10, data to 2026-12-10',
    )
  })

  it('renders nothing when the API gave neither date (old snapshot)', () => {
    expect(frozenStampText('research', undefined, undefined)).toBeNull()
    expect(frozenStampText('signal', null, null)).toBeNull()
  })
})
