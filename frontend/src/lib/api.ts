import { errorMessageFromBody } from '@/lib/apiError'

const BASE = '/api'

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json() as Promise<T>
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(errorMessageFromBody(res.status, await res.text().catch(() => '')))
  return res.json() as Promise<T>
}

export interface StorageLatestRow {
  country: string
  gas_day: string
  full_pct: number | null
  d7_pct: number | null
  vs_avg5_pct: number | null
  yoy_pct: number | null
  injection: number | null
  withdrawal: number | null
  working_gas_volume: number | null
}

export interface GasMapResponse {
  as_of: string
  rows: StorageLatestRow[]
  pipeline_offline_bcm: number | null
}

export interface StorageFacilityItem {
  id: string
  name: string
  operator: string | null
  country: string
  lat: number
  lon: number
  capacity_twh: number | null
  fill_pct: number | null
}

export interface StorageFacilitiesResponse {
  facilities: StorageFacilityItem[]
}

export interface GasPacePoint {
  gas_day: string
  full_pct: number | null
  avg5: number | null
  projected: number | null
  net_inj_gwh_d: number | null
  seas_inj_avg: number | null
  seas_inj_p25: number | null
  seas_inj_p75: number | null
}

export interface GasPaceStats {
  country: string
  season: 'injection' | 'withdrawal'
  current_pct: number | null
  current_date: string
  target_date: string
  target_pct: number
  days_to_target: number
  pct_gap: number | null
  required_gwh_per_day: number | null
  current_rate_gwh_per_day: number | null
  days_at_current_rate: number | null
  on_track: boolean | null
  seasonal_inj_avg_gwh_d: number | null
  seasonal_inj_p25_gwh_d: number | null
  seasonal_inj_p75_gwh_d: number | null
  window_start: string
  window_end: string
  window_best_pct: number | null
  window_best_day: string | null
  history: GasPacePoint[]
}

export interface GasPaceResponse {
  eu: GasPaceStats
}

export interface CountryPaceRow {
  country: string
  current_pct: number | null
  current_rate_gwh_per_day: number | null
  required_gwh_per_day: number | null
  pct_gap: number | null
  on_track: boolean | null
}

export interface GasPaceCountriesResponse {
  season: 'injection' | 'withdrawal'
  target_date: string
  rows: CountryPaceRow[]
}

export interface SeasonalPoint {
  gas_day: string
  full_pct: number | null
  injection: number | null
  withdrawal: number | null
}

export interface SeasonalBandPoint {
  doy: number
  avg5: number | null
  min5: number | null
  max5: number | null
}

export interface GasDoyPoint {
  doy: number
  full_pct: number | null
}

export interface GasYearTrack {
  year: number
  data: GasDoyPoint[]
}

export interface GasCountryResponse {
  country: string
  latest: StorageLatestRow | null
  current_year: SeasonalPoint[]
  prior_year: SeasonalPoint[]
  seasonal_band: SeasonalBandPoint[]
  yearly_tracks: GasYearTrack[]
  pace: GasPaceStats | null
}

export interface SourceFreshness {
  dataset: string
  source: string
  label: string
  latest: string | null
  age_days: number | null
  max_lag_days: number
  stale: boolean
  behind: { name: string; latest: string; age_days: number }[]
}

export interface MetaResponse {
  gas_countries: string[]
  gas_refreshed_at: string | null
  power_zones: string[]
  power_refreshed_at: string | null
  spreads_refreshed_at: string | null
  imbalance_refreshed_at: string | null
  freshness: SourceFreshness[]
  freshness_error: string | null
}

export interface LngLatestRow {
  country: string
  gas_day: string
  inventory_gwh: number | null
  sendout_gwh: number | null
  dtmi_gwh: number | null
  dtrs_gwh: number | null
  fill_pct: number | null
  sendout_util_pct: number | null
  d7_sendout_gwh: number | null
  vs_avg5_sendout: number | null
  avg5_sendout: number | null
}

export interface LngMapResponse {
  rows: LngLatestRow[]
}

export interface LngTrendPoint {
  gas_day: string
  sendout_gwh: number | null
  fill_pct: number | null
  avg5_sendout: number | null
}

export interface LngSeasonalPoint {
  doy: number
  avg5_sendout: number | null
  min5_sendout: number | null
  max5_sendout: number | null
  avg5_fill: number | null
  min5_fill: number | null
  max5_fill: number | null
}

export interface LngHistoryPoint {
  gas_day: string
  sendout_gwh: number | null
  fill_pct: number | null
  inventory_gwh: number | null
}

export interface LngCountryResponse {
  country: string
  latest: LngLatestRow | null
  history: LngHistoryPoint[]
  seasonal: LngSeasonalPoint[]
  trend: LngTrendPoint[]
}

export interface NuclearCountryRow {
  zone: string
  gen_date: string
  nuclear_mw: number
  avg5_mw: number | null
  min5_mw: number | null
  max5_mw: number | null
  vs_avg5_pct: number | null
  util_pct: number | null
  installed_mw: number | null
}

export interface NuclearFrTrendPoint {
  gen_date: string
  nuclear_mw: number | null
  avg5_nuclear_mw: number | null
  fr_de_spread: number | null
}

export interface NuclearScatterPoint {
  gen_date: string
  nuclear_mw: number | null
  fr_de_spread: number | null
}

export interface NuclearTrackerResponse {
  country_latest: NuclearCountryRow[]
  fr_trend: NuclearFrTrendPoint[]
  fr_scatter: NuclearScatterPoint[]
}

export interface NuclearHeatRiskPlant {
  plant_code: string
  plant_name: string
  river: string
  capacity_mw: number
  lat: number
  lon: number
  obs_date: string | null
  temp_max_c: number | null
  avg5_temp_c: number | null
  anomaly_c: number | null
  alert_level: 'normal' | 'watch' | 'warning' | 'critical' | 'unknown'
  days_above_35_last5: number
  peak_fc_temp_c: number | null
  peak_fc_date: string | null
  fc_alert_level: 'normal' | 'watch' | 'warning' | 'critical' | 'unknown'
  implied_river_c: number | null
  river_limit_c: number | null // null where the permit was not checked
  summer_limit_c: number | null
  n_cut: number | null // past summers of the alert at this plant, in days
  n_alert: number | null
  n_hit: number | null // alerts followed by a cut
}

/** One unit held below its nominal power for the environment, from EDF's notice. */
export interface NuclearHeatCut {
  notice_id: string
  plant_code: string
  unit_name: string
  start_ts: string
  end_ts: string
  available_mw: number
  nominal_mw: number | null
}

export interface NuclearHeatRiskTrendPoint {
  plant_code: string
  river: string
  obs_date: string
  temp_max_c: number | null
  is_forecast: boolean
}

export interface NuclearHeatRiskResponse {
  plants: NuclearHeatRiskPlant[]
  trend: NuclearHeatRiskTrendPoint[]
  cuts: NuclearHeatCut[] // in force or announced, every French nuclear plant
  cuts_read_at: string | null // null: EDF's notices were not read, cuts unknown
  refreshed_at: string | null
}

export interface PowerLatestRow {
  zone: string
  price_date: string
  base_eur: number | null
  peak_eur: number | null
  vs_30d_pct: number | null
  day_range_eur: number | null
  neg_hours: number | null
  pct_rank_2yr: number | null
}

export interface PowerMapResponse {
  as_of: string
  price_date: string
  rows: PowerLatestRow[]
}

export interface PowerHourlyMapResponse {
  as_of: string | null
  /** UTC hours, "2026-12-29T17:00:00Z". */
  hours: string[]
  /** One value per entry of `hours`. */
  zones: Record<string, (number | null)[]>
}

export interface PowerHourlyPoint {
  ts: string
  price_eur_mwh: number | null
}

export interface PowerDailyPoint {
  price_date: string
  base_eur: number | null
  peak_eur: number | null
  offpeak_eur: number | null
  day_range_eur: number | null
  neg_hours: number | null
  min_eur: number | null
  max_eur: number | null
}

export interface GenerationMixRow {
  zone: string
  gen_date: string | null
  biomass: number | null
  coal: number | null
  gas: number | null
  geothermal: number | null
  hydro: number | null
  nuclear: number | null
  oil: number | null
  other: number | null
  solar: number | null
  wind: number | null
  renewable_pct: number | null
  total_mw: number | null
}

export interface GenHourlyPoint {
  ts: string
  biomass: number | null
  coal: number | null
  gas: number | null
  geothermal: number | null
  hydro: number | null
  nuclear: number | null
  oil: number | null
  other: number | null
  solar: number | null
  wind: number | null
}

export interface PowerZoneResponse {
  zone: string
  latest: PowerLatestRow | null
  hourly_recent: PowerHourlyPoint[]
  daily_history: PowerDailyPoint[]
  generation_mix: GenerationMixRow | null
  generation_hourly: GenHourlyPoint[]
  net_import_mw: number | null
  net_import_date: string | null
}

export interface GenMapItem {
  zone: string
  gen_date: string | null
  renewable_pct: number | null
  solar_mw: number | null
  wind_mw: number | null
  hydro_mw: number | null
  gas_mw: number | null
  coal_mw: number | null
  nuclear_mw: number | null
  biomass_mw: number | null
  geothermal_mw: number | null
  oil_mw: number | null
  other_mw: number | null
  total_mw: number | null
  // Optional capacity factor fields (from /api/power/cf-map)
  wind_cf?: number | null
  solar_cf?: number | null
  wind_installed_mw?: number | null
  solar_installed_mw?: number | null
}

export interface GenMapResponse {
  as_of: string | null
  zones: GenMapItem[]
  min_date: string | null
  max_date: string | null
}

export interface HydroCountryLatest {
  country: string
  week_date: string
  stored_twh: number | null
  vs_avg5_pct: number | null
  yoy_pct: number | null
  rank5yr_pct: number | null
}

export interface HydroMapResponse {
  countries: HydroCountryLatest[]
  refreshed_at: string | null
}

export interface HydroHistPoint {
  week_date: string
  stored_twh: number | null
}

export interface HydroSeasonalPoint {
  week_of_year: number
  avg5_twh: number | null
  min5_twh: number | null
  max5_twh: number | null
}

export interface HydroCountryResponse {
  country: string
  history: HydroHistPoint[]
  seasonal: HydroSeasonalPoint[]
  latest: HydroCountryLatest | null
}

export interface HydroBalanceCountry {
  country: string
  n_weeks: number
  corr: number
  corr_diff: number | null
  r2: number
  slope_eur_per_pct: number
  latest_week: string
  current_balance_pct: number
  current_price_eur: number
  fitted_price_eur: number
  residual_eur: number
}

export interface HydroBalancePoint {
  country: string
  week_date: string
  balance_pct: number
  price_eur: number
}

export interface HydroBalanceResponse {
  countries: HydroBalanceCountry[]
  series: HydroBalancePoint[]
  refreshed_at: string | null
}

export interface GenDailyPoint {
  gen_date: string
  renewable_pct: number | null
  solar: number | null
  wind: number | null
  hydro: number | null
  gas: number | null
  coal: number | null
  nuclear: number | null
  biomass: number | null
  geothermal: number | null
  oil: number | null
  other: number | null
  total_mw: number | null
}

