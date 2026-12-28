import { describe, expect, it } from 'vitest'
import type { MetaResponse, SourceFreshness } from './api'
import { dataDatesText, freshnessNotice, mostCommonDay, shortDay } from './freshness'

const NOW = new Date('2026-12-17T19:00:00Z')

const source = (over: Partial<SourceFreshness>): SourceFreshness => ({
  dataset: 'prices',
  source: 'ttf',
  label: 'TTF',
  latest: '2026-12-16',
  age_days: 1,
  max_lag_days: 5,
  stale: false,
  behind: [],
  ...over,
})

const meta = (freshness: SourceFreshness[], over: Partial<MetaResponse> = {}): MetaResponse => ({
  gas_countries: [],
  gas_refreshed_at: '2026-12-17T14:33:49Z',
  power_zones: [],
  power_refreshed_at: '2026-12-17T14:33:49Z',
  spreads_refreshed_at: null,
  imbalance_refreshed_at: null,
  freshness,
  freshness_error: null,
  ...over,
})

const oldCurve = source({
  source: 'ttf_curve',
  label: 'TTF forward curve',
  latest: '2026-12-11',
  age_days: 6,
  stale: true,
})

const generation = source({
  dataset: 'generation',
  label: 'Generation',
  behind: [
    { name: 'MK', latest: '2026-12-08', age_days: 9 },
    { name: 'DK-2', latest: '2026-11-04', age_days: 43 },
    { name: 'DK-1', latest: '2026-11-04', age_days: 43 },
  ],
})

describe('freshnessNotice', () => {
  it('old data under a refresh that ran today: warns with the date of the data', () => {
    expect(freshnessNotice(meta([source({}), oldCurve]), 'prices', NOW)).toEqual({
      warning: 'TTF forward curve: latest is 11 Dec (6 days old).',
      note: null,
    })
  })

  it('everything recent: says nothing', () => {
    expect(freshnessNotice(meta([source({})]), 'prices', NOW)).toEqual({ warning: null, note: null })
  })

  it('another page has old data: this page says nothing', () => {
    expect(freshnessNotice(meta([oldCurve]), 'gas', NOW).warning).toBeNull()
  })

  it('leaves out the note, never the warning, of a source the view does not show', () => {
    const none = () => false
    expect(freshnessNotice(meta([generation]), 'generation', NOW).note).not.toBeNull()
    expect(freshnessNotice(meta([generation]), 'generation', NOW, none).note).toBeNull()
    expect(freshnessNotice(meta([oldCurve]), 'prices', NOW, none).warning).not.toBeNull()
  })

  it('zones that stop earlier: a note grouped by day, oldest first, not a warning', () => {
    expect(freshnessNotice(meta([generation]), 'generation', NOW)).toEqual({
      warning: null,
      note: 'Earlier data for some zones. Generation: DK-1, DK-2 to 4 Nov; MK to 8 Dec.',
    })
  })

  it('source with no data at all: warns without inventing a date', () => {
    const empty = source({ latest: null, age_days: null, stale: true })
    expect(freshnessNotice(meta([empty]), 'prices', NOW).warning).toBe('TTF: no data.')
  })

  it('refresh job stopped: warns even while every source is within its limit', () => {
    const stopped = meta([source({})], { power_refreshed_at: '2026-12-14T19:00:00Z' })
    expect(freshnessNotice(stopped, 'prices', NOW).warning).toBe(
      'The site has not been refreshed for 3 days.',
    )
  })

  it('age not measured: says so instead of staying silent', () => {
    const unknown = meta([], { freshness_error: 'RuntimeError' })
    expect(freshnessNotice(unknown, 'prices', NOW).warning).toBe(
      'The age of this data could not be checked.',
    )
  })

  it('meta not loaded yet: says nothing', () => {
    expect(freshnessNotice(undefined, 'prices', NOW)).toEqual({ warning: null, note: null })
  })
})

describe('dates', () => {
  it('names the year only when it is not the current one', () => {
    expect(shortDay('2026-12-11', NOW)).toBe('11 Dec')
    expect(shortDay('2025-12-31', NOW)).toBe('31 Dec 2025')
  })

  it('lists the last real value of each source', () => {
    const coal = source({ source: 'coal', label: 'Coal (monthly)', latest: '2026-10-01' })
    expect(dataDatesText(meta([source({}), coal]), 'prices', NOW)).toBe(
      'TTF 16 Dec · Coal (monthly) 1 Oct',
    )
    expect(dataDatesText(meta([]), 'prices', NOW)).toBeNull()
  })
})

describe('mostCommonDay', () => {
  it('ignores the one zone that is ahead and the ones that stopped', () => {
    const days = ['2026-11-04', '2026-12-16', '2026-12-16', '2026-12-17', null]
    expect(mostCommonDay(days)).toBe('2026-12-16')
  })
  it('takes the later day on a tie, and nothing from nothing', () => {
    expect(mostCommonDay(['2026-12-16', '2026-12-17'])).toBe('2026-12-17')
    expect(mostCommonDay(['2026-12-17', '2026-12-16'])).toBe('2026-12-17')
    expect(mostCommonDay([undefined, null])).toBeNull()
  })
})
