// Pure logic of the /track-record page: labels, the live-versus-backtest metric rows, the
// cumulative CRPS series and the fan-chart rows. No React or recharts, so vitest runs it in node.
import type {
  TrackRecordBacktest,
  TrackRecordBlendWeights,
  TrackRecordEvidence,
  TrackRecordExplainHour,
  TrackRecordImportanceSubset,
  TrackRecordFanHour,
  TrackRecordLive,
  TrackRecordPairedPoint,
  TrackRecordSummary,
} from './api'

export const DESK_TZ = 'Europe/Berlin'

/** Tabs of the page that have their own address; the power price one is the page without `?desk=`. */
export type Desk = 'battery' | 'gas' | 'calls'

/**
 * The `?desk=` value, or an explicit `undefined`: the router keeps the raw value of a key that is
 * left out, and an unknown tab name then shows an empty page.
 */
export function deskSearch(search: Record<string, unknown>): { desk?: Desk } {
  const v = search.desk
  return { desk: v === 'battery' || v === 'gas' || v === 'calls' ? v : undefined }
}

export interface ModelInfo {
  label: string
  desc: string
}

const COMPONENT_WX2 =
  'A building block of the challenger blend, logged from 2026-12-14 so the blend can be rebuilt. Same model as its namesake, with wind and solar output averaged over ECMWF and ICON-EU. Not in the accuracy table.'

