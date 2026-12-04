// Pure display logic for /hedge (kept out of the route so vitest can run it in node).
import type { HedgeMonth, HedgePolicy, HedgeYear } from './api'

export type HedgeFamily = 'ladder' | 'budget'
export const HEDGE_HORIZONS = [3, 6, 12, 18, 24] as const
export const HEDGE_RATIOS = [50, 75, 100] as const

/** Backend policy key for a family, horizon (months, ladder only) and hedge ratio in %. */
export function policyKey(family: HedgeFamily, horizon: number, ratioPct: number): string {
  return family === 'budget' ? `budget_${ratioPct}` : `ladder_${horizon}_${ratioPct}`
}

export interface HedgeChartRow {
  month: string // YYYY-MM
  spot: number
  budget: number
  policy: number | null
}

/** One row per delivery month; a month the policy has no cost for stays null (line breaks). */
export function monthlyChartRows(months: HedgeMonth[], key: string): HedgeChartRow[] {
  return months.map((m) => ({
    month: m.delivery_month.slice(0, 7),
    spot: m.spot,
    budget: m.budget,
    policy: m.costs[key] ?? null,
  }))
}

export interface HedgeYearRow {
  year: string
  spot: number
  budget: number
  policy: number | null
}

export function yearlyChartRows(years: HedgeYear[], key: string): HedgeYearRow[] {
  return years.map((y) => ({
    year: String(y.year),
    spot: y.spot,
    budget: y.budget,
    policy: y.costs[key] ?? null,
  }))
}

export type PolicyMetric = 'mean_cost' | 'std_cost' | 'max_cost' | 'max_year_vs_budget'

/** Policies sorted ascending on a metric (lower is better for all four); nulls last. */
export function rankPolicies(policies: HedgePolicy[], metric: PolicyMetric): HedgePolicy[] {
  return [...policies].sort((a, b) => {
    const x = a[metric]
    const y = b[metric]
    if (x == null && y == null) return 0
    if (x == null) return 1
    if (y == null) return -1
    return x - y
  })
}

export interface HedgeHeadline {
  extraCost: number // policy mean cost minus spot mean cost, EUR/MWh
  stdPolicy: number
  stdSpot: number
  stdCutPct: number // share of the spot dispersion removed, %
  budgetMissPolicy: number | null
  budgetMissSpot: number | null
}

/** The comparison the page leads with: what the policy paid for, and what it bought. */
export function headline(policies: HedgePolicy[], key: string): HedgeHeadline | null {
  const p = policies.find((x) => x.policy === key)
  const s = policies.find((x) => x.policy === 'spot')
  if (!p || !s || p.mean_cost == null || s.mean_cost == null) return null
  if (p.std_cost == null || s.std_cost == null) return null
  return {
    extraCost: p.mean_cost - s.mean_cost,
    stdPolicy: p.std_cost,
    stdSpot: s.std_cost,
    stdCutPct: s.std_cost > 0 ? (1 - p.std_cost / s.std_cost) * 100 : 0,
    budgetMissPolicy: p.max_year_vs_budget,
    budgetMissSpot: s.max_year_vs_budget,
  }
}
