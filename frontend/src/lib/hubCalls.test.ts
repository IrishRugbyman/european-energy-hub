import { describe, expect, it } from 'vitest'
import type {
  HeatCallBacktestRow,
  HeatCallSummary,
  HubCallBacktestRow,
  HubCallRow,
  HubCallSummaryRow,
  ImbalanceCallBacktestRow,
} from '@/lib/api'
import {
  backtestAtLiveLag,
  callText,
  heatOutcomeText,
  heatReferenceText,
  heatScoreReady,
  hitText,
  imbalanceOutcomeText,
  imbalanceReferenceText,
  outcomeText,
  plantName,
  referenceText,
  shareText,
  zoneList,
} from '@/lib/hubCalls'

const summary = (over: Partial<HubCallSummaryRow>): HubCallSummaryRow => ({
  zone: 'DE-LU',
  strength: 'all',
  n_calls: 0,
  n_scored: 0,
  n_pending: 0,
  n_expired: 0,
  hit_rate: null,
  hit_lo: null,
  hit_hi: null,
  expected_hit: null,
  naive_hit: null,
  mean_edge: null,
  median_edge: null,
  mean_lag: null,
  ...over,
})

const bt = (zone: string, lag: number): HubCallBacktestRow => ({
  zone,
  min_lag: Math.floor(lag),
  mean_lag: lag,
  n_calls: 100,
  hit_rate: 0.55,
  expected_hit: 0.5,
  naive_hit: 0.6,
  mean_edge: 1,
  median_edge: 1,
  first_day: '2025-02-04',
  last_day: '2026-12-01',
})

const call = (over: Partial<HubCallRow>): HubCallRow => ({
  zone: 'DE-LU',
  issued_at: '2026-12-18T13:45:00Z',
  ref_date: '2026-12-18',
  target_date: '2026-12-20',
  lag_days: 2,
  reading: 'MILD RICH',
  direction: 'down',
  zscore: 0.8,
  ref_price: 100,
  status: 'observed',
  target_price: 90,
  change: -10,
  hit: true,
  counted: true,
  ...over,
})

describe('hitText', () => {
  it('shows a count, not a rate, below the minimum', () => {
    expect(hitText(summary({ n_scored: 8, hit_rate: 0.625 }), 30)).toBe('5 of 8')
  })
  it('shows the rate with its interval from the minimum', () => {
    expect(hitText(summary({ n_scored: 40, hit_rate: 0.6, hit_lo: 0.45, hit_hi: 0.74 }), 30)).toBe('60% (45%-74%)')
  })
  it('is a dash with nothing scored', () => {
    expect(hitText(summary({}), 30)).toBe('-')
  })
})

describe('outcomeText and callText', () => {
  it('names pending, hit, miss, no call and expired apart', () => {
    expect(outcomeText(call({ status: 'pending', hit: null }))).toBe('waiting for the auction')
    expect(outcomeText(call({}))).toBe('hit')
    expect(outcomeText(call({ hit: false }))).toBe('miss')
    expect(outcomeText(call({ direction: 'none', hit: null }))).toBe('no call')
    expect(outcomeText(call({ status: 'no_observation', hit: null }))).toBe('never observed')
    expect(outcomeText(call({ counted: false }))).toBe('weekend, not counted')
    expect(callText('down')).toBe('price falls')
    expect(callText('up')).toBe('price rises')
    expect(callText('none')).toBe('no call')
  })
})

describe('backtestAtLiveLag', () => {
  const rows = [bt('DE-LU', 1), bt('DE-LU', 2), bt('DE-LU', 3), bt('DE-LU', 4), bt('NL', 3)]
  it('picks the replay lag nearest the live mean lag, for that zone only', () => {
    const s = [summary({ n_calls: 5, mean_lag: 2.6 })]
    expect(backtestAtLiveLag('DE-LU', s, rows)?.mean_lag).toBe(3)
    expect(backtestAtLiveLag('DE-LU', [summary({ mean_lag: 1.2 })], rows)?.mean_lag).toBe(1)
  })
  it('falls back to the usual lag before a live call, and is null without a replay', () => {
    expect(backtestAtLiveLag('DE-LU', [], rows)?.mean_lag).toBe(4)
    expect(backtestAtLiveLag('FR', [summary({ zone: 'FR', mean_lag: 2 })], rows)).toBeNull()
  })
})

describe('referenceText', () => {
  it('counts the zones where the no-model rule was right more often', () => {
    const rows = [bt('DE-LU', 3), { ...bt('IT-NORD', 3), naive_hit: 0.5 }]
    expect(referenceText([], rows)).toContain('in 1 of 2 zones')
    expect(referenceText([], [rows[1]])).toContain('beat that rule in every zone')
    expect(referenceText([], [])).toBe('')
  })
})

