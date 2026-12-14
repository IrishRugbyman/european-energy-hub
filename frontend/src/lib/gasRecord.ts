// Pure logic of the US gas storage tab of /track-record. No React, so vitest runs it in node.
import type { GasRecordResponse, GasRecordScore, GasRecordWeek } from './api'

export const GAS_MODEL_INFO: Record<string, { label: string; desc: string }> = {
  ridge: {
    label: 'Weather model',
    desc: 'Ridge regression on heating and cooling degree days, season, holidays, past changes and the stock level.',
  },
  dd_ols: { label: 'Degree-day rule', desc: 'A straight line through degree days. The rule the model has to beat.' },
  avg5: { label: 'Five-year average', desc: 'Mean change of the same week in the last five years.' },
  last_year: { label: 'Last year', desc: 'Change of the same week a year earlier.' },
}

export const REGION_LABELS: Record<string, string> = {
  lower48: 'Lower 48',
  east: 'East',
  midwest: 'Midwest',
  south_central: 'South Central',
  mountain: 'Mountain',
  pacific: 'Pacific',
}

export const gasModelLabel = (m: string): string => GAS_MODEL_INFO[m]?.label ?? m
export const regionLabel = (r: string): string => REGION_LABELS[r] ?? r

/** "+12" / "-37", whole Bcf; a rounded zero carries no sign. */
export function fmtBcf(v: number | null | undefined): string {
  if (v == null) return '--'
  const n = Math.round(v)
  return n === 0 ? '0' : n > 0 ? `+${n}` : `${n}`
}

export interface RegionRow {
  region: string
  main: GasRecordWeek
  others: Record<string, GasRecordWeek | undefined>
}

/** Newest live week as one row per region: the headline forecast beside the simple rules. */
export function latestRows(r: Pick<GasRecordResponse, 'latest' | 'regions' | 'models' | 'headline'>): RegionRow[] {
  return r.regions.flatMap((region) => {
    const own = r.latest.filter((w) => w.region === region)
    const main = own.find((w) => w.model === r.headline)
    if (!main) return []
    const others = Object.fromEntries(
      r.models.filter((m) => m !== r.headline).map((m) => [m, own.find((w) => w.model === m)]),
    )
    return [{ region, main, others }]
  })
}

export interface HistoryPoint {
  week: string
  live: boolean
  forecast: number
  band: [number, number]
  actual: number | null
}

export const historyPoints = (history: GasRecordWeek[], region: string): HistoryPoint[] =>
  history
    .filter((w) => w.region === region)
    .map((w) => ({ week: w.week_ending, live: w.source === 'live', forecast: w.point, band: [w.p10, w.p90], actual: w.actual }))

export interface GasScoreRow {
  model: string
  live?: GasRecordScore
  backtest?: GasRecordScore
}

export function scoreRows(r: Pick<GasRecordResponse, 'scores' | 'models'>, region: string): GasScoreRow[] {
  const pick = (model: string, source: string) =>
    r.scores.find((s) => s.region === region && s.scope === 'all' && s.model === model && s.source === source)
  return r.models.map((model) => ({ model, live: pick(model, 'live'), backtest: pick(model, 'backtest') }))
}

export interface YearRow {
  year: string
  weeks: number
  headline: GasRecordScore
  baseline?: GasRecordScore
}

/** Backtest by year, newest first: the headline model against the baseline. */
export function yearRows(
  r: Pick<GasRecordResponse, 'scores' | 'headline' | 'baseline'>,
  region: string,
): YearRow[] {
  const own = r.scores.filter((s) => s.region === region && s.source === 'backtest' && s.scope !== 'all')
  return own
    .filter((s) => s.model === r.headline)
    .sort((a, b) => b.scope.localeCompare(a.scope))
    .map((s) => ({
      year: s.scope,
      weeks: s.n_weeks,
      headline: s,
      baseline: own.find((b) => b.model === r.baseline && b.scope === s.scope),
    }))
}

/** Comparison with the baseline, or why there is no test yet. Negative is better. */
export function gasPairedText(s: GasRecordScore | undefined, isBaseline: boolean, minWeeks: number): string {
  if (isBaseline) return 'baseline'
  if (!s || s.crps_diff == null || s.dm_p == null) return `n too small (${s?.paired_n ?? 0} of ${minWeeks} weeks)`
  const p = s.dm_p < 0.001 ? 'p < 0.001' : `p = ${s.dm_p.toFixed(3)}`
  return `${s.crps_diff >= 0 ? '+' : '-'}${Math.abs(s.crps_diff).toFixed(1)} (${p})`
}

export const GAS_STATUS: Record<string, string> = {
  pending: 'waiting for the report',
  scored: 'scored',
  no_observation: 'the report never came, not scored',
  issued_late: 'logged after the report, not scored',
}
