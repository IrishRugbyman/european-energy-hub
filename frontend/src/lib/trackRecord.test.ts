import { describe, expect, it } from 'vitest'
import type { TrackRecordBacktest, TrackRecordFanHour, TrackRecordLive } from './api'
import {
  backtestLabel,
  backtestPairedText,
  blendShares,
  cumulativeCrps,
  deskSearch,
  evidenceText,
  explainTerms,
  familyColor,
  familyLabel,
  FAMILY_INFO,
  fanHitRate,
  fanRows,
  fmtEvalue,
  fmtP,
  groupLatest,
  hourLabels,
  importanceBars,
  liveLabel,
  localHour,
  MODEL_COLORS,
  MODEL_INFO,
  metricRows,
  modelLabel,
  orderByModels,
  pairedText,
  subsetLabel,
  waterfall,
  waterfallDomain,
} from './trackRecord'

describe('deskSearch', () => {
  it('keeps the tabs that have an address', () => {
    for (const desk of ['battery', 'gas', 'calls']) expect(deskSearch({ desk })).toEqual({ desk })
  })

  // toStrictEqual: the key must be there. Left out, the router keeps the raw value and no tab opens.
  it('clears an unknown, empty or missing tab name explicitly', () => {
    for (const desk of ['nonsense', '', 'Battery', 1, null, undefined])
      expect(deskSearch({ desk })).toStrictEqual({ desk: undefined })
    expect(deskSearch({})).toStrictEqual({ desk: undefined })
  })
})

describe('groupLatest', () => {
  const m = (...ids: string[]) => ids.map((model) => ({ model }))
  it('puts the headline first, then the two strongest challengers and the baseline', () => {
    const g = groupLatest(m('naive_d1', 'fund_wx', 'blend_wx2_hb', 'blend_pfs_hb', 'blend_wx_hb', 'blend_pfd_hb'))
    expect(g.featured).toEqual(m('blend_wx_hb', 'blend_pfd_hb', 'blend_pfs_hb', 'naive_d1'))
    expect(g.others).toEqual(m('fund_wx', 'blend_wx2_hb'))
  })
  it('does without a challenger that has not been issued yet', () => {
    expect(groupLatest(m('blend_pfs_hb', 'blend_wx_hb')).featured).toEqual(m('blend_wx_hb', 'blend_pfs_hb'))
  })
  it('leaves out the building blocks the page does not describe', () => {
    const g = groupLatest(m('pfn_nbs', 'ddnn_nbs_cal', 'gbm_nbt_cal', 'blend_pfc_hb', 'naive_d1'))
    expect([...g.featured, ...g.others]).toEqual(m('naive_d1', 'blend_pfc_hb'))
  })
})

const live = (model: string, o: Partial<TrackRecordLive> = {}): TrackRecordLive => ({
  model,
  n_scored: 0,
  n_pending: 0,
  n_other: 0,
  first_issue: null,
  last_issue: null,
  first_day: null,
  last_day: null,
  pinball: null,
  crps: null,
  mae: null,
  bias: null,
  cov50: null,
  cov80: null,
  cov90: null,
  cov98: null,
  paired_status: 'n_too_small',
  paired_n: 0,
  crps_diff: null,
  dm_stat: null,
  dm_p: null,
  ...o,
})

const bt = (model: string, first: string, last: string): TrackRecordBacktest => ({
  scope: 'all',
  model,
  run_id: 'r',
  code_hash: 'h',
  scarcity: 2,
  below_zero: 0.7,
  first_day: first,
  last_day: last,
  n_days: 10,
  n_hours: 240,
  pinball: 1,
  crps: 2,
  mae: 3,
  bias: 0,
  cov50: 0.5,
  cov80: 0.8,
  cov90: 0.9,
  cov98: 0.98,
  paired_n: 10,
  crps_diff: null,
  dm_stat: null,
  dm_p: null,
})

describe('labels', () => {
  it('states the empty live state plainly', () => {
    expect(liveLabel({ first_issue: null, n_days_scored: 0 })).toBe('live: no forecast issued yet')
  })
  it('names the live start date and the day count with the right plural', () => {
    expect(liveLabel({ first_issue: '2026-12-12T08:35:00Z', n_days_scored: 1 })).toBe('live, since 2026-12-12, 1 day scored')
    expect(liveLabel({ first_issue: '2026-12-12T08:35:00Z', n_days_scored: 14 })).toBe('live, since 2026-12-12, 14 days scored')
  })
  it('spans the earliest to the latest stored backtest day', () => {
    const rows = [bt('a', '2022-11-01', '2026-12-10'), bt('b', '2022-11-03', '2026-12-11')]
    expect(backtestLabel(rows)).toBe('backtest 2022-11..2026-12, walk-forward')
    expect(backtestLabel([])).toBe('backtest: none stored')
  })
})

