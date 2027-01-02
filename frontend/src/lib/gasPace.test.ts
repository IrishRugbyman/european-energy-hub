import { describe, expect, it } from 'vitest'
import { windowResult } from './gasPace'

const w = { target_pct: 90, window_start: '2026-10-01', window_end: '2026-12-01' }

describe('windowResult', () => {
  it('says the target was missed, with the fullest day', () => {
    expect(windowResult({ ...w, window_best_pct: 75.04, window_best_day: '2026-10-27' })).toBe(
      '2026: not met, 75.0% at most, on Tuesday 27 October',
    )
  })
  it('counts exactly 90% as met', () => {
    expect(windowResult({ ...w, window_best_pct: 90, window_best_day: '2026-10-08' })).toContain('2026: met')
  })
  it('says nothing without a reading', () => {
    expect(windowResult({ ...w, window_best_pct: null, window_best_day: null })).toBeNull()
  })
})
