from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class FrozenStamp(BaseModel):
    """Provenance of a frozen model result (Wave 3): refresh builds it once, the API replays it.

    ``as_of`` is the last date the result covers, ``built_at`` the UTC time of the refresh
    that fitted it. Subclasses that already declare ``as_of`` keep their own declaration.
    """

    as_of: str | None = None
    built_at: str | None = None


class HealthResponse(BaseModel):
    ok: bool
    refreshed_at_gas: str | None = None
    refreshed_at_power: str | None = None


class BehindZone(BaseModel):
    name: str
    latest: str
    age_days: int


class SourceFreshness(BaseModel):
    """Age of one source behind a page, from the data's own dates (analytics/freshness.py)."""

    dataset: str
    source: str
    label: str
    latest: str | None
    age_days: int | None
    max_lag_days: int
    stale: bool
    behind: list[BehindZone] = []


class MetaResponse(BaseModel):
    gas_countries: list[str]
    gas_refreshed_at: str | None = None
    power_zones: list[str] = []
    power_refreshed_at: str | None = None
    spreads_refreshed_at: str | None = None
    imbalance_refreshed_at: str | None = None
    freshness: list[SourceFreshness] = []
    freshness_error: str | None = None


# Gas map


class StorageLatestRow(BaseModel):
    country: str
    gas_day: str
    full_pct: float | None
    d7_pct: float | None = None
    vs_avg5_pct: float | None = None
    yoy_pct: float | None = None
    injection: float | None = None
    withdrawal: float | None = None
    working_gas_volume: float | None = None


class GasMapResponse(BaseModel):
    as_of: str
    rows: list[StorageLatestRow]
    pipeline_offline_bcm: float | None = None


class StorageFacilityItem(BaseModel):
    id: str
    name: str
    operator: str | None = None
    country: str
    lat: float
    lon: float
    capacity_twh: float | None = None
    fill_pct: float | None = None


class StorageFacilitiesResponse(BaseModel):
    facilities: list[StorageFacilityItem]


# Gas pace-to-target


class GasPacePoint(BaseModel):
    gas_day: str
    full_pct: float | None = None
    avg5: float | None = None
    projected: float | None = None
    net_inj_gwh_d: float | None = None
    seas_inj_avg: float | None = None
    seas_inj_p25: float | None = None
    seas_inj_p75: float | None = None


class GasPaceStats(BaseModel):
    country: str
    # Nov-Mar is 'withdrawal': no pace verdict and no projection
    season: Literal["injection", "withdrawal"]
    current_pct: float | None
    current_date: str
    target_date: str
    target_pct: float
    days_to_target: int
    pct_gap: float | None
    required_gwh_per_day: float | None
    current_rate_gwh_per_day: float | None
    days_at_current_rate: float | None
    on_track: bool | None
    seasonal_inj_avg_gwh_d: float | None = None
    seasonal_inj_p25_gwh_d: float | None = None
    seasonal_inj_p75_gwh_d: float | None = None
    # The latest legal window (1 Oct to 1 Dec) and the fullest day reached in it
    window_start: str
    window_end: str
    window_best_pct: float | None = None
    window_best_day: str | None = None
    history: list[GasPacePoint]


class GasPaceResponse(BaseModel):
    eu: GasPaceStats


class CountryPaceRow(BaseModel):
    country: str
    current_pct: float | None
    current_rate_gwh_per_day: float | None
    required_gwh_per_day: float | None
    pct_gap: float | None
    on_track: bool | None


class GasPaceCountriesResponse(BaseModel):
    season: Literal["injection", "withdrawal"]
    target_date: str
    rows: list[CountryPaceRow]


class ImbalanceHourlyPoint(BaseModel):
    hour: int
    avg_eur: float | None
    p25_eur: float | None
    p75_eur: float | None
    neg_pct: float | None


class ImbalanceProfileResponse(BaseModel):
    days: int
    rows: list[ImbalanceHourlyPoint]


# Gas physical flows (ENTSOG)


class GasFlowItem(BaseModel):
    country: str
    period_date: str
    net_gwh_d: float | None
    entry_gwh_d: float | None = None
    exit_gwh_d: float | None = None


class GasFlowResponse(BaseModel):
    as_of: str | None
    rows: list[GasFlowItem]


class GasFlowCountryResponse(BaseModel):
    country: str
    rows: list[GasFlowItem]


# Gas country detail


class SeasonalPoint(BaseModel):
    gas_day: str
    full_pct: float | None
    injection: float | None = None
    withdrawal: float | None = None


class SeasonalBandPoint(BaseModel):
    doy: int
    avg5: float | None
    min5: float | None
    max5: float | None


class GasDoyPoint(BaseModel):
    doy: int
    full_pct: float | None


class GasYearTrack(BaseModel):
    year: int
    data: list[GasDoyPoint]


class GasCountryResponse(BaseModel):
    country: str
    latest: StorageLatestRow | None
    current_year: list[SeasonalPoint]
    prior_year: list[SeasonalPoint]
    seasonal_band: list[SeasonalBandPoint]
    yearly_tracks: list[GasYearTrack] = []
    pace: GasPaceStats | None = None


# Power map


class PowerLatestRow(BaseModel):
    zone: str
    price_date: str
    base_eur: float | None
    peak_eur: float | None = None
    vs_30d_pct: float | None = None
    day_range_eur: float | None = None
    neg_hours: int | None = None
    pct_rank_2yr: float | None = None


class PowerMapResponse(BaseModel):
    as_of: str
    price_date: str
    rows: list[PowerLatestRow]


class PowerHourlyMapResponse(BaseModel):
    """Hourly mean prices of every zone, one value per entry of ``hours`` (null = not published)."""

    as_of: str | None
    hours: list[str]
    zones: dict[str, list[float | None]]


# Power zone detail


class PowerHourlyPoint(BaseModel):
    ts: str
    price_eur_mwh: float | None


class PowerDailyPoint(BaseModel):
    price_date: str
    base_eur: float | None
    peak_eur: float | None = None
    offpeak_eur: float | None = None
    day_range_eur: float | None = None
    neg_hours: int | None = None
    min_eur: float | None = None
    max_eur: float | None = None


class PowerZoneResponse(BaseModel):
    zone: str
    latest: PowerLatestRow | None
    hourly_recent: list[PowerHourlyPoint]
    daily_history: list[PowerDailyPoint]
    generation_mix: GenerationMixRow | None = None
    generation_hourly: list[GenHourlyPoint] = []
    net_import_mw: float | None = None
    net_import_date: str | None = None


class HourlyProfilePoint(BaseModel):
    hour: int
    avg_eur: float | None
    p25_eur: float | None
    p75_eur: float | None
    neg_pct: float | None


class PowerZoneProfileResponse(BaseModel):
    zone: str
    days: int
    rows: list[HourlyProfilePoint]


class DowPoint(BaseModel):
    dow: int
    label: str
    avg_eur: float | None


class MonthPoint(BaseModel):
    month: int
    label: str
    avg_eur: float | None
    avg_neg_hrs: float | None


class PowerSeasonalityResponse(BaseModel):
    zone: str
    dow: list[DowPoint]
    monthly: list[MonthPoint]


# Spreads


class SpreadsDailyPoint(BaseModel):
    price_date: str
    power_de: float | None
    ttf: float | None
    eua: float | None
    coal_eur_mwh: float | None
    css: float | None
    cds: float | None
    fss: float | None
    regime_threshold: str | None = None
    disruption_bcm: float | None = None


class SpreadsResponse(BaseModel):
    as_of: str | None
    rows: list[SpreadsDailyPoint]


# Prices


class PricesDailyPoint(BaseModel):
    price_date: str
    ttf_eur_mwh: float | None
    eua_eur_t: float | None
    coal_usd_t: float | None
    hh_usd_mmbtu: float | None
    nbp_eur_mwh: float | None
    hh_eur_mwh: float | None = None


class PricesResponse(BaseModel):
    as_of: str | None
    rows: list[PricesDailyPoint]


class TtfCurvePoint(BaseModel):
    contract: str
    settlement: float
    tenor_type: str


class TtfCurveResponse(BaseModel):
    as_of: str | None
    price_date: str | None = None  # settlement day of the curve; as_of is the refresh time
    rows: list[TtfCurvePoint]


class PriceRegimePoint(BaseModel):
    price_date: str
    ttf_vol_30d: float | None
    eua_vol_30d: float | None
    ttf_eua_corr_90d: float | None


class PriceRegimeResponse(BaseModel):
    rows: list[PriceRegimePoint]


class TtfSeasonalMonth(BaseModel):
    month: int
    label: str
    min: float | None = None
    p25: float | None = None
    median: float | None = None
    p75: float | None = None
    max: float | None = None
    current: float | None = None
    n_years: int


class TtfSeasonalityResponse(BaseModel):
    current_month: int
    months: list[TtfSeasonalMonth]


# Flows


class BorderFlowRow(BaseModel):
    from_zone: str
    to_zone: str
    net_flow_mw: float | None


class FlowsResponse(BaseModel):
    price_date: str | None
    rows: list[BorderFlowRow]


# Power congestion (NTC vs scheduled)


class CongestionRow(BaseModel):
    from_zone: str
    to_zone: str
    price_date: str
    ntc_mw: float | None
    scheduled_mw: float | None
    utilization_pct: float | None


class CongestionResponse(BaseModel):
    as_of: str | None
    rows: list[CongestionRow]


class CongestionBorderResponse(BaseModel):
    from_zone: str
    to_zone: str
    rows: list[CongestionRow]


class BorderFlowHistPoint(BaseModel):
    price_date: str
    net_flow_mw: float | None


class BorderFlowHistResponse(BaseModel):
    from_zone: str
    to_zone: str
    rows: list[BorderFlowHistPoint]


class ZoneNetFlowRow(BaseModel):
    zone: str
    net_import_mw: float | None


class ZoneNetFlowsResponse(BaseModel):
    price_date: str | None
    rows: list[ZoneNetFlowRow]


