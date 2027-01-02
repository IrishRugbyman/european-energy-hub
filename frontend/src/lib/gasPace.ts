import { longDay } from '@/lib/brief'
import type { GasPaceStats } from '@/lib/api'

type Window = Pick<GasPaceStats, 'target_pct' | 'window_start' | 'window_end' | 'window_best_pct' | 'window_best_day'>

/** The EU storage rule, in the words of Regulation (EU) 2017/1938 as amended in 2025. */
export const STORAGE_RULE =
  'EU rule: stores must reach 90% on any one day between 1 October and 1 December. ' +
  'Each country may fall short by 10 points or more when filling is difficult.'

/** How the latest 1 October to 1 December window went, or null when no day of it is known. */
export function windowResult(p: Window): string | null {
  if (p.window_best_pct == null || p.window_best_day == null) return null
  const met = p.window_best_pct >= p.target_pct
  return `${p.window_start.slice(0, 4)}: ${met ? 'met' : 'not met'}, ${p.window_best_pct.toFixed(1)}% at most, on ${longDay(p.window_best_day)}`
}
