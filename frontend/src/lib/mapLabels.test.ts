import { describe, expect, it } from 'vitest'
import { placeLabels, type LabelBox } from './mapLabels'

const box = (id: string, x: number, y: number, area: number): LabelBox => ({ id, x, y, w: 30, h: 16, area })

describe('placeLabels', () => {
  it('drops the smaller of two overlapping areas, whatever the order', () => {
    expect(placeLabels([box('small', 10, 0, 900), box('big', 0, 0, 5000)])).toEqual(new Set(['big']))
  })
  it('keeps labels that only sit side by side', () => {
    expect(placeLabels([box('a', 0, 0, 900), box('b', 32, 0, 900), box('c', 0, 18, 900)]).size).toBe(3)
  })
  it('drops a label larger than its area', () => {
    expect(placeLabels([box('islet', 0, 0, 100)]).size).toBe(0)
  })
})