export const MODEL_INFO: Record<string, ModelInfo> = {
  naive_d1: { label: 'Naive D-1', desc: 'Same hour yesterday. The baseline every model is compared with.' },
  snaive_d7: { label: 'Seasonal naive D-7', desc: 'Same hour, same weekday last week.' },
  snaive_dt: {
    label: 'Naive, last same day type (backtest only)',
    desc: 'Same hour on the last earlier day of the same German day type: a working day reads the last working day, a Saturday the last Saturday, a Sunday or public holiday the last Sunday or holiday. A reference rule, not issued.',
  },
  fund_causal: {
    label: 'Fundamental (causal)',
    desc: 'Ridge on the price minus the gas marginal cost, lagged spreads, fuel levels and calendar: only inputs known at issue.',
  },
  fund_causal_dt: {
    label: 'Fundamental (causal) + German calendar (backtest only)',
    desc: 'The causal model with the hour x weekend calendar replaced by hour x day type (working day, Saturday, Sunday or holiday), the share of Germans on a regional holiday, bridge days, holiday eves, the Christmas period, runs of days off, and the price of the last same-type day.',
  },
  fund_wx_dt: {
    label: 'Fundamental + weather + German calendar',
    desc: 'The weather model with the same German calendar features. Issued at 10:50 Berlin from 2026-12-12, after passing the promotion gate (CRPS 13.36 -> 13.24 on the corrected weather input, Diebold-Mariano p = 0.005); the gain is on working days, not on public holidays.',
  },
  gbm_wx: {
    label: 'LightGBM + weather + German calendar (challenger)',
    desc: "Gradient-boosted trees on the same inputs, target and error construction as the calendar weather model, with monotone constraints (price rises with residual load, falls with wind and solar). Backtest CRPS 12.71 vs 13.24 (-4.0%, Diebold-Mariano p = 0.045). Below zero its score is 16% lower (p = 0.06) and on scarcity 5% lower (p = 0.46): neither is significant alone. Issued at 10:50 from 2026-12-12 as a challenger: it failed the gate's holiday clause (holidays, bridges and days next to a holiday: 13.53 vs 12.71 for the plain weather model), so it is not the headline model. It enters the headline blend through its calibrated version.",
  },
  gbm_wx_q: {
    label: 'LightGBM direct quantiles',
    desc: 'LightGBM fitted on the quantile loss at seven levels (1 to 99%), interpolated to 21, instead of a point forecast plus a pool of past errors. Same inputs as the LightGBM model, without monotone constraints (LightGBM refuses them with this loss). Sharp but far too narrow before calibration: the 80% band holds 66% of hours. Issued at 10:50 from 2026-12-12 so its live record can feed the calibrated version.',
  },
  stack_wx: {
    label: 'Stack: ridge + LightGBM (backtest only)',
    desc: "Per quantile level, a blend of the calendar weather model and the LightGBM model, with the weight that gave the lowest pinball loss over the previous 365 days (only days before the one forecast). Beats both components, but no better than the calibrated LightGBM model.",
  },
  fund_wx_h: {
    label: 'Fundamental + weather + calendar, holidays own type (backtest only)',
    desc: "The calendar weather model with public holidays as their own day type (an hourly deviation from the Sunday profile) and a lag on the previous holiday. No gain: 13.25 vs 13.24 overall, and worse on holidays.",
  },
  gbm_wx_h: {
    label: 'LightGBM, holidays own type (backtest only)',
    desc: 'The LightGBM model with the same holiday type. No significant gain (12.68 vs 12.71, p = 0.18); still behind the plain weather model on public holidays.',
  },
  fund_wx: {
    label: 'Fundamental + weather',
    desc: "Issued 10:50 Berlin, before the 12:00 auction: the causal model plus German wind and solar output derived from ECMWF weather forecasts already published at issue, and the delivery day's ENTSO-E load forecast as first seen (published about 10:30).",
  },
  fund_wx_noload: {
    label: 'Fundamental + weather, no load',
    desc: 'The weather model without the ENTSO-E load forecast: what can be issued on a day the load forecast is late.',
  },
  fund_d1fc: {
    label: 'Fundamental + D+1 forecasts',
    desc: "Backtest only, NOT issuable: adds the delivery day's ENTSO-E load, wind and solar forecasts, but wind and solar are first published about 18:30, after the 12:00 auction. Kept as an upper bound.",
  },
  fund_causal_cal: {
    label: 'Fundamental (causal), calibrated (backtest only)',
    desc: 'The causal model with its quantile levels remapped to the coverage it achieved on its own past out-of-sample forecasts (trailing 365 days, at least 90). Backtest only: not yet issued live.',
  },
  fund_wx_cal: {
    label: 'Fundamental + weather, calibrated (backtest only)',
    desc: 'The weather model with the same calibration. Backtest only: not yet issued live.',
  },
  fund_wx_dt_cal: {
    label: 'Fundamental + weather + calendar, calibrated',
    desc: 'The calendar weather model with the same calibration. Issued at 10:50 from 2026-12-13 as a component of the headline blend.',
  },
  gbm_wx_cal: {
    label: 'LightGBM + weather + calendar, calibrated',
    desc: 'The LightGBM model with the same calibration. Issued at 10:50 from 2026-12-13 as a component of the headline blend.',
  },
  gbm_wx_q_cal: {
    label: 'LightGBM direct quantiles, calibrated',
    desc: 'The direct-quantile model with the same calibration, the headline model until the blend below replaced it on 2026-12-13. CRPS 11.38 vs 13.24 for the weather model (-14%), and the first model to pass every clause of the promotion gate, holidays included. Its far tails stay too narrow (the 1-99% band holds 90% of hours) so read its 1% and 99% levels with care; the version below corrects them. Issued at 10:50 from 2026-12-12; until it has a live record of its own, its calibration map is fitted on the stored backtest forecasts.',
  },
  gbm_wx_q_cal_xs: {
    label: 'LightGBM direct quantiles, calibrated, wider far tails',
    desc: 'The calibrated direct-quantile model with its outermost levels moved out to where past prices actually fell: calibration alone cannot go beyond the 1% and 99% levels the model gives. Same median and same 80% band. Backtest: the 1-99% band holds 97% of hours instead of 90%, CRPS 11.34 vs 11.38 (Diebold-Mariano p < 0.001). Issued at 10:50 from 2026-12-13; the main component of the headline blend.',
  },
  blend_wx_hb: {
    label: 'Blend of three calibrated models (headline)',
    desc: "The calibrated calendar weather model, the calibrated LightGBM model and the wider-tail direct-quantile model, mixed per quantile level and block of hours. The weights are those that gave the lowest pinball loss over the previous 365 days, only days before the one forecast. On the 596 days both cover, CRPS 11.41 vs 11.54 for its best component (-1.2%, Diebold-Mariano p = 0.010); the gain is on ordinary prices: neither tail score moves (scarcity -1.0%, p = 0.52; below zero -0.3%, p = 0.94). The backtest columns cover each model's own days, and the blend's start three months later, so compare CRPS across rows with care. Issued at 10:50 from 2026-12-13. If a component is missing, no blend is issued that day.",
  },
  blend_wx2_hb: {
    label: 'Blend with two weather models (challenger)',
    desc: 'The headline blend with its wind and solar output averaged over two weather models (ECMWF and ICON-EU) instead of ECMWF alone. On the 590 days both cover, CRPS 11.01 vs 11.40 (-3.5%, Diebold-Mariano p < 0.001); scarcity -3.2% (p = 0.08), below zero +0.7% (p = 0.54). Issued at 10:50 from 2026-12-14 beside the headline, which it can replace only on its live record: the decision is due after 60 shared live days.',
  },
  blend_nbt_hb: {
    label: 'Blend + neighbouring countries (challenger)',
    desc: "The blend with two weather models, plus the expected load, wind and solar of Germany's neighbours (FR, NL, BE, AT, CZ, PL, DK), which help set its price. Backtest, 596 days: CRPS 8% below the headline. Issued at 10:50 from 2026-12-18.",
  },
  blend_pfc_hb: {
    label: 'Blend + neighbours + TabPFN (challenger)',
    desc: 'The blend with neighbouring countries, plus a fourth model: TabPFN, a network trained in advance on other tables, which reads the past days of each hour as examples. Backtest, 596 days: CRPS 15% below the headline. Issued late in the morning from 2026-12-20, before the auction.',
  },
  blend_pfs_hb: {
    label: 'Blend + TabPFN + better solar (challenger)',
    desc: 'The same four models on a better solar estimate: 32 weather points, tilted panels, and a correction from the output of the last fortnight. Backtest, 596 days: CRPS 17% below the headline. Issued late in the morning from 2026-12-21, before the auction.',
  },
  blend_pfd_hb: {
    label: 'Full blend with neural network (challenger)',
    desc: 'The four models above plus a neural network from the research literature, trained again every day. The best score of the backtest: on 586 days, CRPS 23% below the headline. On trial: its first live runs decide whether it stays.',
  },
  fund_wx2_dt: { label: 'Fundamental + two weather models + calendar', desc: COMPONENT_WX2 },
  fund_wx2_dt_cal: { label: 'Fundamental + two weather models + calendar, calibrated', desc: COMPONENT_WX2 },
  gbm_wx2: { label: 'LightGBM + two weather models', desc: COMPONENT_WX2 },
  gbm_wx2_cal: { label: 'LightGBM + two weather models, calibrated', desc: COMPONENT_WX2 },
  gbm_wx2_q: { label: 'LightGBM direct quantiles, two weather models', desc: COMPONENT_WX2 },
  gbm_wx2_q_cal: { label: 'LightGBM direct quantiles, two weather models, calibrated', desc: COMPONENT_WX2 },
  gbm_wx2_q_cal_xs: { label: 'LightGBM direct quantiles, two weather models, calibrated, wider far tails', desc: COMPONENT_WX2 },
  fund_d1fc_cal: {
    label: 'Fundamental + D+1 forecasts, calibrated (backtest only)',
    desc: 'The D+1-forecast model with the same calibration. Backtest only: not yet issued live.',
  },
}