export interface GenZoneResponse {
  zone: string
  gen_date: string | null
  renewable_pct: number | null
  total_mw: number | null
  dominant_fuel: string | null
  hourly: GenHourlyPoint[]
  daily: GenDailyPoint[]
}

export interface CapacityFactorPoint {
  gen_date: string
  wind_cf: number | null
  solar_cf: number | null
  wind_mw: number | null
  solar_mw: number | null
  wind_installed_mw: number | null
  solar_installed_mw: number | null
}

export interface GenCapacityResponse {
  zone: string
  wind_installed_mw: number | null
  solar_installed_mw: number | null
  daily: CapacityFactorPoint[]
}

/**
 * One day of island supply. Every field is nullable: days inside the EDF source gap
 * (2025-01-01 to 2026-07-19) arrive with all-null values on purpose. Do not filter them
 * out before charting - they are what makes the chart break instead of interpolating a
 * straight line across 19 months that were never published.
 */
export interface IslandDailyPoint {
  gen_date: string
  net_import_mw: number | null
  min_import_mw: number | null
  max_import_mw: number | null
  local_gen_mw: number | null
  oil_mw: number | null
  renewable_mw: number | null
  total_supply_mw: number | null
  import_share_pct: number | null
  renewable_share_pct: number | null
}

export interface IslandHourlyPoint {
  ts: string
  net_import_mw: number | null
  oil_mw: number | null
  renewable_mw: number | null
  total_supply_mw: number | null
}

export interface IslandProfilePoint {
  hour: number
  net_import_mw: number | null
  oil_mw: number | null
  renewable_mw: number | null
  import_share_pct: number | null
}

export interface IslandResponse {
  zone: string
  gen_date: string | null
  net_import_mw: number | null
  local_gen_mw: number | null
  oil_mw: number | null
  renewable_mw: number | null
  total_supply_mw: number | null
  import_share_pct: number | null
  renewable_share_pct: number | null
  max_import_mw: number | null
  peak_supply_mw: number | null
  data_start: string | null
  data_end: string | null
  gap_days: number | null
  profile_days: number | null
  daily: IslandDailyPoint[]
  hourly: IslandHourlyPoint[]
  profile: IslandProfilePoint[]
}

export interface ImbalanceHourlyPoint {
  hour: number
  avg_eur: number | null
  p25_eur: number | null
  p75_eur: number | null
  neg_pct: number | null
}

export interface ImbalanceProfileResponse {
  days: number
  rows: ImbalanceHourlyPoint[]
}

export interface ImbalanceRecentPoint {
  ts: string
  rebap_eur_mwh: number | null
}

export interface ImbalanceDailyPoint {
  price_date: string
  mean_eur: number | null
  min_eur: number | null
  max_eur: number | null
}

export interface ImbalanceLatest {
  current_ts: string
  rebap_eur_mwh: number | null
  today_mean: number | null
  today_min: number | null
  today_max: number | null
}

export interface ImbalanceResponse {
  as_of: string | null
  latest: ImbalanceLatest | null
  recent: ImbalanceRecentPoint[]
  daily: ImbalanceDailyPoint[]
}

export interface ImbalanceEstimatePoint {
  ts: string
  est_eur_mwh: number
  /** 0 = every input was there. */
  status: number
}

export interface ImbalanceEstimateDay {
  price_date: string
  mean_eur: number
  n: number
}

export interface ImbalanceEstimateGap {
  /** 'all' quarter-hours, or the 'dear' 1% by settled price. */
  scope: string
  year: number
  n: number
  median_gap: number
  mean_gap: number
  p95_gap: number
  max_gap: number
  mean_settled: number
}

export interface ImbalanceEstimateResponse {
  polled_at: string | null
  rows: ImbalanceEstimatePoint[]
  daily: ImbalanceEstimateDay[]
  gap: ImbalanceEstimateGap[]
  build_error: string | null
}

export interface SpreadsDailyPoint {
  price_date: string
  power_de: number | null
  ttf: number | null
  eua: number | null
  coal_eur_mwh: number | null
  css: number | null
  cds: number | null
  fss: number | null
  regime_threshold: string | null
  disruption_bcm: number | null
}

export interface SpreadsResponse {
  as_of: string | null
  rows: SpreadsDailyPoint[]
}

export interface PricesDailyPoint {
  price_date: string
  ttf_eur_mwh: number | null
  eua_eur_t: number | null
  coal_usd_t: number | null
  hh_usd_mmbtu: number | null
  nbp_eur_mwh: number | null
  hh_eur_mwh: number | null
}

export interface PricesResponse {
  as_of: string | null
  rows: PricesDailyPoint[]
}

export interface TtfCurvePoint {
  contract: string
  settlement: number
  tenor_type: string
}

export interface TtfCurveResponse {
  as_of: string | null
  price_date: string | null
  rows: TtfCurvePoint[]
}

export interface TtfSeasonalMonth {
  month: number
  label: string
  min: number | null
  p25: number | null
  median: number | null
  p75: number | null
  max: number | null
  current: number | null
  n_years: number
}

export interface TtfSeasonalityResponse {
  current_month: number
  months: TtfSeasonalMonth[]
}

export interface PriceRegimePoint {
  price_date: string
  ttf_vol_30d: number | null
  eua_vol_30d: number | null
  ttf_eua_corr_90d: number | null
}

export interface PriceRegimeResponse {
  rows: PriceRegimePoint[]
}

export interface BorderFlowRow {
  from_zone: string
  to_zone: string
  net_flow_mw: number | null
}

export interface FlowsResponse {
  price_date: string | null
  rows: BorderFlowRow[]
}

export interface CongestionRow {
  from_zone: string
  to_zone: string
  price_date: string
  ntc_mw: number | null
  scheduled_mw: number | null
  utilization_pct: number | null
}

export interface CongestionResponse {
  as_of: string | null
  rows: CongestionRow[]
}

export interface CongestionBorderResponse {
  from_zone: string
  to_zone: string
  rows: CongestionRow[]
}

export interface BorderFlowHistPoint {
  price_date: string
  net_flow_mw: number | null
}

export interface BorderFlowHistResponse {
  from_zone: string
  to_zone: string
  rows: BorderFlowHistPoint[]
}

export interface BatteryHourlyPoint {
  ts: string
  rebap_price: number | null
  charge_mw: number | null
  discharge_mw: number | null
  soc_mwh: number | null
  cumulative_pnl_eur: number | null
}

export interface BatterySummary {
  total_pnl_eur: number | null
  n_charge_hours: number | null
  n_discharge_hours: number | null
  avg_spread_captured_eur: number | null
  avg_buy_price_eur: number | null
  avg_sell_price_eur: number | null
  trailing_days: number | null
  days_failed?: number | null
}

export interface BatteryResponse {
  as_of: string | null
  summary: BatterySummary | null
  hourly: BatteryHourlyPoint[]
}

export interface GenAnnualRow {
  zone: string
  year: number
  renewable_pct: number | null
}

export interface GenTrendsResponse {
  zones: string[]
  years: number[]
  rows: GenAnnualRow[]
}

export interface EuAnnualFuelRow {
  year: number
  solar_mw: number | null
  wind_mw: number | null
  nuclear_mw: number | null
  hydro_mw: number | null
  gas_mw: number | null
  coal_mw: number | null
  biomass_mw: number | null
  other_mw: number | null
  zones: number
}

export interface EuAnnualFuelResponse {
  rows: EuAnnualFuelRow[]
}

export interface DowPoint {
  dow: number
  label: string
  avg_eur: number | null
}

export interface MonthPoint {
  month: number
  label: string
  avg_eur: number | null
  avg_neg_hrs: number | null
}

export interface PowerSeasonalityResponse {
  zone: string
  dow: DowPoint[]
  monthly: MonthPoint[]
}

export interface HourlyProfilePoint {
  hour: number
  avg_eur: number | null
  p25_eur: number | null
  p75_eur: number | null
  neg_pct: number | null
}

export interface PowerZoneProfileResponse {
  zone: string
  days: number
  rows: HourlyProfilePoint[]
}

export interface DivergenceLatestRow {
  from_zone: string
  to_zone: string
  price_date: string
  from_price: number | null
  to_price: number | null
  diff_eur_mwh: number | null
}

export interface DivergenceDailyPoint {
  price_date: string
  from_price: number | null
  to_price: number | null
  diff_eur_mwh: number | null
}

export interface DivergenceBorderHistory {
  from_zone: string
  to_zone: string
  history: DivergenceDailyPoint[]
}

export interface DivergenceResponse {
  as_of: string | null
  rows: DivergenceLatestRow[]
  history: DivergenceBorderHistory[]
}

export interface MultiZoneSpreadRow {
  price_date: string
  zone: string
  power_eur_mwh: number | null
  css: number | null
  cds: number | null
  fss: number | null
  regime_threshold: string | null
}

export interface MultiZoneSpreadsResponse {
  as_of: string | null
  zones: string[]
  rows: MultiZoneSpreadRow[]
}

export interface GasFlowItem {
  country: string
  period_date: string
  net_gwh_d: number | null
  entry_gwh_d: number | null
  exit_gwh_d: number | null
}

export interface GasFlowResponse {
  as_of: string | null
  rows: GasFlowItem[]
}

export interface GasFlowCountryResponse {
  country: string
  rows: GasFlowItem[]
}

export interface ZoneCorrelationRow {
  zone_a: string
  zone_b: string
  correlation: number | null
}

export interface PowerCorrelationResponse {
  window_days: number
  rows: ZoneCorrelationRow[]
}

export interface TtfCurveSnapshotRow {
  snapshot_label: string
  contract: string
  settlement: number
  tenor_type: string
  sort_key: number
}

export interface TtfCurveSnapshotsResponse {
  rows: TtfCurveSnapshotRow[]
}

export interface GenMonthlyRow {
  year: number
  month: number
  renewable_pct: number | null
  solar_pct: number | null
  wind_pct: number | null
  nuclear_pct: number | null
  gas_pct: number | null
  coal_pct: number | null
  n_zones: number
}

export interface GenMonthlyResponse {
  rows: GenMonthlyRow[]
}

export interface EuCiDailyPoint {
  gen_date: string
  ci_gco2_kwh: number | null
  re_pct: number | null
  fossil_pct: number | null
}

export interface EuCiDailyResponse {
  rows: EuCiDailyPoint[]
}

export interface EuCfLatestResponse {
  gen_date: string | null
  wind_cf: number | null
  solar_cf: number | null
  wind_installed_gw: number | null
  solar_installed_gw: number | null
  wind_cf_month_avg: number | null
  solar_cf_month_avg: number | null
  wind_cf_month_pct_rank: number | null
  solar_cf_month_pct_rank: number | null
}

export interface ZoneCfRow {
  zone: string
  gen_date: string
  wind_cf: number | null
  solar_cf: number | null
  wind_installed_mw: number | null
  solar_installed_mw: number | null
}

export interface ZoneCfResponse {
  gen_date: string | null
  rows: ZoneCfRow[]
}