# Generation mix (used in PowerZoneResponse)


class GenerationMixRow(BaseModel):
    zone: str
    gen_date: str | None
    biomass: float | None = None
    coal: float | None = None
    gas: float | None = None
    geothermal: float | None = None
    hydro: float | None = None
    nuclear: float | None = None
    oil: float | None = None
    other: float | None = None
    solar: float | None = None
    wind: float | None = None
    renewable_pct: float | None = None
    total_mw: float | None = None


# Generation map + zone endpoints


class GenMapItem(BaseModel):
    zone: str
    gen_date: str | None
    renewable_pct: float | None
    solar_mw: float | None = None
    wind_mw: float | None = None
    hydro_mw: float | None = None
    gas_mw: float | None = None
    coal_mw: float | None = None
    nuclear_mw: float | None = None
    biomass_mw: float | None = None
    geothermal_mw: float | None = None
    oil_mw: float | None = None
    other_mw: float | None = None
    total_mw: float | None = None


class GenMapResponse(BaseModel):
    as_of: str | None
    zones: list[GenMapItem]
    min_date: str | None = None
    max_date: str | None = None


class GenHourlyPoint(BaseModel):
    ts: str
    biomass: float | None = None
    coal: float | None = None
    gas: float | None = None
    geothermal: float | None = None
    hydro: float | None = None
    nuclear: float | None = None
    oil: float | None = None
    other: float | None = None
    solar: float | None = None
    wind: float | None = None


class GenDailyPoint(BaseModel):
    gen_date: str
    renewable_pct: float | None
    solar: float | None = None
    wind: float | None = None
    hydro: float | None = None
    gas: float | None = None
    coal: float | None = None
    nuclear: float | None = None
    biomass: float | None = None
    geothermal: float | None = None
    oil: float | None = None
    other: float | None = None
    total_mw: float | None = None


class GenZoneResponse(BaseModel):
    zone: str
    gen_date: str | None
    renewable_pct: float | None = None
    total_mw: float | None = None
    dominant_fuel: str | None = None
    hourly: list[GenHourlyPoint]
    daily: list[GenDailyPoint]


class IslandDailyPoint(BaseModel):
    """One day of island supply. Every field is nullable: days inside the source gap are
    present with all-null values so charts render a break rather than interpolating."""

    gen_date: str
    net_import_mw: float | None = None
    min_import_mw: float | None = None
    max_import_mw: float | None = None
    local_gen_mw: float | None = None
    oil_mw: float | None = None
    renewable_mw: float | None = None
    total_supply_mw: float | None = None
    import_share_pct: float | None = None
    renewable_share_pct: float | None = None


class IslandHourlyPoint(BaseModel):
    ts: str
    net_import_mw: float | None = None
    oil_mw: float | None = None
    renewable_mw: float | None = None
    total_supply_mw: float | None = None


class IslandProfilePoint(BaseModel):
    hour: int
    net_import_mw: float | None = None
    oil_mw: float | None = None
    renewable_mw: float | None = None
    import_share_pct: float | None = None


class IslandResponse(BaseModel):
    zone: str
    gen_date: str | None = None
    net_import_mw: float | None = None
    local_gen_mw: float | None = None
    oil_mw: float | None = None
    renewable_mw: float | None = None
    total_supply_mw: float | None = None
    import_share_pct: float | None = None
    renewable_share_pct: float | None = None
    max_import_mw: float | None = None
    peak_supply_mw: float | None = None
    data_start: str | None = None
    data_end: str | None = None
    # Days inside [data_start, data_end] with no published data. Surfaced so the UI can
    # state the gap instead of leaving an unexplained hole in the history chart.
    gap_days: int | None = None
    # Distinct days behind each hour of `profile`. The window is capped at a year but is
    # currently far shorter, because the source gap swallows most of it.
    profile_days: int | None = None
    daily: list[IslandDailyPoint]
    hourly: list[IslandHourlyPoint]
    profile: list[IslandProfilePoint]


class GenAnnualRow(BaseModel):
    zone: str
    year: int
    renewable_pct: float | None


class GenTrendsResponse(BaseModel):
    zones: list[str]
    years: list[int]
    rows: list[GenAnnualRow]


class CapacityFactorPoint(BaseModel):
    gen_date: str
    wind_cf: float | None = None
    solar_cf: float | None = None
    wind_mw: float | None = None
    solar_mw: float | None = None
    wind_installed_mw: float | None = None
    solar_installed_mw: float | None = None


class GenCapacityResponse(BaseModel):
    zone: str
    wind_installed_mw: float | None = None
    solar_installed_mw: float | None = None
    daily: list[CapacityFactorPoint]


class BatteryHourlyPoint(BaseModel):
    ts: str
    rebap_price: float | None
    charge_mw: float | None
    discharge_mw: float | None
    soc_mwh: float | None
    cumulative_pnl_eur: float | None


class BatterySummary(BaseModel):
    total_pnl_eur: float | None
    n_charge_hours: int | None
    n_discharge_hours: int | None
    avg_spread_captured_eur: float | None
    avg_buy_price_eur: float | None
    avg_sell_price_eur: float | None
    trailing_days: int | None
    # Days whose LP was not a proven optimum: skipped, never shown as zero-profit days.
    days_failed: int | None = None


class BatteryResponse(BaseModel):
    as_of: str | None
    summary: BatterySummary | None
    hourly: list[BatteryHourlyPoint]


class DivergenceLatestRow(BaseModel):
    from_zone: str
    to_zone: str
    price_date: str
    from_price: float | None
    to_price: float | None
    diff_eur_mwh: float | None


class DivergenceDailyPoint(BaseModel):
    price_date: str
    from_price: float | None
    to_price: float | None
    diff_eur_mwh: float | None


class DivergenceBorderHistory(BaseModel):
    from_zone: str
    to_zone: str
    history: list[DivergenceDailyPoint]


class DivergenceResponse(BaseModel):
    as_of: str | None
    rows: list[DivergenceLatestRow]
    history: list[DivergenceBorderHistory]


class ImbalanceRecentPoint(BaseModel):
    ts: str
    rebap_eur_mwh: float | None


class ImbalanceDailyPoint(BaseModel):
    price_date: str
    mean_eur: float | None
    min_eur: float | None
    max_eur: float | None


class ImbalanceLatest(BaseModel):
    current_ts: str
    rebap_eur_mwh: float | None
    today_mean: float | None
    today_min: float | None
    today_max: float | None


class ImbalanceResponse(BaseModel):
    as_of: str | None
    latest: ImbalanceLatest | None
    recent: list[ImbalanceRecentPoint]
    daily: list[ImbalanceDailyPoint]


class ImbalanceEstimatePoint(BaseModel):
    ts: str
    est_eur_mwh: float
    status: int


class ImbalanceEstimateDay(BaseModel):
    price_date: str
    mean_eur: float
    n: int


class ImbalanceEstimateGap(BaseModel):
    scope: str
    year: int
    n: int
    median_gap: float
    mean_gap: float
    p95_gap: float
    max_gap: float
    mean_settled: float


class ImbalanceEstimateResponse(BaseModel):
    polled_at: str | None
    rows: list[ImbalanceEstimatePoint]
    daily: list[ImbalanceEstimateDay]
    gap: list[ImbalanceEstimateGap]
    build_error: str | None


class EuAnnualFuelRow(BaseModel):
    year: int
    solar_mw: float | None
    wind_mw: float | None
    nuclear_mw: float | None
    hydro_mw: float | None
    gas_mw: float | None
    coal_mw: float | None
    biomass_mw: float | None
    other_mw: float | None
    zones: int


class EuAnnualFuelResponse(BaseModel):
    rows: list[EuAnnualFuelRow]


class MultiZoneSpreadRow(BaseModel):
    price_date: str
    zone: str
    power_eur_mwh: float | None
    css: float | None
    cds: float | None
    fss: float | None
    regime_threshold: str | None


class MultiZoneSpreadsResponse(BaseModel):
    as_of: str | None
    zones: list[str]
    rows: list[MultiZoneSpreadRow]


class ZoneCorrelationRow(BaseModel):
    zone_a: str
    zone_b: str
    correlation: float | None


class PowerCorrelationResponse(BaseModel):
    window_days: int
    rows: list[ZoneCorrelationRow]


class TtfCurveSnapshotRow(BaseModel):
    snapshot_label: str
    contract: str
    settlement: float
    tenor_type: str
    sort_key: int


class TtfCurveSnapshotsResponse(BaseModel):
    rows: list[TtfCurveSnapshotRow]


class ImbalanceMonthlyRow(BaseModel):
    year: int
    month: int
    avg_eur: float | None
    p25_eur: float | None
    p75_eur: float | None
    neg_pct: float | None
    n_days: int


class ImbalanceMonthlyResponse(BaseModel):
    rows: list[ImbalanceMonthlyRow]


class RebapSignalPerfBlock(BaseModel):
    sharpe: float | None
    cum_pnl: float
    max_dd_eur: float


class RebapCoefStability(BaseModel):
    mean: float
    std: float
    cv: float | None


class RebapSignalCoef(BaseModel):
    wind_fc_d: RebapCoefStability
    rebap_dev_lag1: RebapCoefStability
    nrv_dev_lag1: RebapCoefStability


class RebapEquityPoint(BaseModel):
    date: str
    cum_net_pnl: float
    cum_naive_pnl: float


class RebapSignalToday(BaseModel):
    gen_date: str
    pred_excess: float
    direction: str
    rebap_roll5: float
    wind_fc_d: float
    rebap_dev_lag1: float
    nrv_dev_lag1: float


class RebapSignalResponse(FrozenStamp):
    n_oos: int
    accuracy_pct: float
    naive_accuracy_pct: float
    weekday_accuracy_pct: float
    naive_pos_rate_pct: float
    cost_per_mwh: float
    model: RebapSignalPerfBlock
    naive_excess: RebapSignalPerfBlock
    structural_long: RebapSignalPerfBlock
    coef: RebapSignalCoef
    equity_curve: list[RebapEquityPoint]
    signal_today: RebapSignalToday | None


