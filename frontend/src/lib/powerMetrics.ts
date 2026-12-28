/** The metrics of the /power map: names, legends, and the number written on each zone. */
import type { GenMapItem, PowerLatestRow } from './api'
import { FUEL_PALETTE, carbonIntensityColor, computeCarbonIntensity, renewablePctColor, type MapMetric } from './scales'

export type MetricConfig = {
  label: string
  /** Names the map above it. */
  heading: string
  /** Of the legend. */
  title: string
  items: { label: string; color: string }[]
}

export const METRIC_CONFIG: Record<MapMetric, MetricConfig> = {
  price: {
    heading: 'Day-ahead price',
    label: 'Price',
    title: '€/MWh',
    // The price classes follow the day on screen: lib/priceView.ts priceScale.
    items: [],
  },
  range: {
    heading: 'Highest minus lowest hour',
    label: 'Range',
    title: 'Intraday range (€/MWh)',
    items: [
      { label: '< 20',    color: '#1e293b' },
      { label: '20-40',   color: '#4c1d95' },
      { label: '40-60',   color: '#6d28d9' },
      { label: '60-80',   color: '#7c3aed' },
      { label: '80-100',  color: '#8b5cf6' },
      { label: '100-150', color: '#a78bfa' },
      { label: '> 150',   color: '#c4b5fd' },
      { label: 'no data', color: '#374151' },
    ],
  },
  neg_hours: {
    heading: 'Hours below zero',
    label: 'Neg hrs',
    title: 'Negative-price hours',
    items: [
      { label: '0',    color: '#374151' },
      { label: '1',    color: '#ca8a04' },
      { label: '2-3',  color: '#d97706' },
      { label: '4-7',  color: '#ea580c' },
      { label: '8-11', color: '#b91c1c' },
      { label: '12+',  color: '#7f1d1d' },
    ],
  },
  pct_rank: {
    heading: 'Price rank over 2 years',
    label: '2yr rank',
    title: '2yr price rank',
    items: [
      { label: '< 10th (cheap)', color: '#1d4ed8' },
      { label: '10-25th',        color: '#0369a1' },
      { label: '25-40th',        color: '#0e7490' },
      { label: '40-60th (mid)',  color: '#15803d' },
      { label: '60-75th',        color: '#65a30d' },
      { label: '75-90th',        color: '#d97706' },
      { label: '> 90th (dear)',  color: '#b91c1c' },
      { label: 'no data',        color: '#374151' },
    ],
  },
  renewable: {
    heading: 'Renewable share',
    label: 'Renewable %',
    title: 'Renewable %',
    items: [
      { label: '80-100%', color: renewablePctColor(90) },
      { label: '60-80%',  color: renewablePctColor(70) },
      { label: '40-60%',  color: renewablePctColor(50) },
      { label: '20-40%',  color: renewablePctColor(30) },
      { label: '0-20%',   color: renewablePctColor(10) },
      { label: 'no data', color: '#374151' },
    ],
  },
  dominant_fuel: {
    heading: 'Largest source',
    label: 'Dom. fuel',
    title: 'Dominant fuel',
    items: [
      { label: 'nuclear',    color: FUEL_PALETTE.nuclear },
      { label: 'wind',       color: FUEL_PALETTE.wind },
      { label: 'hydro',      color: FUEL_PALETTE.hydro },
      { label: 'solar',      color: FUEL_PALETTE.solar },
      { label: 'gas',        color: FUEL_PALETTE.gas },
      { label: 'coal',       color: FUEL_PALETTE.coal },
      { label: 'biomass',    color: FUEL_PALETTE.biomass },
      { label: 'geothermal', color: FUEL_PALETTE.geothermal },
      { label: 'oil',        color: FUEL_PALETTE.oil },
      { label: 'no data',    color: '#374151' },
    ],
  },
  carbon_intensity: {
    heading: 'Carbon intensity',
    label: 'Carbon',
    title: 'Carbon intensity (gCO₂/kWh)',
    items: [
      { label: '< 50 (clean)',  color: carbonIntensityColor(30) },
      { label: '50-100',        color: carbonIntensityColor(75) },
      { label: '100-200',       color: carbonIntensityColor(150) },
      { label: '200-300',       color: carbonIntensityColor(250) },
      { label: '300-400',       color: carbonIntensityColor(350) },
      { label: '400-500',       color: carbonIntensityColor(450) },
      { label: '> 500 (dirty)', color: carbonIntensityColor(550) },
      { label: 'no data',       color: '#374151' },
    ],
  },
  wind_cf: {
    heading: 'Wind capacity used',
    label: 'Wind CF',
    title: 'Wind capacity factor',
    items: [
      { label: '< 5% (drought)',  color: '#b91c1c' },
      { label: '5-10%',           color: '#dc2626' },
      { label: '10-15%',          color: '#f97316' },
      { label: '15-20%',          color: '#f59e0b' },
      { label: '20-25%',          color: '#a3a300' },
      { label: '25-35%',          color: '#4ade80' },
      { label: '35-45%',          color: '#22c55e' },
      { label: '> 45% (strong)',  color: '#16a34a' },
      { label: 'no data',         color: '#374151' },
    ],
  },
  solar_cf: {
    heading: 'Solar capacity used',
    label: 'Solar CF',
    title: 'Solar capacity factor',
    items: [
      { label: '< 2% (dark)',    color: '#374151' },
      { label: '2-5%',           color: '#44403c' },
      { label: '5-8%',           color: '#78350f' },
      { label: '8-12%',          color: '#92400e' },
      { label: '12-16%',         color: '#b45309' },
      { label: '16-20%',         color: '#d97706' },
      { label: '20-24%',         color: '#f59e0b' },
      { label: '> 24% (bright)', color: '#fbbf24' },
      { label: 'no data',        color: '#374151' },
    ],
  },
  hydro_fill: {
    heading: 'Reservoirs against the 5-year average',
    label: 'Hydro',
    title: 'Reservoir fill vs 5yr avg',
    items: [
      { label: '>+30%',          color: '#1e3a8a' },
      { label: '+5 to +30%',     color: '#3b82f6' },
      { label: '±5% (avg)',      color: '#6b7280' },
      { label: '-5 to -30%',     color: '#ef4444' },
      { label: '<-30%',          color: '#7f1d1d' },
      { label: 'no data',        color: '#374151' },
    ],
  },
}