describe('zoneList', () => {
  it('drops the pooled row and repeats nothing', () => {
    const s = [summary({ zone: 'ALL' }), summary({ zone: 'DE-LU' }), summary({ zone: 'DE-LU', strength: 'MILD' }), summary({ zone: 'FR' })]
    expect(zoneList(s)).toEqual(['DE-LU', 'FR'])
  })
})

describe('imbalance calls', () => {
  const row = (o: Partial<ImbalanceCallBacktestRow>): ImbalanceCallBacktestRow => ({
    period: 'all', n_calls: 1602, hit_rate: 0.596, weekday_hit: 0.627, diff_lo: -0.068, diff_hi: 0.006,
    brier: 0.237, brier_weekday: 0.232, first_day: '2022-07-07', last_day: '2026-11-30', ...o,
  })

  it('names the gap only when the interval excludes zero', () => {
    expect(imbalanceReferenceText([row({})])).toBe(
      'In the backtest the weekday was right 63% of the time and the model 60%: the model shows no gain over it.',
    )
    expect(imbalanceReferenceText([row({ diff_lo: -0.1, diff_hi: -0.01 })])).toContain('does worse')
    expect(imbalanceReferenceText([row({ diff_lo: 0.01, diff_hi: 0.1 })])).toContain('adds to it')
  })

  it('reads the whole backtest, never a single year, and is silent without one', () => {
    expect(imbalanceReferenceText([row({ period: '2022' })])).toBe('')
    expect(imbalanceReferenceText([])).toBe('')
  })

  it('words every state of a call', () => {
    expect(imbalanceOutcomeText({ status: 'pending', hit: null })).toBe('waiting for the price')
    expect(imbalanceOutcomeText({ status: 'no_observation', hit: null })).toBe('never published')
    expect(imbalanceOutcomeText({ status: 'observed', hit: true })).toBe('hit')
    expect(imbalanceOutcomeText({ status: 'observed', hit: false })).toBe('miss')
  })
})

describe('heat calls', () => {
  const scores = {
    n_scored: 100, n_cut: 10, n_alert: 20, n_ref: 9, n_hit: 5, n_ref_hit: 6,
    precision: 0.25, recall: 0.5, csi: 0.2, ref_precision: 0.667, ref_recall: 0.6, ref_csi: 0.46,
  }
  const row = (o: Partial<HeatCallBacktestRow>): HeatCallBacktestRow => ({
    ...scores, scope: 'all', key: 'all', diff_lo: -0.4, diff_hi: -0.1, first_day: '2021-05-01', last_day: '2026-09-30', ...o,
  })

  it('compares the alert with the rule without weather, by the interval', () => {
    expect(heatReferenceText([row({})])).toBe(
      'In the backtest 25% of alerts were followed by a cut, and 50% of cuts had an alert. ' +
        'For the rule without weather it was 67% and 60%: that rule does better overall.',
    )
    expect(heatReferenceText([row({ diff_hi: 0.1 })])).toContain('too close to separate')
    expect(heatReferenceText([row({ diff_lo: 0.1, diff_hi: 0.2 })])).toContain('the alert does better')
  })

  it('reads all summers, never one summer or plant, and is silent without them', () => {
    expect(heatReferenceText([row({ scope: 'year', key: '2022' }), row({ scope: 'plant', key: 'BUGEY' })])).toBe('')
    expect(heatReferenceText([row({ precision: null })])).toBe('')
  })

  it('words every outcome, a quiet day included', () => {
    const t = (alert: boolean, cut: boolean | null, status: 'pending' | 'observed' | 'no_observation' = 'observed') =>
      heatOutcomeText({ alert, cut, status })
    expect(t(true, null, 'pending')).toBe('waiting for the day')
    expect(t(true, null, 'no_observation')).toBe('never observed')
    expect([t(true, true), t(true, false), t(false, true), t(false, false)]).toEqual([
      'cut, as called', 'no cut, false alarm', 'cut, missed', 'no cut',
    ])
  })

  it('shows counts until enough plant-days had an alert or a cut', () => {
    const s = (o: Partial<HeatCallSummary>): HeatCallSummary => ({ ...scores, n_calls: 100, n_pending: 0, n_expired: 0, ...o })
    expect(heatScoreReady(s({}), 30)).toBe(false) // 20 alerts + 10 cuts, 5 of them the same day: 25
    expect(heatScoreReady(s({ n_alert: 25 }), 30)).toBe(true)
    expect(shareText(5, 20)).toBe('25% (5 of 20)')
    expect(shareText(5, 20, false)).toBe('5 of 20')
    expect(shareText(0, 0)).toBe('-')
  })

  it('names plants as the generation page does', () => {
    expect(['SAINT_ALBAN', 'CRUAS', 'BUGEY'].map(plantName)).toEqual(['Saint-Alban', 'Cruas-Meysse', 'Bugey'])
  })
})
