import { describe, expect, it } from 'vitest'
import type { HedgeMonth, HedgePolicy } from './api'
import { headline, monthlyChartRows, policyKey, rankPolicies } from './hedge'

const pol = (policy: string, o: Partial<HedgePolicy> = {}): HedgePolicy => ({
  policy,
  family: policy === 'spot' ? 'spot' : 'ladder',
  horizon_m: 0,
  ratio: 1,
  label: policy,
  mean_cost: null,
  std_cost: null,
  max_cost: null,
  min_cost: null,
  vs_spot: null,
  max_year_vs_budget: null,
  mean_year_vs_budget: null,
  n_months: 48,
  ...o,
})

describe('policyKey', () => {
  it('builds ladder keys with horizon and ratio', () => {
    expect(policyKey('ladder', 24, 100)).toBe('ladder_24_100')
  })
  it('ignores the horizon for the budget family', () => {
    expect(policyKey('budget', 24, 75)).toBe('budget_75')
  })
})

describe('monthlyChartRows', () => {
  const months: HedgeMonth[] = [
    { delivery_month: '2023-01-01', spot: 83.8, budget: 167.8, costs: { spot: 83.8, ladder_3_100: 147.3 } },
    { delivery_month: '2023-02-01', spot: 55.0, budget: 167.8, costs: { spot: 55.0 } },
  ]
  it('maps the selected policy and keeps a missing cost null, not zero', () => {
    const rows = monthlyChartRows(months, 'ladder_3_100')
    expect(rows[0]).toEqual({ month: '2023-01', spot: 83.8, budget: 167.8, policy: 147.3 })
    expect(rows[1].policy).toBeNull()
  })
  it('returns an empty array for no months', () => {
    expect(monthlyChartRows([], 'spot')).toEqual([])
  })
})

describe('rankPolicies', () => {
  it('sorts ascending and puts nulls last', () => {
    const ranked = rankPolicies(
      [pol('a', { std_cost: 20 }), pol('b'), pol('c', { std_cost: 10 })],
      'std_cost',
    )
    expect(ranked.map((p) => p.policy)).toEqual(['c', 'a', 'b'])
  })
  it('does not mutate its input', () => {
    const input = [pol('a', { mean_cost: 2 }), pol('b', { mean_cost: 1 })]
    rankPolicies(input, 'mean_cost')
    expect(input[0].policy).toBe('a')
  })
})

describe('headline', () => {
  const policies = [
    pol('spot', { mean_cost: 42.5, std_cost: 15.9, max_year_vs_budget: 124.4 }),
    pol('ladder_24_100', { mean_cost: 52.2, std_cost: 15.8, max_year_vs_budget: 95.2 }),
    pol('ladder_24_50', { mean_cost: 47.4, std_cost: 10.5, max_year_vs_budget: 109.8 }),
  ]
  it('computes the extra cost and the share of dispersion removed', () => {
    const h = headline(policies, 'ladder_24_50')!
    expect(h.extraCost).toBeCloseTo(4.9, 10)
    expect(h.stdCutPct).toBeCloseTo((1 - 10.5 / 15.9) * 100, 10)
    expect(h.budgetMissSpot).toBe(124.4)
  })
  it('is zero for spot against itself', () => {
    const h = headline(policies, 'spot')!
    expect(h.extraCost).toBe(0)
    expect(h.stdCutPct).toBe(0)
  })
  it('returns null for an unknown policy or missing statistics', () => {
    expect(headline(policies, 'ladder_99_100')).toBeNull()
    expect(headline([pol('spot'), pol('x')], 'x')).toBeNull()
  })
  it('guards a zero spot dispersion instead of dividing by zero', () => {
    const flat = [pol('spot', { mean_cost: 80, std_cost: 0 }), pol('x', { mean_cost: 90, std_cost: 0 })]
    expect(headline(flat, 'x')!.stdCutPct).toBe(0)
  })
})