export const PRICE_METRICS: MapMetric[] = ['price', 'range', 'neg_hours', 'pct_rank']
export const GEN_METRICS: MapMetric[] = ['renewable', 'dominant_fuel', 'carbon_intensity', 'wind_cf', 'solar_cf', 'hydro_fill']

/** The number on a zone, or null when the metric is not a number or the zone has none. */
export function zoneLabel(
  metric: MapMetric,
  price: number | null | undefined,
  power: PowerLatestRow | undefined,
  gen: GenMapItem | undefined,
  hydroVsAvg: number | null | undefined,
): string | null {
  const n = (v: number | null | undefined, suffix = '') => (v == null ? null : `${Math.round(v) + 0}${suffix}`)
  switch (metric) {
    case 'price': return n(price)
    case 'range': return n(power?.day_range_eur)
    case 'neg_hours': return power?.neg_hours ? `${power.neg_hours}h` : null
    case 'pct_rank': return n(power?.pct_rank_2yr)
    case 'renewable': return n(gen?.renewable_pct, '%')
    case 'carbon_intensity': return n(computeCarbonIntensity(gen))
    case 'wind_cf': return n(gen?.wind_cf == null ? null : gen.wind_cf * 100, '%')
    case 'solar_cf': return n(gen?.solar_cf == null ? null : gen.solar_cf * 100, '%')
    case 'hydro_fill': return hydroVsAvg == null ? null : `${hydroVsAvg > 0 ? '+' : ''}${n(hydroVsAvg, '%')}`
    case 'dominant_fuel': return null
  }
}