class GenMonthlyRow(BaseModel):
    year: int
    month: int
    renewable_pct: float | None
    solar_pct: float | None
    wind_pct: float | None
    nuclear_pct: float | None
    gas_pct: float | None
    coal_pct: float | None
    n_zones: int


class GenMonthlyResponse(BaseModel):
    rows: list[GenMonthlyRow]


class EuCiDailyPoint(BaseModel):
    gen_date: str
    ci_gco2_kwh: float | None
    re_pct: float | None
    fossil_pct: float | None


class EuCiDailyResponse(BaseModel):
    rows: list[EuCiDailyPoint]


class EuCfLatestResponse(BaseModel):
    gen_date: str | None
    wind_cf: float | None
    solar_cf: float | None
    wind_installed_gw: float | None
    solar_installed_gw: float | None
    wind_cf_month_avg: float | None
    solar_cf_month_avg: float | None
    wind_cf_month_pct_rank: float | None
    solar_cf_month_pct_rank: float | None


class ZoneCfRow(BaseModel):
    zone: str
    gen_date: str
    wind_cf: float | None
    solar_cf: float | None
    wind_installed_mw: float | None
    solar_installed_mw: float | None


class ZoneCfResponse(BaseModel):
    gen_date: str | None
    rows: list[ZoneCfRow]


class EuPriceRePoint(BaseModel):
    price_date: str
    eu_avg_eur: float | None
    re_pct: float | None


class EuPriceReResponse(BaseModel):
    rows: list[EuPriceRePoint]


class StorageCountryRow(BaseModel):
    gas_day: str
    EU: float | None = None
    EU_avg5: float | None = None
    DE: float | None = None
    FR: float | None = None
    NL: float | None = None
    AT: float | None = None
    IT: float | None = None
    ES: float | None = None


class StorageCountryResponse(BaseModel):
    rows: list[StorageCountryRow]


class PowerMonthlyCell(BaseModel):
    zone: str
    yr: int
    mo: int
    avg_eur: float | None = None
    neg_day_pct: float | None = None


class PowerMonthlyResponse(BaseModel):
    zones: list[str]
    months: list[str]
    cells: list[PowerMonthlyCell]


class EuGenHourlyPoint(BaseModel):
    ts: str
    wind: float | None = None
    solar: float | None = None
    hydro: float | None = None
    nuclear: float | None = None
    gas: float | None = None
    coal: float | None = None
    biomass: float | None = None
    other_fuel: float | None = None
    n_zones: int | None = None


class EuGenHourlyResponse(BaseModel):
    rows: list[EuGenHourlyPoint]


class EuDuckCurvePoint(BaseModel):
    hour: int
    avg_eur: float | None = None
    p25_eur: float | None = None
    p75_eur: float | None = None
    neg_pct: float | None = None
    n_zones: int | None = None


class EuDuckCurveResponse(BaseModel):
    rows: list[EuDuckCurvePoint]


class CapacityAnnualRow(BaseModel):
    yr: int
    wind_gw: float
    solar_gw: float
    n_zones: int


class CapacityAnnualResponse(BaseModel):
    rows: list[CapacityAnnualRow]


class NegHoursMonthlyRow(BaseModel):
    month: str
    eu_avg: float | None = None
    es: float | None = None
    fr: float | None = None
    de: float | None = None
    nl: float | None = None


class NegHoursMonthlyResponse(BaseModel):
    rows: list[NegHoursMonthlyRow]


class GasPriceScatterRow(BaseModel):
    gas_day: str
    fill_pct: float
    ttf_eur_mwh: float


class GasPriceScatterResponse(BaseModel):
    rows: list[GasPriceScatterRow]


class NegHoursZoneRow(BaseModel):
    zone: str
    neg_pct_30d: float
    n_days: int


class NegHoursZoneResponse(BaseModel):
    window_days: int
    rows: list[NegHoursZoneRow]


class ZonePriceReCorrRow(BaseModel):
    zone: str
    corr: float
    avg_price_eur: float
    avg_re_pct: float
    n_days: int


class ZonePriceReCorrResponse(BaseModel):
    window_days: int
    rows: list[ZonePriceReCorrRow]


class MonthlyFuelMixRow(BaseModel):
    month: int
    solar_pct: float
    wind_pct: float
    nuclear_pct: float
    hydro_pct: float
    gas_pct: float
    coal_pct: float
    biomass_pct: float
    other_pct: float


class MonthlyFuelMixResponse(BaseModel):
    rows: list[MonthlyFuelMixRow]


class ZoneHourlyProfileRow(BaseModel):
    zone: str
    hour: int
    avg_eur: float | None
    neg_pct: float | None


class ZoneHourlyProfilesResponse(BaseModel):
    rows: list[ZoneHourlyProfileRow]


class ZoneTtfCorrRow(BaseModel):
    zone: str
    corr: float
    n_days: int


class ZoneTtfCorrResponse(BaseModel):
    window_days: int
    rows: list[ZoneTtfCorrRow]


class ZoneCarbonIntensityRow(BaseModel):
    zone: str
    ci_g_kwh: float
    avg_re_pct: float
    n_days: int


class ZoneCarbonIntensityResponse(BaseModel):
    window_days: int
    rows: list[ZoneCarbonIntensityRow]


class ForecastAccuracyRow(BaseModel):
    zone: str
    wind_mae_mw: float | None
    wind_avg_mw: float | None
    solar_mae_mw: float | None
    solar_avg_mw: float | None
    wind_installed_mw: float | None
    solar_installed_mw: float | None
    wind_mae_pct: float | None
    solar_mae_pct: float | None
    n_hours: int


class ForecastAccuracyResponse(BaseModel):
    window_days: int
    rows: list[ForecastAccuracyRow]


class CrossZoneSpreadPoint(BaseModel):
    price_date: str
    zone: str
    spread_eur: float


class CrossZoneSpreadResponse(BaseModel):
    ref_zone: str
    country: str
    window_days: int
    zones: list[str]
    rows: list[CrossZoneSpreadPoint]


# US natural gas storage (EIA weekly regional)


class UsStorageLatestRow(BaseModel):
    region: str
    week_date: str
    value_bcf: float | None
    week_change_bcf: float | None = None
    yoy_bcf: float | None = None
    vs_avg5_bcf: float | None = None
    vs_avg5_pct: float | None = None
    implied_fill_pct: float | None = None
    avg5_bcf: float | None = None
    min5_bcf: float | None = None
    max5_bcf: float | None = None


class UsStorageMapResponse(BaseModel):
    as_of: str
    rows: list[UsStorageLatestRow]


class UsStorageWeekPoint(BaseModel):
    week_date: str
    value_bcf: float | None


class UsStorageSeasonalPoint(BaseModel):
    week_of_year: int
    avg5: float | None
    min5: float | None
    max5: float | None


class UsStorageRegionResponse(BaseModel):
    region: str
    latest: UsStorageLatestRow
    history: list[UsStorageWeekPoint]
    seasonal: list[UsStorageSeasonalPoint]


class UsPaceWeekPoint(BaseModel):
    week_date: str
    value_bcf: float | None
    avg5: float | None = None
    min5: float | None = None
    max5: float | None = None
    projected: float | None = None


class UsPaceStats(BaseModel):
    season: str  # injection (April-October) | withdrawal (November-March)
    current_bcf: float | None
    current_date: str
    end_date: str  # 31 October or 31 March
    weeks_left: int
    avg_end_bcf: float | None  # 5-year average level at the end of the season
    projected_end_bcf: float | None  # current + the 5-year average change over the weeks left
    current_rate_bcf_w: float | None  # this week's change (negative = withdrawal)
    seasonal_rate_bcf_w: float | None  # 5-year average change in the same week
    history: list[UsPaceWeekPoint]


class UsPaceResponse(BaseModel):
    us48: UsPaceStats


# US power generation


class UsPowerFuelPoint(BaseModel):
    fueltype: str
    fuel_name: str
    value_mwh: float


class UsPowerRegionLatest(BaseModel):
    region: str
    region_name: str
    period: str
    fuels: list[UsPowerFuelPoint]
    ng_mwh: float
    ng_pct: float
    total_mwh: float


class UsPowerMixResponse(BaseModel):
    as_of: str
    regions: list[UsPowerRegionLatest]


class UsPowerHourlyPoint(BaseModel):
    period: str
    ng_mwh: float
    total_mwh: float
    ng_pct: float


class UsPowerHistoryResponse(BaseModel):
    region: str
    region_name: str
    hourly: list[UsPowerHourlyPoint]


# US NG power plants (cleanview + EIA-860)


class UsNgPlant(BaseModel):
    plant_id: int
    name: str
    state: str
    county: str
    lat: float
    lon: float
    nameplate_mw: float | None
    entity_name: str
    ba_code: str
    op_year: int | None
    gen_gwh: float | None
    category: str
    cleanview_url: str


class UsNgPlantsResponse(BaseModel):
    count: int
    plants: list[UsNgPlant]


# Fundamental value model


class FundamentalCoefficients(BaseModel):
    intercept: float
    ttf_eur_mwh: float
    eua_eur_t: float
    wind_pct: float
    solar_pct: float
    r2: float
    n: int


class FundamentalPoint(BaseModel):
    price_date: str
    actual: float
    fitted: float
    residual: float
    zscore: float


class FundamentalCurrent(BaseModel):
    actual: float
    fitted: float
    residual: float
    zscore: float
    pct_rank_1yr: int
    half_life_days: float | None = None


class RollingCoefPoint(BaseModel):
    date: str
    ttf_eur_mwh: float
    eua_eur_t: float
    wind_pct: float
    solar_pct: float
    r2: float


