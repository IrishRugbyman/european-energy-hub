import type { DivergenceLatestRow } from './api'

export interface WidestBorder {
  cheap: string
  dear: string
  /** Always positive: how much dearer `dear` is, EUR/MWh. */
  spread: number
  from: string
  to: string
}

/** The neighbouring pair with the largest day-ahead price gap, or null when none reaches `min`. */
export function widestBorder(rows: DivergenceLatestRow[], min = 2): WidestBorder | null {
  let best: WidestBorder | null = null
  for (const r of rows) {
    const d = r.diff_eur_mwh
    if (d == null || Math.abs(d) < min || (best && Math.abs(d) <= best.spread)) continue
    // diff is from - to
    const [cheap, dear] = d > 0 ? [r.to_zone, r.from_zone] : [r.from_zone, r.to_zone]
    best = { cheap, dear, spread: Math.abs(d), from: r.from_zone, to: r.to_zone }
  }
  return best
}
