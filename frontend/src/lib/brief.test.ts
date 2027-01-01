import { describe, expect, it } from 'vitest'
import type { BriefReading } from '@/lib/api'
import { hitCount, longDay, movePage, openCall, unusualText, writtenBy } from './brief'

const reading = (o: Partial<BriefReading>): BriefReading => ({
  zone: 'FR',
  direction: 'down',
  strength: 'STRONG',
  target_date: '2027-01-04',
  n_scored: 10,
  hit_rate: 0.3,
  naive_hit_rate: 0.5,
  ...o,
})

describe('longDay', () => {
  it('names the day the ISO date says, whatever the browser time zone', () => {
    expect(longDay('2027-01-01')).toBe('Friday 1 January')
    expect(longDay('2028-02-29')).toBe('Tuesday 29 February')
  })
})

describe('unusualText', () => {
  it('counts the past moves it stands out from and says when there are too few', () => {
    expect(unusualText({ beats: 45, n: 52 })).toBe('more unusual than 45 of 52')
    expect(unusualText({ beats: 0, n: 52 })).toBe('more unusual than 0 of 52')
    expect(unusualText({ beats: null, n: null })).toBe('too little history')
  })
})

describe('openCall', () => {
  it('tells an open call, a reading that makes none, and no open call apart', () => {
    expect(openCall(reading({}))).toBe('price falls for Monday 4 January')
    expect(openCall(reading({ direction: 'none' }))).toBe('no call for Monday 4 January')
    expect(openCall(reading({ direction: null, target_date: null }))).toBe('no open call')
  })
})

describe('hitCount', () => {
  it('turns a rate back into the count it came from', () => {
    expect(hitCount(0.3, 10)).toBe('3 of 10')
    expect(hitCount(0.333, 9)).toBe('3 of 9')
    expect(hitCount(0, 5)).toBe('0 of 5')
    expect(hitCount(null, 0)).toBe('-')
  })
})

describe('writtenBy', () => {
  it('names the model only when a model wrote the text', () => {
    expect(writtenBy({ source: 'model', model: 'claude-haiku-5-5' })).toContain('claude-haiku-5-5')
    expect(writtenBy({ source: 'template', model: null })).toContain('without a language model')
  })
})

describe('movePage', () => {
  it('keeps a page of the site and replaces one it does not know', () => {
    expect(movePage('/gas')).toBe('/gas')
    expect(movePage('/nowhere')).toBe('/power')
  })
})