class FundamentalModelResponse(FrozenStamp):
    zone: str
    coefficients: FundamentalCoefficients
    series: list[FundamentalPoint]
    current: FundamentalCurrent
    rolling_coefs: list[RollingCoefPoint] = []


class SignalSnapshotRow(BaseModel):
    zone: str
    actual: float
    fitted: float
    residual: float
    zscore: float
    pct_rank_1yr: int
    r2: float


class SignalSnapshotResponse(FrozenStamp):
    as_of: str | None
    rows: list[SignalSnapshotRow]


class CfMapRow(BaseModel):
    zone: str
    gen_date: str
    wind_cf: float | None
    solar_cf: float | None
    wind_mw: float | None
    solar_mw: float | None
    wind_installed_mw: float | None
    solar_installed_mw: float | None


class CfMapResponse(BaseModel):
    gen_date: str | None
    rows: list[CfMapRow]


class WindPriceBin(BaseModel):
    wind_bin: str
    bin_order: int
    wind_lo: int
    wind_hi: int
    n: int
    median_price: float
    mean_price: float
    std_price: float
    mean_residual: float
    median_residual: float


class WindPriceInterpretation(BaseModel):
    nonlinear_premium_eur: float | None
    cv_low_wind_pct: float | None
    cv_high_wind_pct: float | None


class WindPriceAnalysisResponse(FrozenStamp):
    zone: str
    as_of: str | None
    bins: list[WindPriceBin]
    interpretation: WindPriceInterpretation


class BacktestEquityPoint(BaseModel):
    date: str
    daily_pnl: float
    cum_pnl: float
    zscore: float
    position: float
    in_sample: bool


class BacktestStats(BaseModel):
    sharpe_oos: float | None
    sharpe_is: float | None
    sharpe_all: float | None
    hit_rate_pct: float
    hit_rate_oos_pct: float
    max_dd_eur: float
    n_oos: int
    n_is: int
    avg_daily_pnl: float
    pnl_std: float


class FundamentalBacktestResponse(FrozenStamp):
    zone: str
    equity: list[BacktestEquityPoint]
    stats: BacktestStats


class ModelFitMetrics(BaseModel):
    rmse: float | None
    mae: float | None
    r2: float | None
    n: int


class ModelMetricsByRegime(BaseModel):
    overall: ModelFitMetrics
    low_wind: ModelFitMetrics
    high_wind: ModelFitMetrics


class NonlinearImprovement(BaseModel):
    rmse_pct: float | None
    low_wind_rmse_pct: float | None
    r2_delta: float | None


class NonlinearScatterPoint(BaseModel):
    price_date: str
    wind_pct: float
    actual: float
    pred_linear: float
    pred_nonlinear: float


class NonlinearModelResponse(FrozenStamp):
    zone: str
    as_of: str | None
    n_oos: int
    knot_pct: float
    hinge_coef_eur_per_pp: float
    linear: ModelMetricsByRegime
    nonlinear: ModelMetricsByRegime
    improvement: NonlinearImprovement
    scatter: list[NonlinearScatterPoint]


class BacktestModelStats(BaseModel):
    sharpe: float | None
    sharpe_low_wind: float | None
    hit_rate_pct: float
    cum_pnl: float
    max_dd_eur: float
    avg_daily_pnl: float
    n: int
    n_low_wind: int


class NonlinearBacktestImprovement(BaseModel):
    sharpe_delta: float | None
    sharpe_low_wind_delta: float | None
    cum_pnl_delta: float
    hit_rate_delta: float


class NonlinearBacktestEquityPoint(BaseModel):
    date: str
    cum_linear: float
    cum_nonlinear: float
    wind_pct: float


class LookaheadPremium(BaseModel):
    actual_nonlinear_sharpe: float | None
    actual_linear_sharpe: float | None
    forecast_nonlinear_sharpe: float | None
    premium_sharpe: float | None


class NonlinearBacktestResponse(FrozenStamp):
    zone: str
    as_of: str | None
    n_eval: int
    signal_window: int
    knot_pct: float
    source: str
    linear: BacktestModelStats
    nonlinear: BacktestModelStats
    improvement: NonlinearBacktestImprovement
    lookahead: LookaheadPremium | None
    equity: list[NonlinearBacktestEquityPoint]


class CostSweepPoint(BaseModel):
    cost: float
    linear_sharpe: float | None
    nonlinear_sharpe: float | None
    linear_cum_pnl: float
    nonlinear_cum_pnl: float
    sharpe_delta: float | None
    cum_pnl_delta: float


class CostRobustnessGross(BaseModel):
    linear_sharpe: float | None
    nonlinear_sharpe: float | None
    linear_cum_pnl: float
    nonlinear_cum_pnl: float


class CostRobustnessResponse(FrozenStamp):
    zone: str
    as_of: str | None
    n_eval: int
    avg_turnover_linear: float
    avg_turnover_nonlinear: float
    gross: CostRobustnessGross
    breakeven_cost_sharpe: float | None
    breakeven_cost_cum: float | None
    sweep: list[CostSweepPoint]


class EdgeByZoneRow(BaseModel):
    zone: str
    mean_wind_pct: float
    n_eval: int
    sharpe_lin: float | None
    sharpe_nl: float | None
    sharpe_delta_gross: float
    sharpe_delta_net: float | None
    cum_pnl_delta_gross: float


class EdgeByZoneResponse(FrozenStamp):
    cost: float
    zones: list[EdgeByZoneRow]
    slope: float | None
    intercept: float | None
    corr: float | None
    dose_response_holds: bool


class EnrichedFactorStability(BaseModel):
    mean: float
    std: float
    cv: float | None


class EnrichedModelCoef(BaseModel):
    residual_demand_gw: EnrichedFactorStability
    ttf_change: EnrichedFactorStability
    nuclear_lag1_gw: EnrichedFactorStability


class EnrichedModelStats(BaseModel):
    rmse_overall: float | None
    rmse_low_wind: float | None
    sharpe_net: float | None


class EnrichedModelImprovement(BaseModel):
    rmse_pct: float | None
    low_wind_rmse_pct: float | None
    sharpe_delta: float | None


class EnrichedModelResponse(FrozenStamp):
    zone: str
    as_of: str | None
    n_oos: int
    source: str
    knot_pct: float
    baseline: EnrichedModelStats
    enriched: EnrichedModelStats
    improvement: EnrichedModelImprovement
    coef: EnrichedModelCoef
    factors_added: list[str]
    factors_deferred: list[str]


class NuclearWindCoef(BaseModel):
    mean: float
    std: float
    cv: float | None


class NuclearWindInteractionResponse(FrozenStamp):
    zone: str
    as_of: str | None
    n_oos: int
    source: str
    knot_pct: float
    enriched: EnrichedModelStats
    interaction: EnrichedModelStats
    improvement: EnrichedModelImprovement
    coef: NuclearWindCoef
    aic_delta_mean: float
    bic_delta_mean: float
    justified: bool


class PortfolioZoneRow(BaseModel):
    zone: str
    weight: float
    vol: float
    sharpe_standalone: float | None
    risk_contribution_pct: float
    cum_pnl: float


class PortfolioStats(BaseModel):
    sharpe: float | None
    cum_pnl: float
    max_dd_eur: float
    vol: float
    n_zones: int | None = None


class PortfolioEquityPoint(BaseModel):
    date: str
    cum_portfolio: float
    cum_portfolio_oos: float | None = None
    cum_de_lu: float | None


class DeflatedSharpe(BaseModel):
    sr_hat: float | None
    sr_benchmark: float | None
    psr: float | None
    dsr: float | None
    n_obs: int


class ResidualMeanReversionRow(BaseModel):
    zone: str
    n_obs: int
    half_life_days: float | None
    ou_mu: float | None
    vr: float | None
    vr_pvalue: float | None
    hurst: float | None
    mean_reverting: bool


class ResidualMeanReversionResponse(FrozenStamp):
    zones: list[ResidualMeanReversionRow]
    n_zones: int
    n_mean_reverting: int


class BootstrapSharpeCI(BaseModel):
    point: float
    ci_low: float
    ci_high: float
    p_positive: float


class PortfolioSignificance(BaseModel):
    n_trials: int
    portfolio_oos: DeflatedSharpe
    de_lu: DeflatedSharpe | None
    bootstrap_portfolio_oos: BootstrapSharpeCI | None = None
    bootstrap_de_lu: BootstrapSharpeCI | None = None


class PortfolioBacktestResponse(FrozenStamp):
    as_of: str | None
    n_days: int
    cost: float
    weighting: str
    weighting_oos: str
    zones: list[PortfolioZoneRow]
    portfolio: PortfolioStats
    portfolio_oos: PortfolioStats
    de_lu: PortfolioStats | None
    diversification_ratio: float | None
    significance: PortfolioSignificance
    equity: list[PortfolioEquityPoint]


class GbmImportanceRow(BaseModel):
    feature: str
    importance_pct: float


class GbmPartialPoint(BaseModel):
    wind_pct: float
    pred: float
    pred_centered: float


class GbmModelResponse(FrozenStamp):
    zone: str
    as_of: str | None
    n_oos: int
    source: str
    knot_pct: float
    refit_every: int
    linear: EnrichedModelStats
    hinge: EnrichedModelStats
    gbm: EnrichedModelStats
    importance: list[GbmImportanceRow]
    partial_wind: list[GbmPartialPoint]


class RegimeBookStats(BaseModel):
    sharpe: float | None
    sharpe_sub_knot: float | None
    sharpe_normal: float | None
    hit_rate_pct: float
    cum_pnl: float
    max_dd_eur: float
    avg_daily_pnl: float
    n: int
    n_sub_knot: int


class RegimeAwareEquityPoint(BaseModel):
    date: str
    cum_linear: float
    cum_nonlinear: float
    cum_regime_aware: float
    wind_pct: float


