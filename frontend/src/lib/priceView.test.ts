import { describe, expect, it } from 'vitest'
import { divergenceAt, formatAt, median, medianCurve, NEGATIVE_FILL, parseAt, priceDays, pricesAt, priceScale, scaleForDay } from './priceView'

const hoursFrom = (start: string, n: number) =>
  Array.from({ length: n }, (_, i) => new Date(Date.parse(start) + i * 3600e3).toISOString().slice(0, 19) + 'Z')

/** 2 h of 27 Dec, all of 28 and 29 Dec (CET). A costs its position, B a flat 100 with a hole. */
const map = (() => {
  const hours = hoursFrom('2026-12-27T21:00:00Z', 50)
  return { as_of: null, hours, zones: { A: hours.map((_, i) => i), B: hours.map((_, i) => (i === 40 ? null : 100)) } }
})()
const days = priceDays(map)

describe('priceDays', () => {
  it('leaves out a day that is cut off', () => {
    expect(days.map((d) => [d.day, d.idx.length, d.idx[0]])).toEqual([['2026-12-28', 24, 2], ['2026-12-29', 24, 26]])
  })
  it('has 23 hours in spring and 25 in autumn', () => {
    const n = (start: string, len: number) => priceDays({ as_of: null, hours: hoursFrom(start, len), zones: {} }).map((d) => d.idx.length)
    expect(n('2026-03-28T23:00:00Z', 23)).toEqual([23])
    expect(n('2026-10-24T22:00:00Z', 25)).toEqual([25])
  })
})

describe('parseAt and formatAt', () => {
  it('go back and forth for an hour and for an older day', () => {
    for (const at of ['2026-12-29T17Z', '2026-12-27T23Z', '2026-12-28']) {
      expect(formatAt(parseAt(at, days, map.hours)!, days, map.hours)).toBe(at)
    }
  })
  it('reads 17 UTC as the 18:00 hour of the CET day', () => {
    expect(parseAt('2026-12-29T17Z', days, map.hours)).toEqual({ day: days[1], step: 18 })
  })
  it('falls back to the latest average for an hour that is gone', () => {
    const m = parseAt('2020-01-01T00Z', days, map.hours)!
    expect(m).toEqual({ day: days[1], step: null })
    expect(formatAt(m, days, map.hours)).toBeUndefined()
    expect(parseAt(undefined, [], [])).toBeNull()
  })
})

describe('prices', () => {
  it('gives one hour, or the mean of the hours that were published', () => {
    expect(pricesAt(map, { day: days[1], step: 14 })).toEqual({ A: 40, B: null })
    expect(pricesAt(map, { day: days[1], step: null })).toEqual({ A: 37.5, B: 100 })
  })
  it('has no day average for a zone with only a few hours, but keeps those hours', () => {
    const begun = { ...map, zones: { C: map.hours.map((_, i) => (i === 26 ? 7 : null)) } }
    expect(pricesAt(begun, { day: days[1], step: null })).toEqual({ C: null })
    expect(pricesAt(begun, { day: days[1], step: 0 })).toEqual({ C: 7 })
  })
  it('takes the median of the zones that have a price', () => {
    expect(median([5, null, 1, 3])).toBe(3)
    expect(median([1, 2, 3, 10])).toBe(2.5)
    expect(median([null])).toBeNull()
    expect(medianCurve(map, days[1])[14]).toBe(40)
    expect(medianCurve(map, days[1])[0]).toBe(63)
  })
  it('recomputes border gaps, and has none where a price is missing', () => {
    const row = { from_zone: 'A', to_zone: 'B', price_date: 'x', from_price: 1, to_price: 1, diff_eur_mwh: 0 }
    expect(divergenceAt([row], { A: 40, B: 100 })[0].diff_eur_mwh).toBe(-60)
    expect(divergenceAt([row], { A: 40, B: null })[0].diff_eur_mwh).toBeNull()
  })
})

const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

describe('priceScale', () => {
  const uniform = Array.from({ length: 400 }, (_, i) => i)
  it('puts an equal share of the prices in each class, and brightens with price', () => {
    const s = priceScale(uniform)
    const counts = new Map<string, number>()
    for (const p of uniform) counts.set(s.color(p), (counts.get(s.color(p)) ?? 0) + 1)
    expect([...counts.values()].every((n) => n >= 45 && n <= 55)).toBe(true)
    const lum = [...counts.keys()].map(luminance)
    expect(lum.every((l, i) => i === 0 || l > lum[i - 1])).toBe(true)
  })
  it('has legend edges that match the colours', () => {
    const s = priceScale(uniform)
    const mid = s.items.find((x) => x.label === '100-150')!
    expect(s.color(100)).toBe(mid.color)
    expect(s.color(149.9)).toBe(mid.color)
    expect(s.color(150)).not.toBe(mid.color)
  })
  it('keeps negative and missing prices off the ramp', () => {
    const s = priceScale([-5, 10, 50, 90])
    expect(s.color(-0.1)).toBe(NEGATIVE_FILL)
    expect(s.items[0]).toEqual({ label: 'below 0', color: NEGATIVE_FILL })
    expect(s.color(null)).toBe(s.items[s.items.length - 1].color)
    expect(priceScale(uniform).items[0].label).toBe('< 50')
  })
  it('survives one price for everyone, and no price at all', () => {
    expect(priceScale([80, 80, 80]).color(80)).toMatch(/^#/)
    expect(priceScale([]).items.map((i) => i.label)).toEqual(['all prices', 'no data'])
  })
  it('is built from every hour of the day', () => {
    expect(scaleForDay(map, days[1]).color(100)).not.toBe(scaleForDay(map, days[1]).color(27))
  })
})
