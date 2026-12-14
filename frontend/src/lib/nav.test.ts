import { describe, expect, it } from 'vitest'
import { activeItem, cycleIndex, itemsOf, NAV_GROUPS, NAV_ITEMS, searchNav } from './nav'

describe('site map', () => {
  it('has unique routes and every item in a known group', () => {
    const routes = NAV_ITEMS.map((i) => i.to)
    expect(new Set(routes).size).toBe(routes.length)
    const groups = new Set(NAV_GROUPS.map((g) => g.id))
    expect(NAV_ITEMS.every((i) => groups.has(i.group))).toBe(true)
  })
  it('keeps every group non-empty', () => {
    for (const g of NAV_GROUPS) expect(itemsOf(g.id).length).toBeGreaterThan(0)
  })
})

describe('activeItem', () => {
  it('matches an exact route', () => {
    expect(activeItem('/hedge')?.label).toBe('Hedging')
  })
  it('matches a trailing slash and a sub-path', () => {
    expect(activeItem('/spreads/')?.to).toBe('/spreads')
    expect(activeItem('/pricing/heston')?.to).toBe('/pricing')
  })
  it('does not confuse a route with a longer sibling sharing its prefix', () => {
    // '/us-gas' must not be claimed by a hypothetical '/us' and '/gas' must not match '/gasoline'
    expect(activeItem('/gasoline')).toBeNull()
    expect(activeItem('/us-gas')?.to).toBe('/us-gas')
  })
  it('gives the home page and unknown paths no item', () => {
    expect(activeItem('/')).toBeNull()
    expect(activeItem('')).toBeNull()
    expect(activeItem('/nope')).toBeNull()
  })
})

describe('searchNav', () => {
  it('returns the full site map for an empty query', () => {
    expect(searchNav('   ')).toEqual(NAV_ITEMS)
  })
  it('ranks a label prefix above a keyword hit', () => {
    // 'pr' starts 'Prices' and 'Pricing'; 'power' has 'price' as a keyword only
    const out = searchNav('pr').map((i) => i.to)
    expect(out.slice(0, 2)).toEqual(['/prices', '/pricing'])
    expect(out).toContain('/power')
    expect(out.indexOf('/power')).toBeGreaterThan(1)
  })
  it('finds a page by keyword', () => {
    expect(searchNav('rebap')[0].to).toBe('/imbalance')
    expect(searchNav('eua')[0].to).toBe('/prices')
  })
  it('requires every term to match', () => {
    // US Plants also matches ('Gas-fired' in its description) but ranks below the label hit
    expect(searchNav('us gas').map((i) => i.to)).toEqual(['/us-gas', '/us-plants', '/track-record'])
    expect(searchNav('gas zzz')).toEqual([])
  })
  it('matches a word inside a multi-word label', () => {
    expect(searchNav('surf')[0].to).toBe('/vol-surface')
  })
  it('is case-insensitive', () => {
    expect(searchNav('HEDG')[0].to).toBe('/hedge')
  })
})

describe('cycleIndex', () => {
  it('wraps forwards and backwards', () => {
    expect(cycleIndex(2, 1, 3)).toBe(0)
    expect(cycleIndex(0, -1, 3)).toBe(2)
    expect(cycleIndex(-1, 1, 3)).toBe(0)
  })
  it('returns -1 for an empty list', () => {
    expect(cycleIndex(0, 1, 0)).toBe(-1)
  })
})