class RegimeAwareBacktestResponse(FrozenStamp):
    zone: str
    as_of: str | None
    n_eval: int
    signal_window: int
    mom_window: int
    source: str
    drought_pctile: float
    drought_thr_pct: float
    cost: float
    linear: RegimeBookStats
    nonlinear: RegimeBookStats
    regime_aware: RegimeBookStats
    recovers_drought: bool
    equity: list[RegimeAwareEquityPoint]


class LngLatestRow(BaseModel):
    country: str
    gas_day: str
    inventory_gwh: float | None
    sendout_gwh: float | None
    dtmi_gwh: float | None
    dtrs_gwh: float | None
    fill_pct: float | None
    sendout_util_pct: float | None
    d7_sendout_gwh: float | None
    vs_avg5_sendout: float | None
    avg5_sendout: float | None


class LngMapResponse(BaseModel):
    rows: list[LngLatestRow]


class LngTrendPoint(BaseModel):
    gas_day: str
    sendout_gwh: float | None
    fill_pct: float | None
    avg5_sendout: float | None


class LngSeasonalPoint(BaseModel):
    doy: int
    avg5_sendout: float | None
    min5_sendout: float | None
    max5_sendout: float | None
    avg5_fill: float | None
    min5_fill: float | None
    max5_fill: float | None


class LngHistoryPoint(BaseModel):
    gas_day: str
    sendout_gwh: float | None
    fill_pct: float | None
    inventory_gwh: float | None


class LngCountryResponse(BaseModel):
    country: str
    latest: LngLatestRow | None
    history: list[LngHistoryPoint]
    seasonal: list[LngSeasonalPoint]
    trend: list[LngTrendPoint]


# --- Nuclear tracker ---


class NuclearCountryRow(BaseModel):
    zone: str
    gen_date: str
    nuclear_mw: float
    avg5_mw: float | None
    min5_mw: float | None
    max5_mw: float | None
    vs_avg5_pct: float | None
    util_pct: float | None
    installed_mw: int | None


class NuclearFrTrendPoint(BaseModel):
    gen_date: str
    nuclear_mw: float | None
    avg5_nuclear_mw: float | None
    fr_de_spread: float | None


class NuclearScatterPoint(BaseModel):
    gen_date: str
    nuclear_mw: float | None
    fr_de_spread: float | None


class NuclearTrackerResponse(BaseModel):
    country_latest: list[NuclearCountryRow]
    fr_trend: list[NuclearFrTrendPoint]
    fr_scatter: list[NuclearScatterPoint]


# --- Nuclear heat risk ---


class NuclearHeatRiskPlant(BaseModel):
    plant_code: str
    plant_name: str
    river: str
    capacity_mw: int
    lat: float
    lon: float
    obs_date: str | None
    temp_max_c: float | None
    avg5_temp_c: float | None
    anomaly_c: float | None
    alert_level: str
    days_above_35_last5: int
    peak_fc_temp_c: float | None
    peak_fc_date: str | None
    fc_alert_level: str
    implied_river_c: float | None
    river_limit_c: float | None  # None where the permit was not checked
    summer_limit_c: float | None
    # Past summers of the alert at this plant (plant-days), None before the replay is in the snapshot
    n_cut: int | None
    n_alert: int | None
    n_hit: int | None  # alerts followed by a cut


class NuclearHeatCut(BaseModel):
    """One unit held below its nominal power for the environment, from EDF's notice."""

    notice_id: str
    plant_code: str
    unit_name: str
    start_ts: str  # UTC
    end_ts: str  # UTC
    available_mw: float
    nominal_mw: float | None


class NuclearHeatRiskTrendPoint(BaseModel):
    plant_code: str
    river: str
    obs_date: str
    temp_max_c: float | None
    is_forecast: bool


class NuclearHeatRiskResponse(BaseModel):
    plants: list[NuclearHeatRiskPlant]
    trend: list[NuclearHeatRiskTrendPoint]
    cuts: list[NuclearHeatCut]  # in force or announced, every French nuclear plant, by start
    cuts_read_at: str | None  # last reading of EDF's notices; None: not read, cuts unknown
    refreshed_at: str | None


# --- Market pulse ---


class MarketPulseSpread(BaseModel):
    zone: str
    css: float | None
    cds: float | None
    regime: str | None


class MarketPulseSignal(BaseModel):
    zone: str
    zscore: float | None
    pct_rank_1yr: int | None


class MarketPulseResponse(BaseModel):
    as_of: str
    ttf_eur_mwh: float | None
    ttf_d1: float | None
    eua_eur_t: float | None
    eua_d1: float | None
    eu_storage_pct: float | None
    eu_storage_vs_avg5: float | None
    de_lu_price: float | None
    de_lu_vs_30d_pct: float | None
    spreads: list[MarketPulseSpread]
    rebap_today_mean: float | None
    rebap_date: str | None = None  # the day that mean is for: prices settle ~2 weeks late
    signal: list[MarketPulseSignal]
    signal_built_at: str | None = None  # when the frozen z-score strip was fitted


# --- Daily brief ---


class BriefSentence(BaseModel):
    text: str
    facts: list[str]  # ids in ``moves``


class BriefText(BaseModel):
    headline: str
    sentences: list[BriefSentence]
    source: str  # "model" | "template"
    model: str | None = None
    note: str = ""  # why the template was used


class BriefMove(BaseModel):
    id: str
    group: str
    text: str
    day: str
    to: str
    z: float | None
    beats: int | None  # past changes closer to the usual one, out of n
    n: int | None
    in_text: bool


class BriefDeskScore(BaseModel):
    model: str
    n_days: int
    crps: float | None
    crps_baseline: float | None


class BriefReading(BaseModel):
    zone: str
    direction: str | None  # None: no open call
    strength: str | None
    target_date: str | None
    n_scored: int
    hit_rate: float | None
    naive_hit_rate: float | None


class BriefCalls(BaseModel):
    window_days: int
    desk: BriefDeskScore
    readings: list[BriefReading]


class BriefResponse(BaseModel):
    as_of: str | None = None
    built_at: str | None = None
    text: BriefText | None = None  # None: not built yet, or the build failed (``error``)
    moves: list[BriefMove] = []
    missing: list[str] = []
    calls: BriefCalls | None = None
    error: str = ""


# --- Holding period sensitivity ---


class HoldingPeriodRow(BaseModel):
    k: int
    n_periods: int
    sharpe_gross: float | None
    sharpe_net: float | None
    avg_daily_gross: float | None
    avg_daily_net: float | None
    max_dd: float | None


class HoldingPeriodResponse(FrozenStamp):
    zone: str
    cost: float
    signal_window: int
    best_k: int
    best_sharpe_net: float | None
    periods: list[HoldingPeriodRow]


# --- Signal posture ---


class ZonePostureRow(BaseModel):
    zone: str
    zscore: float | None
    pct_rank_1yr: int | None
    wind_today: float | None
    reading: str
    reading_detail: str
    caveat: str | None


class SignalPostureResponse(FrozenStamp):
    as_of: str | None
    zones: list[ZonePostureRow]
    n_rich: int
    n_cheap: int
    n_fair: int
    systematic: bool
    systematic_note: str | None


# --- reBAP vs z-score cross-signal correlation ---


class RebapZscoreRollingPoint(BaseModel):
    date: str
    corr: float


class RebapZscoreScatterPoint(BaseModel):
    date: str
    zscore: float
    rebap: float


class RebapZscoreDoseBucket(BaseModel):
    bucket: str
    z_lo: float
    z_hi: float
    n: int
    mean_rebap: float
    med_rebap: float


class RebapZscoreCorrelationResponse(FrozenStamp):
    n: int
    pearson_r: float
    spearman_r: float
    corr_window: int
    rolling: list[RebapZscoreRollingPoint]
    scatter: list[RebapZscoreScatterPoint]
    dose_response: list[RebapZscoreDoseBucket]


# Phase 66: EU gas storage deviation as a fundamental factor
class StorageFactorStats(BaseModel):
    rmse_overall: float | None
    rmse_low_wind: float | None
    sharpe_net: float | None


class StorageFactorImprovementStats(BaseModel):
    rmse_pct: float | None
    low_wind_rmse_pct: float | None
    sharpe_delta: float | None


class StorageFactorCoef(BaseModel):
    mean: float
    std: float
    cv: float | None


class StorageFactorRollingPoint(BaseModel):
    date: str
    corr: float


class StorageFactorScatterPoint(BaseModel):
    date: str
    storage_dev: float
    residual: float


class StorageFactorTestResponse(FrozenStamp):
    zone: str
    as_of: str
    n_oos: int
    source: str
    aic_delta_mean: float
    bic_delta_mean: float
    justified: bool
    pearson_r: float | None
    enriched: StorageFactorStats
    extended: StorageFactorStats
    improvement: StorageFactorImprovementStats
    coef: StorageFactorCoef
    rolling_corr: list[StorageFactorRollingPoint]
    scatter: list[StorageFactorScatterPoint]
    current_storage_dev: float | None
    current_residual: float | None
    corr_window: int


# Phase 67: D-1 load forecast error as a demand-side fundamental factor
class LoadErrorScatterPoint(BaseModel):
    date: str
    load_err: float
    residual: float


class LoadErrorRollingPoint(BaseModel):
    date: str
    corr: float


class LoadErrorFactorTestResponse(FrozenStamp):
    zone: str
    as_of: str
    n_oos: int
    source: str
    aic_delta_mean: float
    bic_delta_mean: float
    justified: bool
    pearson_r: float | None
    enriched: StorageFactorStats
    extended: StorageFactorStats
    improvement: StorageFactorImprovementStats
    coef: StorageFactorCoef
    rolling_corr: list[LoadErrorRollingPoint]
    scatter: list[LoadErrorScatterPoint]
    current_load_err: float | None
    current_residual: float | None
    corr_window: int


# Phase 75: US gas storage vs EIA 5yr range
class UsStorageRegionPoint(BaseModel):
    region: str
    value_bcf: float
    avg5_bcf: float
    min5_bcf: float
    max5_bcf: float
    vs_avg5_pct: float
    implied_fill_pct: float