export const HEADLINE_MODEL = 'blend_wx_hb'
/** Under a forecast issued without ENTSO-E's DE-LU load total (`load_source` is set). */
export const LOAD_BACKUP_NOTE =
  "ENTSO-E had not published the German load forecast when this was issued: it uses the sum of the four grid areas and an estimate for Luxembourg (0.04% off on average in 2025 and 2026)."

/** One click away on the latest-forecast card; every other described model is in a list. */
const FEATURED_MODELS = [HEADLINE_MODEL, 'blend_pfd_hb', 'blend_pfs_hb', 'naive_d1']

/**
 * TabPFN's licence asks for this line on any page that shows its forecasts (blend_pfc_hb, blend_pfs_hb,
 * blend_pfd_hb). It stays up whatever the tables hold: the latest forecast is read from the live ledger.
 */
export const TABPFN_NOTICE = 'Built with PriorLabs-TabPFN'

/** Names for the weights line of a blend. Not in MODEL_INFO: that would list them as forecasts. */
const COMPONENT_LABELS: Record<string, string> = {
  fund_nbt_dt_cal: 'Fundamental + weather + neighbours, calibrated',
  gbm_nbt_cal: 'LightGBM + weather + neighbours, calibrated',
  gbm_nbt_q_cal_xs: 'LightGBM direct quantiles + neighbours, calibrated, wider far tails',
}