export interface EuPriceRePoint {
  price_date: string
  eu_avg_eur: number | null
  re_pct: number | null
}

export interface EuPriceReResponse {
  rows: EuPriceRePoint[]
}

export interface StorageCountryRow {
  gas_day: string
  EU: number | null
  EU_avg5: number | null
  DE: number | null
  FR: number | null
  NL: number | null
  AT: number | null
  IT: number | null
  ES: number | null
}

export interface StorageCountryResponse {
  rows: StorageCountryRow[]
}

export interface PowerMonthlyCell {
  zone: string
  yr: number
  mo: number
  avg_eur: number | null
  neg_day_pct: number | null
}

export interface PowerMonthlyResponse {
  zones: string[]
  months: string[]
  cells: PowerMonthlyCell[]
}

export interface EuGenHourlyPoint {
  ts: string
  wind: number | null
  solar: number | null
  hydro: number | null
  nuclear: number | null
  gas: number | null
  coal: number | null
  biomass: number | null
  other_fuel: number | null
  n_zones: number | null
}

export interface EuGenHourlyResponse {
  rows: EuGenHourlyPoint[]
}

export interface EuDuckCurvePoint {
  hour: number
  avg_eur: number | null
  p25_eur: number | null
  p75_eur: number | null
  neg_pct: number | null
  n_zones: number | null
}

export interface EuDuckCurveResponse {
  rows: EuDuckCurvePoint[]
}

export interface CapacityAnnualRow {
  yr: number
  wind_gw: number
  solar_gw: number
  n_zones: number
}

export interface CapacityAnnualResponse {
  rows: CapacityAnnualRow[]
}

export interface NegHoursMonthlyRow {
  month: string
  eu_avg: number | null
  es: number | null
  fr: number | null
  de: number | null
  nl: number | null
}

export interface NegHoursMonthlyResponse {
  rows: NegHoursMonthlyRow[]
}

export interface NegHoursZoneRow {
  zone: string
  neg_pct_30d: number
  n_days: number
}

export interface NegHoursZoneResponse {
  window_days: number
  rows: NegHoursZoneRow[]
}

export interface MonthlyFuelMixRow {
  month: number
  solar_pct: number
  wind_pct: number
  nuclear_pct: number
  hydro_pct: number
  gas_pct: number
  coal_pct: number
  biomass_pct: number
  other_pct: number
}

export interface MonthlyFuelMixResponse {
  rows: MonthlyFuelMixRow[]
}

export interface ZoneCarbonIntensityRow {
  zone: string
  ci_g_kwh: number
  avg_re_pct: number
  n_days: number
}

export interface ZoneCarbonIntensityResponse {
  window_days: number
  rows: ZoneCarbonIntensityRow[]
}

export interface ZoneTtfCorrRow {
  zone: string
  corr: number
  n_days: number
}

export interface ZoneTtfCorrResponse {
  window_days: number
  rows: ZoneTtfCorrRow[]
}

export interface ForecastAccuracyRow {
  zone: string
  wind_mae_mw: number | null
  wind_avg_mw: number | null
  solar_mae_mw: number | null
  solar_avg_mw: number | null
  wind_installed_mw: number | null
  solar_installed_mw: number | null
  wind_mae_pct: number | null
  solar_mae_pct: number | null
  n_hours: number
}

export interface ForecastAccuracyResponse {
  window_days: number
  rows: ForecastAccuracyRow[]
}

export interface CrossZoneSpreadPoint {
  price_date: string
  zone: string
  spread_eur: number
}

export interface CrossZoneSpreadResponse {
  ref_zone: string
  country: string
  window_days: number
  zones: string[]
  rows: CrossZoneSpreadPoint[]
}

export interface ZoneHourlyProfileRow {
  zone: string
  hour: number
  avg_eur: number | null
  neg_pct: number | null
}

export interface ZoneHourlyProfilesResponse {
  rows: ZoneHourlyProfileRow[]
}

export interface ZonePriceReCorrRow {
  zone: string
  corr: number
  avg_price_eur: number
  avg_re_pct: number
  n_days: number
}

export interface ZonePriceReCorrResponse {
  window_days: number
  rows: ZonePriceReCorrRow[]
}

export interface GasPriceScatterRow {
  gas_day: string
  fill_pct: number
  ttf_eur_mwh: number
}

export interface GasPriceScatterResponse {
  rows: GasPriceScatterRow[]
}

export interface ImbalanceMonthlyRow {
  year: number
  month: number
  avg_eur: number | null
  p25_eur: number | null
  p75_eur: number | null
  neg_pct: number | null
  n_days: number
}

export interface ImbalanceMonthlyResponse {
  rows: ImbalanceMonthlyRow[]
}

export interface RebapCoefStability {
  mean: number
  std: number
  cv: number | null
}

export interface RebapSignalPerfBlock {
  sharpe: number | null
  cum_pnl: number
  max_dd_eur: number
}

export interface RebapEquityPoint {
  date: string
  cum_net_pnl: number
  cum_naive_pnl: number
}

export interface RebapSignalToday {
  gen_date: string
  pred_excess: number
  direction: string
  rebap_roll5: number
  wind_fc_d: number
  rebap_dev_lag1: number
  nrv_dev_lag1: number
}

export interface RebapSignalResponse {
  as_of?: string | null
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  n_oos: number
  accuracy_pct: number
  naive_accuracy_pct: number
  /** Causal day-of-week-only baseline on the same OOS days: the calendar the model must beat. */
  weekday_accuracy_pct: number
  naive_pos_rate_pct: number
  cost_per_mwh: number
  /** Booked on the reBAP excess above its 5-day trend (see backend build_rebap_signal). */
  model: RebapSignalPerfBlock
  /** Always predicts a positive excess - the apples-to-apples baseline for `model`. */
  naive_excess: RebapSignalPerfBlock
  /** Always long the LEVEL, unconditionally - a different question, not a comparator. */
  structural_long: RebapSignalPerfBlock
  coef: {
    wind_fc_d: RebapCoefStability
    rebap_dev_lag1: RebapCoefStability
    nrv_dev_lag1: RebapCoefStability
  }
  equity_curve: RebapEquityPoint[]
  signal_today: RebapSignalToday | null
}

export interface ZoneNetFlowRow {
  zone: string
  net_import_mw: number | null
}

export interface ZoneNetFlowsResponse {
  price_date: string | null
  rows: ZoneNetFlowRow[]
}

// US natural gas storage (EIA weekly regional)

export interface UsStorageLatestRow {
  region: string
  week_date: string
  value_bcf: number | null
  week_change_bcf: number | null
  yoy_bcf: number | null
  vs_avg5_bcf: number | null
  vs_avg5_pct: number | null
  implied_fill_pct: number | null
  avg5_bcf: number | null
  min5_bcf: number | null
  max5_bcf: number | null
}

export interface UsStorageMapResponse {
  as_of: string
  rows: UsStorageLatestRow[]
}

export interface UsStorageWeekPoint {
  week_date: string
  value_bcf: number | null
}

export interface UsStorageSeasonalPoint {
  week_of_year: number
  avg5: number | null
  min5: number | null
  max5: number | null
}

export interface UsStorageRegionResponse {
  region: string
  latest: UsStorageLatestRow
  history: UsStorageWeekPoint[]
  seasonal: UsStorageSeasonalPoint[]
}

export interface UsPaceWeekPoint {
  week_date: string
  value_bcf: number | null
  avg5: number | null
  min5: number | null
  max5: number | null
  projected: number | null
}

export interface UsPaceStats {
  season: 'injection' | 'withdrawal' | string
  current_bcf: number | null
  current_date: string
  end_date: string // 31 October or 31 March
  weeks_left: number
  avg_end_bcf: number | null // 5-year average at the season's last report
  projected_end_bcf: number | null // current + the 5-year average change over the weeks left
  current_rate_bcf_w: number | null
  seasonal_rate_bcf_w: number | null
  history: UsPaceWeekPoint[]
}

export interface UsPaceResponse {
  us48: UsPaceStats
}

// ---- Tools: option pricing (POST /api/pricing/*) ----

export type OptionType = 'call' | 'put'

export interface PricingRequest {
  S: number; K: number; T: number; r: number; sigma: number
  option_type: OptionType
}

export interface BSResult {
  price: number; delta: number; gamma: number
  vega: number; theta: number; rho: number
  bachelier_price: number
}

export interface CRRResult {
  bs_price: number
  steps: { n: number; price: number }[]
}

export interface SpreadRequest {
  S1: number; S2: number; K: number; T: number; r: number
  sig1: number; sig2: number; rho: number
}

export interface SpreadResult {
  margrabe: number; kirk: number; mc: number
}

export interface SurfaceRequest {
  sigma_atm: number; skew: number; convexity: number
}

export interface SurfaceResult {
  grid: { k_rel: number; t: number; vol: number }[]
}

export interface CrackRequest {
  S_WTI: number; S_RBOB: number; S_HO: number
  K: number; T: number; r: number
  sig_WTI: number; sig_RBOB: number; sig_HO: number
  rho_WR: number; rho_WH: number; rho_RH: number
  nb_paths?: number
  calibrate?: boolean
  calib_window?: number
}

export interface CrackResult {
  crack_spot: number
  crack_vol_n: number
  crack_vol_n_uncorr: number
  kirk: number
  bachelier: number
  mc: number
  mc_stderr: number
  portfolio_vanilla: number
  basis: number
  as_of?: string
  crack_spot_calib?: number
}

export interface CrackCalibration {
  S_WTI: number; S_RBOB: number; S_HO: number
  sig_WTI: number; sig_RBOB: number; sig_HO: number
  rho_WR: number; rho_WH: number; rho_RH: number
  crack_spot: number
  as_of: string
}

export interface HestonSurfaceRequest {
  S: number; r: number; v0: number; kappa: number; theta: number; xi: number; rho_sv: number
}

export interface MertonSurfaceRequest {
  S: number; r: number; sigma: number; lambda: number; muJ: number; sigmaJ: number
}

export interface HestonRequest {
  S: number; K: number; T: number; r: number
  v0: number; kappa: number; theta: number; xi: number; rho_sv: number
  option_type: OptionType
  nb_paths: number; nb_steps: number
}

export interface LSMRequest {
  S: number; K: number; T: number; r: number; sigma: number
  option_type: OptionType
  nb_paths: number; nb_steps: number
}

export interface HestonResult {
  price: number; ci_lo: number; ci_hi: number; bs_ref: number
  nb_paths: number; nb_steps: number
}

export interface LSMResult {
  lsm_price: number; crr_price: number; eu_price: number
  nb_paths: number; nb_steps: number
}

export interface DigitalRequest {
  S: number; K: number; T: number; r: number; sigma: number
}

export interface DigitalResult {
  call_price: number; put_price: number
  parity_sum: number; disc: number
  call_delta: number; call_gamma: number; call_vega: number; call_theta: number
  put_delta: number; put_gamma: number; put_vega: number; put_theta: number
}

export interface AsianRequest {
  S: number; K: number; T: number; r: number; sigma: number
  option_type: OptionType
  n_fixings: number; nb_paths: number
}