class UsStorageHistPoint(BaseModel):
    week_date: str
    total_bcf: float


class UsStorageResponse(BaseModel):
    week_date: str
    total_bcf: float
    avg5_bcf: float
    min5_bcf: float
    max5_bcf: float
    vs_avg5_pct: float  # % above/below 5yr avg
    implied_fill_pct: float  # % of the 5yr max for this week of the year
    regions: list[UsStorageRegionPoint]  # the five EIA regions, without the US-48 total
    history: list[UsStorageHistPoint]
    hh_usd_mmbtu: float | None  # latest HH price for context
    eu_vs_avg5_pp: float | None  # EU fill minus its 5yr average, percentage points
    eu_gas_day: str | None  # gas day of eu_vs_avg5_pp


# Phase 74: EUA surrender calendar seasonality
class EuaMonthlySeasonalPoint(BaseModel):
    month_num: int  # 1-12
    month: str  # "Jan", "Feb", etc.
    avg_eua: float
    ann_vol_pct: float
    n: int  # number of trading days in history


class EuaSeasonalityResponse(BaseModel):
    monthly: list[EuaMonthlySeasonalPoint]
    current_month: int
    current_eua: float
    current_rolling_30d_vol: float  # current 30d realized vol annualized
    days_to_surrender: int  # days until April 30 surrender deadline
    surrender_month: str  # "Apr"
    historical_march_vol: float  # avg March annualized vol (pre-surrender)
    historical_avg_vol: float  # full-history avg annualized vol


# Phase 73: Rolling gas-to-power pass-through coefficients
class PassThroughPoint(BaseModel):
    date: str
    beta_ttf: float
    beta_eua: float


class PassThroughZone(BaseModel):
    zone: str
    series: list[PassThroughPoint]
    full_sample_beta_ttf: float
    full_sample_beta_eua: float
    recent_90d_beta_ttf: float
    recent_90d_beta_eua: float
    theory_beta_ttf: float


class GasPowerPassThroughResponse(BaseModel):
    zones: list[PassThroughZone]
    theory_beta_ttf: float
    ccgt_efficiency: float
    rolling_window: int
    as_of: str


# Phase 72: LNG arbitrage spread (TTF vs Henry Hub)
class LngArbPoint(BaseModel):
    date: str
    ttf: float
    hh_eur: float
    arb_spread: float  # ttf - hh_eur; positive = EU premium
    arb_net: float  # arb_spread - breakeven_cost; positive = LNG to EU economic


class LngArbResponse(BaseModel):
    rows: list[LngArbPoint]
    breakeven_cost: float  # EUR/MWh all-in LNG cost assumption
    current_date: str
    current_ttf: float
    current_hh_eur: float
    current_arb_spread: float
    current_arb_net: float  # net economic margin above breakeven
    current_lng_economic: bool
    avg_arb_spread_1y: float
    avg_arb_spread_full: float
    pct_time_economic_1y: float  # % of last 365d where arb > breakeven
    pct_time_economic_full: float


# Phase 71: Regime-conditional signal P&L
class RegimeStats(BaseModel):
    n: int
    sharpe: float
    avg_daily: float
    cum_pnl: float


class RegimeConditionalZoneRow(BaseModel):
    zone: str
    gas: RegimeStats | None = None
    coal: RegimeStats | None = None
    transition: RegimeStats | None = None


class RegimeConditionalResponse(FrozenStamp):
    as_of: str
    current_regime: str
    current_fss: float
    fss_threshold: float
    zones: list[RegimeConditionalZoneRow]
    portfolio_gas: RegimeStats | None = None
    portfolio_coal: RegimeStats | None = None
    portfolio_transition: RegimeStats | None = None


# Phase 70: Fuel-switching EUA indicator
class FuelSwitchingEuaPoint(BaseModel):
    date: str
    eua_actual: float
    eua_switching: float
    eua_premium: float  # eua_actual - eua_switching; >0 = gas marginal, <0 = coal marginal
    regime: str  # 'gas' | 'coal' | 'transition'


class FuelSwitchingEuaResponse(BaseModel):
    rows: list[FuelSwitchingEuaPoint]
    current_eua_actual: float
    current_eua_switching: float
    current_eua_premium: float
    current_regime: str
    eua_gap_to_switch: float  # how many EUR/t needed to change regime
    days_gas_regime: int  # days out of last 90 that EUA was above switching price
    days_coal_regime: int


# Phase 69: TTF-storage fundamental scatter
class StorageTtfScatterPoint(BaseModel):
    date: str
    storage_dev: float
    ttf: float
    season: str  # 'winter' | 'spring' | 'summer' | 'autumn'


class StorageTtfRollingCorrPoint(BaseModel):
    date: str
    corr: float


class StorageTtfFundamentalResponse(BaseModel):
    scatter: list[StorageTtfScatterPoint]
    rolling_corr: list[StorageTtfRollingCorrPoint]
    full_pearson: float
    ols_alpha: float
    ols_beta: float  # EUR/MWh per pp of storage deviation
    current_date: str
    current_storage_dev: float
    current_ttf: float
    current_predicted_ttf: float
    current_residual: float
    corr_window: int


# Phase 78: Interconnection congestion premium quantification
class CongestionPremiumRow(BaseModel):
    from_zone: str
    to_zone: str
    avg_util_pct: float
    days_saturated: int
    n_days: int
    pct_saturated: float
    spread_saturated: float | None
    spread_free: float | None
    spread_avg: float
    congestion_premium: float | None


class CongestionScatterPoint(BaseModel):
    price_date: str
    utilization_pct: float
    spread_eur: float


class CongestionMonthlyPoint(BaseModel):
    month: str
    avg_spread: float
    avg_util: float


class CongestionPremiumResponse(BaseModel):
    borders: list[CongestionPremiumRow]
    focus_border: str
    focus_scatter: list[CongestionScatterPoint]
    focus_monthly: list[CongestionMonthlyPoint]
    focus_premium: float | None
    focus_current_spread: float | None
    focus_current_util: float | None
    as_of: str


# Phase 77: EU power price variance decomposition (factor attribution)
class PriceVarianceZoneRow(BaseModel):
    zone: str
    n: int
    att_ttf: float
    att_eua: float
    att_wind: float
    att_solar: float
    att_residual: float
    r2: float


class PriceVarianceDecompResponse(BaseModel):
    zones: list[PriceVarianceZoneRow]
    window_days: int
    as_of: str


# Phase 76: EU gas storage historical analog year comparison
class AnalogTrajectoryPoint(BaseModel):
    gas_day: str
    doy: int
    fill_pct: float


class StorageAnalogYear(BaseModel):
    year: int
    fill_on_date: float
    delta_pp: float
    nov1_fill: float | None
    trajectory: list[AnalogTrajectoryPoint]


class StorageAnalogResponse(BaseModel):
    current_year: int
    current_fill: float
    current_date: str
    analog_years: list[StorageAnalogYear]
    implied_nov1_min: float | None
    implied_nov1_max: float | None
    implied_nov1_median: float | None
    seasonal_median: list[AnalogTrajectoryPoint]


# Phase 68: Zone signal correlation heatmap
class ZoneSignalCorrPoint(BaseModel):
    date: str
    concentration: float


class ZoneSignalPairSeries(BaseModel):
    date: str
    corr: float


class ZoneSignalPair(BaseModel):
    zone_a: str
    zone_b: str
    full_pearson: float
    current_30d: float
    series: list[ZoneSignalPairSeries]


class ZoneSignalCorrelationResponse(FrozenStamp):
    zones: list[str]
    n_oos: int
    as_of: str
    corr_full: dict[str, dict[str, float]]
    corr_30d: dict[str, dict[str, float]]
    concentration_full: float
    concentration_30d: float
    concentration_alert: bool
    concentration_threshold: float
    rolling_concentration: list[ZoneSignalCorrPoint]
    pairs: list[ZoneSignalPair]
    current_zscores: dict[str, float]


class TtfWinterPremiumYear(BaseModel):
    gas_year: int
    winter_avg: float | None
    summer_avg: float | None
    premium: float | None  # winter_avg - summer_avg
    winter_n: int
    summer_n: int
    is_partial: bool  # True if the gas year is not yet complete


class TtfWinterPremiumResponse(BaseModel):
    years: list[TtfWinterPremiumYear]
    avg_premium_pre_crisis: float | None  # mean of 2019-2020 gas years (baseline)
    current_gas_year: int
    as_of: str


class ReMeritOrderBin(BaseModel):
    re_bin: str  # e.g. "0-10", "10-20", ...
    re_mid: float  # midpoint of bin for plotting
    mean_price: float | None
    p25_price: float | None
    p75_price: float | None
    count: int


class ReMeritOrderZone(BaseModel):
    zone: str
    correlation: float  # Pearson(RE%, price)
    bins: list[ReMeritOrderBin]


class ReMeritOrderResponse(BaseModel):
    zones: list[ReMeritOrderZone]
    as_of: str


# Phase 81: Annual negative-price hours trend by zone
class NegPriceAnnualYear(BaseModel):
    year: int
    total_neg_hours: int
    days_observed: int
    is_partial: bool
    projected_full_year: int | None  # annualized for partial years


class NegPriceAnnualZone(BaseModel):
    zone: str
    years: list[NegPriceAnnualYear]


class NegPriceAnnualResponse(BaseModel):
    zones: list[NegPriceAnnualZone]
    current_year: int
    as_of: str


# Phase 82: Monthly cross-zone price dispersion (market integration metric)
class ZoneDispersionMonth(BaseModel):
    month: str  # YYYY-MM
    std_eur: float  # cross-zone std of daily avg base price
    range_eur: float  # max minus min across zones
    avg_eur: float  # simple average across zones
    n_days: int


class ZoneDispersionResponse(BaseModel):
    months: list[ZoneDispersionMonth]
    avg_std_2025: float | None  # calendar year 2025 average std for YoY context
    avg_std_2026_ytd: float | None  # 2026 YTD average std
    peak_month: str | None  # month with highest std
    peak_std: float | None
    as_of: str