/** Models this page describes; the others are trials (see groupLatest). */
export const isDescribed = (m: { model: string }): boolean => m.model in MODEL_INFO

/** Split the latest forecasts into the featured ones, headline first, and the rest. Models this page
 *  does not describe are trials or building blocks: they stay off it. */
export function groupLatest<T extends { model: string }>(models: T[]): { featured: T[]; others: T[] } {
  const known = models.filter(isDescribed)
  return {
    featured: FEATURED_MODELS.flatMap((id) => known.filter((m) => m.model === id)),
    others: known.filter((m) => !FEATURED_MODELS.includes(m.model)),
  }
}

export const modelLabel = (m: string): string => MODEL_INFO[m]?.label ?? COMPONENT_LABELS[m] ?? m

/** Fixed series colours per model (data colours, same hues as the Tools pages). */
export const MODEL_COLORS: Record<string, string> = {
  naive_d1: 'hsl(215 15% 65%)',
  snaive_d7: 'hsl(38 92% 60%)',
  fund_causal: 'hsl(200 80% 60%)',
  fund_wx: 'hsl(280 65% 65%)',
  fund_wx_noload: 'hsl(320 60% 65%)',
  snaive_dt: 'hsl(38 70% 75%)',
  fund_causal_dt: 'hsl(190 70% 45%)',
  fund_wx_dt: 'hsl(265 75% 55%)',
  fund_wx_dt_cal: 'hsl(265 75% 72%)',
  gbm_wx: 'hsl(345 80% 60%)',
  gbm_wx_cal: 'hsl(345 80% 75%)',
  gbm_wx_q: 'hsl(15 85% 58%)',
  gbm_wx_q_cal: 'hsl(15 85% 74%)',
  gbm_wx_q_cal_xs: 'hsl(15 55% 45%)',
  blend_wx_hb: 'hsl(95 65% 55%)',
  blend_wx2_hb: 'hsl(60 80% 50%)',
  blend_nbt_hb: 'hsl(75 55% 38%)',
  blend_pfc_hb: 'hsl(120 45% 40%)',
  blend_pfs_hb: 'hsl(155 70% 42%)',
  blend_pfd_hb: 'hsl(0 0% 95%)',
  stack_wx: 'hsl(170 65% 48%)',
  fund_wx_h: 'hsl(250 50% 70%)',
  gbm_wx_h: 'hsl(330 55% 70%)',
  fund_d1fc: 'hsl(142 70% 55%)',
  fund_causal_cal: 'hsl(200 80% 75%)',
  fund_wx_cal: 'hsl(280 65% 78%)',
  fund_d1fc_cal: 'hsl(142 70% 72%)',
}