describe('fmtP and pairedText', () => {
  it('floors tiny p-values', () => {
    expect(fmtP(3e-16)).toBe('p < 0.001')
    expect(fmtP(0.0412)).toBe('p = 0.041')
    expect(fmtP(null)).toBe('--')
  })
  it('says n too small below the minimum, with the paired count', () => {
    expect(pairedText(live('fund_d1fc', { paired_n: 5 }), 20)).toBe('n too small (5 of 20 paired days)')
  })
  it('shows signed difference, DM statistic and p once ok', () => {
    const r = live('fund_causal', { paired_status: 'ok', paired_n: 25, crps_diff: -2.777, dm_stat: -8.28, dm_p: 1e-9 })
    expect(pairedText(r, 20)).toBe('-2.78 (DM -8.3, p < 0.001)')
  })
  it('marks the baseline and an unavailable test', () => {
    expect(pairedText(live('naive_d1', { paired_status: 'baseline', paired_n: null }), 20)).toBe('baseline')
    expect(pairedText(live('x', { paired_status: 'unavailable', paired_n: 30 }), 20)).toBe('test unavailable')
  })
  it('backtest text falls back when no DM was computed', () => {
    expect(backtestPairedText(bt('a', '', ''), false)).toBe('n too small (10 paired days)')
    expect(backtestPairedText({ ...bt('a', '', ''), crps_diff: 7.04, dm_stat: 9.6, dm_p: 0.5 }, false)).toBe(
      '+7.04 (DM +9.6, p = 0.500)',
    )
  })
})

describe('metricRows', () => {
  it('joins live and backtest per model in the backend order, tolerating either side missing', () => {
    const rows = metricRows({
      models: ['naive_d1', 'fund_causal'],
      live: [live('fund_causal')],
      backtest: [bt('naive_d1', 'a', 'b'), bt('fund_causal', 'a', 'b'), bt('zzz_new', 'a', 'b')],
    })
    expect(rows.map((r) => r.model)).toEqual(['naive_d1', 'fund_causal', 'zzz_new'])
    expect(rows[0].live).toBeNull()
    expect(rows[1].live?.model).toBe('fund_causal')
    expect(rows[2].live).toBeNull()
  })
  it('orders unknown models last, alphabetically', () => {
    const out = orderByModels([{ model: 'b' }, { model: 'a' }, { model: 'naive_d1' }], ['naive_d1'])
    expect(out.map((r) => r.model)).toEqual(['naive_d1', 'a', 'b'])
  })
})

describe('cumulativeCrps', () => {
  it('sums per model from its first day and is null where a model has no point', () => {
    const rows = cumulativeCrps([
      { model: 'a', day: '2026-12-02', crps_diff: -1 },
      { model: 'a', day: '2026-12-01', crps_diff: -2 },
      { model: 'a', day: '2026-12-04', crps_diff: 0.5 },
      { model: 'b', day: '2026-12-01', crps_diff: 3 },
      { model: 'b', day: '2026-12-02', crps_diff: 1 },
    ])
    expect(rows.map((r) => r.day)).toEqual(['2026-12-01', '2026-12-02', '2026-12-04'])
    expect(rows.map((r) => r.a)).toEqual([-2, -3, -2.5])
    expect(rows.map((r) => r.b)).toEqual([3, 4, null])
  })
  it('is empty for no points', () => {
    expect(cumulativeCrps([])).toEqual([])
  })
})

describe('fan rows', () => {
  const h = (ts: string, actual: number | null): TrackRecordFanHour => ({
    ts_utc: ts,
    p10: 10,
    p25: 20,
    p50: 30,
    p75: 40,
    p90: 50,
    actual,
  })
  it('labels hours in Berlin time across both DST offsets', () => {
    expect(localHour('2026-12-12T23:00:00Z')).toBe('00:00') // CET, UTC+1
    expect(localHour('2026-07-01T22:00:00Z')).toBe('00:00') // CEST, UTC+2
  })
  it('nests the bands and keeps a missing actual null', () => {
    const [r] = fanRows([h('2026-12-12T23:00:00Z', null)])
    expect(r.band80).toEqual([10, 50])
    expect(r.band50).toEqual([20, 40])
    expect(r.actual).toBeNull()
  })
  it('hit rate counts only known actuals, inclusive of the band edges', () => {
    expect(fanHitRate([h('a', null)])).toBeNull()
    expect(fanHitRate([h('a', 10), h('b', 51), h('c', 30), h('d', null)])).toBeCloseTo(2 / 3)
  })
})