export interface AsianResult {
  asian_price: number; ci_lo: number; ci_hi: number
  eu_price: number; ratio: number
  n_fixings: number; nb_paths: number
}

export interface MertonRequest {
  S: number; K: number; T: number; r: number; sigma: number
  lambda: number; muJ: number; sigmaJ: number
  option_type: OptionType
  nb_paths: number
}

export interface MertonResult {
  analytic: number; mc: number; mc_stderr: number
  ci_lo: number; ci_hi: number
  bs_ref: number; total_vol: number; k_hat: number
  nb_paths: number
}


// ---- /hedge: TTF hedging-policy backtest (backend analytics/hedge.py) ----

export interface HedgePolicy {
  policy: string
  family: 'spot' | 'ladder' | 'budget' | string
  horizon_m: number
  ratio: number
  label: string
  mean_cost: number | null
  std_cost: number | null
  max_cost: number | null
  min_cost: number | null
  vs_spot: number | null
  max_year_vs_budget: number | null
  mean_year_vs_budget: number | null
  n_months: number | null
}

export interface HedgeMonth {
  delivery_month: string
  spot: number
  budget: number
  costs: Record<string, number>
}

export interface HedgeYear {
  year: number
  spot: number
  budget: number
  costs: Record<string, number>
}

export interface HedgeResponse {
  as_of: string | null
  policies: HedgePolicy[]
  months: HedgeMonth[]
  years: HedgeYear[]
}

export interface HedgePurchase {
  trade_date: string
  price: number
  share: number
}

export interface HedgePurchasesResponse {
  policy: string
  delivery_month: string
  spot: number | null
  purchases: HedgePurchase[]
}

// ---- /track-record: the forecast desk's live record (backend analytics/track_record.py) ----

export interface TrackRecordMetrics {
  pinball: number | null
  crps: number | null
  mae: number | null
  bias: number | null
  cov50: number | null
  cov80: number | null
  cov90: number | null
  cov98: number | null
}

export interface TrackRecordLive extends TrackRecordMetrics {
  model: string
  n_scored: number
  n_pending: number
  n_other: number
  first_issue: string | null
  last_issue: string | null
  first_day: string | null
  last_day: string | null
  paired_status: 'baseline' | 'ok' | 'n_too_small' | 'unavailable' | string
  paired_n: number | null
  crps_diff: number | null
  dm_stat: number | null
  dm_p: number | null
}

export interface TrackRecordBacktest extends TrackRecordMetrics {
  scarcity: number | null // CRPS of the part above scarcity_multiple x the gas SRMC at issue
  below_zero: number | null // CRPS of the part below 0 EUR/MWh
  scope: string
  model: string
  run_id: string
  code_hash: string
  first_day: string | null
  last_day: string | null
  n_days: number
  n_hours: number
  paired_n: number | null
  crps_diff: number | null
  dm_stat: number | null
  dm_p: number | null
}

export interface TrackRecordEvidence {
  model: string
  reference: string
  n_days: number
  first_day: string | null
  last_day: string | null
  crps_diff: number // model minus reference, per day: negative = better
  evalue: number
  evalue_max: number
}

export interface TrackRecordPairedPoint {
  model: string
  day: string
  crps_diff: number
}

export interface TrackRecordSummary {
  built_at: string | null
  build_error: string | null
  project: string
  target: string
  subject: string
  baseline: string
  min_paired_days: number
  scarcity_multiple: number
  models: string[]
  n_logged: number
  n_scored: number
  n_days_scored: number
  n_pending: number
  first_issue: string | null
  live: TrackRecordLive[]
  evidence: TrackRecordEvidence[]
  backtest: TrackRecordBacktest[]
  backtest_years: TrackRecordBacktest[]
  backtest_run_id: string | null
  backtest_code_hash: string | null
  backtest_assumptions: Record<string, string>
  paired_crps: TrackRecordPairedPoint[]
}

export interface TrackRecordFanHour {
  ts_utc: string
  p10: number
  p25: number
  p50: number
  p75: number
  p90: number
  actual: number | null
}

export interface TrackRecordLatestModel {
  model: string
  model_version: string
  issued_at: string
  delivery_day: string
  status: string
  /** Set when ENTSO-E had not published the German load forecast and the desk used its backup. */
  load_source: string | null
  hours: TrackRecordFanHour[]
}

export interface TrackRecordLatest {
  built_at: string | null
  models: TrackRecordLatestModel[]
}

export interface TrackRecordDay extends Pick<TrackRecordMetrics, 'pinball' | 'crps' | 'mae' | 'bias'> {
  ledger_id: number
  model: string
  model_version: string
  issued_at: string
  delivery_day: string
  status: string
  n_hours: number | null
  scored_at: string | null
}

export interface TrackRecordDays {
  model: string | null
  limit: number
  total: number
  days: TrackRecordDay[]
}

export interface TrackRecordExplainHour {
  ts_utc: string
  base: number
  contrib: number[] // one per `families`, same order
  forecast: number // base + sum(contrib): the issued median
}

export interface TrackRecordExplainModel {
  model: string
  days: string[] // newest first
}

export interface TrackRecordBlendWeights {
  components: string[]
  weights: number[][] // per hour of `hours`, one weight per component
}

export interface TrackRecordExplain {
  built_at: string | null
  unit: string
  model: string | null
  day: string | null
  issued_at: string | null
  families: string[]
  hours: TrackRecordExplainHour[]
  blend?: TrackRecordBlendWeights | null // weights at the median; absent for a single model
  available: TrackRecordExplainModel[]
}

export interface TrackRecordImportanceSubset {
  subset: string
  n_hours: number
  rows: { family: string; mean_abs_eur: number; mean_eur: number }[]
}

export interface TrackRecordImportance {
  built_at: string | null
  unit: string
  model: string | null
  families: string[]
  subsets: TrackRecordImportanceSubset[]
  available: string[]
}

export interface GasRecordWeek {
  source: string
  model: string
  region: string
  week_ending: string
  issued_at: string
  release_at: string
  status: string
  point: number
  p10: number
  p90: number
  actual: number | null
}

export interface GasRecordScore {
  source: string
  scope: string
  region: string
  model: string
  first_week: string
  last_week: string
  n_weeks: number
  crps: number
  mae: number
  bias: number
  cov80: number
  cov98: number
  paired_n: number | null
  crps_diff: number | null
  dm_p: number | null
}

export interface GasRecordResponse {
  built_at: string | null
  build_error: string | null
  unit: string
  headline: string
  baseline: string
  min_paired_weeks: number
  models: string[]
  regions: string[]
  n_issued: number
  n_scored: number
  first_issue: string | null
  latest: GasRecordWeek[]
  history: GasRecordWeek[]
  scores: GasRecordScore[]
  backtest_run_id: string | null
}

export interface HubCallRow {
  zone: string
  issued_at: string
  ref_date: string
  target_date: string
  lag_days: number
  reading: string
  direction: 'down' | 'up' | 'none'
  zscore: number
  ref_price: number
  status: 'pending' | 'observed' | 'no_observation'
  target_price: number | null
  change: number | null
  hit: boolean | null
  counted: boolean
}

export interface HubCallSummaryRow {
  zone: string
  strength: 'all' | 'MILD' | 'STRONG'
  n_calls: number
  n_scored: number
  n_pending: number
  n_expired: number
  hit_rate: number | null
  hit_lo: number | null
  hit_hi: number | null
  expected_hit: number | null
  naive_hit: number | null
  mean_edge: number | null
  median_edge: number | null
  mean_lag: number | null
}

export interface HubCallBacktestRow {
  zone: string
  min_lag: number
  mean_lag: number
  n_calls: number
  hit_rate: number
  expected_hit: number
  naive_hit: number
  mean_edge: number
  median_edge: number
  first_day: string
  last_day: string
}

interface ImbalanceCallScores {
  hit_rate: number | null
  weekday_hit: number | null // the calendar reference on the same days
  brier: number | null
  brier_weekday: number | null
}

export interface ImbalanceCallSummary extends ImbalanceCallScores {
  n_calls: number
  n_scored: number
  n_pending: number
  n_expired: number
  hit_lo: number | null
  hit_hi: number | null
}

export interface ImbalanceCallBacktestRow extends ImbalanceCallScores {
  period: string // all | a calendar year
  n_calls: number
  diff_lo: number // 95% interval of hit_rate - weekday_hit
  diff_hi: number
  first_day: string
  last_day: string
}

export interface ImbalanceCallRow {
  target_date: string
  issued_at: string
  direction: 'above' | 'below'
  p_above: number
  p_weekday: number
  status: 'pending' | 'observed' | 'no_observation'
  excess: number | null
  hit: boolean | null
  weekday_hit: boolean | null
}

export interface ImbalanceCallsResponse {
  built_at: string | null
  build_error: string | null
  min_scored: number
  summary: ImbalanceCallSummary | null
  backtest: ImbalanceCallBacktestRow[]
  backtest_run_id: string | null
  recent: ImbalanceCallRow[]
}

interface HeatCallScores {
  n_scored: number // plant-days
  n_cut: number
  n_alert: number
  n_ref: number // days the no-weather rule would have alerted
  n_hit: number
  n_ref_hit: number
  precision: number | null // alerts followed by a cut
  recall: number | null // cuts that had an alert
  csi: number | null // hits / (hits + false alarms + misses)
  ref_precision: number | null
  ref_recall: number | null
  ref_csi: number | null
}

export interface HeatCallSummary extends HeatCallScores {
  n_calls: number
  n_pending: number
  n_expired: number
}

export interface HeatCallBacktestRow extends HeatCallScores {
  scope: 'all' | 'year' | 'plant'
  key: string
  diff_lo: number | null // 95% interval of csi - ref_csi
  diff_hi: number | null
  first_day: string
  last_day: string
}

export interface HeatCallRow {
  target_date: string
  plant_code: string
  issued_at: string
  level: 'normal' | 'watch' | 'warning' | 'critical'
  alert: boolean
  reference: boolean
  temp_max_c: number
  river_c: number
  status: 'pending' | 'observed' | 'no_observation'
  cut: boolean | null
}

export interface HeatCallsResponse {
  built_at: string | null
  build_error: string | null
  min_events: number
  summary: HeatCallSummary | null
  backtest: HeatCallBacktestRow[]
  backtest_run_id: string | null
  recent: HeatCallRow[]
}

export interface HubCallsResponse {
  built_at: string | null
  build_error: string | null
  min_scored: number
  first_issue: string | null
  summary: HubCallSummaryRow[]
  backtest: HubCallBacktestRow[]
  backtest_run_id: string | null
  recent: HubCallRow[]
}

export interface BatteryRecordPair {
  strategy: string
  buy_hour: string // HH:MM, German time
  sell_hour: string
  buy_eur: number | null // auction prices, null until settled
  sell_eur: number | null
  margin_eur: number | null // after wear and fees
  filled: boolean | null
}

export interface BatteryRecordDay {
  strategy: string
  day: string
  issued_at: string
  status: 'pending' | 'settled' | 'no_observation'
  eur: number | null
  perfect_eur: number | null
  n_bid: number
  n_filled: number | null
}