# Phase 84: Hydro reservoir levels


class HydroCountryLatest(BaseModel):
    country: str
    week_date: str
    stored_twh: float | None
    vs_avg5_pct: float | None
    yoy_pct: float | None
    rank5yr_pct: float | None


class HydroMapResponse(BaseModel):
    countries: list[HydroCountryLatest]
    refreshed_at: str | None


class HydroHistPoint(BaseModel):
    week_date: str
    stored_twh: float | None


class HydroSeasonalPoint(BaseModel):
    week_of_year: int
    avg5_twh: float | None
    min5_twh: float | None
    max5_twh: float | None


class HydroCountryResponse(BaseModel):
    country: str
    history: list[HydroHistPoint]
    seasonal: list[HydroSeasonalPoint]
    latest: HydroCountryLatest | None


# Hydro balance vs power price (hydrological balance as a price fundamental)


class HydroBalanceCountry(BaseModel):
    country: str
    n_weeks: int
    corr: float
    corr_diff: float | None
    r2: float
    slope_eur_per_pct: float
    latest_week: str
    current_balance_pct: float
    current_price_eur: float
    fitted_price_eur: float
    residual_eur: float


class HydroBalancePoint(BaseModel):
    country: str
    week_date: str
    balance_pct: float
    price_eur: float


class HydroBalanceResponse(BaseModel):
    countries: list[HydroBalanceCountry]
    series: list[HydroBalancePoint]
    refreshed_at: str | None


# Phase 83: Monthly peak-offpeak spread trend (EU duck curve)
class PeakOffpeakPoint(BaseModel):
    month: str
    zone: str
    peak_eur: float
    offpeak_eur: float
    spread_eur: float  # peak minus offpeak; negative = duck curve inversion


class PeakOffpeakResponse(BaseModel):
    data: list[PeakOffpeakPoint]
    zones: list[str]
    inversion_onset: dict  # zone -> first month with spread < 0 (str | None)
    current_spread: dict  # zone -> latest month spread
    as_of: str


# ---------------------------------------------------------------- /hedge


class HedgePolicy(BaseModel):
    policy: str
    family: str  # spot | ladder | budget
    horizon_m: int
    ratio: float
    label: str
    mean_cost: float | None  # EUR/MWh, volume-weighted (days in month)
    std_cost: float | None  # EUR/MWh, monthly cost dispersion
    max_cost: float | None
    min_cost: float | None
    vs_spot: float | None  # mean cost minus mean spot, EUR/MWh (positive = hedging cost)
    max_year_vs_budget: float | None  # worst |calendar-year cost - Cal budget|, EUR/MWh
    mean_year_vs_budget: float | None
    n_months: int | None


class HedgeMonth(BaseModel):
    delivery_month: str
    spot: float
    budget: float
    costs: dict[str, float]  # policy -> EUR/MWh


class HedgeYear(BaseModel):
    year: int
    spot: float
    budget: float
    costs: dict[str, float]


class HedgeResponse(BaseModel):
    as_of: str | None
    policies: list[HedgePolicy]
    months: list[HedgeMonth]
    years: list[HedgeYear]  # full calendar years only


class HedgePurchase(BaseModel):
    trade_date: str
    price: float
    share: float  # share of the month's volume fixed by this trade


class HedgePurchasesResponse(BaseModel):
    policy: str
    delivery_month: str
    spot: float | None
    purchases: list[HedgePurchase]


# ---- /track-record: the forecast desk's live record (analytics/track_record.py) ----


class TrackRecordLive(BaseModel):
    """Live metrics of one model over its own scored days (hours pooled)."""

    model: str
    n_scored: int
    n_pending: int
    n_other: int  # settled without a scoreable outcome (no_observation / unscorable)
    first_issue: str | None
    last_issue: str | None
    first_day: str | None
    last_day: str | None
    pinball: float | None  # EUR/MWh, mean over levels and hours
    crps: float | None
    mae: float | None  # of the median
    bias: float | None  # median minus actual, mean
    cov50: float | None
    cov80: float | None
    cov90: float | None
    cov98: float | None
    paired_status: str  # baseline | ok | n_too_small | unavailable
    paired_n: int | None  # days both this model and the baseline were observed
    crps_diff: float | None  # mean per-day CRPS minus the baseline's (negative = better)
    dm_stat: float | None
    dm_p: float | None


class TrackRecordBacktest(BaseModel):
    """Stored reference backtest of one model: overall (scope 'all') or one delivery year."""

    scope: str
    model: str
    run_id: str
    code_hash: str
    first_day: str | None
    last_day: str | None
    n_days: int
    n_hours: int
    pinball: float | None
    crps: float | None
    mae: float | None
    bias: float | None
    cov50: float | None
    cov80: float | None
    cov90: float | None
    cov98: float | None
    scarcity: float | None  # CRPS of the part above scarcity_multiple x the gas SRMC at issue
    below_zero: float | None  # CRPS of the part below 0 EUR/MWh
    paired_n: int | None
    crps_diff: float | None
    dm_stat: float | None
    dm_p: float | None


class TrackRecordEvidence(BaseModel):
    """Live evidence that ``model`` beats ``reference``: an e-value, readable on any day."""

    model: str
    reference: str
    n_days: int
    first_day: str | None
    last_day: str | None
    crps_diff: float  # mean per-day CRPS, model minus reference (negative = better)
    evalue: float  # starts at 1; reaches 20 with probability <= 5% if never expected to be better
    evalue_max: float  # highest value so far


class TrackRecordPairedPoint(BaseModel):
    model: str
    day: str
    crps_diff: float  # model minus baseline, same delivery day


class TrackRecordSummary(BaseModel):
    built_at: str | None
    build_error: str | None  # set when the last refresh could not build the track record
    project: str
    target: str
    subject: str
    baseline: str
    min_paired_days: int
    scarcity_multiple: float  # of the gas SRMC known at issue: the threshold of `scarcity`
    models: list[str]
    n_logged: int  # every ledger row of the desk
    n_scored: int  # scored rows, one per model and delivery day
    n_days_scored: int  # distinct delivery days with a scored forecast
    n_pending: int
    first_issue: str | None  # when the live record starts
    live: list[TrackRecordLive]
    evidence: list[TrackRecordEvidence]  # live only; a pair with no common scored day is absent
    backtest: list[TrackRecordBacktest]  # scope 'all'
    backtest_years: list[TrackRecordBacktest]  # one row per (year, model)
    backtest_run_id: str | None
    backtest_code_hash: str | None
    backtest_assumptions: dict[str, str]
    paired_crps: list[TrackRecordPairedPoint]


class TrackRecordDay(BaseModel):
    ledger_id: int
    model: str
    model_version: str
    issued_at: str
    delivery_day: str
    status: str  # pending | scored | no_observation | unscorable
    n_hours: int | None
    scored_at: str | None
    pinball: float | None
    crps: float | None
    mae: float | None
    bias: float | None


class TrackRecordDays(BaseModel):
    model: str | None
    limit: int
    total: int  # rows matching the model filter, before the limit
    days: list[TrackRecordDay]


class TrackRecordFanHour(BaseModel):
    ts_utc: str
    p10: float
    p25: float
    p50: float
    p75: float
    p90: float
    actual: float | None


class TrackRecordLatestModel(BaseModel):
    model: str
    model_version: str
    issued_at: str
    delivery_day: str
    status: str
    load_source: str | None = None  # set when ENTSO-E's load total was missing at the issue
    hours: list[TrackRecordFanHour]


class TrackRecordLatest(BaseModel):
    built_at: str | None
    models: list[TrackRecordLatestModel]  # empty until the first forecast is logged


class TrackRecordExplainHour(BaseModel):
    ts_utc: str
    base: float  # today's gas-plant cost plus the model's average markup, EUR/MWh
    contrib: list[float]  # one per entry of `families`, same order
    forecast: float  # base + sum(contrib): the issued median


class TrackRecordExplainModel(BaseModel):
    model: str
    days: list[str]  # delivery days with an explanation, newest first


class TrackRecordBlendWeights(BaseModel):
    components: list[str]  # desk model names
    weights: list[list[float]]  # per hour of `hours`, one weight per component, sum 1


class TrackRecordExplain(BaseModel):
    """Attribution of one issued forecast. Empty (model/day None, no hours) when nothing is
    explained yet, which is the normal state before the first explained live issue."""

    built_at: str | None
    unit: str
    model: str | None
    day: str | None
    issued_at: str | None
    families: list[str]
    hours: list[TrackRecordExplainHour]  # 23, 24 or 25 on a delivery day
    blend: TrackRecordBlendWeights | None = None  # weights at the median; None: not a blend
    available: list[TrackRecordExplainModel]  # models (desk order) that have an explanation


class GasRecordWeek(BaseModel):
    """One forecast of the weekly storage change (Bcf, withdrawals negative)."""

    source: str  # live | backtest
    model: str
    region: str
    week_ending: str
    issued_at: str
    release_at: str
    status: str  # pending | scored | no_observation | issued_late
    point: float
    p10: float
    p90: float
    actual: float | None


class GasRecordScore(BaseModel):
    """Scores of one model over the scored weeks of one source, scope and region."""

    source: str
    scope: str  # 'all' or a year
    region: str
    model: str
    first_week: str
    last_week: str
    n_weeks: int
    crps: float
    mae: float  # of the point forecast
    bias: float  # forecast less actual
    cov80: float
    cov98: float
    paired_n: int | None  # weeks shared with the baseline; None for the baseline
    crps_diff: float | None  # model less baseline (negative = better)
    dm_p: float | None  # None below min_paired_weeks


class BatteryRecordPair(BaseModel):
    strategy: str
    buy_hour: str  # HH:MM, German time
    sell_hour: str
    buy_eur: float | None  # auction prices, None until settled
    sell_eur: float | None
    margin_eur: float | None  # after wear and fees
    filled: bool | None