describe('fmtCov', () => {
  it('rounds to a whole percentage without a space, so a table cell never wraps', async () => {
    const { fmtCov } = await import('./trackRecord')
    expect(fmtCov(0.8182)).toBe('82%')
    expect(fmtCov(null)).toBe('--')
  })
})

describe('calibrated models (forecast-desk v1.1)', () => {
  const cal = ['fund_causal_cal', 'fund_d1fc_cal']

  it('are labelled calibrated and backtest only, so a reader cannot take them for live models', () => {
    for (const m of cal) {
      expect(modelLabel(m)).toMatch(/calibrated \(backtest only\)/)
      expect(MODEL_INFO[m].desc).toMatch(/not yet issued live/)
    }
  })

  it('have their own colour, distinct from the raw base model', () => {
    expect(MODEL_COLORS.fund_causal_cal).toBeDefined()
    expect(MODEL_COLORS.fund_causal_cal).not.toBe(MODEL_COLORS.fund_causal)
    expect(MODEL_COLORS.fund_d1fc_cal).not.toBe(MODEL_COLORS.fund_d1fc)
  })

  it('sort after the raw models when the backend order says so', () => {
    const order = ['naive_d1', 'snaive_d7', 'fund_causal', 'fund_d1fc', ...cal]
    const rows = [...cal, 'fund_d1fc', 'naive_d1'].map((model) => ({ model }))
    expect(orderByModels(rows, order).map((r) => r.model)).toEqual(['naive_d1', 'fund_d1fc', ...cal])
  })
})

describe('live evidence', () => {
  it('never rounds a value up to the level it has not reached', () => {
    expect(fmtEvalue(1.3166)).toBe('1.31')
    expect(fmtEvalue(1.26)).toBe('1.26')
    expect(fmtEvalue(19.97)).toBe('19.9')
    expect(fmtEvalue(20)).toBe('20.0')
    expect(fmtEvalue(1234.9)).toBe('1,234')
    expect(fmtEvalue(3e9)).toBe('over 1,000,000')
  })
  it('reads the peak: a finding stands after the value falls back, and says so', () => {
    expect(evidenceText({ evalue: 1.3, evalue_max: 1.3 })).toBe('not enough evidence yet')
    expect(evidenceText({ evalue: 19.97, evalue_max: 19.97 })).toBe('not enough evidence yet')
    expect(evidenceText({ evalue: 20, evalue_max: 20 })).toBe('better, shown live')
    expect(evidenceText({ evalue: 12, evalue_max: 25.04 })).toBe('better, shown live (peak 25.0)')
  })
})

describe('blends', () => {
  const blends = ['blend_wx_hb', 'blend_wx2_hb', 'blend_nbt_hb', 'blend_pfc_hb', 'blend_pfs_hb', 'blend_pfd_hb']
  it('each have a name and a colour of their own', () => {
    expect(new Set(blends.map(modelLabel)).size).toBe(blends.length)
    for (const b of blends) expect(modelLabel(b)).not.toBe(b)
    const colours = blends.map((b) => MODEL_COLORS[b])
    expect(colours).not.toContain(undefined)
    expect(new Set(colours).size).toBe(blends.length)
  })
})

describe('challenger blend', () => {
  it('has a label and a colour apart from the headline, and its building blocks are named', () => {
    expect(modelLabel('blend_wx2_hb')).toMatch(/challenger/)
    expect(MODEL_COLORS.blend_wx2_hb).not.toBe(MODEL_COLORS.blend_wx_hb)
    for (const m of ['fund_wx2_dt', 'fund_wx2_dt_cal', 'gbm_wx2', 'gbm_wx2_cal', 'gbm_wx2_q', 'gbm_wx2_q_cal', 'gbm_wx2_q_cal_xs'])
      expect(modelLabel(m)).not.toBe(m)
  })
})

// ---------------------------------------------------------------- why this forecast