export interface BatteryRecordScore {
  source: 'live' | 'backtest'
  strategy: string
  first_day: string
  last_day: string
  n_days: number
  eur_day: number
  perfect_share: number | null
  gap_day: number | null // EUR a day above the opponent, on the same days
  gap_lo: number | null
  gap_hi: number | null
}

export interface BatteryRecordPoint {
  source: 'live' | 'backtest'
  day: string
  eur: number
  opponent: number
}

export interface BatteryRecordResponse {
  built_at: string | null
  build_error: string | null
  strategies: string[]
  headline: string
  opponent: string
  verdict_days: number
  min_paired_days: number
  first_day: string | null
  n_settled: number
  n_pending: number
  n_missed: number
  latest_day: string | null
  latest_pairs: BatteryRecordPair[]
  recent: BatteryRecordDay[]
  scores: BatteryRecordScore[]
  curve: BatteryRecordPoint[]
  backtest_run_id: string | null
}

export type ReserveStrategy = 'forecast_stack' | 'stack' | 'fcr_all' | 'day_ahead'

export interface ReserveRecordDay {
  strategy: ReserveStrategy
  day: string
  issued_at: string
  status: 'pending' | 'settled' | 'no_observation'
  eur: number | null
  fcr: number | null
  afrr: number | null
  pairs: number | null
  shift: number | null
  n_fcr: number | null
  n_afrr: number | null
  sold: string[] // six blocks: FCR, aFRR or "-" (day-ahead)
  pairs_logged: boolean | null
}

export interface ReserveRecordScore {
  source: 'live' | 'backtest'
  strategy: ReserveStrategy
  first_day: string
  last_day: string
  n_days: number
  eur_day: number
  fcr_day: number
  afrr_day: number
  pairs_day: number
  gap_day: number | null
  gap_lo: number | null
  gap_hi: number | null
}

export interface ReserveRecordPoint {
  source: 'live' | 'backtest'
  day: string
  forecast_stack: number
  stack: number
  fcr_all: number
  day_ahead: number
}

export interface ReserveEnergyDay {
  source: 'live' | 'backtest'
  day: string
  status: 'pending' | 'settled' | 'no_observation'
  margin: number | null // EUR/MWh asked above cost, null: never called
  eur: number | null
  income: number | null
  refill: number | null
  costs: number | null // wear, fees, charges
  sold: number | null // MWh
}

export interface ReserveRecordResponse {
  built_at: string | null
  build_error: string | null
  strategies: ReserveStrategy[]
  opponent: ReserveStrategy
  verdict_days: number
  min_paired_days: number
  first_day: string | null
  n_compared: number
  n_missed: number
  latest_day: string | null
  energy: ReserveEnergyDay[]
  energy_verdict_days: number
  recent: ReserveRecordDay[]
  scores: ReserveRecordScore[]
  curve: ReserveRecordPoint[]
  backtest_run_id: string | null
}

export interface YardstickRow {
  desk_model: string
  model: string
  n_days: number
  first_day: string
  last_day: string
  desk_mae: number
  mae: number
  days_closer: number
  p_holm: number | null
}

export interface YardstickResponse {
  built_at: string | null
  build_error: string | null
  min_paired_days: number
  desk_models: string[]
  rows: YardstickRow[]
}

export const api = {
  trackRecordYardstick: () => get<YardstickResponse>('/track-record/yardstick'),
  trackRecordReserve: () => get<ReserveRecordResponse>('/track-record/battery-reserve'),
  trackRecordBattery: () => get<BatteryRecordResponse>('/track-record/battery'),
  trackRecordHubCalls: () => get<HubCallsResponse>('/track-record/hub-calls'),
  trackRecordImbalanceCalls: () => get<ImbalanceCallsResponse>('/track-record/imbalance-calls'),
  trackRecordHeatCalls: () => get<HeatCallsResponse>('/track-record/heat-calls'),
  trackRecordGas: () => get<GasRecordResponse>('/track-record/gas-storage'),
  trackRecordExplain: (model: string | null, day: string | null) => {
    const q = [model && `model=${encodeURIComponent(model)}`, day && `day=${encodeURIComponent(day)}`].filter(Boolean)
    return get<TrackRecordExplain>(`/track-record/explain${q.length ? `?${q.join('&')}` : ''}`)
  },
  trackRecordImportance: (model: string | null) =>
    get<TrackRecordImportance>(`/track-record/importance${model ? `?model=${encodeURIComponent(model)}` : ''}`),
  trackRecordSummary: () => get<TrackRecordSummary>('/track-record/summary'),
  trackRecordLatest: () => get<TrackRecordLatest>('/track-record/latest'),
  trackRecordDays: (model: string | null, limit = 60) =>
    get<TrackRecordDays>(
      `/track-record/days?limit=${limit}${model ? `&model=${encodeURIComponent(model)}` : ''}`,
    ),
  hedge: () => get<HedgeResponse>('/hedge'),
  hedgePurchases: (policy: string, deliveryMonth: string) =>
    get<HedgePurchasesResponse>(
      `/hedge/purchases?policy=${encodeURIComponent(policy)}&delivery_month=${encodeURIComponent(deliveryMonth)}`,
    ),
  meta: () => get<MetaResponse>('/meta'),
  health: () => get<{ ok: boolean; refreshed_at_gas: string | null }>('/health'),
  gasMap: () => get<GasMapResponse>('/gas/map'),
  gasLngMap: () => get<LngMapResponse>('/gas/lng/map'),
  gasLngTrend: () => get<LngTrendPoint[]>('/gas/lng/trend'),
  gasLngCountry: (cc: string) => get<LngCountryResponse>(`/gas/lng/country/${cc}`),
  gasCountry: (cc: string) => get<GasCountryResponse>(`/gas/country/${cc}`),
  gasFacilities: () => get<StorageFacilitiesResponse>('/gas/facilities'),
  gasFlows: () => get<GasFlowResponse>('/gas/flows'),
  gasFlowsCountry: (cc: string) => get<GasFlowCountryResponse>(`/gas/flows/${cc}`),
  gasPace: () => get<GasPaceResponse>('/gas/pace'),
  gasPaceCountries: () => get<GasPaceCountriesResponse>('/gas/pace/countries'),
  powerCongestion: () => get<CongestionResponse>('/power/congestion'),
  powerCongestionBorder: (fz: string, tz: string) => get<CongestionBorderResponse>(`/power/congestion/border/${fz}/${tz}`),
  powerBorderFlows: (fz: string, tz: string) => get<BorderFlowHistResponse>(`/power/border-flows/${fz}/${tz}`),
  powerZoneNetFlows: () => get<ZoneNetFlowsResponse>('/power/zone-net-flows'),
  powerDivergence: () => get<DivergenceResponse>('/power/divergence'),
  powerHourlyMap: () => get<PowerHourlyMapResponse>('/power/hourly-map'),
  powerMap: () => get<PowerMapResponse>('/power/map'),
  powerCfMap: () => get<CfMapResponse>('/power/cf-map'),
  spreadsWindPriceAnalysis: (zone?: string) => get<WindPriceAnalysisResponse>(`/spreads/wind-price-analysis${zone ? `?zone=${zone}` : ''}`),
  spreadsFundamentalBacktest: (zone?: string) => get<FundamentalBacktestResponse>(`/spreads/fundamental-backtest${zone ? `?zone=${zone}` : ''}`),
  spreadsNonlinearModel: (zone?: string) => get<NonlinearModelResponse>(`/spreads/nonlinear-model${zone ? `?zone=${zone}` : ''}`),
  spreadsNonlinearBacktest: (zone?: string) => get<NonlinearBacktestResponse>(`/spreads/nonlinear-backtest${zone ? `?zone=${zone}` : ''}`),
  spreadsNonlinearCostRobustness: (zone?: string) => get<CostRobustnessResponse>(`/spreads/nonlinear-cost-robustness${zone ? `?zone=${zone}` : ''}`),
  spreadsNonlinearEdgeByZone: () => get<EdgeByZoneResponse>('/spreads/nonlinear-edge-by-zone'),
  spreadsRegimeAwareBacktest: (zone?: string) => get<RegimeAwareBacktestResponse>(`/spreads/regime-aware-backtest${zone ? `?zone=${zone}` : ''}`),
  spreadsEnrichedModel: (zone?: string) => get<EnrichedModelResponse>(`/spreads/enriched-model${zone ? `?zone=${zone}` : ''}`),
  spreadsNuclearWindInteraction: (zone?: string) => get<NuclearWindInteractionResponse>(`/spreads/nuclear-wind-interaction${zone ? `?zone=${zone}` : ''}`),
  spreadsGbmModel: (zone?: string) => get<GbmModelResponse>(`/spreads/gbm-model${zone ? `?zone=${zone}` : ''}`),
  spreadsPortfolioBacktest: () => get<PortfolioBacktestResponse>('/spreads/portfolio-backtest'),
  spreadsResidualMeanReversion: () => get<ResidualMeanReversionResponse>('/spreads/residual-mean-reversion'),
  powerZone: (zone: string) => get<PowerZoneResponse>(`/power/zone/${zone}`),
  powerZoneProfile: (zone: string) => get<PowerZoneProfileResponse>(`/power/zone/${zone}/profile`),
  powerZoneSeasonality: (zone: string) => get<PowerSeasonalityResponse>(`/power/zone/${zone}/seasonality`),
  spreads: () => get<SpreadsResponse>('/spreads'),
  spreadsZones: () => get<MultiZoneSpreadsResponse>('/spreads/zones'),
  prices: () => get<PricesResponse>('/prices'),
  pricesCurve: () => get<TtfCurveResponse>('/prices/curve'),
  pricesSeasonality: () => get<TtfSeasonalityResponse>('/prices/seasonality'),
  pricesRegime: () => get<PriceRegimeResponse>('/prices/regime'),
  flows: () => get<FlowsResponse>('/flows'),
  genNuclearTracker: () => get<NuclearTrackerResponse>('/generation/nuclear-tracker'),
  genHeatRisk: () => get<NuclearHeatRiskResponse>('/generation/heat-risk'),
  genMap: (date?: string) => get<GenMapResponse>(date ? `/generation/map?date=${date}` : '/generation/map'),
  genTrends: () => get<GenTrendsResponse>('/generation/trends'),
  genEuAnnual: () => get<EuAnnualFuelResponse>('/generation/eu/annual'),
  genEuMonthly: () => get<GenMonthlyResponse>('/generation/eu/monthly'),
  genEuCfLatest: () => get<EuCfLatestResponse>('/generation/eu/cf-latest'),
  hydroMap: () => get<HydroMapResponse>('/hydro/map'),
  hydroCountry: (cc: string) => get<HydroCountryResponse>(`/hydro/country/${cc}`),
  hydroPriceBalance: () => get<HydroBalanceResponse>('/hydro/price-balance'),
  genEuCarbonIntensity: () => get<EuCiDailyResponse>('/generation/eu/carbon-intensity'),
  genZonesCf: () => get<ZoneCfResponse>('/generation/zones/cf'),
  genEuPriceRe: () => get<EuPriceReResponse>('/generation/eu/price-re'),
  gasCountryCompare: () => get<StorageCountryResponse>('/gas/country-compare'),
  powerMonthly: () => get<PowerMonthlyResponse>('/power/monthly'),
  genEuHourly: () => get<EuGenHourlyResponse>('/generation/eu/hourly'),
  powerHourlyProfileEu: () => get<EuDuckCurveResponse>('/power/hourly-profile-eu'),
  genZone: (zone: string) => get<GenZoneResponse>(`/generation/zone/${zone}`),
  genCapacity: (zone: string) => get<GenCapacityResponse>(`/generation/zone/${zone}/capacity`),
  island: (zone: string) => get<IslandResponse>(`/island/${zone}`),
  imbalance: () => get<ImbalanceResponse>('/imbalance'),
  imbalanceEstimate: () => get<ImbalanceEstimateResponse>('/imbalance/estimate'),
  imbalanceProfile: () => get<ImbalanceProfileResponse>('/imbalance/profile'),
  imbalanceDispatch: () => get<BatteryResponse>('/imbalance/dispatch'),
  powerCorrelations: () => get<PowerCorrelationResponse>('/power/correlations'),
  pricesCurveSnapshots: () => get<TtfCurveSnapshotsResponse>('/prices/curve/snapshots'),
  imbalanceMonthly: () => get<ImbalanceMonthlyResponse>('/imbalance/monthly'),
  imbalanceSignal: () => get<RebapSignalResponse>('/imbalance/signal'),
  imbalanceRebapZscoreCorr: () => get<RebapZscoreCorrelationResponse>('/imbalance/rebap-zscore-correlation'),
  genCapacityAnnual: () => get<CapacityAnnualResponse>('/generation/capacity-annual'),
  powerNegHoursMonthly: () => get<NegHoursMonthlyResponse>('/power/neg-hours-monthly'),
  powerNegHoursZones: () => get<NegHoursZoneResponse>('/power/neg-hours-zones'),
  genZonePriceReCorr: () => get<ZonePriceReCorrResponse>('/generation/zone-price-re-corr'),
  genEuMonthlyFuelMix: () => get<MonthlyFuelMixResponse>('/generation/eu/monthly-fuel-mix'),
  gasPriceScatter: () => get<GasPriceScatterResponse>('/gas/price-scatter'),
  powerHourlyProfilesAll: () => get<ZoneHourlyProfilesResponse>('/power/hourly-profiles-all'),
  genZoneTtfCorr: () => get<ZoneTtfCorrResponse>('/generation/zone-ttf-corr'),
  genZoneCarbonIntensity: () => get<ZoneCarbonIntensityResponse>('/generation/zone-carbon-intensity'),
  genForecastAccuracy: () => get<ForecastAccuracyResponse>('/generation/forecast-accuracy'),
  powerCrossZoneSpreads: (country: string, windowDays?: number) => get<CrossZoneSpreadResponse>(`/power/cross-zone-spreads?country=${country}${windowDays ? `&window_days=${windowDays}` : ''}`),
  usGasMap: () => get<UsStorageMapResponse>('/us-gas/map'),
  usGasRegion: (region: string) => get<UsStorageRegionResponse>(`/us-gas/region/${encodeURIComponent(region)}`),
  usGasPace: () => get<UsPaceResponse>('/us-gas/pace'),
  usPowerMix: () => get<UsPowerMixResponse>('/us-power/mix'),
  usPowerHistory: (region: string) => get<UsPowerHistoryResponse>(`/us-power/history/${encodeURIComponent(region)}`),
  usNgPlants: () => get<UsNgPlantsResponse>('/us-power/plants'),
  spreadsFundamentalModel: (zone?: string) => get<FundamentalModelResponse>(`/spreads/fundamental-model${zone ? `?zone=${zone}` : ''}`),
  spreadsSignalSnapshot: () => get<SignalSnapshotResponse>('/spreads/signal-snapshot'),
  marketPulse: () => get<MarketPulseResponse>('/market-pulse'),
  brief: () => get<BriefResponse>('/brief'),
  spreadsHoldingPeriod: (zone?: string) => get<HoldingPeriodResponse>(`/spreads/holding-period${zone ? `?zone=${zone}` : ''}`),
  spreadsSignalPosture: () => get<SignalPostureResponse>('/spreads/signal-posture'),
  spreadsStorageFactorTest: (zone?: string) => get<StorageFactorTestResponse>(`/spreads/storage-factor-test${zone ? `?zone=${zone}` : ''}`),
  spreadsLoadErrorFactorTest: (zone?: string) => get<LoadErrorFactorTestResponse>(`/spreads/load-error-factor-test${zone ? `?zone=${zone}` : ''}`),
  spreadsZoneSignalCorrelations: () => get<ZoneSignalCorrelationResponse>('/spreads/zone-signal-correlations'),
  spreadsRegimeConditionalPnl: () => get<RegimeConditionalResponse>('/spreads/regime-conditional-pnl'),
  spreadsGasPowerPassthrough: () => get<GasPowerPassThroughResponse>('/spreads/gas-power-passthrough'),
  spreadsPriceVarianceDecomp: () => get<PriceVarianceDecompResponse>('/spreads/price-variance-decomp'),
  spreadsCongestionPremium: () => get<CongestionPremiumResponse>('/spreads/congestion-premium'),
  pricesStorageTtf: () => get<StorageTtfFundamentalResponse>('/prices/storage-ttf'),
  pricesFuelSwitchingEua: () => get<FuelSwitchingEuaResponse>('/prices/fuel-switching-eua'),
  pricesLngArb: () => get<LngArbResponse>('/prices/lng-arb'),
  pricesEuaSeasonality: () => get<EuaSeasonalityResponse>('/prices/eua-seasonality'),
  pricesUsGasStorage: () => get<UsStorageResponse>('/prices/us-gas-storage'),
  gasStorageAnalogs: () => get<StorageAnalogResponse>('/gas/storage-analogs'),
  pricesTtfWinterPremium: () => get<TtfWinterPremiumResponse>('/prices/ttf-winter-premium'),
  spreadsReMeritOrder: () => get<ReMeritOrderResponse>('/spreads/re-merit-order'),
  spreadsNegPriceAnnual: () => get<NegPriceAnnualResponse>('/spreads/neg-price-annual'),
  spreadsZoneDispersion: () => get<ZoneDispersionResponse>('/spreads/zone-dispersion'),
  spreadsPeakOffpeakTrend: () => get<PeakOffpeakResponse>('/spreads/peak-offpeak-trend'),

  // ---- Tools: option pricing ----
  pricing: {
    price: (body: PricingRequest) => post<BSResult>('/pricing/price', body),
    crr: (body: PricingRequest) => post<CRRResult>('/pricing/crr', body),
    spread: (body: SpreadRequest) => post<SpreadResult>('/pricing/spread', body),
    surface: (body: SurfaceRequest) => post<SurfaceResult>('/pricing/surface', body),
    surfaceHeston: (body: HestonSurfaceRequest) =>
      post<SurfaceResult>('/pricing/surface/heston', body),
    surfaceMerton: (body: MertonSurfaceRequest) =>
      post<SurfaceResult>('/pricing/surface/merton', body),
    heston: (body: HestonRequest) => post<HestonResult>('/pricing/heston', body),
    lsm: (body: LSMRequest) => post<LSMResult>('/pricing/lsm', body),
    digital: (body: DigitalRequest) => post<DigitalResult>('/pricing/digital', body),
    asian: (body: AsianRequest) => post<AsianResult>('/pricing/asian', body),
    merton: (body: MertonRequest) => post<MertonResult>('/pricing/merton', body),
    crack: (body: CrackRequest) => post<CrackResult>('/pricing/crack', body),
    crackCalibrate: () => get<CrackCalibration>('/pricing/crack/calibrate'),
  },
}

