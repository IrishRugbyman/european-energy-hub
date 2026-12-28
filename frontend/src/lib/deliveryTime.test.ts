import { describe, expect, it } from 'vitest'
import { buildPriceHeatmap, clockLabel, dayLabel, deliveryTime, hourTicks, lastDeliveryDays, parseUtc } from './deliveryTime'

/** Hourly points from a UTC start; the price is the index, so a shifted hour shows. */
const series = (startUtc: string, n: number) =>
  Array.from({ length: n }, (_, i) => ({
    ts: new Date(Date.parse(startUtc) + i * 3600e3).toISOString().slice(0, 19).replace('T', ' '),
    price_eur_mwh: i as number | null,
  }))

describe('parseUtc', () => {
  it('reads every spelling the API uses as the same UTC instant', () => {
    const want = Date.UTC(2026, 11, 28, 20, 45)
    for (const s of ['2026-12-28 20:45:00', '2026-12-28 20:45:00+00', '2026-12-28T20:45:00Z', '2026-12-28T20:45:00+00:00', '2026-12-28T21:45:00+0100']) {
      expect(parseUtc(s), s).toBe(want)
    }
  })
  it('is NaN on something that is not a timestamp', () => {
    expect(parseUtc('nope')).toBeNaN()
  })
})

describe('deliveryTime', () => {
  it('puts 23:00 UTC in winter on the next delivery day', () => {
    expect(deliveryTime(Date.UTC(2026, 11, 28, 23))).toEqual({ day: '2026-12-29', hour: 0, minute: 0 })
  })
  it('puts 22:00 UTC in summer on the next delivery day', () => {
    expect(deliveryTime(Date.UTC(2026, 6, 1, 22))).toEqual({ day: '2026-07-02', hour: 0, minute: 0 })
  })
  it('labels the clock and the day', () => {
    expect(clockLabel(Date.UTC(2026, 11, 29, 17, 15))).toBe('18:15')
    expect(dayLabel('2026-12-29')).toBe('Tue 29 Dec')
  })
})

describe('buildPriceHeatmap', () => {
  it('starts a winter day at 23:00 UTC of the day before, with no empty hour', () => {
    const [row] = buildPriceHeatmap(series('2026-12-28T23:00:00Z', 24))
    expect(row.day).toBe('2026-12-29')
    expect(row.cells).toEqual(Array.from({ length: 24 }, (_, i) => i))
  })
  it('leaves the skipped hour of the spring change empty', () => {
    // 2026-03-29: 23 hours, 02:00 does not exist
    const [row] = buildPriceHeatmap(series('2026-03-28T23:00:00Z', 23))
    expect(row.cells[1]).toBe(1)
    expect(row.cells[2]).toBeNull()
    expect(row.cells[3]).toBe(2)
    expect(row.cells[23]).toBe(22)
  })
  it('averages the repeated hour of the autumn change', () => {
    // 2026-10-25: 25 hours, 02:00 happens twice (index 2 and 3)
    const [row] = buildPriceHeatmap(series('2026-10-24T22:00:00Z', 25))
    expect(row.cells[2]).toBe(2.5)
    expect(row.cells[3]).toBe(4)
    expect(row.cells[23]).toBe(24)
  })
  it('averages quarter hours, skips nulls and keeps the newest days first', () => {
    const q = [10, 20, 30, 40].map((v, i) => ({ ts: `2026-12-29 11:${String(i * 15).padStart(2, '0')}:00`, price_eur_mwh: v }))
    const rows = buildPriceHeatmap([...series('2026-12-26T23:00:00Z', 48), ...q, { ts: '2026-12-29 13:00:00', price_eur_mwh: null }], 2)
    expect(rows.map((r) => r.day)).toEqual(['2026-12-29', '2026-12-28'])
    expect(rows[0].cells[12]).toBe(25)
    expect(rows[0].cells[14]).toBeNull()
  })
  it('is empty without data', () => {
    expect(buildPriceHeatmap([])).toEqual([])
  })
})

describe('lastDeliveryDays', () => {
  it('counts whole delivery days back from the data, not from now', () => {
    const pts = lastDeliveryDays(series('2020-01-01T23:00:00Z', 72), 2)
    expect(pts).toHaveLength(48)
    expect(new Set(pts.map((p) => p.day))).toEqual(new Set(['2020-01-03', '2020-01-04']))
  })
  it('puts ticks on full hours of the delivery clock', () => {
    const ticks = hourTicks(lastDeliveryDays(series('2026-12-28T23:00:00Z', 24), 1), 6)
    expect(ticks.map(clockLabel)).toEqual(['00:00', '06:00', '12:00', '18:00'])
  })
})