/** Rows in the order of `order` (the backend's model list); unknown models go last, by name. */
export function orderByModels<T extends { model: string }>(rows: T[], order: string[]): T[] {
  const rank = (m: string) => {
    const i = order.indexOf(m)
    return i < 0 ? order.length : i
  }
  return [...rows].sort((a, b) => rank(a.model) - rank(b.model) || a.model.localeCompare(b.model))
}

const isoDay = (iso: string | null | undefined): string | null => (iso ? iso.slice(0, 10) : null)

/** "live, since 2026-12-12, 14 days scored": the header of the live column, never mixed with the backtest. */
export function liveLabel(s: Pick<TrackRecordSummary, 'first_issue' | 'n_days_scored'>): string {
  const since = isoDay(s.first_issue)
  if (!since) return 'live: no forecast issued yet'
  return `live, since ${since}, ${s.n_days_scored} ${s.n_days_scored === 1 ? 'day' : 'days'} scored`
}

/** "backtest 2022-11..2026-12, walk-forward": from the first and last delivery day stored. */
export function backtestLabel(rows: Pick<TrackRecordBacktest, 'first_day' | 'last_day'>[]): string {
  const firsts = rows.map((r) => r.first_day).filter((d): d is string => !!d)
  const lasts = rows.map((r) => r.last_day).filter((d): d is string => !!d)
  if (!firsts.length || !lasts.length) return 'backtest: none stored'
  const lo = firsts.reduce((a, b) => (a < b ? a : b)).slice(0, 7)
  const hi = lasts.reduce((a, b) => (a > b ? a : b)).slice(0, 7)
  return `backtest ${lo}..${hi}, walk-forward`
}

/** p-value text: "p < 0.001" below 0.001, else three decimals. */
export function fmtP(p: number | null | undefined): string {
  if (p == null || Number.isNaN(p)) return '--'
  return p < 0.001 ? 'p < 0.001' : `p = ${p.toFixed(3)}`
}

const sign = (v: number, d: number): string => `${v >= 0 ? '+' : '-'}${Math.abs(v).toFixed(d)}`

/** Coverage as a whole percentage, "88%"; null gives "--". */
export const fmtCov = (v: number | null | undefined): string => (v == null ? '--' : `${(v * 100).toFixed(0)}%`)

/**
 * The paired comparison against the baseline for a live row: the CRPS difference with its DM
 * statistic and p-value once enough days are paired, else a plain statement of why not.
 * Negative difference = better than the baseline.
 */
export function pairedText(
  r: Pick<TrackRecordLive, 'paired_status' | 'paired_n' | 'crps_diff' | 'dm_stat' | 'dm_p'>,
  minDays: number,
): string {
  if (r.paired_status === 'baseline') return 'baseline'
  if (r.paired_status === 'ok' && r.crps_diff != null && r.dm_stat != null) {
    return `${sign(r.crps_diff, 2)} (DM ${sign(r.dm_stat, 1)}, ${fmtP(r.dm_p)})`
  }
  if (r.paired_status === 'unavailable') return 'test unavailable'
  return `n too small (${r.paired_n ?? 0} of ${minDays} paired days)`
}

/** Backtest counterpart: DM from the stored rows, shown only where the backend computed one. */
export function backtestPairedText(r: Pick<TrackRecordBacktest, 'paired_n' | 'crps_diff' | 'dm_stat' | 'dm_p'>, isBaseline: boolean): string {
  if (isBaseline) return 'baseline'
  if (r.crps_diff == null || r.dm_stat == null) return `n too small (${r.paired_n ?? 0} paired days)`
  return `${sign(r.crps_diff, 2)} (DM ${sign(r.dm_stat, 1)}, ${fmtP(r.dm_p)})`
}

/** E-value at which the evidence counts, at the 5% level (1 / 0.05), whenever it is read. */
export const EVIDENCE_LEVEL = 20