// Phase 78: Interconnection congestion premium
export interface CongestionPremiumRow {
  from_zone: string
  to_zone: string
  avg_util_pct: number
  days_saturated: number
  n_days: number
  pct_saturated: number
  spread_saturated: number | null
  spread_free: number | null
  spread_avg: number
  congestion_premium: number | null
}

export interface CongestionScatterPoint {
  price_date: string
  utilization_pct: number
  spread_eur: number
}

export interface CongestionMonthlyPoint {
  month: string
  avg_spread: number
  avg_util: number
}

export interface CongestionPremiumResponse {
  borders: CongestionPremiumRow[]
  focus_border: string
  focus_scatter: CongestionScatterPoint[]
  focus_monthly: CongestionMonthlyPoint[]
  focus_premium: number | null
  focus_current_spread: number | null
  focus_current_util: number | null
  as_of: string
}

// Phase 77: EU power price variance decomposition
export interface PriceVarianceZoneRow {
  zone: string
  n: number
  att_ttf: number
  att_eua: number
  att_wind: number
  att_solar: number
  att_residual: number
  r2: number
}

export interface PriceVarianceDecompResponse {
  zones: PriceVarianceZoneRow[]
  window_days: number
  as_of: string
}

// Phase 76: EU gas storage analog year comparison
export interface AnalogTrajectoryPoint {
  gas_day: string
  doy: number
  fill_pct: number
}

export interface StorageAnalogYear {
  year: number
  fill_on_date: number
  delta_pp: number
  nov1_fill: number | null
  trajectory: AnalogTrajectoryPoint[]
}

export interface StorageAnalogResponse {
  current_year: number
  current_fill: number
  current_date: string
  analog_years: StorageAnalogYear[]
  implied_nov1_min: number | null
  implied_nov1_max: number | null
  implied_nov1_median: number | null
  seasonal_median: AnalogTrajectoryPoint[]
}

// Phase 75: US gas storage
export interface UsStorageRegionPoint {
  region: string
  value_bcf: number
  avg5_bcf: number
  min5_bcf: number
  max5_bcf: number
  vs_avg5_pct: number
  implied_fill_pct: number
}

export interface UsStorageHistPoint {
  week_date: string
  total_bcf: number
}

export interface UsStorageResponse {
  week_date: string
  total_bcf: number
  avg5_bcf: number
  min5_bcf: number
  max5_bcf: number
  vs_avg5_pct: number
  implied_fill_pct: number
  regions: UsStorageRegionPoint[]
  history: UsStorageHistPoint[]
  hh_usd_mmbtu: number | null
  eu_vs_avg5_pp: number | null
  eu_gas_day: string | null
}

// Phase 74: EUA surrender calendar seasonality
export interface EuaMonthlySeasonalPoint {
  month_num: number
  month: string
  avg_eua: number
  ann_vol_pct: number
  n: number
}

export interface EuaSeasonalityResponse {
  monthly: EuaMonthlySeasonalPoint[]
  current_month: number
  current_eua: number
  current_rolling_30d_vol: number
  days_to_surrender: number
  surrender_month: string
  historical_march_vol: number
  historical_avg_vol: number
}

// Phase 73: Rolling gas-to-power pass-through coefficients
export interface PassThroughPoint {
  date: string
  beta_ttf: number
  beta_eua: number
}

export interface PassThroughZone {
  zone: string
  series: PassThroughPoint[]
  full_sample_beta_ttf: number
  full_sample_beta_eua: number
  recent_90d_beta_ttf: number
  recent_90d_beta_eua: number
  theory_beta_ttf: number
}

