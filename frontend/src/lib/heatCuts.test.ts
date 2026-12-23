import { describe, expect, it } from 'vitest'
import type { NuclearHeatCut } from '@/lib/api'
import { alertInSeason, panelInSeason, cutBadge, cutHeadline, cutNow, cutRows, parisTime, pastAlertText, unitLabel } from './heatCuts'

const NOW = new Date('2027-07-14T14:00:00Z')
const cut = (o: Partial<NuclearHeatCut>): NuclearHeatCut => ({
  notice_id: 'a',
  plant_code: 'GOLFECH',
  unit_name: 'GOLFECH 2',
  start_ts: '2027-07-13T20:00:00Z',
  end_ts: '2027-07-16T04:00:00Z',
  available_mw: 0,
  nominal_mw: 1310,
  ...o,
})
const bugey = cut({ notice_id: 'b', plant_code: 'BUGEY', unit_name: 'BUGEY 3', available_mw: 180, nominal_mw: 910 })
const later = cut({ notice_id: 'c', plant_code: 'SAINT_ALBAN', unit_name: 'ST ALBAN 2', start_ts: '2027-07-15T13:00:00Z', nominal_mw: 1335 })

describe('panelInSeason', () => {
  const july = new Date('2027-07-10T12:00:00Z')
  it('uses the readings, and the date when no plant has one', () => {
    expect(panelInSeason(['2027-10-01', null], july)).toBe(false)
    expect(panelInSeason([null, null], july)).toBe(true)
    expect(panelInSeason([null], new Date('2027-12-10T12:00:00Z'))).toBe(false)
  })
})

describe('cutNow', () => {
  it('adds the units in force, largest plant first, and leaves out what has not started or is over', () => {
    const over = cut({ unit_name: 'NOGENT 1', plant_code: 'NOGENT', end_ts: '2027-07-14T14:00:00Z' })
    expect(cutNow([bugey, cut({}), later, over], NOW)).toEqual({ mw: 2040, units: 2, plants: ['Golfech', 'Bugey'] })
  })
  it('counts a unit under two notices once, at its lowest power', () => {
    expect(cutNow([bugey, { ...bugey, notice_id: 'z', available_mw: 500 }], NOW).mw).toBe(730)
  })
  it('counts a unit without a nominal power but adds no megawatts', () => {
    expect(cutNow([cut({ nominal_mw: null })], NOW)).toMatchObject({ mw: 0, units: 1 })
  })
})

describe('cutRows', () => {
  it('joins the periods of a notice and puts what is in force first', () => {
    const second = cut({ start_ts: '2027-07-17T00:00:00Z', end_ts: '2027-07-18T00:00:00Z', available_mw: 300 })
    const rows = cutRows([later, second, cut({ available_mw: 400 })], NOW)
    expect(rows.map((r) => [r.unit, r.inForce])).toEqual([['Golfech 2', true], ['Saint-Alban 2', false]])
    expect(rows[0]).toMatchObject({ start: '2027-07-13T20:00:00Z', end: '2027-07-18T00:00:00Z', available_mw: 300 })
  })
})

describe('cutHeadline', () => {
  const read = '2027-07-14T08:20:00Z'
  it('never says "no cut" when the notices were not read', () => {
    expect(cutHeadline([], null, NOW)).toContain('could not be read')
  })
  it('covers none, announced only, and in force', () => {
    expect(cutHeadline([], read, NOW)).toBe('No cut in force or announced for the next seven days.')
    expect(cutHeadline([later], read, NOW)).toBe('No cut in force. 1 announced.')
    expect(cutHeadline([cut({})], read, NOW)).toBe('1.3 GW held back now on 1 unit: Golfech.')
    expect(cutHeadline([cut({}), bugey, later], read, NOW)).toBe(
      '2.0 GW held back now on 2 units: Golfech, Bugey. 1 more announced.',
    )
  })
})

describe('cutBadge', () => {
  it('is hidden without a cut, and tells in force from announced', () => {
    expect(cutBadge([], NOW)).toBeNull()
    expect(cutBadge([bugey], NOW)).toEqual({ value: '0.7 GW cut', detail: 'Bugey', inForce: true })
    expect(cutBadge([later], NOW)).toEqual({ value: 'Cut announced', detail: 'Saint-Alban 2 from 15 Jul 15:00', inForce: false })
  })
})

describe('labels', () => {
  it('names units and French time, summer and winter', () => {
    expect(unitLabel({ plant_code: 'SAINT_LAURENT', unit_name: 'ST LAURENT 1' })).toBe('Saint-Laurent 1')
    expect(parisTime('2027-07-14T22:30:00Z')).toBe('15 Jul 00:30')
    expect(parisTime('2027-01-14T22:30:00Z')).toBe('14 Jan 23:30')
  })
  it('knows the season', () => {
    expect(['2027-04-30', '2027-05-01', '2027-09-30', '2027-10-01', null].map(alertInSeason)).toEqual([false, true, true, false, false])
  })
  it('words the past record, with no division by zero', () => {
    expect(pastAlertText({ n_cut: 90, n_alert: 281, n_hit: 73 })).toBe('Past summers: 73 of 90 days with a cut had an alert, 26% of alerts right')
    expect(pastAlertText({ n_cut: 1, n_alert: 0, n_hit: 0 })).toBe('Past summers: 0 of 1 days with a cut had an alert, no alert')
    expect(pastAlertText({ n_cut: 0, n_alert: 5, n_hit: 0 })).toBe('Past summers: no cut, 0% of alerts right')
    expect(pastAlertText({ n_cut: null, n_alert: null, n_hit: null })).toBeNull()
  })
})