/** What an e-value says so far. Once it has reached the level the finding stands, even if it falls back. */
export function evidenceText(e: Pick<TrackRecordEvidence, 'evalue' | 'evalue_max'>): string {
  if (e.evalue_max >= EVIDENCE_LEVEL) {
    return e.evalue >= EVIDENCE_LEVEL ? 'better, shown live' : `better, shown live (peak ${fmtEvalue(e.evalue_max)})`
  }
  return 'not enough evidence yet'
}

/** Two decimals below 10, then fewer; it can grow very large. Rounds down, so 19.97 never reads 20. */
export function fmtEvalue(v: number): string {
  if (v >= 1e6) return 'over 1,000,000'
  const d = v < 10 ? 2 : v < 100 ? 1 : 0
  const k = 10 ** d
  return (Math.floor(v * k + 1e-9) / k).toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d })
}

export interface MetricRow {
  model: string
  live: TrackRecordLive | null
  backtest: TrackRecordBacktest | null
}

/** One row per model joining its live summary and its overall backtest row (either may be absent). */
export function metricRows(summary: Pick<TrackRecordSummary, 'models' | 'live' | 'backtest'>): MetricRow[] {
  const names = new Set<string>(summary.models)
  summary.live.forEach((r) => names.add(r.model))
  summary.backtest.forEach((r) => names.add(r.model))
  const rows = [...names].map((model) => ({
    model,
    live: summary.live.find((r) => r.model === model) ?? null,
    backtest: summary.backtest.find((r) => r.model === model) ?? null,
  }))
  return orderByModels(rows, summary.models)
}

export interface CumulativePoint {
  day: string
  [model: string]: number | string | null
}

/**
 * Cumulative CRPS difference to the baseline per model over delivery days (model minus
 * baseline, summed from the first paired day: falling = beating the baseline). One row per
 * day on which any model has a paired point; a model with no point that day is null so the
 * chart breaks its line instead of drawing across the gap.
 */
export function cumulativeCrps(points: TrackRecordPairedPoint[]): CumulativePoint[] {
  const days = [...new Set(points.map((p) => p.day))].sort()
  const byModel = new Map<string, Map<string, number>>()
  for (const p of points) {
    if (!byModel.has(p.model)) byModel.set(p.model, new Map())
    byModel.get(p.model)!.set(p.day, (byModel.get(p.model)!.get(p.day) ?? 0) + p.crps_diff)
  }
  const running = new Map<string, number>()
  return days.map((day) => {
    const row: CumulativePoint = { day }
    for (const [model, perDay] of byModel) {
      const d = perDay.get(day)
      if (d === undefined) {
        row[model] = null
        continue
      }
      const total = (running.get(model) ?? 0) + d
      running.set(model, total)
      row[model] = total
    }
    return row
  })
}

export interface FanRow {
  ts: string
  hour: string // local delivery hour, "00:00" ...
  p50: number
  band80: [number, number] // p10..p90
  band50: [number, number] // p25..p75
  actual: number | null
}

