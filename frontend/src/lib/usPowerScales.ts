// US power choropleth ramps and the renewable-share helper (moved from USPowerMap.tsx).
import type { UsPowerRegionLatest } from './api'

export type UsPowerColorMode = 'ng-pct' | 're-pct' | 'total-mwh'

const RE_FUELS = new Set(['WND', 'SUN', 'WAT'])

export function computeRePct(region: UsPowerRegionLatest): number {
  if (region.total_mwh <= 0) return 0
  const reMwh = region.fuels
    .filter((f) => RE_FUELS.has(f.fueltype))
    .reduce((s, f) => s + f.value_mwh, 0)
  return (100 * reMwh) / region.total_mwh
}

// NG% color: green (low gas) -> amber -> red (high gas, like FL at ~81%)
export function ngPctColor(pct: number | null | undefined): string {
  if (pct == null) return '#374151'
  if (pct < 20)  return '#15803d'  // deep green
  if (pct < 35)  return '#16a34a'
  if (pct < 45)  return '#65a30d'
  if (pct < 55)  return '#ca8a04'
  if (pct < 65)  return '#d97706'
  if (pct < 75)  return '#b91c1c'
  return '#7f1d1d'                  // deep red (Florida/very gas-heavy)
}

// RE% color: grey (low RE) -> green (high RE)
export function rePctColor(pct: number | null | undefined): string {
  if (pct == null) return '#374151'
  if (pct < 10)  return '#374151'
  if (pct < 20)  return '#1d4ed8'
  if (pct < 30)  return '#2563eb'
  if (pct < 40)  return '#65a30d'
  if (pct < 55)  return '#16a34a'
  if (pct < 70)  return '#15803d'
  return '#064e3b'  // deep green (very high RE, e.g. NW hydro)
}

// Total MWh color: blue gradient by generation scale
export function totalMwhColor(mwh: number | null | undefined): string {
  if (mwh == null || mwh <= 0) return '#374151'
  if (mwh < 10000)  return '#1e3a5f'
  if (mwh < 20000)  return '#1d4ed8'
  if (mwh < 35000)  return '#2563eb'
  if (mwh < 55000)  return '#3b82f6'
  if (mwh < 80000)  return '#60a5fa'
  if (mwh < 110000) return '#93c5fd'
  return '#bfdbfe'  // pale blue (largest regions, MISO/MIDA)
}

export function resolveColor(region: UsPowerRegionLatest | undefined, mode: UsPowerColorMode): string {
  if (!region) return '#374151'
  if (mode === 'ng-pct') return ngPctColor(region.ng_pct)
  if (mode === 're-pct') return rePctColor(computeRePct(region))
  return totalMwhColor(region.total_mwh)
}