class BatteryRecordDay(BaseModel):
    strategy: str
    day: str
    issued_at: str
    status: str  # pending | settled | no_observation
    eur: float | None
    perfect_eur: float | None  # the same battery with the prices known
    n_bid: int
    n_filled: int | None


class BatteryRecordScore(BaseModel):
    source: str  # live | backtest
    strategy: str
    first_day: str
    last_day: str
    n_days: int
    eur_day: float
    perfect_share: float | None
    gap_day: float | None  # EUR a day above the opponent, on the same days
    gap_lo: float | None  # 95% interval, None below min_paired_days
    gap_hi: float | None


class BatteryRecordPoint(BaseModel):
    source: str
    day: str
    eur: float
    opponent: float


class BatteryRecordResponse(BaseModel):
    built_at: str | None
    build_error: str | None
    strategies: list[str]
    headline: str
    opponent: str
    verdict_days: int
    min_paired_days: int
    first_day: str | None
    n_settled: int
    n_pending: int
    n_missed: int  # days without bids, from the first live day to the snapshot's
    latest_day: str | None
    latest_pairs: list[BatteryRecordPair]
    recent: list[BatteryRecordDay]  # live, newest day first
    scores: list[BatteryRecordScore]
    curve: list[BatteryRecordPoint]
    backtest_run_id: str | None


class ReserveRecordDay(BaseModel):
    strategy: str
    day: str
    issued_at: str
    status: str  # pending | settled | no_observation
    eur: float | None
    fcr: float | None
    afrr: float | None
    pairs: float | None
    shift: float | None  # charge for going between an empty and a half-full night
    n_fcr: int | None
    n_afrr: int | None  # aFRR blocks won
    sold: list[str]  # six blocks: FCR, aFRR or "-" (day-ahead); empty for the day-ahead battery
    pairs_logged: bool | None


class ReserveRecordScore(BaseModel):
    source: str
    strategy: str
    first_day: str
    last_day: str
    n_days: int
    eur_day: float
    fcr_day: float
    afrr_day: float
    pairs_day: float
    gap_day: float | None  # EUR a day above the day-ahead battery, on the same days
    gap_lo: float | None
    gap_hi: float | None


class ReserveRecordPoint(BaseModel):
    source: str
    day: str
    forecast_stack: float
    stack: float
    fcr_all: float
    day_ahead: float


class ReserveEnergyDay(BaseModel):
    source: str  # live | backtest
    day: str
    status: str  # pending | settled | no_observation
    margin: float | None  # EUR/MWh asked above cost; None: it asked never to be called
    eur: float | None  # after refilling, wear and fees
    income: float | None  # paid for the calls, both directions
    refill: float | None
    costs: float | None  # wear, fees and charges
    sold: float | None  # MWh discharged


class ReserveRecordResponse(BaseModel):
    built_at: str | None
    build_error: str | None
    strategies: list[str]
    opponent: str
    verdict_days: int
    min_paired_days: int
    first_day: str | None
    n_compared: int  # days settled for the three strategies of the first verdict
    n_missed: int  # days without a plan, from the first one to the snapshot's
    latest_day: str | None
    energy: list[ReserveEnergyDay]  # aFRR energy of forecast_stack, oldest day first
    energy_verdict_days: int
    recent: list[ReserveRecordDay]  # live, newest day first
    scores: list[ReserveRecordScore]
    curve: list[ReserveRecordPoint]
    backtest_run_id: str | None


class YardstickRow(BaseModel):
    desk_model: str
    model: str  # as EnergyBench names it
    n_days: int  # delivery days both forecast live
    first_day: str
    last_day: str
    desk_mae: float  # EUR/MWh, hourly prices, on those days
    mae: float
    days_closer: int  # days on which the desk's error was the lower one
    p_holm: float | None  # None below min_paired_days; adjusted for all models of this desk model


class YardstickResponse(BaseModel):
    built_at: str | None
    build_error: str | None
    min_paired_days: int
    desk_models: list[str]  # with at least one row, headline first
    rows: list[YardstickRow]  # per desk model, the best EnergyBench model against it first


class GasRecordResponse(BaseModel):
    built_at: str | None
    build_error: str | None
    unit: str
    headline: str
    baseline: str
    min_paired_weeks: int
    models: list[str]
    regions: list[str]
    n_issued: int  # weeks with a live forecast
    n_scored: int
    first_issue: str | None
    latest: list[GasRecordWeek]  # every region and model of the newest live week
    history: list[GasRecordWeek]  # headline model, newest weeks, live replacing backtest
    scores: list[GasRecordScore]
    backtest_run_id: str | None


# --- Phase 91: the hub's own calls (/spreads fair-value reading) on the forecast ledger ---


class HubCallRow(BaseModel):
    zone: str
    issued_at: str
    ref_date: str  # the day the reading is about
    target_date: str  # the first delivery day still unpublished when the call was issued
    lag_days: int
    reading: str
    direction: str  # down (RICH) | up (CHEAP) | none (FAIR)
    zscore: float
    ref_price: float
    status: str  # pending | observed | no_observation
    target_price: float | None
    change: float | None
    hit: bool | None
    counted: bool  # False: weekend target logged before the weekday rule, in no rate


class HubCallSummaryRow(BaseModel):
    zone: str  # a fundamental zone or ALL
    strength: str  # all | MILD | STRONG
    n_calls: int
    n_scored: int
    n_pending: int
    n_expired: int
    hit_rate: float | None
    hit_lo: float | None
    hit_hi: float | None
    expected_hit: float | None  # what a call with no skill would hit, from the pool's own drift
    naive_hit: float | None  # the model-free reference on the same calls
    mean_edge: float | None  # EUR/MWh moved in the called direction
    median_edge: float | None
    mean_lag: float | None


class HubCallBacktestRow(BaseModel):
    zone: str
    min_lag: int  # how late the reading is available, days
    mean_lag: float  # target day minus reading day, weekends included
    n_calls: int
    hit_rate: float
    expected_hit: float
    naive_hit: float  # same calls, price against its own recent mean, no model
    mean_edge: float
    median_edge: float
    first_day: str
    last_day: str


class ImbalanceCallScores(BaseModel):
    hit_rate: float | None
    weekday_hit: float | None  # the calendar reference on the same days
    brier: float | None
    brier_weekday: float | None


class ImbalanceCallSummary(ImbalanceCallScores):
    n_calls: int
    n_scored: int
    n_pending: int
    n_expired: int
    hit_lo: float | None
    hit_hi: float | None


class ImbalanceCallBacktestRow(ImbalanceCallScores):
    period: str  # all | a calendar year
    n_calls: int
    diff_lo: float  # 95% interval of hit_rate - weekday_hit
    diff_hi: float
    first_day: str
    last_day: str


class ImbalanceCallRow(BaseModel):
    target_date: str
    issued_at: str
    direction: str  # above | below the mean of the five days before
    p_above: float
    p_weekday: float
    status: str  # pending | observed | no_observation
    excess: float | None  # EUR/MWh above that mean
    hit: bool | None
    weekday_hit: bool | None


class ImbalanceCallsResponse(BaseModel):
    built_at: str | None
    build_error: str | None
    min_scored: int
    summary: ImbalanceCallSummary | None  # None before the first call
    backtest: list[ImbalanceCallBacktestRow]
    backtest_run_id: str | None
    recent: list[ImbalanceCallRow]  # newest day first


class HeatCallScores(BaseModel):
    """Plant-days of the heat alert; ``ref_*`` is the rule "cut two days earlier" on the same days."""

    n_scored: int
    n_cut: int
    n_alert: int
    n_ref: int
    n_hit: int
    n_ref_hit: int
    precision: float | None  # alerts followed by a cut
    recall: float | None  # cuts that had an alert
    csi: float | None  # hits / (hits + false alarms + misses)
    ref_precision: float | None
    ref_recall: float | None
    ref_csi: float | None


class HeatCallSummary(HeatCallScores):
    n_calls: int
    n_pending: int
    n_expired: int


class HeatCallBacktestRow(HeatCallScores):
    scope: str  # all | year | plant
    key: str  # all | a summer | a plant code
    diff_lo: float | None  # 95% interval of csi - ref_csi; None per plant
    diff_hi: float | None
    first_day: str
    last_day: str


class HeatCallRow(BaseModel):
    target_date: str
    plant_code: str
    issued_at: str
    level: str  # normal | watch | warning | critical
    alert: bool
    reference: bool
    temp_max_c: float
    river_c: float
    status: str  # pending | observed | no_observation
    cut: bool | None


class HeatCallsResponse(BaseModel):
    built_at: str | None
    build_error: str | None
    min_events: int  # alerts or cuts scored before a live score is read as more than counts
    summary: HeatCallSummary | None  # None before the first call
    backtest: list[HeatCallBacktestRow]
    backtest_run_id: str | None
    recent: list[HeatCallRow]  # newest day first; only days with an alert or a cut


class HubCallsResponse(BaseModel):
    built_at: str | None
    build_error: str | None
    min_scored: int  # calls scored before a hit rate is read as more than a count
    first_issue: str | None
    summary: list[HubCallSummaryRow]
    backtest: list[HubCallBacktestRow]
    backtest_run_id: str | None
    recent: list[HubCallRow]  # newest target days first, FAIR readings included


class TrackRecordImportanceRow(BaseModel):
    family: str
    mean_abs_eur: float
    mean_eur: float


class TrackRecordImportanceSubset(BaseModel):
    subset: str  # all | working | ... | scarcity | negative | a delivery year
    n_hours: int
    rows: list[TrackRecordImportanceRow]  # in family order


class TrackRecordImportance(BaseModel):
    built_at: str | None
    unit: str
    model: str | None
    families: list[str]
    subsets: list[TrackRecordImportanceSubset]  # display order; subsets with no hours omitted
    available: list[str]  # models (desk order) with an importance table