describe('explanation maths', () => {
  const hrs = [
    { ts_utc: '2026-10-24T22:00:00Z', base: 50, contrib: [4, -1, 0.5], forecast: 53.5 },
    { ts_utc: '2026-10-24T23:00:00Z', base: 60, contrib: [2, -3, -0.5], forecast: 58.5 },
  ]
  const fams = ['lags', 'wind', 'adjust']

  it('explainTerms averages every hour equally, or picks one', () => {
    expect(explainTerms(hrs, null)).toEqual({ base: 55, contrib: [3, -2, 0] })
    expect(explainTerms(hrs, 1)).toEqual({ base: 60, contrib: [2, -3, -0.5] })
    expect(explainTerms(hrs, 5)).toBeNull()
    expect(explainTerms([], null)).toBeNull()
  })

  it('blendShares averages the day or picks an hour, largest first, and is empty without a blend', () => {
    const b = { components: ['a', 'b'], weights: [[0.6, 0.4], [0.1, 0.9]] }
    expect(blendShares(b, 0)).toEqual([{ model: 'a', share: 0.6 }, { model: 'b', share: 0.4 }])
    const day = blendShares(b, null)
    expect(day.map((s) => s.model)).toEqual(['b', 'a'])
    expect(day[0].share).toBeCloseTo(0.65)
    expect(blendShares(b, 7)).toEqual([])
    expect(blendShares(null, null)).toEqual([])
  })

  it('waterfall chains the bars and closes on the sum of the terms', () => {
    const bars = waterfall(explainTerms(hrs, null)!, fams)
    expect(bars.map((b) => b.key)).toEqual(['base', 'lags', 'wind', 'adjust', 'forecast'])
    expect(bars.map((b) => [b.start, b.end])).toEqual([
      [0, 55],
      [55, 58],
      [58, 56],
      [56, 56],
      [0, 56],
    ])
    expect(bars[2].range).toEqual([56, 58]) // a negative step floats between its two totals
    expect(bars[4].value).toBeCloseTo((53.5 + 58.5) / 2) // mean of the issued medians
  })

  it('waterfall handles a negative base and a crossing of zero', () => {
    const bars = waterfall({ base: -10, contrib: [25, -20] }, ['lags', 'wind'])
    expect(bars[0].range).toEqual([-10, 0])
    expect(bars[1].range).toEqual([-10, 15])
    expect(bars[2].range).toEqual([-5, 15])
    expect(bars[3].range).toEqual([-5, 0]) // forecast -5
    expect(bars[3].kind).toBe('total')
  })

  it('hourLabels marks the repeated hour of a 25-hour day', () => {
    const ts = Array.from({ length: 25 }, (_, i) => ({
      ts_utc: new Date(Date.parse('2026-10-24T22:00:00Z') + i * 3600e3).toISOString(),
    }))
    const l = hourLabels(ts)
    expect(l[0]).toBe('00:00')
    expect(l[2]).toBe('02:00')
    expect(l[3]).toBe('02:00 (2nd)')
    expect(l[24]).toBe('23:00')
  })

  it('importanceBars sort by mean absolute contribution and keep the sign of the mean', () => {
    const bars = importanceBars({
      subset: 'all',
      n_hours: 480,
      rows: [
        { family: 'wind', mean_abs_eur: 0.6, mean_eur: -0.05 },
        { family: 'lags', mean_abs_eur: 2, mean_eur: 2 },
      ],
    })
    expect(bars.map((b) => b.family)).toEqual(['lags', 'wind'])
    expect(bars[1].mean).toBe(-0.05)
    expect(importanceBars(undefined)).toEqual([])
  })

  it('labels: adjust is the error and calibration step, years show as themselves, unknown families as their name', () => {
    expect(familyLabel('adjust')).toBe('Error + calibration')
    expect(familyLabel('mystery')).toBe('mystery')
    expect(familyColor('mystery')).toMatch(/^hsl/)
    expect(subsetLabel('2025')).toBe('2025')
    expect(subsetLabel('scarcity')).toMatch(/gas cost/)
    expect(subsetLabel('next_to_holiday')).toBe('Days next to a holiday')
  })

  it('every known family has its own colour', () => {
    const colors = Object.values(FAMILY_INFO).map((f) => f.color)
    expect(new Set(colors).size).toBe(colors.length)
  })
})

describe('waterfallDomain', () => {
  const ends = (...v: number[]) => v.map((end) => ({ end }))
  it('zooms below the lowest running total when all are positive', () => {
    // span 33, pad 8.25: floor(167.5 / 10) and ceil(217 / 10)
    expect(waterfallDomain(ends(175.75, 192, 208.75))).toEqual([160, 220])
  })
  it('keeps zero on the axis when a total is negative', () => {
    expect(waterfallDomain(ends(60, 10, -20))).toEqual([-40, 80])
  })
  it('never starts below zero for small positive totals', () => {
    expect(waterfallDomain(ends(3, 8))).toEqual([0, 20])
  })
  it('has a usable range with no bars', () => {
    expect(waterfallDomain([])).toEqual([0, 1])
  })
})
