// Choropleth fill for the unified EU map, one function per MapMetric. Moved out of
// EuroMap.tsx so the component file exports only components (react-refresh) and the
// colour logic sits with the other ramps in lib/.
import {
  powerPriceColor,
  dayRangeColor,
  negHoursColor,
  pctRankColor,
  renewablePctColor,
  dominantFuelColor,
  carbonIntensityColor,
  computeCarbonIntensity,
  noPriceFillFor,
  type MapMetric,
} from './scales'
import type { PowerLatestRow, GenMapItem } from './api'


// Wind CF: low = red (wind drought -> gas fills gap), high = green
function windCfColor(cf: number | null | undefined): string {
  if (cf == null) return '#374151'
  const p = cf // 0-1 fraction
  if (p < 0.05) return '#b91c1c'  // < 5% - severe drought
  if (p < 0.10) return '#dc2626'
  if (p < 0.15) return '#f97316'
  if (p < 0.20) return '#f59e0b'
  if (p < 0.25) return '#a3a300'
  if (p < 0.35) return '#4ade80'
  if (p < 0.45) return '#22c55e'
  return '#16a34a'                // > 45% - strong wind
}

// Solar CF: grey (no sun/winter) to gold (peak summer)
function solarCfColor(cf: number | null | undefined): string {
  if (cf == null) return '#374151'
  const p = cf
  if (p < 0.02) return '#374151'  // essentially zero (night/winter)
  if (p < 0.05) return '#44403c'
  if (p < 0.08) return '#78350f'
  if (p < 0.12) return '#92400e'
  if (p < 0.16) return '#b45309'
  if (p < 0.20) return '#d97706'
  if (p < 0.24) return '#f59e0b'
  return '#fbbf24'                // > 24% - peak summer irradiance
}

// Hydro fill: diverging red (drought) -> grey (avg) -> blue (high fill)
// Input: vs_avg5_pct (e.g. -15 means 15% below 5yr avg)
function hydroFillColor(vsAvg: number | null | undefined): string {
  if (vsAvg == null) return '#374151'  // no data
  if (vsAvg <= -30) return '#7f1d1d'
  if (vsAvg <= -20) return '#b91c1c'
  if (vsAvg <= -10) return '#ef4444'
  if (vsAvg <= -5)  return '#f87171'
  if (vsAvg <   5)  return '#6b7280'  // near-average band
  if (vsAvg <  10)  return '#60a5fa'
  if (vsAvg <  20)  return '#3b82f6'
  if (vsAvg <  30)  return '#1d4ed8'
  return '#1e3a8a'  // > +30%
}

function computeDominantFuel(item: GenMapItem | undefined): string | null {
  if (!item) return null
  const fuels: [string, number | null][] = [
    ['solar', item.solar_mw], ['wind', item.wind_mw], ['hydro', item.hydro_mw],
    ['gas', item.gas_mw], ['coal', item.coal_mw], ['nuclear', item.nuclear_mw],
    ['biomass', item.biomass_mw], ['geothermal', item.geothermal_mw],
    ['oil', item.oil_mw], ['other', item.other_mw],
  ]
  const valid = fuels.filter(([, v]) => v != null && v > 0) as [string, number][]
  if (valid.length === 0) return null
  return valid.reduce((a, b) => (a[1] > b[1] ? a : b))[0]
}

export function zoneColor(
  metric: MapMetric,
  power: PowerLatestRow | undefined,
  gen: GenMapItem | undefined,
  hydroVsAvg?: number | null,
  zone?: string,
): string {
  // A zone with no market price is not a zone with a missing price. Give it its own fill
  // (paired with a dashed stroke in zoneStyle) so it never reads as a data gap.
  const noPrice = noPriceFillFor(metric, zone)
  if (noPrice) return noPrice
  switch (metric) {
    case 'price':             return powerPriceColor(power?.base_eur)
    case 'range':             return dayRangeColor(power?.day_range_eur)
    case 'neg_hours':         return negHoursColor(power?.neg_hours)
    case 'pct_rank':          return pctRankColor(power?.pct_rank_2yr)
    case 'renewable':         return renewablePctColor(gen?.renewable_pct)
    case 'dominant_fuel':     return dominantFuelColor(computeDominantFuel(gen))
    case 'carbon_intensity':  return carbonIntensityColor(computeCarbonIntensity(gen))
    case 'wind_cf':           return windCfColor(gen?.wind_cf)
    case 'solar_cf':          return solarCfColor(gen?.solar_cf)
    case 'hydro_fill':        return hydroFillColor(hydroVsAvg)
  }
}
