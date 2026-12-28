import { describe, expect, it } from 'vitest'
import type { ReserveEnergyDay, ReserveRecordPoint, ReserveRecordScore } from './api'
import { blockLabel, energyRows, energyStatus, energyTotal, reserveGapText, reserveGaps, reserveStatus } from './reserveRecord'

const score = (o: Partial<ReserveRecordScore>): ReserveRecordScore => ({
  source: 'live', strategy: 'stack', first_day: '2026-12-25', last_day: '2026-12-25', n_days: 1, eur_day: 300,
  fcr_day: 200, afrr_day: 60, pairs_day: 40, gap_day: 200.4, gap_lo: null, gap_hi: null, ...o,
})

describe('reserveStatus', () => {
  it('counts compared and missed days', () => {
    const base = { first_day: '2026-12-25', n_compared: 3, n_missed: 0, verdict_days: 250 }
    expect(reserveStatus(base)).toBe('3 of 250 days settled since 2026-12-25 · none missed')
    expect(reserveStatus({ ...base, n_missed: 2 })).toContain('2 without offers')
    expect(reserveStatus({ ...base, first_day: null })).toMatch(/^No offer logged yet/)
  })
})

describe('reserveGaps', () => {
  const p = (source: 'live' | 'backtest', stack: number, fcr_all: number, day_ahead: number): ReserveRecordPoint => ({ source, day: 'd', forecast_stack: stack + 10, stack, fcr_all, day_ahead })
  it('adds up against day-ahead and never mixes live and backtest', () => {
    const curve = [p('backtest', 900, 900, 0), p('live', 300, 250, 100), p('live', 50, 80, 100)]
    expect(reserveGaps(curve, 'live')).toEqual([{ day: 'd', forecast_stack: 210, stack: 200, fcr_all: 150 }, { day: 'd', forecast_stack: 170, stack: 150, fcr_all: 130 }])
  })
})

describe('labels', () => {
  it('shows an interval only when there is one', () => {
    expect([reserveGapText(score({}), false), reserveGapText(score({ gap_lo: 108.6, gap_hi: 163.8 }), false)]).toEqual(['+€200', '+€200 [109, 164]'])
    expect([reserveGapText(score({}), true), reserveGapText(undefined, false)]).toEqual(['reference', '-'])
  })
  it('names a kept block', () => {
    expect(['-', 'FCR', 'aFRR'].map(blockLabel)).toEqual(['day-ahead', 'FCR', 'aFRR'])
  })
})

describe('aFRR energy', () => {
  const day = (source: 'live' | 'backtest', d: string, eur: number | null, margin: number | null = 40): ReserveEnergyDay => ({
    source, day: d, status: eur === null ? 'pending' : 'settled', margin, eur, income: eur === null ? null : eur + 10, refill: 0, costs: -10, sold: 1,
  })
  const test = [day('backtest', '2025-12-31', 100), day('backtest', '2026-06-01', 10), day('backtest', '2026-09-02', 20), day('backtest', '2026-12-01', 30)]

  it('averages by year and over the last 90 calendar days, without an empty live row', () => {
    expect(energyRows(test).map((r) => [r.label, r.days, r.eur])).toEqual([
      ['Backtest 2025', 1, 100],
      ['Backtest 2026', 3, 20],
      ['Backtest, last 90 days', 1, 30],
    ])
    expect(energyRows([])).toEqual([])
  })

  it('keeps live and backtest apart and leaves out days that wait', () => {
    const all = [...test, day('live', '2026-12-25', -5), day('live', '2026-12-26', null)]
    expect(energyRows(all)[0]).toMatchObject({ label: 'Live', days: 1, eur: -5, income: 5 })
    expect(energyTotal(all, 'live')).toEqual([{ day: '2026-12-25', total: -5 }])
    expect(energyTotal(all, 'backtest').at(-1)).toEqual({ day: '2026-12-01', total: 160 })
  })

  it('says what the battery asks for', () => {
    expect(energyStatus(test, 180)).toContain('No live day yet')
    expect(energyStatus([day('live', '2026-12-25', -5), day('live', '2026-12-26', null)], 180)).toBe('1 of 180 days settled · for 2026-12-26 it asks 40 €/MWh above its costs')
    expect(energyStatus([day('live', '2026-12-26', null, null)], 180)).toContain('asks never to be called')
  })
})