export interface GasPowerPassThroughResponse {
  zones: PassThroughZone[]
  theory_beta_ttf: number
  ccgt_efficiency: number
  rolling_window: number
  as_of: string
}

// Phase 72: LNG arb spread
export interface LngArbPoint {
  date: string
  ttf: number
  hh_eur: number
  arb_spread: number
  arb_net: number
}

export interface LngArbResponse {
  rows: LngArbPoint[]
  breakeven_cost: number
  current_date: string
  current_ttf: number
  current_hh_eur: number
  current_arb_spread: number
  current_arb_net: number
  current_lng_economic: boolean
  avg_arb_spread_1y: number
  avg_arb_spread_full: number
  pct_time_economic_1y: number
  pct_time_economic_full: number
}

// Phase 71: Regime-conditional signal P&L
export interface RegimeStats {
  n: number
  sharpe: number
  avg_daily: number
  cum_pnl: number
}

export interface RegimeConditionalZoneRow {
  zone: string
  gas?: RegimeStats
  coal?: RegimeStats
  transition?: RegimeStats
}

export interface RegimeConditionalResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  as_of: string
  current_regime: string
  current_fss: number
  fss_threshold: number
  zones: RegimeConditionalZoneRow[]
  portfolio_gas?: RegimeStats
  portfolio_coal?: RegimeStats
  portfolio_transition?: RegimeStats
}

// Phase 70: Fuel-switching EUA indicator
export interface FuelSwitchingEuaPoint {
  date: string
  eua_actual: number
  eua_switching: number
  eua_premium: number
  regime: string
}

export interface FuelSwitchingEuaResponse {
  rows: FuelSwitchingEuaPoint[]
  current_eua_actual: number
  current_eua_switching: number
  current_eua_premium: number
  current_regime: string
  eua_gap_to_switch: number
  days_gas_regime: number
  days_coal_regime: number
}

// Phase 69: TTF-storage fundamental scatter
export interface StorageTtfScatterPoint {
  date: string
  storage_dev: number
  ttf: number
  season: string
}

export interface StorageTtfRollingCorrPoint {
  date: string
  corr: number
}

export interface StorageTtfFundamentalResponse {
  scatter: StorageTtfScatterPoint[]
  rolling_corr: StorageTtfRollingCorrPoint[]
  full_pearson: number
  ols_alpha: number
  ols_beta: number
  current_date: string
  current_storage_dev: number
  current_ttf: number
  current_predicted_ttf: number
  current_residual: number
  corr_window: number
}

// US power generation

export interface UsPowerFuelPoint {
  fueltype: string
  fuel_name: string
  value_mwh: number
}

export interface UsPowerRegionLatest {
  region: string
  region_name: string
  period: string
  fuels: UsPowerFuelPoint[]
  ng_mwh: number
  ng_pct: number
  total_mwh: number
}

export interface UsPowerMixResponse {
  as_of: string
  regions: UsPowerRegionLatest[]
}

export interface UsPowerHourlyPoint {
  period: string
  ng_mwh: number
  total_mwh: number
  ng_pct: number
}

export interface UsPowerHistoryResponse {
  region: string
  region_name: string
  hourly: UsPowerHourlyPoint[]
}

// US NG power plants (cleanview + EIA-860)

export interface UsNgPlant {
  plant_id: number
  name: string
  state: string
  county: string
  lat: number
  lon: number
  nameplate_mw: number | null
  entity_name: string
  ba_code: string
  op_year: number | null
  gen_gwh: number | null
  category: string
  cleanview_url: string
}

export interface UsNgPlantsResponse {
  count: number
  plants: UsNgPlant[]
}

// Fundamental value model

export interface FundamentalCoefficients {
  intercept: number
  ttf_eur_mwh: number
  eua_eur_t: number
  wind_pct: number
  solar_pct: number
  r2: number
  n: number
}

export interface FundamentalPoint {
  price_date: string
  actual: number
  fitted: number
  residual: number
  zscore: number
}

export interface FundamentalCurrent {
  actual: number
  fitted: number
  residual: number
  zscore: number
  pct_rank_1yr: number
  half_life_days: number | null
}

export interface RollingCoefPoint {
  date: string
  ttf_eur_mwh: number
  eua_eur_t: number
  wind_pct: number
  solar_pct: number
  r2: number
}

export interface FundamentalModelResponse {
  as_of?: string | null
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  coefficients: FundamentalCoefficients
  series: FundamentalPoint[]
  current: FundamentalCurrent
  rolling_coefs: RollingCoefPoint[]
}

export interface SignalSnapshotRow {
  zone: string
  actual: number
  fitted: number
  residual: number
  zscore: number
  pct_rank_1yr: number
  r2: number
}

export interface SignalSnapshotResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  as_of: string | null
  rows: SignalSnapshotRow[]
}

export interface CfMapRow {
  zone: string
  gen_date: string
  wind_cf: number | null
  solar_cf: number | null
  wind_mw: number | null
  solar_mw: number | null
  wind_installed_mw: number | null
  solar_installed_mw: number | null
}

export interface CfMapResponse {
  gen_date: string | null
  rows: CfMapRow[]
}

export interface WindPriceBin {
  wind_bin: string
  bin_order: number
  wind_lo: number
  wind_hi: number
  n: number
  median_price: number
  mean_price: number
  std_price: number
  mean_residual: number
  median_residual: number
}

export interface WindPriceInterpretation {
  nonlinear_premium_eur: number | null
  cv_low_wind_pct: number | null
  cv_high_wind_pct: number | null
}

export interface WindPriceAnalysisResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  bins: WindPriceBin[]
  interpretation: WindPriceInterpretation
}

export interface ModelFitMetrics {
  rmse: number | null
  mae: number | null
  r2: number | null
  n: number
}

export interface ModelMetricsByRegime {
  overall: ModelFitMetrics
  low_wind: ModelFitMetrics
  high_wind: ModelFitMetrics
}

export interface NonlinearImprovement {
  rmse_pct: number | null
  low_wind_rmse_pct: number | null
  r2_delta: number | null
}

export interface NonlinearScatterPoint {
  price_date: string
  wind_pct: number
  actual: number
  pred_linear: number
  pred_nonlinear: number
}

export interface NonlinearModelResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  n_oos: number
  knot_pct: number
  hinge_coef_eur_per_pp: number
  linear: ModelMetricsByRegime
  nonlinear: ModelMetricsByRegime
  improvement: NonlinearImprovement
  scatter: NonlinearScatterPoint[]
}

export interface BacktestModelStats {
  sharpe: number | null
  sharpe_low_wind: number | null
  hit_rate_pct: number
  cum_pnl: number
  max_dd_eur: number
  avg_daily_pnl: number
  n: number
  n_low_wind: number
}

export interface NonlinearBacktestImprovement {
  sharpe_delta: number | null
  sharpe_low_wind_delta: number | null
  cum_pnl_delta: number
  hit_rate_delta: number
}

export interface NonlinearBacktestEquityPoint {
  date: string
  cum_linear: number
  cum_nonlinear: number
  wind_pct: number
}

export interface LookaheadPremium {
  actual_nonlinear_sharpe: number | null
  actual_linear_sharpe: number | null
  forecast_nonlinear_sharpe: number | null
  premium_sharpe: number | null
}

export interface NonlinearBacktestResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  n_eval: number
  signal_window: number
  knot_pct: number
  source: string
  linear: BacktestModelStats
  nonlinear: BacktestModelStats
  improvement: NonlinearBacktestImprovement
  lookahead: LookaheadPremium | null
  equity: NonlinearBacktestEquityPoint[]
}

export interface CostSweepPoint {
  cost: number
  linear_sharpe: number | null
  nonlinear_sharpe: number | null
  linear_cum_pnl: number
  nonlinear_cum_pnl: number
  sharpe_delta: number | null
  cum_pnl_delta: number
}

export interface CostRobustnessGross {
  linear_sharpe: number | null
  nonlinear_sharpe: number | null
  linear_cum_pnl: number
  nonlinear_cum_pnl: number
}

export interface CostRobustnessResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  n_eval: number
  avg_turnover_linear: number
  avg_turnover_nonlinear: number
  gross: CostRobustnessGross
  breakeven_cost_sharpe: number | null
  breakeven_cost_cum: number | null
  sweep: CostSweepPoint[]
}

export interface EdgeByZoneRow {
  zone: string
  mean_wind_pct: number
  n_eval: number
  sharpe_lin: number | null
  sharpe_nl: number | null
  sharpe_delta_gross: number
  sharpe_delta_net: number | null
  cum_pnl_delta_gross: number
}

export interface EdgeByZoneResponse {
  as_of?: string | null
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  cost: number
  zones: EdgeByZoneRow[]
  slope: number | null
  intercept: number | null
  corr: number | null
  dose_response_holds: boolean
}

export interface EnrichedFactorStability {
  mean: number
  std: number
  cv: number | null
}

export interface EnrichedModelStats {
  rmse_overall: number | null
  rmse_low_wind: number | null
  sharpe_net: number | null
}

export interface EnrichedModelResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  n_oos: number
  source: string
  knot_pct: number
  baseline: EnrichedModelStats
  enriched: EnrichedModelStats
  improvement: {
    rmse_pct: number | null
    low_wind_rmse_pct: number | null
    sharpe_delta: number | null
  }
  coef: {
    residual_demand_gw: EnrichedFactorStability
    ttf_change: EnrichedFactorStability
    nuclear_lag1_gw: EnrichedFactorStability
  }
  factors_added: string[]
  factors_deferred: string[]
}

export interface NuclearWindInteractionResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  n_oos: number
  source: string
  knot_pct: number
  enriched: EnrichedModelStats
  interaction: EnrichedModelStats
  improvement: {
    rmse_pct: number | null
    low_wind_rmse_pct: number | null
    sharpe_delta: number | null
  }
  coef: {
    mean: number
    std: number
    cv: number | null
  }
  aic_delta_mean: number
  bic_delta_mean: number
  justified: boolean
}

export interface PortfolioZoneRow {
  zone: string
  weight: number
  vol: number
  sharpe_standalone: number | null
  risk_contribution_pct: number
  cum_pnl: number
}

export interface PortfolioStats {
  sharpe: number | null
  cum_pnl: number
  max_dd_eur: number
  vol: number
  n_zones?: number | null
}

export interface PortfolioEquityPoint {
  date: string
  cum_portfolio: number
  cum_portfolio_oos: number | null
  cum_de_lu: number | null
}

export interface DeflatedSharpe {
  sr_hat: number | null
  sr_benchmark: number | null
  psr: number | null
  dsr: number | null
  n_obs: number
}

export interface ResidualMeanReversionRow {
  zone: string
  n_obs: number
  half_life_days: number | null
  ou_mu: number | null
  vr: number | null
  vr_pvalue: number | null
  hurst: number | null
  mean_reverting: boolean
}

export interface ResidualMeanReversionResponse {
  as_of?: string | null
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zones: ResidualMeanReversionRow[]
  n_zones: number
  n_mean_reverting: number
}

export interface BootstrapSharpeCI {
  point: number
  ci_low: number
  ci_high: number
  p_positive: number
}