/** Local (Berlin) clock time of a UTC instant, "HH:MM". DST-safe: taken from Intl, not +1/+2. */
export function localHour(tsUtc: string, tz: string = DESK_TZ): string {
  return new Intl.DateTimeFormat('en-GB', { timeZone: tz, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(
    new Date(tsUtc),
  )
}

/** Rows for the fan chart: two nested bands, the median and the actual (null while unknown). */
export function fanRows(hours: TrackRecordFanHour[]): FanRow[] {
  return hours.map((h) => ({
    ts: h.ts_utc,
    hour: localHour(h.ts_utc),
    p50: h.p50,
    band80: [h.p10, h.p90],
    band50: [h.p25, h.p75],
    actual: h.actual,
  }))
}

/** Share of the actuals that fall inside the 10-90 band, or null when none is known. */
export function fanHitRate(hours: TrackRecordFanHour[]): number | null {
  const known = hours.filter((h) => h.actual != null)
  if (!known.length) return null
  return known.filter((h) => h.actual! >= h.p10 && h.actual! <= h.p90).length / known.length
}

// ---------------------------------------------------------------- why this forecast

export interface FamilyInfo {
  label: string
  color: string
  hint: string
}

/**
 * Feature families of an explanation. Attributions describe what the model used, not what
 * caused the price. `residual_load` is load minus weather-derived wind and solar, so part of
 * wind's and solar's effect sits inside it.
 */
export const FAMILY_INFO: Record<string, FamilyInfo> = {
  base: {
    label: 'Gas cost + avg markup',
    color: 'hsl(215 15% 65%)',
    hint: "Today's cost of running a gas plant, plus the markup the model has averaged over its training days.",
  },
  lags: { label: 'Recent prices', color: 'hsl(38 92% 60%)', hint: 'Lagged prices and spreads over the last days.' },
  fuel: { label: 'Fuel and carbon', color: 'hsl(25 80% 50%)', hint: "The level of today's gas and carbon cost, beyond its place in the base." },
  residual_load: {
    label: 'Residual load',
    color: 'hsl(280 65% 65%)',
    hint: 'Load minus weather-derived wind and solar. Part of the wind and solar effect is inside this bar.',
  },
  wind: { label: 'Wind', color: 'hsl(190 70% 50%)', hint: 'Wind output beyond what residual load already holds.' },
  solar: { label: 'Solar', color: 'hsl(50 90% 55%)', hint: 'Solar output beyond what residual load already holds.' },
  temperature: { label: 'Temperature', color: 'hsl(350 75% 62%)', hint: 'Weather-forecast temperature.' },
  calendar: { label: 'Calendar', color: 'hsl(150 55% 48%)', hint: 'Hour, day type, holidays, bridge days and the Christmas period.' },
  adjust: {
    label: 'Error + calibration',
    color: 'hsl(230 15% 55%)',
    hint: "The step from the model's central prediction to the issued median: the median of its past errors for that block of hours, quantile ordering and, for calibrated models, the calibration.",
  },
}

const FALLBACK_FAMILY: FamilyInfo = { label: '', color: 'hsl(0 0% 60%)', hint: '' }

export const familyLabel = (f: string): string => FAMILY_INFO[f]?.label || f
export const familyColor = (f: string): string => (FAMILY_INFO[f] ?? FALLBACK_FAMILY).color
export const familyHint = (f: string): string => FAMILY_INFO[f]?.hint ?? ''

/** Display names of the importance subsets; a delivery year is shown as itself. */
export const SUBSET_LABELS: Record<string, string> = {
  all: 'All hours',
  working: 'Working days',
  saturday: 'Saturdays',
  sunday: 'Sundays',
  holiday: 'Public holidays',
  bridge: 'Bridge days',
  next_to_holiday: 'Days next to a holiday',
  scarcity: 'Scarcity (price above 1.5 x gas cost)',
  negative: 'Negative prices',
}
export const subsetLabel = (s: string): string => SUBSET_LABELS[s] ?? s

export interface WaterfallBar {
  key: string // 'base' | family | 'forecast'
  label: string
  value: number // the term itself (base, a contribution, or the forecast)
  start: number // running total before the bar (0 for base and forecast)
  end: number // running total after it
  range: [number, number] // [min, max] of start/end: what a floating bar draws
  color: string
  kind: 'base' | 'delta' | 'total'
}

/** The bar for one hour, or the mean over all hours when `hour` is null. */
export interface ExplainTerms {
  base: number
  contrib: number[]
}

/** Per-hour terms, or their plain mean over the day's hours (23, 24 or 25: every hour weighs the same). */
export function explainTerms(hours: TrackRecordExplainHour[], hour: number | null): ExplainTerms | null {
  if (!hours.length) return null
  if (hour != null) {
    const h = hours[hour]
    return h ? { base: h.base, contrib: [...h.contrib] } : null
  }
  const n = hours.length
  const k = hours[0].contrib.length
  const contrib = Array.from({ length: k }, (_, j) => hours.reduce((a, h) => a + h.contrib[j], 0) / n)
  return { base: hours.reduce((a, h) => a + h.base, 0) / n, contrib }
}

/** Share of each component in a blend's median, largest first: one hour, or the day's mean. */
export function blendShares(
  blend: TrackRecordBlendWeights | null | undefined,
  hour: number | null,
): { model: string; share: number }[] {
  const rows = hour == null ? blend?.weights : blend?.weights.slice(hour, hour + 1)
  if (!blend || !rows?.length) return []
  return blend.components
    .map((model, k) => ({ model, share: rows.reduce((a, w) => a + w[k], 0) / rows.length }))
    .sort((a, b) => b.share - a.share)
}

/**
 * Axis range of the waterfall. The steps are small next to the base, so when every running
 * total is positive the axis starts just below the lowest one (in round tens) and the caption
 * says so; as soon as a total touches zero or below, zero stays on the axis.
 */
export function waterfallDomain(bars: Pick<WaterfallBar, 'end'>[]): [number, number] {
  if (!bars.length) return [0, 1]
  const ends = bars.map((b) => b.end)
  const lo = Math.min(...ends)
  const hi = Math.max(...ends)
  const pad = Math.max((hi - lo) * 0.25, 5)
  const up = Math.ceil((Math.max(hi, 0) + pad) / 10) * 10
  if (lo <= 0) return [Math.floor((lo - pad) / 10) * 10, up]
  return [Math.max(0, Math.floor((lo - pad) / 10) * 10), up]
}

/**
 * Waterfall bars base -> each family -> forecast. Running totals chain exactly (each bar
 * starts where the last ended) and the closing bar is the sum, which is the issued median.
 */
export function waterfall(terms: ExplainTerms, families: string[]): WaterfallBar[] {
  const bars: WaterfallBar[] = [
    {
      key: 'base',
      label: familyLabel('base'),
      value: terms.base,
      start: 0,
      end: terms.base,
      range: [Math.min(0, terms.base), Math.max(0, terms.base)],
      color: familyColor('base'),
      kind: 'base',
    },
  ]
  let run = terms.base
  families.forEach((f, j) => {
    const v = terms.contrib[j]
    bars.push({
      key: f,
      label: familyLabel(f),
      value: v,
      start: run,
      end: run + v,
      range: [Math.min(run, run + v), Math.max(run, run + v)],
      color: familyColor(f),
      kind: 'delta',
    })
    run += v
  })
  bars.push({
    key: 'forecast',
    label: 'Forecast (median)',
    value: run,
    start: 0,
    end: run,
    range: [Math.min(0, run), Math.max(0, run)],
    color: 'hsl(210 90% 60%)',
    kind: 'total',
  })
  return bars
}

/** Local clock labels of a delivery day's hours; the repeated hour of a 25-hour day gets " (2nd)". */
export function hourLabels(hours: Pick<TrackRecordExplainHour, 'ts_utc'>[]): string[] {
  const seen = new Map<string, number>()
  return hours.map((h) => {
    const l = localHour(h.ts_utc)
    const n = (seen.get(l) ?? 0) + 1
    seen.set(l, n)
    return n > 1 ? `${l} (2nd)` : l
  })
}

export interface ImportanceBar {
  family: string
  label: string
  color: string
  meanAbs: number
  mean: number
}

/** Bars of one subset, largest mean absolute contribution first. */
export function importanceBars(subset: TrackRecordImportanceSubset | undefined): ImportanceBar[] {
  if (!subset) return []
  return subset.rows
    .map((r) => ({
      family: r.family,
      label: familyLabel(r.family),
      color: familyColor(r.family),
      meanAbs: r.mean_abs_eur,
      mean: r.mean_eur,
    }))
    .sort((a, b) => b.meanAbs - a.meanAbs)
}
