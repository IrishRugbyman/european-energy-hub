// US gas storage choropleth ramps (moved from USGasMap.tsx).
import type { UsStorageLatestRow } from './api'

export type UsGasColorMode = 'vs-avg' | 'implied-fill'

// vs 5yr avg % -> color. Diverging: deep red (deficit) -> grey (neutral) -> deep green (surplus).
export function vsAvgColor(pct: number | null | undefined): string {
  if (pct == null) return '#374151'
  if (pct <= -20) return '#7f1d1d'
  if (pct <= -10) return '#b91c1c'
  if (pct <= -5)  return '#d97706'
  if (pct <= -2)  return '#ca8a04'
  if (pct <=  2)  return '#4b5563'
  if (pct <=  5)  return '#4d7c0f'
  if (pct <= 10)  return '#16a34a'
  return '#15803d'
}

// Implied fill % (current vs 5yr max) -> color. Same scale as EU gas fill.
export function impliedFillColor(pct: number | null | undefined): string {
  if (pct == null) return '#374151'
  const v = Math.max(0, Math.min(100, pct))
  if (v < 40)  return '#7f1d1d'
  if (v < 55)  return '#b91c1c'
  if (v < 70)  return '#d97706'
  if (v < 80)  return '#ca8a04'
  if (v < 88)  return '#65a30d'
  if (v < 95)  return '#16a34a'
  return '#15803d'
}

export function resolveColor(row: UsStorageLatestRow | undefined, mode: UsGasColorMode): string {
  if (!row) return '#374151'
  return mode === 'implied-fill'
    ? impliedFillColor(row.implied_fill_pct)
    : vsAvgColor(row.vs_avg5_pct)
}
