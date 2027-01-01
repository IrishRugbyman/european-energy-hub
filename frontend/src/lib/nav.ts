// Site map and the pure logic behind the header nav and the command palette.
// No React or icon imports here, so vitest can run it in node; icons are mapped in the
// component (components/nav/SiteNav.tsx) by route.

export type NavGroupId = 'EU' | 'US' | 'Tools'

export interface NavItem {
  to: string
  label: string
  group: NavGroupId
  desc: string
  keywords: string[]
}

export const NAV_GROUPS: { id: NavGroupId; heading: string; short: string }[] = [
  { id: 'EU', heading: 'Europe', short: 'Europe' },
  { id: 'US', heading: 'United States', short: 'US' },
  { id: 'Tools', heading: 'Tools', short: 'Tools' },
]

export const NAV_ITEMS: NavItem[] = [
  { to: '/brief', label: 'Brief', group: 'EU', desc: 'What moved since yesterday, the unusual moves first', keywords: ['daily', 'today', 'summary', 'moves', 'news', 'digest'] },
  { to: '/gas', label: 'EU Gas', group: 'EU', desc: 'Storage by country, LNG, pipeline flows', keywords: ['agsi', 'storage', 'lng', 'entsog', 'ttf'] },
  { to: '/power', label: 'EU Power', group: 'EU', desc: 'Day-ahead prices and generation map', keywords: ['day-ahead', 'map', 'entso-e', 'bidding zone', 'price'] },
  { to: '/generation', label: 'Generation', group: 'EU', desc: 'Fuel mix, renewables, capacity factors', keywords: ['wind', 'solar', 'nuclear', 'mix', 'renewable'] },
  { to: '/spreads', label: 'Spreads', group: 'EU', desc: 'Clean spark, dark and fuel-switching spreads', keywords: ['css', 'cds', 'spark', 'dark', 'signal'] },
  { to: '/prices', label: 'Prices', group: 'EU', desc: 'TTF, EUA, coal, Henry Hub and the TTF curve', keywords: ['ttf', 'eua', 'carbon', 'coal', 'curve', 'forward'] },
  { to: '/imbalance', label: 'Imbalance', group: 'EU', desc: 'German reBAP imbalance prices', keywords: ['rebap', 'balancing', 'nrv', 'germany'] },
  { to: '/us-gas', label: 'US Gas', group: 'US', desc: 'EIA weekly storage by region', keywords: ['eia', 'storage', 'henry hub'] },
  { to: '/us-power', label: 'US Power', group: 'US', desc: 'Generation mix by ISO', keywords: ['ercot', 'caiso', 'pjm', 'iso', 'eia'] },
  { to: '/us-plants', label: 'US Plants', group: 'US', desc: 'Gas-fired power plant fleet', keywords: ['ccgt', 'eia-860', 'plants', 'fleet'] },
  { to: '/pricing', label: 'Pricing', group: 'Tools', desc: 'Option pricers and Greeks', keywords: ['black-scholes', 'greeks', 'heston', 'spread option', 'asian', 'digital'] },
  { to: '/vol-surface', label: 'Vol Surface', group: 'Tools', desc: 'Parametric implied volatility surface', keywords: ['volatility', 'smile', 'skew', 'surface'] },
  { to: '/hedge', label: 'Hedging', group: 'Tools', desc: 'TTF hedging-policy backtest', keywords: ['hedge', 'tranches', 'budget', 'collar', 'consumer', 'industrial'] },
  { to: '/track-record', label: 'Track record', group: 'Tools', desc: 'Live forecasts of German power prices and US gas storage, scored when the outcome is known', keywords: ['forecast', 'battery', 'pnl', 'arbitrage', 'gas storage', 'eia', 'desk', 'crps', 'pinball', 'ledger', 'backtest', 'quantile', 'day-ahead'] },
]

export function itemsOf(group: NavGroupId): NavItem[] {
  return NAV_ITEMS.filter((i) => i.group === group)
}

/** The nav item a pathname belongs to: exact route or a sub-path of it. `/` has none. */
export function activeItem(pathname: string): NavItem | null {
  const path = pathname.replace(/\/+$/, '') || '/'
  return NAV_ITEMS.find((i) => path === i.to || path.startsWith(`${i.to}/`)) ?? null
}

/**
 * Command-palette ranking. Every whitespace-separated term must match somewhere (label,
 * description, keywords, group heading). Score: label prefix 100, word-in-label prefix 60,
 * label substring 40, keyword prefix 30, description or group substring 10, per term.
 * Ties keep site-map order. An empty query returns the whole site map.
 */
export function searchNav(query: string, items: NavItem[] = NAV_ITEMS): NavItem[] {
  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean)
  if (!terms.length) return items
  const scored: { item: NavItem; score: number; order: number }[] = []
  items.forEach((item, order) => {
    const label = item.label.toLowerCase()
    const words = label.split(/[\s-]+/)
    const group = NAV_GROUPS.find((g) => g.id === item.group)?.heading.toLowerCase() ?? ''
    const desc = item.desc.toLowerCase()
    let total = 0
    for (const t of terms) {
      let s = 0
      if (label.startsWith(t)) s = 100
      else if (words.some((w) => w.startsWith(t))) s = 60
      else if (label.includes(t)) s = 40
      else if (item.keywords.some((k) => k.toLowerCase().startsWith(t))) s = 30
      else if (desc.includes(t) || group.includes(t) || item.keywords.some((k) => k.toLowerCase().includes(t))) s = 10
      if (s === 0) return
      total += s
    }
    scored.push({ item, score: total, order })
  })
  return scored.sort((a, b) => b.score - a.score || a.order - b.order).map((s) => s.item)
}

/** Next index for arrow-key navigation in a list of n items, wrapping at both ends. */
export function cycleIndex(current: number, delta: number, n: number): number {
  if (n <= 0) return -1
  return (((current + delta) % n) + n) % n
}