export interface PortfolioSignificance {
  n_trials: number
  portfolio_oos: DeflatedSharpe
  de_lu: DeflatedSharpe | null
  bootstrap_portfolio_oos: BootstrapSharpeCI | null
  bootstrap_de_lu: BootstrapSharpeCI | null
}

export interface PortfolioBacktestResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  as_of: string | null
  n_days: number
  cost: number
  weighting: string
  weighting_oos: string
  zones: PortfolioZoneRow[]
  portfolio: PortfolioStats
  portfolio_oos: PortfolioStats
  de_lu: PortfolioStats | null
  diversification_ratio: number | null
  significance: PortfolioSignificance
  equity: PortfolioEquityPoint[]
}

export interface GbmImportanceRow {
  feature: string
  importance_pct: number
}

export interface GbmPartialPoint {
  wind_pct: number
  pred: number
  pred_centered: number
}

export interface GbmModelResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  n_oos: number
  source: string
  knot_pct: number
  refit_every: number
  linear: EnrichedModelStats
  hinge: EnrichedModelStats
  gbm: EnrichedModelStats
  importance: GbmImportanceRow[]
  partial_wind: GbmPartialPoint[]
}

export interface RegimeBookStats {
  sharpe: number | null
  sharpe_sub_knot: number | null
  sharpe_normal: number | null
  hit_rate_pct: number
  cum_pnl: number
  max_dd_eur: number
  avg_daily_pnl: number
  n: number
  n_sub_knot: number
}

export interface RegimeAwareEquityPoint {
  date: string
  cum_linear: number
  cum_nonlinear: number
  cum_regime_aware: number
  wind_pct: number
}

export interface RegimeAwareBacktestResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string | null
  n_eval: number
  signal_window: number
  mom_window: number
  source: string
  drought_pctile: number
  drought_thr_pct: number
  cost: number
  linear: RegimeBookStats
  nonlinear: RegimeBookStats
  regime_aware: RegimeBookStats
  recovers_drought: boolean
  equity: RegimeAwareEquityPoint[]
}

export interface BacktestEquityPoint {
  date: string
  daily_pnl: number
  cum_pnl: number
  zscore: number
  position: number
  in_sample: boolean
}

export interface BacktestStats {
  sharpe_oos: number | null
  sharpe_is: number | null
  sharpe_all: number | null
  hit_rate_pct: number
  hit_rate_oos_pct: number
  max_dd_eur: number
  n_oos: number
  n_is: number
  avg_daily_pnl: number
  pnl_std: number
}

export interface FundamentalBacktestResponse {
  as_of?: string | null
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  equity: BacktestEquityPoint[]
  stats: BacktestStats
}

// --- reBAP vs z-score cross-signal correlation ---

export interface RebapZscoreRollingPoint {
  date: string
  corr: number
}

export interface RebapZscoreScatterPoint {
  date: string
  zscore: number
  rebap: number
}

export interface RebapZscoreDoseBucket {
  bucket: string
  z_lo: number
  z_hi: number
  n: number
  mean_rebap: number
  med_rebap: number
}

export interface RebapZscoreCorrelationResponse {
  as_of?: string | null
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  n: number
  pearson_r: number
  spearman_r: number
  corr_window: number
  rolling: RebapZscoreRollingPoint[]
  scatter: RebapZscoreScatterPoint[]
  dose_response: RebapZscoreDoseBucket[]
}

// --- Storage factor test (Phase 66) ---

export interface StorageFactorStats {
  rmse_overall: number | null
  rmse_low_wind: number | null
  sharpe_net: number | null
}

export interface StorageFactorImprovementStats {
  rmse_pct: number | null
  low_wind_rmse_pct: number | null
  sharpe_delta: number | null
}

export interface StorageFactorCoef {
  mean: number
  std: number
  cv: number | null
}

export interface StorageFactorRollingPoint {
  date: string
  corr: number
}

export interface StorageFactorScatterPoint {
  date: string
  storage_dev: number
  residual: number
}

export interface StorageFactorTestResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string
  n_oos: number
  source: string
  aic_delta_mean: number
  bic_delta_mean: number
  justified: boolean
  pearson_r: number | null
  enriched: StorageFactorStats
  extended: StorageFactorStats
  improvement: StorageFactorImprovementStats
  coef: StorageFactorCoef
  rolling_corr: StorageFactorRollingPoint[]
  scatter: StorageFactorScatterPoint[]
  current_storage_dev: number | null
  current_residual: number | null
  corr_window: number
}

// --- Load forecast error factor test (Phase 67) ---

export interface LoadErrorRollingPoint {
  date: string
  corr: number
}

export interface LoadErrorScatterPoint {
  date: string
  load_err: number
  residual: number
}

export interface LoadErrorFactorTestResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  as_of: string
  n_oos: number
  source: string
  aic_delta_mean: number
  bic_delta_mean: number
  justified: boolean
  pearson_r: number | null
  enriched: StorageFactorStats
  extended: StorageFactorStats
  improvement: StorageFactorImprovementStats
  coef: StorageFactorCoef
  rolling_corr: LoadErrorRollingPoint[]
  scatter: LoadErrorScatterPoint[]
  current_load_err: number | null
  current_residual: number | null
  corr_window: number
}

// --- Zone signal correlation heatmap (Phase 68) ---

export interface ZoneSignalCorrPoint {
  date: string
  concentration: number
}

export interface ZoneSignalPairSeries {
  date: string
  corr: number
}

export interface ZoneSignalPair {
  zone_a: string
  zone_b: string
  full_pearson: number
  current_30d: number
  series: ZoneSignalPairSeries[]
}

export interface ZoneSignalCorrelationResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zones: string[]
  n_oos: number
  as_of: string
  corr_full: Record<string, Record<string, number>>
  corr_30d: Record<string, Record<string, number>>
  concentration_full: number
  concentration_30d: number
  concentration_alert: boolean
  concentration_threshold: number
  rolling_concentration: ZoneSignalCorrPoint[]
  pairs: ZoneSignalPair[]
  current_zscores: Record<string, number>
}

// --- Signal posture ---

export interface ZonePostureRow {
  zone: string
  zscore: number | null
  pct_rank_1yr: number | null
  wind_today: number | null
  /** STRONG/MILD RICH (price above the model), STRONG/MILD CHEAP (below) or FAIR. Not a position. */
  reading: string
  reading_detail: string
  caveat: string | null
}

export interface SignalPostureResponse {
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  as_of: string | null
  zones: ZonePostureRow[]
  n_rich: number
  n_cheap: number
  n_fair: number
  systematic: boolean
  systematic_note: string | null
}

// --- Holding period sensitivity ---

export interface HoldingPeriodRow {
  k: number
  n_periods: number
  sharpe_gross: number | null
  sharpe_net: number | null
  avg_daily_gross: number | null
  avg_daily_net: number | null
  max_dd: number | null
}

export interface HoldingPeriodResponse {
  as_of?: string | null
  /** UTC time of the refresh that fitted this frozen result. */
  built_at?: string | null
  zone: string
  cost: number
  signal_window: number
  best_k: number
  best_sharpe_net: number | null
  periods: HoldingPeriodRow[]
}

// --- Market pulse ---

export interface BriefMove {
  id: string
  group: string
  /** The finished sentence, written by the backend. */
  text: string
  day: string
  /** Page that shows the series. */
  to: string
  z: number | null
  /** How many of the `n` past changes were closer to the usual change of the series. */
  beats: number | null
  n: number | null
  in_text: boolean
}

export interface BriefText {
  headline: string
  sentences: { text: string; facts: string[] }[]
  source: 'model' | 'template'
  model: string | null
  note: string
}

export interface BriefReading {
  zone: string
  /** Null: no call is open. */
  direction: 'up' | 'down' | 'none' | null
  strength: string | null
  target_date: string | null
  n_scored: number
  hit_rate: number | null
  naive_hit_rate: number | null
}

export interface BriefResponse {
  as_of: string | null
  built_at: string | null
  /** Null until a refresh has written one, or when its build failed (`error`). */
  text: BriefText | null
  moves: BriefMove[]
  missing: string[]
  calls: {
    window_days: number
    desk: { model: string; n_days: number; crps: number | null; crps_baseline: number | null }
    readings: BriefReading[]
  } | null
  error: string
}

export interface MarketPulseSpread {
  zone: string
  css: number | null
  cds: number | null
  regime: string | null
}

export interface MarketPulseSignal {
  zone: string
  zscore: number | null
  pct_rank_1yr: number | null
}

export interface MarketPulseResponse {
  /** When the frozen fair-value z-score strip was fitted. */
  signal_built_at?: string | null
  as_of: string
  ttf_eur_mwh: number | null
  ttf_d1: number | null
  eua_eur_t: number | null
  eua_d1: number | null
  eu_storage_pct: number | null
  eu_storage_vs_avg5: number | null
  de_lu_price: number | null
  de_lu_vs_30d_pct: number | null
  spreads: MarketPulseSpread[]
  rebap_today_mean: number | null
  rebap_date: string | null
  signal: MarketPulseSignal[]
}

export interface TtfWinterPremiumYear {
  gas_year: number
  winter_avg: number | null
  summer_avg: number | null
  premium: number | null
  winter_n: number
  summer_n: number
  is_partial: boolean
}

export interface TtfWinterPremiumResponse {
  years: TtfWinterPremiumYear[]
  avg_premium_pre_crisis: number | null
  current_gas_year: number
  as_of: string
}

export interface ReMeritOrderBin {
  re_bin: string
  re_mid: number
  mean_price: number | null
  p25_price: number | null
  p75_price: number | null
  count: number
}

export interface ReMeritOrderZone {
  zone: string
  correlation: number
  bins: ReMeritOrderBin[]
}

export interface ReMeritOrderResponse {
  zones: ReMeritOrderZone[]
  as_of: string
}

// Phase 81: Annual negative-price hours trend by zone
export interface NegPriceAnnualYear {
  year: number
  total_neg_hours: number
  days_observed: number
  is_partial: boolean
  projected_full_year: number | null
}

export interface NegPriceAnnualZone {
  zone: string
  years: NegPriceAnnualYear[]
}

export interface NegPriceAnnualResponse {
  zones: NegPriceAnnualZone[]
  current_year: number
  as_of: string
}

// Phase 82: Monthly cross-zone price dispersion
export interface ZoneDispersionMonth {
  month: string
  std_eur: number
  range_eur: number
  avg_eur: number
  n_days: number
}

export interface ZoneDispersionResponse {
  months: ZoneDispersionMonth[]
  avg_std_2025: number | null
  avg_std_2026_ytd: number | null
  peak_month: string | null
  peak_std: number | null
  as_of: string
}

// Phase 83: Peak-offpeak spread trend (EU duck curve)
export interface PeakOffpeakPoint {
  month: string
  zone: string
  peak_eur: number
  offpeak_eur: number
  spread_eur: number
}

export interface PeakOffpeakResponse {
  data: PeakOffpeakPoint[]
  zones: string[]
  inversion_onset: Record<string, string | null>
  current_spread: Record<string, number | null>
  as_of: string
}
