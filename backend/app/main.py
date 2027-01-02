"""energy-api: European Energy Hub backend.

Phase 1+2: gas storage + power price endpoints.
Port :8004. Read-only against energy_hub.duckdb (rebuilt by scripts/refresh.py).
"""

from __future__ import annotations

import json
import math
import statistics
import threading
import time as _time
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, NamedTuple

import pandas as pd
from analytics import imbalance_estimate as imb_est
from analytics import track_record_battery as tb
from analytics import track_record_reserve as trs
from analytics import track_record_yardstick as yst
from analytics.freshness import assess
from analytics.heat_calls import MIN_EVENTS as HEAT_MIN_EVENTS
from analytics.hub_calls import MIN_SCORED as HC_MIN_SCORED
from analytics.imbalance_calls import MIN_SCORED as IC_MIN_SCORED
from analytics.track_record import BASELINE as TR_BASELINE
from analytics.track_record import EXPLAIN_UNIT as TR_EXPLAIN_UNIT
from analytics.track_record import MIN_PAIRED_DAYS as TR_MIN_PAIRED_DAYS
from analytics.track_record import MODELS as TR_MODELS
from analytics.track_record import PROJECT as TR_PROJECT
from analytics.track_record import SCARCITY_MULTIPLE as TR_SCARCITY_MULTIPLE
from analytics.track_record import SUBJECT as TR_SUBJECT
from analytics.track_record import SUBSETS as TR_SUBSETS
from analytics.track_record import TARGET as TR_TARGET
from analytics.track_record_gas import BASELINE as GR_BASELINE
from analytics.track_record_gas import HEADLINE as GR_HEADLINE
from analytics.track_record_gas import MIN_PAIRED_WEEKS as GR_MIN_PAIRED_WEEKS
from analytics.track_record_gas import MODELS as GR_MODELS
from analytics.track_record_gas import REGIONS as GR_REGIONS
from analytics.track_record_gas import UNIT as GR_UNIT
from analytics.us_gas import pace_stats
from da_fair_value.fundamental import FUNDAMENTAL_ZONES
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from . import db
from .pricing import router as pricing_router
from .project_paths import imbalance_estimate_path
from .ratelimit import RateLimitMiddleware
from .schemas import (
    AnalogTrajectoryPoint,
    BacktestEquityPoint,
    BacktestModelStats,
    BacktestStats,
    BatteryHourlyPoint,
    BatteryRecordDay,
    BatteryRecordPair,
    BatteryRecordPoint,
    BatteryRecordResponse,
    BatteryRecordScore,
    BatteryResponse,
    BatterySummary,
    BootstrapSharpeCI,
    BorderFlowHistPoint,
    BorderFlowHistResponse,
    BorderFlowRow,
    BriefResponse,
    CapacityAnnualResponse,
    CapacityAnnualRow,
    CapacityFactorPoint,
    CfMapResponse,
    CfMapRow,
    CongestionBorderResponse,
    CongestionMonthlyPoint,
    CongestionPremiumResponse,
    CongestionPremiumRow,
    CongestionResponse,
    CongestionRow,
    CongestionScatterPoint,
    CostRobustnessGross,
    CostRobustnessResponse,
    CostSweepPoint,
    CountryPaceRow,
    CrossZoneSpreadPoint,
    CrossZoneSpreadResponse,
    DeflatedSharpe,
    DivergenceBorderHistory,
    DivergenceDailyPoint,
    DivergenceLatestRow,
    DivergenceResponse,
    DowPoint,
    EdgeByZoneResponse,
    EdgeByZoneRow,
    EnrichedFactorStability,
    EnrichedModelCoef,
    EnrichedModelImprovement,
    EnrichedModelResponse,
    EnrichedModelStats,
    EuaMonthlySeasonalPoint,
    EuAnnualFuelResponse,
    EuAnnualFuelRow,
    EuaSeasonalityResponse,
    EuCfLatestResponse,
    EuCiDailyPoint,
    EuCiDailyResponse,
    EuDuckCurvePoint,
    EuDuckCurveResponse,
    EuGenHourlyPoint,
    EuGenHourlyResponse,
    EuPriceRePoint,
    EuPriceReResponse,
    FlowsResponse,
    ForecastAccuracyResponse,
    ForecastAccuracyRow,
    FuelSwitchingEuaPoint,
    FuelSwitchingEuaResponse,
    FundamentalBacktestResponse,
    FundamentalCoefficients,
    FundamentalCurrent,
    FundamentalModelResponse,
    FundamentalPoint,
    GasCountryResponse,
    GasDoyPoint,
    GasFlowCountryResponse,
    GasFlowItem,
    GasFlowResponse,
    GasMapResponse,
    GasPaceCountriesResponse,
    GasPacePoint,
    GasPaceResponse,
    GasPaceStats,
    GasPowerPassThroughResponse,
    GasPriceScatterResponse,
    GasPriceScatterRow,
    GasRecordResponse,
    GasRecordScore,
    GasRecordWeek,
    GasYearTrack,
    GbmImportanceRow,
    GbmModelResponse,
    GbmPartialPoint,
    GenAnnualRow,
    GenCapacityResponse,
    GenDailyPoint,
    GenerationMixRow,
    GenHourlyPoint,
    GenMapItem,
    GenMapResponse,
    GenMonthlyResponse,
    GenMonthlyRow,
    GenTrendsResponse,
    GenZoneResponse,
    HealthResponse,
    HeatCallBacktestRow,
    HeatCallRow,
    HeatCallsResponse,
    HeatCallSummary,
    HedgeMonth,
    HedgePolicy,
    HedgePurchase,
    HedgePurchasesResponse,
    HedgeResponse,
    HedgeYear,
    HoldingPeriodResponse,
    HoldingPeriodRow,
    HourlyProfilePoint,
    HubCallBacktestRow,
    HubCallRow,
    HubCallsResponse,
    HubCallSummaryRow,
    HydroBalanceCountry,
    HydroBalancePoint,
    HydroBalanceResponse,
    HydroCountryLatest,
    HydroCountryResponse,
    HydroHistPoint,
    HydroMapResponse,
    HydroSeasonalPoint,
    ImbalanceCallBacktestRow,
    ImbalanceCallRow,
    ImbalanceCallsResponse,
    ImbalanceCallSummary,
    ImbalanceDailyPoint,
    ImbalanceEstimateDay,
    ImbalanceEstimateGap,
    ImbalanceEstimatePoint,
    ImbalanceEstimateResponse,
    ImbalanceHourlyPoint,
    ImbalanceLatest,
    ImbalanceMonthlyResponse,
    ImbalanceMonthlyRow,
    ImbalanceProfileResponse,
    ImbalanceRecentPoint,
    ImbalanceResponse,
    IslandDailyPoint,
    IslandHourlyPoint,
    IslandProfilePoint,
    IslandResponse,
    LngArbPoint,
    LngArbResponse,
    LngCountryResponse,
    LngHistoryPoint,
    LngLatestRow,
    LngMapResponse,
    LngSeasonalPoint,
    LngTrendPoint,
    LoadErrorFactorTestResponse,
    LoadErrorRollingPoint,
    LoadErrorScatterPoint,
    LookaheadPremium,
    MarketPulseResponse,
    MarketPulseSignal,
    MarketPulseSpread,
    MetaResponse,
    ModelFitMetrics,
    ModelMetricsByRegime,
    MonthlyFuelMixResponse,
    MonthlyFuelMixRow,
    MonthPoint,
    MultiZoneSpreadRow,
    MultiZoneSpreadsResponse,
    NegHoursMonthlyResponse,
    NegHoursMonthlyRow,
    NegHoursZoneResponse,
    NegHoursZoneRow,
    NegPriceAnnualResponse,
    NegPriceAnnualYear,
    NegPriceAnnualZone,
    NonlinearBacktestEquityPoint,
    NonlinearBacktestImprovement,
    NonlinearBacktestResponse,
    NonlinearImprovement,
    NonlinearModelResponse,
    NonlinearScatterPoint,
    NuclearCountryRow,
    NuclearFrTrendPoint,
    NuclearHeatCut,
    NuclearHeatRiskPlant,
    NuclearHeatRiskResponse,
    NuclearHeatRiskTrendPoint,
    NuclearScatterPoint,
    NuclearTrackerResponse,
    NuclearWindCoef,
    NuclearWindInteractionResponse,
    PassThroughPoint,
    PassThroughZone,
    PeakOffpeakPoint,
    PeakOffpeakResponse,
    PortfolioBacktestResponse,
    PortfolioEquityPoint,
    PortfolioSignificance,
    PortfolioStats,
    PortfolioZoneRow,
    PowerCorrelationResponse,
    PowerDailyPoint,
    PowerHourlyMapResponse,
    PowerHourlyPoint,
    PowerLatestRow,
    PowerMapResponse,
    PowerMonthlyCell,
    PowerMonthlyResponse,
    PowerSeasonalityResponse,
    PowerZoneProfileResponse,
    PowerZoneResponse,
    PriceRegimePoint,
    PriceRegimeResponse,
    PricesDailyPoint,
    PricesResponse,
    PriceVarianceDecompResponse,
    PriceVarianceZoneRow,
    RebapCoefStability,
    RebapEquityPoint,
    RebapSignalCoef,
    RebapSignalPerfBlock,
    RebapSignalResponse,
    RebapSignalToday,
    RebapZscoreCorrelationResponse,
    RebapZscoreDoseBucket,
    RebapZscoreRollingPoint,
    RebapZscoreScatterPoint,
    RegimeAwareBacktestResponse,
    RegimeAwareEquityPoint,
    RegimeBookStats,
    RegimeConditionalResponse,
    RegimeConditionalZoneRow,
    RegimeStats,
    ReMeritOrderBin,
    ReMeritOrderResponse,
    ReMeritOrderZone,
    ReserveEnergyDay,
    ReserveRecordDay,
    ReserveRecordPoint,
    ReserveRecordResponse,
    ReserveRecordScore,
    ResidualMeanReversionResponse,
    ResidualMeanReversionRow,
    RollingCoefPoint,
    SeasonalBandPoint,
    SeasonalPoint,
    SignalPostureResponse,
    SignalSnapshotResponse,
    SignalSnapshotRow,
    SpreadsDailyPoint,
    SpreadsResponse,
    StorageAnalogResponse,
    StorageAnalogYear,
    StorageCountryResponse,
    StorageCountryRow,
    StorageFacilitiesResponse,
    StorageFacilityItem,
    StorageFactorCoef,
    StorageFactorImprovementStats,
    StorageFactorRollingPoint,
    StorageFactorScatterPoint,
    StorageFactorStats,
    StorageFactorTestResponse,
    StorageLatestRow,
    StorageTtfFundamentalResponse,
    StorageTtfRollingCorrPoint,
    StorageTtfScatterPoint,
    TrackRecordBacktest,
    TrackRecordBlendWeights,
    TrackRecordDay,
    TrackRecordDays,
    TrackRecordEvidence,
    TrackRecordExplain,
    TrackRecordExplainHour,
    TrackRecordExplainModel,
    TrackRecordFanHour,
    TrackRecordImportance,
    TrackRecordImportanceRow,
    TrackRecordImportanceSubset,
    TrackRecordLatest,
    TrackRecordLatestModel,
    TrackRecordLive,
    TrackRecordPairedPoint,
    TrackRecordSummary,
    TtfCurvePoint,
    TtfCurveResponse,
    TtfCurveSnapshotRow,
    TtfCurveSnapshotsResponse,
    TtfSeasonalityResponse,
    TtfSeasonalMonth,
    TtfWinterPremiumResponse,
    TtfWinterPremiumYear,
    UsNgPlant,
    UsNgPlantsResponse,
    UsPaceResponse,
    UsPaceStats,
    UsPaceWeekPoint,
    UsPowerFuelPoint,
    UsPowerHistoryResponse,
    UsPowerHourlyPoint,
    UsPowerMixResponse,
    UsPowerRegionLatest,
    UsStorageHistPoint,
    UsStorageLatestRow,
    UsStorageMapResponse,
    UsStorageRegionPoint,
    UsStorageRegionResponse,
    UsStorageResponse,
    UsStorageSeasonalPoint,
    UsStorageWeekPoint,
    WindPriceAnalysisResponse,
    WindPriceBin,
    WindPriceInterpretation,
    YardstickResponse,
    YardstickRow,
    ZoneCarbonIntensityResponse,
    ZoneCarbonIntensityRow,
    ZoneCfResponse,
    ZoneCfRow,
    ZoneCorrelationRow,
    ZoneDispersionMonth,
    ZoneDispersionResponse,
    ZoneHourlyProfileRow,
    ZoneHourlyProfilesResponse,
    ZoneNetFlowRow,
    ZoneNetFlowsResponse,
    ZonePostureRow,
    ZonePriceReCorrResponse,
    ZonePriceReCorrRow,
    ZoneSignalCorrelationResponse,
    ZoneSignalCorrPoint,
    ZoneSignalPair,
    ZoneSignalPairSeries,
    ZoneTtfCorrResponse,
    ZoneTtfCorrRow,
)

# ---------------------------------------------------------------------------
# In-process TTL cache for expensive OLS-based endpoints.
# Spreads analytics refit walk-forward models on every request by default;
# caching eliminates repeat computation between data refreshes (12h cycle).
# TTL=600s means a cold result stays live for 10 minutes; TanStack Query
# staleTime on the frontend is 1h, so the first visitor warms each key and
# all subsequent visitors within that hour get instant responses.
# ---------------------------------------------------------------------------

_API_CACHE: dict[str, tuple[float, Any, Any]] = {}
_API_CACHE_LOCK = threading.Lock()
_API_CACHE_TTL = 600  # seconds


def _cached_compute(key: str, fn: Callable[[], Any], ttl: int = _API_CACHE_TTL) -> Any:
    """Return cached result if fresh, else compute, store, and return.

    A result computed on an older snapshot is never fresh: each entry keeps the snapshot it read.
    """
    snapshot = db.snapshot_id()
    now = _time.monotonic()
    with _API_CACHE_LOCK:
        entry = _API_CACHE.get(key)
        if entry is not None:
            ts, val, computed_on = entry
            if now - ts < ttl and computed_on == snapshot:
                return val
    result = fn()
    with _API_CACHE_LOCK:
        _API_CACHE[key] = (now, result, snapshot)
    return result


# ---------------------------------------------------------------------------
# Frozen model results (Wave 3). The refresh job fits the DA fair-value stack and the
# reBAP signal once, on the snapshot it just built, and stores each endpoint's payload in a
# `frozen_*` table (analytics/frozen.py). Endpoints read those tables and never fit.
# ---------------------------------------------------------------------------


def _frozen(table: str, key: str = "") -> tuple[Any, dict]:
    """Return ``(payload, meta)`` of one frozen row, or ``(None, {})`` if absent.

    ``meta`` carries ``as_of``, ``built_at``, ``model_version`` and ``data_end``. A missing
    table (older snapshot) reads as an empty frame in ``db.query``, so it lands here too.
    """
    df = db.query(
        f"SELECT payload, as_of, built_at, model_version, data_end FROM {table} WHERE key = ?",
        [key],
    )
    if df is None or df.empty:
        return None, {}
    row = df.iloc[0]
    meta = {c: (None if pd.isna(row[c]) else str(row[c])) for c in df.columns if c != "payload"}
    return json.loads(row["payload"]), meta


def _frozen_unavailable(what: str) -> HTTPException:
    """503 for an absent frozen row; names the build error when the last freeze failed."""
    status = db.query("SELECT value FROM meta WHERE key = 'frozen_build_status'")
    if status is not None and not status.empty and status.iloc[0]["value"] == "failed":
        err = db.scalar("SELECT value FROM meta WHERE key = 'frozen_build_error'", default="")
        return HTTPException(
            status_code=503, detail=f"No frozen {what}: the last refresh failed to build it ({err})"
        )
    return HTTPException(
        status_code=503, detail=f"No frozen {what}: insufficient data or not built yet"
    )


app = FastAPI(title="energy-api", version="0.1.0")
app.include_router(pricing_router)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://energy.lbzgiu.xyz", "http://localhost:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def _iso(v) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, str):
        return v
    return str(v)


def _meta_val(key: str) -> str | None:
    return db.scalar("SELECT value FROM meta WHERE key = ?", [key])


@app.get("/api/health", response_model=HealthResponse)
def health():
    """Liveness probe plus the per-domain refresh timestamps."""
    return HealthResponse(
        ok=True,
        refreshed_at_gas=_meta_val("refreshed_at_gas"),
        refreshed_at_power=_meta_val("refreshed_at_power"),
    )


def _freshness() -> tuple[list[dict], str | None]:
    """Age of every source today, and why it is unknown when it could not be measured."""
    rows = db.query("SELECT * FROM data_freshness")
    if rows.empty:
        return [], _meta_val("freshness_build_error") or "no data dates in this snapshot"
    return assess(rows, datetime.now(UTC).date()), None


@app.get("/api/meta", response_model=MetaResponse)
def meta():
    """Countries and bidding zones in the snapshot, and how old each page's data is."""
    freshness, freshness_error = _freshness()
    cc_df = db.query("SELECT DISTINCT country FROM storage_latest ORDER BY country")
    countries = cc_df["country"].tolist() if not cc_df.empty else []
    zone_df = db.query("SELECT DISTINCT zone FROM power_latest ORDER BY zone")
    zones = zone_df["zone"].tolist() if not zone_df.empty else []
    return MetaResponse(
        gas_countries=countries,
        gas_refreshed_at=_meta_val("refreshed_at_gas"),
        power_zones=zones,
        power_refreshed_at=_meta_val("refreshed_at_power"),
        spreads_refreshed_at=_meta_val("refreshed_at_spreads"),
        imbalance_refreshed_at=_meta_val("refreshed_at_imbalance"),
        freshness=freshness,
        freshness_error=freshness_error,
    )


@app.get("/api/gas/map", response_model=GasMapResponse)
def gas_map():
    """Latest gas storage fill per country, for the choropleth."""
    df = db.query(
        """
        SELECT country, gas_day::VARCHAR AS gas_day, full_pct, d7_pct, vs_avg5_pct,
               yoy_pct, injection, withdrawal, working_gas_volume
        FROM storage_latest
        ORDER BY country
        """
    )
    if df.empty:
        return GasMapResponse(as_of=datetime.now(UTC).isoformat(), rows=[])

    rows = [
        StorageLatestRow(
            country=str(r.country),
            gas_day=str(r.gas_day),
            full_pct=_float(r.full_pct),
            d7_pct=_float(r.d7_pct),
            vs_avg5_pct=_float(r.vs_avg5_pct),
            yoy_pct=_float(r.yoy_pct),
            injection=_float(r.injection),
            withdrawal=_float(r.withdrawal),
            working_gas_volume=_float(r.working_gas_volume),
        )
        for r in df.itertuples()
    ]
    as_of = _meta_val("refreshed_at_gas") or datetime.now(UTC).isoformat()

    pipeline_offline_bcm: float | None = None
    try:
        dis_df = db.query(
            "SELECT disruption_bcm FROM spreads_daily ORDER BY price_date DESC LIMIT 1"
        )
        if not dis_df.empty:
            pipeline_offline_bcm = _float(dis_df["disruption_bcm"].iloc[0])
    except Exception:
        pass

    return GasMapResponse(as_of=as_of, rows=rows, pipeline_offline_bcm=pipeline_offline_bcm)


@app.get("/api/gas/facilities", response_model=StorageFacilitiesResponse)
def gas_facilities():
    """UGS facility reference data for the /gas map layer."""
    df = db.query(
        "SELECT id, name, operator, country, lat, lon, capacity_twh, fill_pct FROM storage_facilities ORDER BY country, capacity_twh DESC NULLS LAST"
    )
    if df.empty:
        return StorageFacilitiesResponse(facilities=[])
    items = [
        StorageFacilityItem(
            id=str(r.id),
            name=str(r.name),
            operator=str(r.operator) if r.operator and str(r.operator) != "nan" else None,
            country=str(r.country),
            lat=float(r.lat),
            lon=float(r.lon),
            capacity_twh=_float(r.capacity_twh),
            fill_pct=_float(r.fill_pct),
        )
        for r in df.itertuples()
    ]
    return StorageFacilitiesResponse(facilities=items)


@app.get("/api/gas/country/{cc}", response_model=GasCountryResponse)
def gas_country(cc: str):
    """Storage history, the five-year band and facilities for one country."""
    cc = cc.upper()
    latest_df = db.query(
        """
        SELECT country, gas_day::VARCHAR AS gas_day, full_pct, d7_pct, vs_avg5_pct,
               yoy_pct, injection, withdrawal, working_gas_volume
        FROM storage_latest WHERE country = ?
        """,
        [cc],
    )
    if latest_df.empty:
        raise HTTPException(status_code=404, detail=f"Country not found: {cc}")

    r = latest_df.iloc[0]
    latest = StorageLatestRow(
        country=cc,
        gas_day=str(r["gas_day"]),
        full_pct=_float(r["full_pct"]),
        d7_pct=_float(r["d7_pct"]),
        vs_avg5_pct=_float(r["vs_avg5_pct"]),
        yoy_pct=_float(r["yoy_pct"]),
        injection=_float(r["injection"]),
        withdrawal=_float(r["withdrawal"]),
        working_gas_volume=_float(r["working_gas_volume"]),
    )

    # Current year and prior year daily series
    hist_df = db.query(
        """
        SELECT gas_day::VARCHAR AS gas_day, full_pct, injection, withdrawal
        FROM storage_history
        WHERE country = ?
          AND gas_day >= make_date(year(current_date) - 1, 1, 1)
        ORDER BY gas_day
        """,
        [cc],
    )

    current_year = datetime.now(UTC).year
    current: list[SeasonalPoint] = []
    prior: list[SeasonalPoint] = []

    if not hist_df.empty:
        for row in hist_df.itertuples():
            yr = int(str(row.gas_day)[:4])
            pt = SeasonalPoint(
                gas_day=str(row.gas_day),
                full_pct=_float(row.full_pct),
                injection=_float(row.injection),
                withdrawal=_float(row.withdrawal),
            )
            if yr == current_year:
                current.append(pt)
            else:
                prior.append(pt)

    # 5-year seasonal band
    band_df = db.query(
        "SELECT doy, avg5, min5, max5 FROM storage_seasonal WHERE country = ? ORDER BY doy",
        [cc],
    )
    band = (
        [
            SeasonalBandPoint(
                doy=int(row.doy),
                avg5=_float(row.avg5),
                min5=_float(row.min5),
                max5=_float(row.max5),
            )
            for row in band_df.itertuples()
        ]
        if not band_df.empty
        else []
    )

    # Year-on-year tracks: daily fill% per calendar year, aligned to day-of-year
    tracks_df = db.query(
        """
        SELECT YEAR(gas_day) AS year,
               DAYOFYEAR(gas_day) AS doy,
               full_pct
        FROM storage_history
        WHERE country = ?
          AND YEAR(gas_day) >= 2019
        ORDER BY year, doy
        """,
        [cc],
    )
    yearly_tracks: list[GasYearTrack] = []
    if not tracks_df.empty:
        from itertools import groupby

        rows_iter = ((int(r.year), int(r.doy), _float(r.full_pct)) for r in tracks_df.itertuples())
        for yr, group in groupby(rows_iter, key=lambda x: x[0]):
            pts = [GasDoyPoint(doy=doy, full_pct=fp) for _, doy, fp in group]
            yearly_tracks.append(GasYearTrack(year=yr, data=pts))

    # Pace-to-target stats using the most recent 90d history
    pace_stats: GasPaceStats | None = None
    recent_hist = db.query(
        """
        SELECT gas_day::VARCHAR AS gas_day, full_pct, injection, withdrawal, working_gas_volume
        FROM storage_history
        WHERE country = ?
          AND gas_day >= current_date - INTERVAL '90 days'
        ORDER BY gas_day
        """,
        [cc],
    )
    if recent_hist is not None and not recent_hist.empty:
        lat = recent_hist.iloc[-1]
        c_pct = _float(lat["full_pct"]) or 0.0
        c_date_str = str(lat["gas_day"])
        c_date_obj = date.fromisoformat(c_date_str)
        wgv_twh = _float(lat["working_gas_volume"]) or 1.0
        nov1 = _pace_date(c_date_obj)
        days_to_t = (nov1 - c_date_obj).days
        window = _fill_window(c_date_obj)
        best = _window_best(window).get(cc)
        tail7 = recent_hist.tail(7)
        inj_vals = tail7["injection"].fillna(0) - tail7["withdrawal"].fillna(0)
        c_rate = float(inj_vals.mean()) if not inj_vals.empty else 0.0
        season = _storage_season(c_date_obj)
        pct_gap = _GAS_FILL_TARGET_PCT - c_pct
        req_total = (pct_gap / 100) * wgv_twh * 1000
        req_rate = req_total / days_to_t if days_to_t > 0 else None
        days_at = req_total / c_rate if c_rate > 0 else None
        pace_stats = GasPaceStats(
            country=cc,
            season=season,
            current_pct=round(c_pct, 2),
            current_date=c_date_str,
            target_date=nov1.isoformat(),
            target_pct=_GAS_FILL_TARGET_PCT,
            days_to_target=days_to_t,
            pct_gap=round(pct_gap, 2),
            required_gwh_per_day=round(req_rate, 1) if req_rate is not None else None,
            current_rate_gwh_per_day=round(c_rate, 1),
            days_at_current_rate=round(days_at) if days_at is not None else None,
            on_track=_pace_on_track(season, pct_gap, req_rate, c_rate, _met_this_year(best, nov1)),
            **_window_fields(window, best),
            history=[],
        )

    return GasCountryResponse(
        country=cc,
        latest=latest,
        current_year=current,
        prior_year=prior,
        seasonal_band=band,
        yearly_tracks=yearly_tracks,
        pace=pace_stats,
    )


@app.get("/api/gas/flows", response_model=GasFlowResponse)
def gas_flows():
    """Latest ENTSOG physical gas flow (entry/exit/net GWh/d) per country."""
    df = db.query(
        """
        SELECT country, period_date::VARCHAR AS period_date,
               entry_gwh_d, exit_gwh_d, net_gwh_d
        FROM gas_flows_latest
        ORDER BY country
        """
    )
    as_of = _meta_val("refreshed_at_gas_flows")
    if df is None or df.empty:
        return GasFlowResponse(as_of=as_of, rows=[])

    rows = [
        GasFlowItem(
            country=str(r.country),
            period_date=str(r.period_date),
            net_gwh_d=_float(r.net_gwh_d),
            entry_gwh_d=_float(r.entry_gwh_d),
            exit_gwh_d=_float(r.exit_gwh_d),
        )
        for r in df.itertuples()
    ]
    return GasFlowResponse(as_of=as_of, rows=rows)


@app.get("/api/gas/flows/{cc}", response_model=GasFlowCountryResponse)
def gas_flows_country(cc: str):
    """ENTSOG physical gas flow history (trailing 400 days) for one country."""
    cc = cc.upper()
    df = db.query(
        """
        SELECT country, period_date::VARCHAR AS period_date,
               entry_gwh_d, exit_gwh_d, net_gwh_d
        FROM gas_flows_daily
        WHERE country = ?
        ORDER BY period_date
        """,
        [cc],
    )
    if df is None or df.empty:
        raise HTTPException(status_code=404, detail=f"No gas flow data for country: {cc}")

    rows = [
        GasFlowItem(
            country=str(r.country),
            period_date=str(r.period_date),
            net_gwh_d=_float(r.net_gwh_d),
            entry_gwh_d=_float(r.entry_gwh_d),
            exit_gwh_d=_float(r.exit_gwh_d),
        )
        for r in df.itertuples()
    ]
    return GasFlowCountryResponse(country=cc, rows=rows)


# Regulation (EU) 2017/1938, article 6a, as amended by (EU) 2025/1733: 90% at any point in time
# between 1 October and 1 December. Each country may deviate by 10 points or more, and sets its own
# indicative steps for February, May, July and September: there are no EU-wide steps.
_GAS_FILL_TARGET_PCT = 90.0


class WindowBest(NamedTuple):
    """The fullest day of one country's stores inside a target window."""

    pct: float
    day: date


def _pace_date(day: date) -> date:
    """The day the pace aims at: the next 1 November.

    Not the legal date. EU stores peaked between 9 October and 13 November in each year from 2016 to
    2026, so a pace to 1 December would count on a month in which they normally empty.
    """
    nov1 = date(day.year, 11, 1)
    return nov1 if day < nov1 else date(day.year + 1, 11, 1)


def _fill_window(day: date) -> tuple[date, date]:
    """The legal window most recently opened on ``day``: 1 October to 1 December."""
    year = day.year if day >= date(day.year, 10, 1) else day.year - 1
    return date(year, 10, 1), date(year, 12, 1)


def _window_best(window: tuple[date, date]) -> dict[str, WindowBest]:
    """The fullest day inside ``window``, per country and for the EU."""
    df = db.query(
        """
        SELECT country, MAX(full_pct) AS pct, ARG_MAX(gas_day, full_pct)::VARCHAR AS day
        FROM storage_history
        WHERE gas_day BETWEEN ? AND ? AND full_pct IS NOT NULL
        GROUP BY country
        """,
        list(window),
    )
    if df is None or df.empty:
        return {}
    return {
        str(r.country): WindowBest(float(r.pct), date.fromisoformat(str(r.day)))
        for r in df.itertuples()
    }


def _met_this_year(best: WindowBest | None, pace_date: date) -> bool:
    """Whether the target the pace aims at is already met: one day at 90% is enough."""
    return best is not None and best.day.year == pace_date.year and best.pct >= _GAS_FILL_TARGET_PCT


def _window_fields(window: tuple[date, date], best: WindowBest | None) -> dict:
    return {
        "window_start": window[0].isoformat(),
        "window_end": window[1].isoformat(),
        "window_best_pct": round(best.pct, 2) if best else None,
        "window_best_day": best.day.isoformat() if best else None,
    }


def _storage_season(day: date) -> str:
    """'withdrawal' from November to March, when stores empty; 'injection' otherwise."""
    return "withdrawal" if day.month in (11, 12, 1, 2, 3) else "injection"


def _pace_on_track(
    season: str, pct_gap: float | None, required: float | None, rate: float, met: bool = False
) -> bool | None:
    """Whether the current net rate reaches the target in time; None when there is no verdict.

    There is none in the withdrawal season. In the injection season a store that is still
    emptying is behind, unless it has already ``met`` the target since 1 October.
    """
    if season == "withdrawal" or pct_gap is None:
        return None
    if met or pct_gap <= 0:
        return True
    return None if required is None else rate >= required


@app.get("/api/gas/pace", response_model=GasPaceResponse)
def gas_pace_to_target():
    """EU gas storage pace-to-target.

    Returns current fill %, required daily injection rate to reach 90% by Nov 1 (when stores
    usually peak; the law accepts any day from 1 October to 1 December), current 7-day avg net injection rate, whether on track, and a 90-day history
    with 5yr seasonal avg band and projected trajectory to Nov 1.
    """
    # Last 180 days of EU history + fill% seasonal band + injection rate seasonal band
    hist_df = db.query("""
        SELECT h.gas_day::VARCHAR AS gas_day,
               h.full_pct,
               h.injection,
               h.withdrawal,
               h.working_gas_volume,
               s.avg5,
               si.avg_gwh_d  AS seas_inj_avg,
               si.p25_gwh_d  AS seas_inj_p25,
               si.p75_gwh_d  AS seas_inj_p75
        FROM storage_history h
        LEFT JOIN storage_seasonal s
          ON s.country = 'EU'
         AND s.doy = DAYOFYEAR(h.gas_day)
        LEFT JOIN storage_injection_seasonal si
          ON si.country = 'EU'
         AND si.doy = DAYOFYEAR(h.gas_day)
        WHERE h.country = 'EU'
          AND h.gas_day >= current_date - INTERVAL '180 days'
        ORDER BY h.gas_day
    """)
    if hist_df is None or hist_df.empty:
        raise HTTPException(status_code=503, detail="Gas storage data not available")

    latest = hist_df.iloc[-1]
    current_pct = _float(latest["full_pct"]) or 0.0
    current_date_str = str(latest["gas_day"])
    current_date_obj = date.fromisoformat(current_date_str)
    wgv_twh = _float(latest["working_gas_volume"]) or 1.0

    nov1 = _pace_date(current_date_obj)
    window = _fill_window(current_date_obj)
    best = _window_best(window).get("EU")
    days_to_target = (nov1 - current_date_obj).days

    # 7-day avg net injection (GWh/day)
    recent = hist_df.tail(7)
    inj_vals = recent["injection"].fillna(0) - recent["withdrawal"].fillna(0)
    current_rate = float(inj_vals.mean()) if not inj_vals.empty else 0.0

    # Required total injection (GWh)
    pct_gap = _GAS_FILL_TARGET_PCT - current_pct
    required_total_gwh = (pct_gap / 100) * wgv_twh * 1000  # TWh -> GWh
    required_rate = required_total_gwh / days_to_target if days_to_target > 0 else None
    days_at_current = required_total_gwh / current_rate if current_rate > 0 else None
    season = _storage_season(current_date_obj)
    on_track = _pace_on_track(
        season, pct_gap, required_rate, current_rate, _met_this_year(best, nov1)
    )

    # Build history list (actual fill + seasonal avg5 + injection rate + seasonal band)
    history: list[GasPacePoint] = []
    for r in hist_df.itertuples():
        inj = _float(getattr(r, "injection", None)) or 0.0
        wd = _float(getattr(r, "withdrawal", None)) or 0.0
        net = inj - wd
        history.append(
            GasPacePoint(
                gas_day=str(r.gas_day),
                full_pct=_float(r.full_pct),
                avg5=_float(r.avg5),
                projected=None,
                net_inj_gwh_d=round(net, 1) if (inj or wd) else None,
                seas_inj_avg=_float(getattr(r, "seas_inj_avg", None)),
                seas_inj_p25=_float(getattr(r, "seas_inj_p25", None)),
                seas_inj_p75=_float(getattr(r, "seas_inj_p75", None)),
            )
        )

    # Append projected trajectory from current date to Nov 1 at current rate. In the withdrawal
    # season that line would run to an empty store, so there is none.
    wgv_gwh = wgv_twh * 1000
    for d_offset in range(1, days_to_target + 1) if season == "injection" else ():
        proj_day = date.fromordinal(current_date_obj.toordinal() + d_offset)
        projected_gwh_stored = (current_pct / 100 * wgv_gwh) + current_rate * d_offset
        projected_pct = max(0.0, min(projected_gwh_stored / wgv_gwh * 100, 100.0))
        history.append(
            GasPacePoint(
                gas_day=proj_day.isoformat(),
                full_pct=None,
                avg5=None,
                projected=round(projected_pct, 2),
            )
        )

    # Seasonal net flow for today's DOY (5yr band)
    current_doy = current_date_obj.timetuple().tm_yday
    inj_seas = db.query(
        "SELECT avg_gwh_d, p25_gwh_d, p75_gwh_d FROM storage_injection_seasonal "
        "WHERE country = 'EU' AND doy = ?",
        [current_doy],
    )
    seasonal_inj_avg = _float(inj_seas.iloc[0]["avg_gwh_d"]) if not inj_seas.empty else None
    seasonal_inj_p25 = _float(inj_seas.iloc[0]["p25_gwh_d"]) if not inj_seas.empty else None
    seasonal_inj_p75 = _float(inj_seas.iloc[0]["p75_gwh_d"]) if not inj_seas.empty else None

    stats = GasPaceStats(
        country="EU",
        season=season,
        current_pct=round(current_pct, 2) if current_pct else None,
        current_date=current_date_str,
        target_date=nov1.isoformat(),
        target_pct=_GAS_FILL_TARGET_PCT,
        days_to_target=days_to_target,
        pct_gap=round(pct_gap, 2) if pct_gap is not None else None,
        required_gwh_per_day=round(required_rate, 1) if required_rate is not None else None,
        current_rate_gwh_per_day=round(current_rate, 1),
        days_at_current_rate=round(days_at_current, 0)
        if days_at_current is not None and not math.isinf(days_at_current)
        else None,
        on_track=on_track,
        seasonal_inj_avg_gwh_d=round(seasonal_inj_avg, 1) if seasonal_inj_avg is not None else None,
        seasonal_inj_p25_gwh_d=round(seasonal_inj_p25, 1) if seasonal_inj_p25 is not None else None,
        seasonal_inj_p75_gwh_d=round(seasonal_inj_p75, 1) if seasonal_inj_p75 is not None else None,
        **_window_fields(window, best),
        history=history,
    )

    return GasPaceResponse(eu=stats)


@app.get("/api/gas/pace/countries", response_model=GasPaceCountriesResponse)
def gas_pace_countries():
    """Injection pace vs required rate for all countries (excluding EU aggregate).

    Uses the latest snapshot + 7-day avg injection rate to compute whether
    each country is on track to reach 90% fill by Nov 1.
    """
    latest_df = db.query(
        """
        SELECT country, full_pct, gas_day::VARCHAR AS gas_day, working_gas_volume
        FROM storage_latest
        WHERE country != 'EU' AND working_gas_volume IS NOT NULL AND working_gas_volume > 0
        ORDER BY full_pct
        """
    )
    if latest_df is None or latest_df.empty:
        raise HTTPException(status_code=503, detail="Gas storage data not available")

    rate_df = db.query(
        """
        SELECT country, AVG(injection - withdrawal) AS rate
        FROM storage_history
        WHERE gas_day >= current_date - INTERVAL '7 days' AND country != 'EU'
        GROUP BY country
        """
    )
    rates = (
        {}
        if rate_df.empty
        else dict(zip(rate_df["country"], rate_df["rate"].fillna(0), strict=True))
    )

    # Determine target date using the most common gas_day
    sample_date_str = str(latest_df.iloc[0]["gas_day"])
    sample_date_obj = date.fromisoformat(sample_date_str)
    nov1 = _pace_date(sample_date_obj)
    window_best = _window_best(_fill_window(sample_date_obj))
    days_to_t = max(1, (nov1 - sample_date_obj).days)
    season = _storage_season(sample_date_obj)

    rows: list[CountryPaceRow] = []
    for r in latest_df.itertuples():
        cc = str(r.country)
        c_pct = _float(r.full_pct)
        wgv_twh = _float(r.working_gas_volume) or 1.0
        c_rate = float(rates.get(cc, 0.0))
        pct_gap = (_GAS_FILL_TARGET_PCT - c_pct) if c_pct is not None else None
        req_rate: float | None = None
        if pct_gap is not None and pct_gap > 0:
            req_rate = (pct_gap / 100) * wgv_twh * 1000 / days_to_t
        on_track = _pace_on_track(
            season, pct_gap, req_rate, c_rate, _met_this_year(window_best.get(cc), nov1)
        )
        rows.append(
            CountryPaceRow(
                country=cc,
                current_pct=round(c_pct, 2) if c_pct is not None else None,
                current_rate_gwh_per_day=round(c_rate, 1),
                required_gwh_per_day=round(req_rate, 1) if req_rate is not None else None,
                pct_gap=round(pct_gap, 2) if pct_gap is not None else None,
                on_track=on_track,
            )
        )

    return GasPaceCountriesResponse(season=season, target_date=nov1.isoformat(), rows=rows)


@app.get("/api/gas/country-compare", response_model=StorageCountryResponse)
def gas_country_compare():
    """365-day storage fill% for DE, FR, NL, AT, IT, ES + EU (wide format).

    Returns one row per gas_day with per-country fill% columns.
    EU_avg5 is the 5-year seasonal average for the EU aggregate.
    """
    df = db.query("""
        SELECT sh.gas_day::VARCHAR AS gas_day,
               MAX(CASE WHEN sh.country = 'EU' THEN sh.full_pct END) AS EU,
               MAX(CASE WHEN sh.country = 'EU' THEN ss.avg5      END) AS EU_avg5,
               MAX(CASE WHEN sh.country = 'DE' THEN sh.full_pct END) AS DE,
               MAX(CASE WHEN sh.country = 'FR' THEN sh.full_pct END) AS FR,
               MAX(CASE WHEN sh.country = 'NL' THEN sh.full_pct END) AS NL,
               MAX(CASE WHEN sh.country = 'AT' THEN sh.full_pct END) AS AT,
               MAX(CASE WHEN sh.country = 'IT' THEN sh.full_pct END) AS IT,
               MAX(CASE WHEN sh.country = 'ES' THEN sh.full_pct END) AS ES
        FROM storage_history sh
        JOIN storage_seasonal ss
          ON ss.country = sh.country AND ss.doy = DAYOFYEAR(sh.gas_day::DATE)
        WHERE sh.country IN ('DE', 'FR', 'IT', 'NL', 'ES', 'AT', 'EU')
          AND sh.gas_day >= (SELECT MAX(gas_day) - INTERVAL 365 DAYS FROM storage_history)
        GROUP BY sh.gas_day
        ORDER BY sh.gas_day
    """)
    if df is None or df.empty:
        return StorageCountryResponse(rows=[])
    rows = [
        StorageCountryRow(
            gas_day=str(r["gas_day"]),
            EU=round(_float(r["EU"]) or 0.0, 1) if r["EU"] is not None else None,
            EU_avg5=round(_float(r["EU_avg5"]) or 0.0, 1) if r["EU_avg5"] is not None else None,
            DE=round(_float(r["DE"]) or 0.0, 1) if r["DE"] is not None else None,
            FR=round(_float(r["FR"]) or 0.0, 1) if r["FR"] is not None else None,
            NL=round(_float(r["NL"]) or 0.0, 1) if r["NL"] is not None else None,
            AT=round(_float(r["AT"]) or 0.0, 1) if r["AT"] is not None else None,
            IT=round(_float(r["IT"]) or 0.0, 1) if r["IT"] is not None else None,
            ES=round(_float(r["ES"]) or 0.0, 1) if r["ES"] is not None else None,
        )
        for _, r in df.iterrows()
    ]
    return StorageCountryResponse(rows=rows)


@app.get("/api/gas/price-scatter", response_model=GasPriceScatterResponse)
def gas_price_scatter():
    """EU storage fill% vs TTF front-month price, daily since 2020, for scatter plot."""
    df = db.query("""
        SELECT sh.gas_day::VARCHAR AS gas_day,
               ROUND(sh.full_pct::REAL, 1)     AS fill_pct,
               ROUND(pd.ttf_eur_mwh::REAL, 2)  AS ttf_eur_mwh
        FROM storage_history sh
        JOIN prices_daily pd ON sh.gas_day::DATE = pd.price_date::DATE
        WHERE sh.country = 'EU'
          AND pd.ttf_eur_mwh IS NOT NULL
          AND sh.gas_day >= '2020-01-01'
        ORDER BY sh.gas_day
    """)
    if df is None or df.empty:
        return GasPriceScatterResponse(rows=[])
    rows = [
        GasPriceScatterRow(
            gas_day=str(r.gas_day),
            fill_pct=float(r.fill_pct),
            ttf_eur_mwh=float(r.ttf_eur_mwh),
        )
        for r in df.itertuples()
    ]
    return GasPriceScatterResponse(rows=rows)


@app.get("/api/gas/lng/map", response_model=LngMapResponse)
def gas_lng_map():
    """Latest LNG terminal snapshot for all 12 EU countries + EU aggregate."""
    df = db.query("""
        SELECT country, gas_day::VARCHAR AS gas_day, inventory_gwh, sendout_gwh,
               dtmi_gwh, dtrs_gwh, fill_pct, sendout_util_pct,
               d7_sendout_gwh, vs_avg5_sendout, avg5_sendout
        FROM lng_latest
        ORDER BY CASE WHEN country = 'EU' THEN 0 ELSE 1 END, sendout_gwh DESC
    """)
    if df is None or df.empty:
        return LngMapResponse(rows=[])
    rows = [
        LngLatestRow(
            country=str(r.country),
            gas_day=str(r.gas_day),
            inventory_gwh=_float(r.inventory_gwh),
            sendout_gwh=_float(r.sendout_gwh),
            dtmi_gwh=_float(r.dtmi_gwh),
            dtrs_gwh=_float(r.dtrs_gwh),
            fill_pct=_float(r.fill_pct),
            sendout_util_pct=_float(r.sendout_util_pct),
            d7_sendout_gwh=_float(r.d7_sendout_gwh),
            vs_avg5_sendout=_float(r.vs_avg5_sendout),
            avg5_sendout=_float(r.avg5_sendout),
        )
        for r in df.itertuples()
    ]
    return LngMapResponse(rows=rows)


@app.get("/api/gas/lng/trend", response_model=list[LngTrendPoint])
def gas_lng_trend():
    """EU aggregate LNG send-out trend over trailing 365 days with 5yr avg band."""
    df = db.query("""
        SELECT gas_day::VARCHAR AS gas_day, sendout_gwh, fill_pct, avg5_sendout
        FROM lng_trend
        ORDER BY gas_day
    """)
    if df is None or df.empty:
        return []
    return [
        LngTrendPoint(
            gas_day=str(r.gas_day),
            sendout_gwh=_float(r.sendout_gwh),
            fill_pct=_float(r.fill_pct),
            avg5_sendout=_float(r.avg5_sendout),
        )
        for r in df.itertuples()
    ]


@app.get("/api/gas/lng/country/{cc}", response_model=LngCountryResponse)
def gas_lng_country(cc: str):
    """LNG terminal data for one country: latest snapshot + 2yr history + 5yr seasonal."""
    cc = cc.upper()

    latest_df = db.query(
        """
        SELECT country, gas_day::VARCHAR AS gas_day, inventory_gwh, sendout_gwh,
               dtmi_gwh, dtrs_gwh, fill_pct, sendout_util_pct,
               d7_sendout_gwh, vs_avg5_sendout, avg5_sendout
        FROM lng_latest WHERE country = ?
        """,
        [cc],
    )
    latest = None
    if latest_df is not None and not latest_df.empty:
        r = latest_df.iloc[0]
        latest = LngLatestRow(
            country=str(r.country),
            gas_day=str(r.gas_day),
            inventory_gwh=_float(r.inventory_gwh),
            sendout_gwh=_float(r.sendout_gwh),
            dtmi_gwh=_float(r.dtmi_gwh),
            dtrs_gwh=_float(r.dtrs_gwh),
            fill_pct=_float(r.fill_pct),
            sendout_util_pct=_float(r.sendout_util_pct),
            d7_sendout_gwh=_float(r.d7_sendout_gwh),
            vs_avg5_sendout=_float(r.vs_avg5_sendout),
            avg5_sendout=_float(r.avg5_sendout),
        )

    hist_df = db.query(
        """
        SELECT gas_day::VARCHAR AS gas_day, sendout_gwh, fill_pct, inventory_gwh
        FROM lng_history WHERE country = ?
        ORDER BY gas_day
        """,
        [cc],
    )
    history = [
        LngHistoryPoint(
            gas_day=str(r.gas_day),
            sendout_gwh=_float(r.sendout_gwh),
            fill_pct=_float(r.fill_pct),
            inventory_gwh=_float(r.inventory_gwh),
        )
        for r in (hist_df if hist_df is not None else pd.DataFrame()).itertuples()
    ]

    seas_df = db.query(
        "SELECT doy, avg5_sendout, min5_sendout, max5_sendout, avg5_fill, min5_fill, max5_fill FROM lng_seasonal WHERE country = ? ORDER BY doy",
        [cc],
    )
    seasonal = [
        LngSeasonalPoint(
            doy=int(r.doy),
            avg5_sendout=_float(r.avg5_sendout),
            min5_sendout=_float(r.min5_sendout),
            max5_sendout=_float(r.max5_sendout),
            avg5_fill=_float(r.avg5_fill),
            min5_fill=_float(r.min5_fill),
            max5_fill=_float(r.max5_fill),
        )
        for r in (seas_df if seas_df is not None else pd.DataFrame()).itertuples()
    ]

    trend_df = db.query(
        "SELECT gas_day::VARCHAR AS gas_day, sendout_gwh, fill_pct, avg5_sendout FROM lng_trend ORDER BY gas_day"
    )
    trend = [
        LngTrendPoint(
            gas_day=str(r.gas_day),
            sendout_gwh=_float(r.sendout_gwh),
            fill_pct=_float(r.fill_pct),
            avg5_sendout=_float(r.avg5_sendout),
        )
        for r in (trend_df if trend_df is not None else pd.DataFrame()).itertuples()
    ]

    return LngCountryResponse(
        country=cc, latest=latest, history=history, seasonal=seasonal, trend=trend
    )


@app.get("/api/gas/storage-analogs", response_model=StorageAnalogResponse)
def gas_storage_analogs():
    """EU gas storage historical analog year comparison.

    Finds the 4 closest historical years by fill % on today's calendar date,
    returns their full injection season trajectories (May 1 to Nov 1) and
    the actual Nov 1 fill for each analog year.
    """

    def _compute():
        from datetime import date as _date

        today = _date.today()
        cal_month = today.month
        cal_day = today.day

        # Latest EU fill for current year
        latest_df = db.query(
            "SELECT gas_day::VARCHAR AS gas_day, full_pct FROM storage_history"
            " WHERE country = 'EU' ORDER BY gas_day DESC LIMIT 1"
        )
        if latest_df is None or latest_df.empty:
            raise HTTPException(status_code=503, detail="EU storage data unavailable")

        current_date = str(latest_df["gas_day"].iloc[0])
        current_fill = float(latest_df["full_pct"].iloc[0])
        current_year = int(current_date[:4])

        # Fill % on same calendar date in each prior year
        same_day_df = db.query(
            "SELECT YEAR(gas_day) AS year, AVG(full_pct) AS fill_pct"
            " FROM storage_history"
            " WHERE country = 'EU'"
            "   AND MONTH(gas_day) = ? AND DAY(gas_day) = ?"
            "   AND YEAR(gas_day) < ?"
            " GROUP BY YEAR(gas_day)"
            " ORDER BY ABS(AVG(full_pct) - ?) ASC"
            " LIMIT 4",
            [cal_month, cal_day, current_year, current_fill],
        )
        if same_day_df is None or same_day_df.empty:
            raise HTTPException(status_code=503, detail="Insufficient historical storage data")

        analog_year_ints = same_day_df["year"].tolist()
        all_years = [current_year] + analog_year_ints

        # Full injection season trajectories (May 1 - Nov 1, every 7 days)
        years_placeholder = ", ".join(str(y) for y in all_years)
        traj_df = db.query(
            f"SELECT YEAR(gas_day) AS year, gas_day::VARCHAR AS gas_day,"
            f"       DAYOFYEAR(gas_day) AS doy, full_pct"
            f" FROM storage_history"
            f" WHERE country = 'EU'"
            f"   AND YEAR(gas_day) IN ({years_placeholder})"
            f"   AND ("
            f"     (MONTH(gas_day) > 5 OR (MONTH(gas_day) = 5 AND DAY(gas_day) >= 1))"
            f"     AND (MONTH(gas_day) < 11 OR (MONTH(gas_day) = 11 AND DAY(gas_day) <= 1))"
            f"   )"
            f"   AND DAYOFYEAR(gas_day) % 7 = 0"
            f" ORDER BY year, gas_day"
        )

        # Nov 1 fill per year
        nov1_df = db.query(
            f"SELECT YEAR(gas_day) AS year, AVG(full_pct) AS fill_pct"
            f" FROM storage_history"
            f" WHERE country = 'EU'"
            f"   AND YEAR(gas_day) IN ({years_placeholder})"
            f"   AND MONTH(gas_day) = 11 AND DAY(gas_day) = 1"
            f" GROUP BY YEAR(gas_day)"
        )
        nov1_by_year: dict[int, float] = {}
        if nov1_df is not None:
            for row in nov1_df.itertuples():
                nov1_by_year[int(row.year)] = float(row.fill_pct)

        # 5yr seasonal median trajectory (May 1 - Nov 1, weekly DOY points)
        seasonal_df = db.query(
            "SELECT DAYOFYEAR(gas_day) AS doy, MEDIAN(full_pct) AS fill_pct"
            " FROM storage_history"
            " WHERE country = 'EU'"
            "   AND YEAR(gas_day) BETWEEN ? AND ?"
            "   AND ("
            "     (MONTH(gas_day) > 5 OR (MONTH(gas_day) = 5 AND DAY(gas_day) >= 1))"
            "     AND (MONTH(gas_day) < 11 OR (MONTH(gas_day) = 11 AND DAY(gas_day) <= 1))"
            "   )"
            "   AND DAYOFYEAR(gas_day) % 7 = 0"
            " GROUP BY DAYOFYEAR(gas_day)"
            " ORDER BY doy",
            [current_year - 5, current_year - 1],
        )

        # Group trajectory rows by year
        traj_by_year: dict[int, list[AnalogTrajectoryPoint]] = {}
        if traj_df is not None:
            for row in traj_df.itertuples():
                y = int(row.year)
                if y not in traj_by_year:
                    traj_by_year[y] = []
                traj_by_year[y].append(
                    AnalogTrajectoryPoint(
                        gas_day=str(row.gas_day),
                        doy=int(row.doy),
                        fill_pct=float(row.full_pct),
                    )
                )

        analog_years_out: list[StorageAnalogYear] = []

        # Current year first
        analog_years_out.append(
            StorageAnalogYear(
                year=current_year,
                fill_on_date=current_fill,
                delta_pp=0.0,
                nov1_fill=nov1_by_year.get(current_year),
                trajectory=traj_by_year.get(current_year, []),
            )
        )

        nov1_fills: list[float] = []
        for row in same_day_df.itertuples():
            y = int(row.year)
            nov1 = nov1_by_year.get(y)
            if nov1 is not None:
                nov1_fills.append(nov1)
            analog_years_out.append(
                StorageAnalogYear(
                    year=y,
                    fill_on_date=float(row.fill_pct),
                    delta_pp=round(float(row.fill_pct) - current_fill, 2),
                    nov1_fill=nov1,
                    trajectory=traj_by_year.get(y, []),
                )
            )

        seasonal_pts: list[AnalogTrajectoryPoint] = []
        if seasonal_df is not None:
            for row in seasonal_df.itertuples():
                seasonal_pts.append(
                    AnalogTrajectoryPoint(
                        gas_day="",
                        doy=int(row.doy),
                        fill_pct=float(row.fill_pct),
                    )
                )

        return StorageAnalogResponse(
            current_year=current_year,
            current_fill=current_fill,
            current_date=current_date,
            analog_years=analog_years_out,
            implied_nov1_min=min(nov1_fills) if nov1_fills else None,
            implied_nov1_max=max(nov1_fills) if nov1_fills else None,
            implied_nov1_median=sorted(nov1_fills)[len(nov1_fills) // 2] if nov1_fills else None,
            seasonal_median=seasonal_pts,
        )

    return _cached_compute("gas_storage_analogs", _compute, ttl=3600)


@app.get("/api/generation/nuclear-tracker", response_model=NuclearTrackerResponse)
def generation_nuclear_tracker():
    """EU nuclear generation tracker: country output vs 5yr avg, FR trend with seasonal norm,
    and FR nuclear vs FR-DE price spread scatter (730 days)."""
    from analytics.nuclear import nuclear_country_latest, nuclear_fr_scatter, nuclear_fr_trend

    cl = nuclear_country_latest(db)
    ft = nuclear_fr_trend(db)
    sc = nuclear_fr_scatter(db)

    return NuclearTrackerResponse(
        country_latest=[NuclearCountryRow(**r) for r in cl],
        fr_trend=[NuclearFrTrendPoint(**r) for r in ft],
        fr_scatter=[NuclearScatterPoint(**r) for r in sc],
    )


@app.get("/api/generation/heat-risk", response_model=NuclearHeatRiskResponse)
def generation_heat_risk():
    """French nuclear heat cuts: what EDF has announced, then the temperature alert per plant.

    ``cuts`` come from EDF's own outage notices. ``alert_level`` is an estimate from air temperature,
    May to September, and each plant carries how often it was followed by a cut in past summers.
    """
    plants_df = db.query("""
        SELECT plant_code, plant_name, river, capacity_mw, lat, lon,
               obs_date::TEXT AS obs_date, temp_max_c, avg5_temp_c, anomaly_c,
               alert_level, days_above_35_last5, peak_fc_temp_c,
               peak_fc_date::TEXT AS peak_fc_date, fc_alert_level,
               implied_river_c, river_limit_c, summer_limit_c
        FROM nuclear_heat_risk_latest
        ORDER BY temp_max_c DESC NULLS LAST
    """)
    trend_df = db.query("""
        SELECT plant_code, river, obs_date::TEXT AS obs_date, temp_max_c, is_forecast
        FROM nuclear_heat_risk_trend
        ORDER BY obs_date, plant_code
    """)
    cuts_df = db.query("SELECT * FROM nuclear_heat_cuts ORDER BY start_ts, unit_name")
    past_df = db.query(
        "SELECT key, n_cut, n_alert, n_hit FROM heat_calls_backtest WHERE scope = 'plant'"
    )
    past = {} if past_df.empty else past_df.set_index("key").astype(int).to_dict("index")
    no_past = {"n_cut": None, "n_alert": None, "n_hit": None}

    def utc(ts) -> str:
        return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")

    return NuclearHeatRiskResponse(
        plants=[
            NuclearHeatRiskPlant(
                plant_code=str(r.plant_code),
                plant_name=str(r.plant_name),
                river=str(r.river),
                capacity_mw=int(r.capacity_mw),
                lat=float(r.lat),
                lon=float(r.lon),
                obs_date=_iso(r.obs_date),
                temp_max_c=_float(r.temp_max_c),
                avg5_temp_c=_float(r.avg5_temp_c),
                anomaly_c=_float(r.anomaly_c),
                alert_level=str(r.alert_level),
                days_above_35_last5=int(r.days_above_35_last5),
                peak_fc_temp_c=_float(r.peak_fc_temp_c),
                peak_fc_date=_iso(r.peak_fc_date),
                fc_alert_level=str(r.fc_alert_level),
                implied_river_c=_float(r.implied_river_c),
                river_limit_c=_float(r.river_limit_c),
                summer_limit_c=_float(r.summer_limit_c),
                **past.get(str(r.plant_code), no_past),
            )
            for r in plants_df.itertuples()
        ],
        trend=[
            NuclearHeatRiskTrendPoint(
                plant_code=str(r.plant_code),
                river=str(r.river),
                obs_date=str(r.obs_date),
                temp_max_c=_float(r.temp_max_c),
                is_forecast=bool(r.is_forecast),
            )
            for r in trend_df.itertuples()
        ],
        cuts=[
            NuclearHeatCut(
                notice_id=str(r.notice_id),
                plant_code=str(r.plant_code),
                unit_name=str(r.unit_name),
                start_ts=utc(r.start_ts),
                end_ts=utc(r.end_ts),
                available_mw=float(r.available_mw),
                nominal_mw=_float(r.nominal_mw),
            )
            for r in cuts_df.itertuples()
        ],
        cuts_read_at=_meta_val("heat_cuts_polled_at") or None,
        refreshed_at=_meta_val("refreshed_at_heat_risk"),
    )


@app.get("/api/power/congestion", response_model=CongestionResponse)
def power_congestion():
    """Latest NTC utilization per directed border pair (congestion_latest)."""
    df = db.query(
        """
        SELECT from_zone, to_zone, price_date::VARCHAR AS price_date,
               ntc_mw, scheduled_mw, utilization_pct
        FROM congestion_latest
        ORDER BY from_zone, to_zone
        """
    )
    as_of = _meta_val("refreshed_at_congestion")
    if df.empty:
        return CongestionResponse(as_of=as_of, rows=[])
    rows = [
        CongestionRow(
            from_zone=str(r.from_zone),
            to_zone=str(r.to_zone),
            price_date=str(r.price_date),
            ntc_mw=_float(r.ntc_mw),
            scheduled_mw=_float(r.scheduled_mw),
            utilization_pct=_float(r.utilization_pct),
        )
        for r in df.itertuples()
    ]
    return CongestionResponse(as_of=as_of, rows=rows)


@app.get(
    "/api/power/congestion/border/{from_zone}/{to_zone}", response_model=CongestionBorderResponse
)
def power_congestion_border(from_zone: str, to_zone: str):
    """Trailing-400d NTC utilization for one directed border pair."""
    fz = from_zone.upper().replace("_", "-")
    tz = to_zone.upper().replace("_", "-")
    df = db.query(
        """
        SELECT from_zone, to_zone, price_date::VARCHAR AS price_date,
               ntc_mw, scheduled_mw, utilization_pct
        FROM congestion_daily
        WHERE from_zone = ? AND to_zone = ?
        ORDER BY price_date
        """,
        [fz, tz],
    )
    if df.empty:
        raise HTTPException(status_code=404, detail=f"Border not found: {fz}->{tz}")
    rows = [
        CongestionRow(
            from_zone=str(r.from_zone),
            to_zone=str(r.to_zone),
            price_date=str(r.price_date),
            ntc_mw=_float(r.ntc_mw),
            scheduled_mw=_float(r.scheduled_mw),
            utilization_pct=_float(r.utilization_pct),
        )
        for r in df.itertuples()
    ]
    return CongestionBorderResponse(from_zone=fz, to_zone=tz, rows=rows)


@app.get("/api/power/zone-net-flows", response_model=ZoneNetFlowsResponse)
def power_zone_net_flows():
    """Latest-day net cross-border flow (import/export) per zone, for all zones in borders_daily."""
    df = db.query(
        """
        WITH latest AS (SELECT MAX(price_date) AS d FROM borders_daily),
        all_zones AS (
            SELECT DISTINCT unnest([from_zone, to_zone]) AS zone FROM borders_daily
        ),
        day_flows AS (
            SELECT from_zone, to_zone, net_flow_mw
            FROM borders_daily
            WHERE price_date = (SELECT d FROM latest)
        )
        SELECT
            z.zone,
            ROUND(
                COALESCE(SUM(CASE WHEN f.to_zone = z.zone THEN f.net_flow_mw ELSE 0 END), 0) -
                COALESCE(SUM(CASE WHEN f.from_zone = z.zone THEN f.net_flow_mw ELSE 0 END), 0),
                1
            ) AS net_import_mw,
            (SELECT d FROM latest) AS price_date
        FROM all_zones z
        LEFT JOIN day_flows f ON f.from_zone = z.zone OR f.to_zone = z.zone
        GROUP BY z.zone
        ORDER BY net_import_mw ASC
        """
    )
    if df.empty:
        return ZoneNetFlowsResponse(price_date=None, rows=[])
    price_date = str(df.iloc[0]["price_date"]) if not df.empty else None
    rows = [
        ZoneNetFlowRow(zone=str(r.zone), net_import_mw=_float(r.net_import_mw))
        for r in df.itertuples()
    ]
    return ZoneNetFlowsResponse(price_date=price_date, rows=rows)


@app.get("/api/power/border-flows/{from_zone}/{to_zone}", response_model=BorderFlowHistResponse)
def power_border_flows(from_zone: str, to_zone: str):
    """Trailing daily net cross-border flow history for one border pair (canonical order)."""
    fz = from_zone.upper().replace("_", "-")
    tz = to_zone.upper().replace("_", "-")
    # Canonical order: a < b alphabetically
    a, b = (fz, tz) if fz < tz else (tz, fz)
    df = db.query(
        """
        SELECT price_date::VARCHAR AS price_date, net_flow_mw
        FROM borders_daily
        WHERE from_zone = ? AND to_zone = ?
        ORDER BY price_date
        """,
        [a, b],
    )
    if df.empty:
        raise HTTPException(status_code=404, detail=f"No flow data for border: {a}-{b}")
    # Sign: positive = a->b. Caller requested fz->tz; if canonical order flipped, negate.
    flip = fz != a
    rows = [
        BorderFlowHistPoint(
            price_date=str(r.price_date),
            net_flow_mw=(
                _float(r.net_flow_mw) * -1
                if flip and r.net_flow_mw is not None
                else _float(r.net_flow_mw)
            ),
        )
        for r in df.itertuples()
    ]
    return BorderFlowHistResponse(from_zone=fz, to_zone=tz, rows=rows)


@app.get("/api/power/divergence", response_model=DivergenceResponse)
def power_divergence():
    """Latest DA price spread per border pair + 30-day daily history."""
    latest_df = db.query(
        """
        SELECT from_zone, to_zone, price_date::VARCHAR AS price_date,
               from_price, to_price, diff_eur_mwh
        FROM divergence_latest
        ORDER BY ABS(diff_eur_mwh) DESC NULLS LAST
        """
    )
    hist_df = db.query(
        """
        SELECT from_zone, to_zone, price_date::VARCHAR AS price_date,
               from_price, to_price, diff_eur_mwh
        FROM divergence_30d
        ORDER BY from_zone, to_zone, price_date
        """
    )

    rows = [
        DivergenceLatestRow(
            from_zone=str(r.from_zone),
            to_zone=str(r.to_zone),
            price_date=str(r.price_date),
            from_price=_float(r.from_price),
            to_price=_float(r.to_price),
            diff_eur_mwh=_float(r.diff_eur_mwh),
        )
        for r in latest_df.itertuples()
    ]

    history: list[DivergenceBorderHistory] = []
    if not hist_df.empty:
        for (fz, tz), grp in hist_df.groupby(["from_zone", "to_zone"]):
            pts = [
                DivergenceDailyPoint(
                    price_date=str(r.price_date),
                    from_price=_float(r.from_price),
                    to_price=_float(r.to_price),
                    diff_eur_mwh=_float(r.diff_eur_mwh),
                )
                for r in grp.itertuples()
            ]
            history.append(DivergenceBorderHistory(from_zone=str(fz), to_zone=str(tz), history=pts))

    return DivergenceResponse(
        as_of=_meta_val("refreshed_at_power"),
        rows=rows,
        history=history,
    )


@app.get("/api/power/map", response_model=PowerMapResponse)
def power_map():
    """Latest day-ahead price metrics per bidding zone, for the choropleth."""
    df = db.query(
        "SELECT zone, price_date::VARCHAR AS price_date, base_eur, peak_eur, vs_30d_pct, day_range_eur, neg_hours, pct_rank_2yr FROM power_latest ORDER BY zone",
    )
    if df.empty:
        return PowerMapResponse(
            as_of=datetime.now(UTC).isoformat(),
            price_date="",
            rows=[],
        )
    rows = [
        PowerLatestRow(
            zone=str(r.zone),
            price_date=str(r.price_date),
            base_eur=_float(r.base_eur),
            peak_eur=_float(r.peak_eur),
            vs_30d_pct=_float(r.vs_30d_pct),
            day_range_eur=_float(r.day_range_eur),
            neg_hours=int(r.neg_hours) if r.neg_hours is not None else None,
            pct_rank_2yr=_float(r.pct_rank_2yr),
        )
        for r in df.itertuples()
    ]
    # Use the most recent price_date across all zones as the map date
    price_date = max((r.price_date for r in rows if r.price_date), default="")
    as_of = _meta_val("refreshed_at_power") or datetime.now(UTC).isoformat()
    return PowerMapResponse(as_of=as_of, price_date=price_date, rows=rows)


@app.get("/api/power/hourly-map", response_model=PowerHourlyMapResponse)
def power_hourly_map():
    """Hourly day-ahead prices of all zones over the last 8 days, for the map's time bar.

    ``hours`` are UTC instants with a "Z". Zones on quarter-hour prices are averaged to the hour.
    """
    df = db.query(
        """
        SELECT zone, date_trunc('hour', ts) AS h, AVG(price_eur_mwh) AS price
        FROM power_hourly_recent
        GROUP BY ALL
        ORDER BY h
        """
    )
    as_of = _meta_val("refreshed_at_power")
    if df is None or df.empty:
        return PowerHourlyMapResponse(as_of=as_of, hours=[], zones={})
    wide = df.pivot(index="h", columns="zone", values="price")
    wide = wide.reindex(pd.date_range(wide.index[0], wide.index[-1], freq="h"))
    return PowerHourlyMapResponse(
        as_of=as_of,
        hours=[t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in wide.index],
        zones={
            str(z): [None if pd.isna(v) else round(float(v), 1) for v in wide[z]]
            for z in wide.columns
        },
    )


@app.get("/api/power/zone/{zone_id}", response_model=PowerZoneResponse)
def power_zone(zone_id: str):
    """Price history, hourly shape and stats for one bidding zone."""
    zone_id = zone_id.upper()
    # Normalise: replace underscore with hyphen for lookup (API uses DE-LU, not DE_LU)
    # The DB stores zone names as they appear in config (e.g. "DE-LU", "SE-1")
    latest_df = db.query(
        "SELECT zone, price_date::VARCHAR AS price_date, base_eur, peak_eur, vs_30d_pct, day_range_eur, neg_hours, pct_rank_2yr FROM power_latest WHERE zone = ?",
        [zone_id],
    )
    if latest_df is None or latest_df.empty:
        raise HTTPException(status_code=404, detail=f"Zone not found: {zone_id}")

    r = latest_df.iloc[0]
    latest = PowerLatestRow(
        zone=zone_id,
        price_date=str(r["price_date"]),
        base_eur=_float(r["base_eur"]),
        peak_eur=_float(r["peak_eur"]),
        vs_30d_pct=_float(r["vs_30d_pct"]),
        day_range_eur=_float(r["day_range_eur"]),
        neg_hours=int(r["neg_hours"]) if r["neg_hours"] is not None else None,
        pct_rank_2yr=_float(r["pct_rank_2yr"]),
    )

    hourly_df = db.query(
        """
        SELECT ts::VARCHAR AS ts, price_eur_mwh
        FROM power_hourly_recent
        WHERE zone = ?
        ORDER BY ts
        """,
        [zone_id],
    )
    hourly = [
        PowerHourlyPoint(ts=str(row.ts), price_eur_mwh=_float(row.price_eur_mwh))
        for row in (hourly_df.itertuples() if not hourly_df.empty else [])
    ]

    daily_df = db.query(
        """
        SELECT price_date::VARCHAR AS price_date, base_eur, peak_eur, offpeak_eur, day_range_eur, neg_hours, min_eur, max_eur
        FROM power_daily
        WHERE zone = ?
          AND price_date >= current_date - INTERVAL '2 years'
        ORDER BY price_date
        """,
        [zone_id],
    )
    daily = [
        PowerDailyPoint(
            price_date=str(row.price_date),
            base_eur=_float(row.base_eur),
            peak_eur=_float(row.peak_eur),
            offpeak_eur=_float(row.offpeak_eur),
            day_range_eur=_float(row.day_range_eur),
            neg_hours=int(row.neg_hours) if row.neg_hours is not None else None,
            min_eur=_float(row.min_eur),
            max_eur=_float(row.max_eur),
        )
        for row in (daily_df.itertuples() if not daily_df.empty else [])
    ]

    gen_df = db.query(
        """
        SELECT zone, gen_date::VARCHAR AS gen_date,
               biomass, coal, gas, geothermal, hydro, nuclear, oil, other, solar, wind,
               renewable_pct, total_mw
        FROM generation_latest WHERE zone = ?
        """,
        [zone_id],
    )
    gen_mix: GenerationMixRow | None = None
    if not gen_df.empty:
        gr = gen_df.iloc[0]
        gen_mix = GenerationMixRow(
            zone=zone_id,
            gen_date=str(gr["gen_date"]),
            biomass=_float(gr["biomass"]),
            coal=_float(gr["coal"]),
            gas=_float(gr["gas"]),
            geothermal=_float(gr["geothermal"]),
            hydro=_float(gr["hydro"]),
            nuclear=_float(gr["nuclear"]),
            oil=_float(gr["oil"]),
            other=_float(gr["other"]),
            solar=_float(gr["solar"]),
            wind=_float(gr["wind"]),
            renewable_pct=_float(gr["renewable_pct"]),
            total_mw=_float(gr["total_mw"]),
        )

    gen_hourly_df = db.query(
        """
        SELECT ts::VARCHAR AS ts,
               biomass, coal, gas, geothermal, hydro, nuclear, oil, other, solar, wind
        FROM generation_hourly_recent
        WHERE zone = ?
        ORDER BY ts
        """,
        [zone_id],
    )
    gen_hourly = [
        GenHourlyPoint(
            ts=str(r.ts),
            biomass=_float(r.biomass),
            coal=_float(r.coal),
            gas=_float(r.gas),
            geothermal=_float(r.geothermal),
            hydro=_float(r.hydro),
            nuclear=_float(r.nuclear),
            oil=_float(r.oil),
            other=_float(r.other),
            solar=_float(r.solar),
            wind=_float(r.wind),
        )
        for r in (gen_hourly_df.itertuples() if not gen_hourly_df.empty else [])
    ]

    # Net import/export from borders_daily (available for 7 core zones)
    net_import_mw: float | None = None
    net_import_date: str | None = None
    net_df = db.query(
        """
        WITH latest_date AS (SELECT MAX(price_date) AS d FROM borders_daily)
        SELECT
            SUM(CASE WHEN to_zone = ? THEN net_flow_mw ELSE 0 END) -
            SUM(CASE WHEN from_zone = ? THEN net_flow_mw ELSE 0 END) AS net_import_mw,
            MAX(price_date)::VARCHAR AS price_date
        FROM borders_daily
        WHERE price_date = (SELECT d FROM latest_date)
          AND (from_zone = ? OR to_zone = ?)
        """,
        [zone_id, zone_id, zone_id, zone_id],
    )
    if not net_df.empty and net_df.iloc[0]["net_import_mw"] is not None:
        net_import_mw = _float(net_df.iloc[0]["net_import_mw"])
        net_import_date = str(net_df.iloc[0]["price_date"])

    return PowerZoneResponse(
        zone=zone_id,
        latest=latest,
        hourly_recent=hourly,
        daily_history=daily,
        generation_mix=gen_mix,
        generation_hourly=gen_hourly,
        net_import_mw=net_import_mw,
        net_import_date=net_import_date,
    )


@app.get("/api/power/zone/{zone_id}/seasonality", response_model=PowerSeasonalityResponse)
def power_zone_seasonality(zone_id: str):
    """Day-of-week and month-of-year avg price for a zone (2-year history)."""
    zone_id = zone_id.upper()
    DOW_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    MONTH_LABELS = [
        "",
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ]

    dow_df = db.query(
        """
        SELECT DAYOFWEEK(price_date) AS dow, AVG(base_eur) AS avg_eur
        FROM power_daily WHERE zone = ? AND base_eur IS NOT NULL
        GROUP BY dow ORDER BY dow
        """,
        [zone_id],
    )
    month_df = db.query(
        """
        SELECT MONTH(price_date) AS month, AVG(base_eur) AS avg_eur, AVG(neg_hours) AS avg_neg_hrs
        FROM power_daily WHERE zone = ? AND base_eur IS NOT NULL
        GROUP BY month ORDER BY month
        """,
        [zone_id],
    )

    dow_rows = [
        DowPoint(dow=int(r.dow), label=DOW_LABELS[int(r.dow)], avg_eur=_float(r.avg_eur))
        for r in dow_df.itertuples()
    ]
    month_rows = [
        MonthPoint(
            month=int(r.month),
            label=MONTH_LABELS[int(r.month)],
            avg_eur=_float(r.avg_eur),
            avg_neg_hrs=_float(r.avg_neg_hrs),
        )
        for r in month_df.itertuples()
    ]
    return PowerSeasonalityResponse(zone=zone_id, dow=dow_rows, monthly=month_rows)


@app.get("/api/power/zone/{zone_id}/profile", response_model=PowerZoneProfileResponse)
def power_zone_profile(zone_id: str):
    """24-hour average price profile for a zone (90-day window, CET local time)."""
    zone_id = zone_id.upper()
    df = db.query(
        "SELECT hour, avg_eur, p25_eur, p75_eur, neg_pct FROM power_hourly_profiles WHERE zone = ? ORDER BY hour",
        [zone_id],
    )
    rows = [
        HourlyProfilePoint(
            hour=int(r.hour),
            avg_eur=_float(r.avg_eur),
            p25_eur=_float(r.p25_eur),
            p75_eur=_float(r.p75_eur),
            neg_pct=_float(r.neg_pct),
        )
        for r in df.itertuples()
    ]
    return PowerZoneProfileResponse(zone=zone_id, days=90, rows=rows)


@app.get("/api/power/correlations", response_model=PowerCorrelationResponse)
def power_correlations():
    """30-day pairwise Pearson correlation of daily base prices across all zones."""
    df = db.query(
        "SELECT zone_a, zone_b, correlation FROM power_correlation_30d ORDER BY zone_a, zone_b"
    )
    rows = [
        ZoneCorrelationRow(
            zone_a=str(r.zone_a),
            zone_b=str(r.zone_b),
            correlation=_float(r.correlation),
        )
        for r in df.itertuples()
    ]
    return PowerCorrelationResponse(window_days=30, rows=rows)


# 8 most-liquid zones for the monthly heatmap (representative coverage)
_MONTHLY_ZONES = ["DE-LU", "FR", "NL", "BE", "AT", "CH", "IT-NORD", "ES"]


@app.get("/api/power/monthly", response_model=PowerMonthlyResponse)
def power_monthly():
    """Monthly average DA base price + negative-day % for 8 key zones, last 24 months."""
    zone_list = ",".join(f"'{z}'" for z in _MONTHLY_ZONES)
    df = db.query(f"""
        SELECT zone,
               YEAR(price_date)  AS yr,
               MONTH(price_date) AS mo,
               ROUND(AVG(base_eur), 1) AS avg_eur,
               ROUND(
                 100.0 * SUM(CASE WHEN base_eur < 0 THEN 1 ELSE 0 END) / COUNT(*),
                 1
               ) AS neg_day_pct
        FROM power_daily
        WHERE zone IN ({zone_list})
          AND base_eur IS NOT NULL
          AND price_date >= (SELECT MAX(price_date) - INTERVAL 24 MONTHS FROM power_daily)
        GROUP BY zone, YEAR(price_date), MONTH(price_date)
        ORDER BY zone, yr, mo
    """)
    if df is None or df.empty:
        return PowerMonthlyResponse(zones=[], months=[], cells=[])

    zone_set: list[str] = sorted(
        df["zone"].unique().tolist(),
        key=lambda z: _MONTHLY_ZONES.index(z) if z in _MONTHLY_ZONES else 99,
    )
    month_set: list[str] = sorted({f"{int(r.yr):04d}-{int(r.mo):02d}" for r in df.itertuples()})

    cells = [
        PowerMonthlyCell(
            zone=str(r.zone),
            yr=int(r.yr),
            mo=int(r.mo),
            avg_eur=round(_float(r.avg_eur) or 0.0, 1) if r.avg_eur is not None else None,
            neg_day_pct=round(_float(r.neg_day_pct) or 0.0, 1)
            if r.neg_day_pct is not None
            else None,
        )
        for r in df.itertuples()
    ]
    return PowerMonthlyResponse(zones=zone_set, months=month_set, cells=cells)


@app.get("/api/flows", response_model=FlowsResponse)
def flows(date: date | None = None):
    """Latest day's net cross-border flows, or a specific date (YYYY-MM-DD)."""
    if date:
        df = db.query(
            """
            SELECT price_date::VARCHAR AS price_date, from_zone, to_zone, net_flow_mw
            FROM borders_daily
            WHERE price_date = ?
            ORDER BY from_zone, to_zone
            """,
            [date],
        )
    else:
        df = db.query(
            """
            SELECT price_date::VARCHAR AS price_date, from_zone, to_zone, net_flow_mw
            FROM borders_daily
            WHERE price_date = (SELECT MAX(price_date) FROM borders_daily)
            ORDER BY from_zone, to_zone
            """
        )
    if df.empty:
        return FlowsResponse(price_date=date.isoformat() if date else None, rows=[])
    price_date = str(df["price_date"].iloc[0])
    rows = [
        BorderFlowRow(
            from_zone=str(r.from_zone),
            to_zone=str(r.to_zone),
            net_flow_mw=_float(r.net_flow_mw),
        )
        for r in df.itertuples()
    ]
    return FlowsResponse(price_date=price_date, rows=rows)


@app.get("/api/spreads/zones", response_model=MultiZoneSpreadsResponse)
def multi_zone_spreads():
    """CSS/CDS/FSS for multiple EU bidding zones (DE-LU, FR, NL, IT-NORD, BE, AT)."""
    df = db.query(
        """
        SELECT price_date::VARCHAR AS price_date, zone,
               power_eur_mwh, css, cds, fss, regime_threshold
        FROM multi_zone_spreads
        WHERE price_date >= current_date - INTERVAL '2 years'
        ORDER BY zone, price_date
        """
    )
    as_of = _meta_val("refreshed_at_spreads")
    if df.empty:
        return MultiZoneSpreadsResponse(as_of=as_of, zones=[], rows=[])
    zones = sorted(df["zone"].unique().tolist())
    rows = [
        MultiZoneSpreadRow(
            price_date=str(r.price_date),
            zone=str(r.zone),
            power_eur_mwh=_float(r.power_eur_mwh),
            css=_float(r.css),
            cds=_float(r.cds),
            fss=_float(r.fss),
            regime_threshold=str(r.regime_threshold) if r.regime_threshold else None,
        )
        for r in df.itertuples()
    ]
    return MultiZoneSpreadsResponse(as_of=as_of, zones=zones, rows=rows)


@app.get("/api/spreads", response_model=SpreadsResponse)
def spreads():
    """Spark, dark and fuel-switch spread history."""
    df = db.query(
        """
        SELECT price_date::VARCHAR AS price_date,
               power_de, ttf, eua, coal_eur_mwh, css, cds, fss, regime_threshold,
               disruption_bcm
        FROM spreads_daily
        ORDER BY price_date
        """
    )
    as_of = _meta_val("refreshed_at_spreads")
    if df.empty:
        return SpreadsResponse(as_of=as_of, rows=[])
    rows = [
        SpreadsDailyPoint(
            price_date=str(r.price_date),
            power_de=_float(r.power_de),
            ttf=_float(r.ttf),
            eua=_float(r.eua),
            coal_eur_mwh=_float(r.coal_eur_mwh),
            css=_float(r.css),
            cds=_float(r.cds),
            fss=_float(r.fss),
            regime_threshold=str(r.regime_threshold) if r.regime_threshold else None,
            disruption_bcm=_float(getattr(r, "disruption_bcm", None)),
        )
        for r in df.itertuples()
    ]
    return SpreadsResponse(as_of=as_of, rows=rows)


@app.get("/api/prices", response_model=PricesResponse)
def prices():
    """Commodity price history: TTF, EUA, coal API2 and Henry Hub."""
    df = db.query(
        """
        SELECT price_date::VARCHAR AS price_date,
               ttf_eur_mwh, eua_eur_t, coal_usd_t, hh_usd_mmbtu, nbp_eur_mwh, hh_eur_mwh
        FROM prices_daily
        ORDER BY price_date
        """
    )
    as_of = _meta_val("refreshed_at_spreads")
    if df.empty:
        return PricesResponse(as_of=as_of, rows=[])
    rows = [
        PricesDailyPoint(
            price_date=str(r.price_date),
            ttf_eur_mwh=_float(r.ttf_eur_mwh),
            eua_eur_t=_float(r.eua_eur_t),
            coal_usd_t=_float(r.coal_usd_t),
            hh_usd_mmbtu=_float(r.hh_usd_mmbtu),
            nbp_eur_mwh=_float(r.nbp_eur_mwh),
            hh_eur_mwh=_float(getattr(r, "hh_eur_mwh", None)),
        )
        for r in df.itertuples()
    ]
    return PricesResponse(as_of=as_of, rows=rows)


@app.get("/api/prices/curve", response_model=TtfCurveResponse)
def prices_curve():
    """TTF forward curve snapshot: latest available settlement for each listed contract."""
    df = db.query(
        """
        SELECT contract, settlement, tenor_type
        FROM ttf_curve_latest
        WHERE tenor_type IN ('Q1','Q2','Q3','Q4','WIN','SUM','CAL')
        ORDER BY sort_key
        """
    )
    as_of = _meta_val("refreshed_at_spreads")
    price_date = db.scalar("SELECT MAX(latest) FROM data_freshness WHERE source = 'ttf_curve'")
    if df.empty:
        return TtfCurveResponse(as_of=as_of, rows=[])
    rows = [
        TtfCurvePoint(
            contract=str(r.contract),
            settlement=float(r.settlement),
            tenor_type=str(r.tenor_type),
        )
        for r in df.itertuples()
    ]
    return TtfCurveResponse(
        as_of=as_of, price_date=str(price_date)[:10] if price_date else None, rows=rows
    )


# ---- /api/track-record: the forecast desk's live record (built by analytics/track_record.py) ----

TR_FAN_LEVELS = {"p10": 0.1, "p25": 0.25, "p50": 0.5, "p75": 0.75, "p90": 0.9}


def _tr_str(v) -> str | None:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    return str(pd.Timestamp(v).date()) if hasattr(v, "year") else str(v)


def _tr_int(v) -> int | None:
    return None if v is None or pd.isna(v) else int(v)


def _tr_floats(r, names: tuple[str, ...]) -> dict:
    return {n: _float(getattr(r, n)) for n in names}


_TR_METRICS = ("pinball", "crps", "mae", "bias", "cov50", "cov80", "cov90", "cov98")


def _tr_backtest(df: pd.DataFrame) -> list[TrackRecordBacktest]:
    return [
        TrackRecordBacktest(
            scope=str(r.scope),
            model=str(r.model),
            run_id=str(r.run_id),
            code_hash=str(r.code_hash),
            first_day=_tr_str(r.first_day),
            last_day=_tr_str(r.last_day),
            n_days=int(r.n_days),
            n_hours=int(r.n_hours),
            paired_n=_tr_int(r.paired_n),
            **_tr_floats(
                r, (*_TR_METRICS, "scarcity", "below_zero", "crps_diff", "dm_stat", "dm_p")
            ),
        )
        for r in df.itertuples(index=False)
    ]


@app.get("/api/track-record/summary", response_model=TrackRecordSummary)
def track_record_summary():
    """Live metrics per model, the stored backtest reference and the paired CRPS series.

    Empty-but-valid before the first forecast is scored (``live`` rows with ``n_scored = 0``
    or no rows at all); the backtest is reconstructed history and always labelled apart.
    """
    live_df = db.query("SELECT * FROM track_record_live")
    bt = db.query("SELECT * FROM track_record_backtest ORDER BY scope, model")
    daily = db.query("SELECT model, delivery_day, crps_diff FROM track_record_daily")
    evidence = db.query("SELECT * FROM track_record_evidence")
    counts = db.query(
        "SELECT status, count(*) AS n, min(issued_at) AS first_issue "
        "FROM track_record_ledger GROUP BY status"
    )
    days = db.query(
        "SELECT count(DISTINCT delivery_day) AS n FROM track_record_ledger WHERE status = 'scored'"
    )
    n_by = {} if counts.empty else {str(r.status): int(r.n) for r in counts.itertuples()}
    live = [
        TrackRecordLive(
            model=str(r.model),
            n_scored=int(r.n_scored),
            n_pending=int(r.n_pending),
            n_other=int(r.n_other),
            first_issue=_tr_str(r.first_issue),
            last_issue=_tr_str(r.last_issue),
            first_day=_tr_str(r.first_day),
            last_day=_tr_str(r.last_day),
            paired_status=str(r.paired_status),
            paired_n=_tr_int(r.paired_n),
            **_tr_floats(r, (*_TR_METRICS, "crps_diff", "dm_stat", "dm_p")),
        )
        for r in live_df.itertuples(index=False)
    ]
    first_issue = None if counts.empty else _tr_str(counts["first_issue"].min())
    allbt = _tr_backtest(bt) if not bt.empty else []
    assumptions = {}
    if not bt.empty:
        assumptions = {k: str(v) for k, v in json.loads(bt["assumptions"].iloc[0]).items()}
    return TrackRecordSummary(
        built_at=_meta_val("refreshed_at_track_record"),
        build_error=_meta_val("track_record_build_error") or None,
        project=TR_PROJECT,
        target=TR_TARGET,
        subject=TR_SUBJECT,
        baseline=TR_BASELINE,
        min_paired_days=TR_MIN_PAIRED_DAYS,
        scarcity_multiple=TR_SCARCITY_MULTIPLE,
        models=list(TR_MODELS),
        n_logged=sum(n_by.values()),
        n_scored=n_by.get("scored", 0),
        n_days_scored=0 if days.empty else int(days["n"].iloc[0]),
        n_pending=n_by.get("pending", 0),
        first_issue=first_issue,
        live=live,
        evidence=[
            TrackRecordEvidence(
                model=str(r.model),
                reference=str(r.reference),
                n_days=int(r.n_days),
                first_day=_tr_str(r.first_day),
                last_day=_tr_str(r.last_day),
                crps_diff=float(r.crps_diff),
                evalue=float(r.evalue),
                evalue_max=float(r.evalue_max),
            )
            for r in evidence.itertuples(index=False)
        ],
        backtest=[b for b in allbt if b.scope == "all"],
        backtest_years=[b for b in allbt if b.scope != "all"],
        backtest_run_id=allbt[0].run_id if allbt else None,
        backtest_code_hash=allbt[0].code_hash if allbt else None,
        backtest_assumptions=assumptions,
        paired_crps=[
            TrackRecordPairedPoint(
                model=str(r.model),
                day=str(pd.Timestamp(r.delivery_day).date()),
                crps_diff=float(r.crps_diff),
            )
            for r in (
                daily.sort_values(["model", "delivery_day"]) if not daily.empty else daily
            ).itertuples(index=False)
        ],
    )


@app.get("/api/track-record/days", response_model=TrackRecordDays)
def track_record_days(
    model: str | None = Query(None, description="one desk model; omit for all"),
    limit: int = Query(60, ge=1, le=1000),
):
    """Ledger rows, newest delivery day first: status and derived scores (no quantiles)."""
    if model is not None and model not in TR_MODELS:
        raise HTTPException(
            status_code=404, detail=f"unknown model {model!r}; known: {', '.join(TR_MODELS)}"
        )
    where, params = ("WHERE model = ?", [model]) if model else ("", [])
    total = db.scalar(f"SELECT count(*) FROM track_record_ledger {where}", params) or 0
    df = db.query(
        "SELECT ledger_id, model, model_version, issued_at, delivery_day, status, n_hours, "
        "scored_at, pinball, crps, mae, bias FROM track_record_ledger "
        f"{where} ORDER BY delivery_day DESC, issued_at DESC, model LIMIT ?",
        [*params, limit],
    )
    days = [
        TrackRecordDay(
            ledger_id=int(r.ledger_id),
            model=str(r.model),
            model_version=str(r.model_version),
            issued_at=str(r.issued_at),
            delivery_day=_tr_str(r.delivery_day) or "",
            status=str(r.status),
            n_hours=_tr_int(r.n_hours),
            scored_at=_tr_str(r.scored_at),
            **_tr_floats(r, ("pinball", "crps", "mae", "bias")),
        )
        for r in df.itertuples(index=False)
    ]
    return TrackRecordDays(model=model, limit=limit, total=int(total), days=days)


@app.get("/api/track-record/latest", response_model=TrackRecordLatest)
def track_record_latest():
    """The most recent issued forecast of each model: hourly p10-p90 fan plus the actual."""
    df = db.query(
        "SELECT model, model_version, issued_at, delivery_day, status, prediction, outcome "
        "FROM track_record_ledger QUALIFY row_number() OVER "
        "(PARTITION BY model ORDER BY issued_at DESC, ledger_id DESC) = 1"
    )
    out = []
    order = {m: i for i, m in enumerate(TR_MODELS)}
    for r in sorted(df.itertuples(index=False), key=lambda r: order.get(r.model, 99)):
        pred = json.loads(r.prediction)
        taus = [float(t) for t in pred["taus"]]
        cols = {
            k: taus.index(min(taus, key=lambda t: abs(t - v))) for k, v in TR_FAN_LEVELS.items()
        }
        outcome = json.loads(r.outcome) if isinstance(r.outcome, str) else None
        actual = outcome["actual"] if outcome and outcome.get("status") == "observed" else None
        hours = [
            TrackRecordFanHour(
                ts_utc=ts,
                actual=None if actual is None else float(actual[i]),
                **{k: float(pred["values"][i][c]) for k, c in cols.items()},
            )
            for i, ts in enumerate(pred["ts_utc"])
        ]
        out.append(
            TrackRecordLatestModel(
                model=str(r.model),
                model_version=str(r.model_version),
                issued_at=str(r.issued_at),
                delivery_day=_tr_str(r.delivery_day) or "",
                status=str(r.status),
                load_source=pred.get("load_source"),
                hours=hours,
            )
        )
    return TrackRecordLatest(built_at=_meta_val("refreshed_at_track_record"), models=out)


GR_HISTORY_WEEKS = 104


def _gas_weeks(df: pd.DataFrame) -> list[GasRecordWeek]:
    return [
        GasRecordWeek(
            **{k: str(getattr(r, k)) for k in ("source", "model", "region", "status")},
            week_ending=str(pd.Timestamp(r.week_ending).date()),
            issued_at=str(r.issued_at),
            release_at=str(r.release_at),
            point=float(r.point),
            p10=float(r.p10),
            p90=float(r.p90),
            actual=_float(r.actual),
        )
        for r in df.itertuples(index=False)
    ]


BATTERY_RECENT_DAYS = 30


def _missed_days(days: pd.Series) -> int:
    """Delivery days without a row, from the first logged one to the day of the snapshot, so a job that stopped shows."""
    first, last = pd.Timestamp(days.min()), pd.Timestamp(days.max())
    built = _meta_val("refreshed_at_track_record")
    if built:
        last = max(last, pd.Timestamp(built).tz_convert(tb.TZ).tz_localize(None).normalize())
    return (last - first).days + 1 - days.nunique()


def _battery_curve(days: pd.DataFrame) -> list[BatteryRecordPoint]:
    """Daily profit of the headline and its opponent, live and backtest apart, settled days only."""
    if days.empty:
        return []
    s = days[days["status"] == "settled"]
    wide = s.pivot(index=["source", "day"], columns="strategy", values="eur")
    if not {tb.HEADLINE, tb.OPPONENT} <= set(wide.columns):
        return []
    wide = wide[[tb.HEADLINE, tb.OPPONENT]].dropna().sort_index()
    return [
        BatteryRecordPoint(
            source=source, day=str(pd.Timestamp(day).date()), eur=round(a, 2), opponent=round(b, 2)
        )
        for (source, day), a, b in zip(
            wide.index, wide[tb.HEADLINE], wide[tb.OPPONENT], strict=True
        )
    ]


@app.get("/api/track-record/battery", response_model=BatteryRecordResponse)
def track_record_battery():
    """The desk's paper battery: the latest bids, recent days, scores and daily profit.

    Empty-but-valid before the first bid; ``build_error`` says when the build failed instead.
    """
    days = db.query("SELECT * FROM track_record_battery_days ORDER BY day DESC")
    scores = db.query("SELECT * FROM track_record_battery_scores")
    live = days[days["source"] == "live"] if not days.empty else days
    main = live[live["strategy"] == tb.HEADLINE] if not live.empty else live
    first = last = None
    missed = 0
    if not main.empty:
        first, last = pd.Timestamp(main["day"].min()), pd.Timestamp(main["day"].max())
        missed = _missed_days(main["day"])
    pairs = db.query(
        "SELECT * FROM track_record_battery_pairs WHERE day = "
        "(SELECT max(day) FROM track_record_battery_pairs) ORDER BY buy_hour, sell_hour"
    )
    rank = {s: i for i, s in enumerate(tb.STRATEGIES)}
    if not scores.empty:
        scores = scores.sort_values("strategy", key=lambda c: c.map(rank), kind="stable")
    recent = live
    if not live.empty:
        keep = sorted(live["day"].unique(), reverse=True)[:BATTERY_RECENT_DAYS]
        recent = live[live["day"].isin(keep)]
    run_id = db.scalar(
        "SELECT max(run_id) FROM track_record_battery_days WHERE source = 'backtest'"
    )
    return BatteryRecordResponse(
        built_at=_meta_val("refreshed_at_track_record"),
        build_error=_meta_val("track_record_battery_build_error") or None,
        strategies=list(tb.STRATEGIES),
        headline=tb.HEADLINE,
        opponent=tb.OPPONENT,
        verdict_days=tb.VERDICT_DAYS,
        min_paired_days=tb.MIN_PAIRED_DAYS,
        first_day=None if first is None else str(first.date()),
        n_settled=0 if main.empty else int((main["status"] == "settled").sum()),
        n_pending=0 if main.empty else int((main["status"] == "pending").sum()),
        n_missed=int(missed),
        latest_day=None if last is None else str(last.date()),
        latest_pairs=[
            BatteryRecordPair(
                strategy=str(r.strategy),
                buy_hour=str(r.buy_hour),
                sell_hour=str(r.sell_hour),
                buy_eur=_float(r.buy_eur),
                sell_eur=_float(r.sell_eur),
                margin_eur=_float(r.margin_eur),
                filled=None if pd.isna(r.filled) else bool(r.filled),
            )
            for r in pairs.itertuples(index=False)
            if last is not None and pd.Timestamp(r.day) == last
        ],
        recent=[
            BatteryRecordDay(
                strategy=str(r.strategy),
                day=str(pd.Timestamp(r.day).date()),
                issued_at=str(r.issued_at),
                status=str(r.status),
                eur=_float(r.eur),
                perfect_eur=_float(r.perfect_eur),
                n_bid=int(r.n_bid),
                n_filled=_tr_int(r.n_filled),
            )
            for r in recent.itertuples(index=False)
        ],
        scores=[
            BatteryRecordScore(
                source=str(r.source),
                strategy=str(r.strategy),
                first_day=str(pd.Timestamp(r.first_day).date()),
                last_day=str(pd.Timestamp(r.last_day).date()),
                n_days=int(r.n_days),
                eur_day=float(r.eur_day),
                **{
                    k: _float(getattr(r, k))
                    for k in ("perfect_share", "gap_day", "gap_lo", "gap_hi")
                },
            )
            for r in scores.itertuples(index=False)
        ],
        curve=_battery_curve(days),
        backtest_run_id=run_id,
    )


@app.get("/api/track-record/yardstick", response_model=YardstickResponse)
def track_record_yardstick():
    """The desk's live price forecasts against the EnergyBench models, on the days both forecast.

    Empty-but-valid before the first shared day; ``build_error`` says when the build failed instead.
    """
    df = db.query("SELECT * FROM track_record_yardstick ORDER BY mae / desk_mae, model")
    present = set() if df.empty else set(df["desk_model"])
    return YardstickResponse(
        built_at=_meta_val("refreshed_at_track_record"),
        build_error=_meta_val("track_record_yardstick_build_error") or None,
        min_paired_days=TR_MIN_PAIRED_DAYS,
        desk_models=[m for m in yst.DESK_MODELS if m in present],
        rows=[
            YardstickRow(
                desk_model=str(r.desk_model),
                model=str(r.model),
                n_days=int(r.n_days),
                first_day=_tr_str(r.first_day),
                last_day=_tr_str(r.last_day),
                desk_mae=float(r.desk_mae),
                mae=float(r.mae),
                days_closer=int(r.days_closer),
                p_holm=_float(r.p_holm),
            )
            for r in df.itertuples(index=False)
        ],
    )


@app.get("/api/track-record/battery-reserve", response_model=ReserveRecordResponse)
def track_record_battery_reserve():
    """The paper battery on the reserve auctions, beside the day-ahead one on the same days.

    Empty-but-valid before the first plan; ``build_error`` says when the build failed instead.
    """
    days = db.query("SELECT * FROM track_record_reserve_days ORDER BY day DESC, strategy")
    scores = db.query("SELECT * FROM track_record_reserve_scores")
    energy = db.query(
        "SELECT *, wear + fees + charges AS costs FROM track_record_reserve_energy ORDER BY day"
    )
    live = days[days["source"] == "live"] if not days.empty else days
    plans = live[live["strategy"] != trs.OPPONENT] if not live.empty else live
    curve, n_compared = [], 0
    if not days.empty:
        done = days[days["status"] == "settled"]
        wide = done.pivot(index=["source", "day"], columns="strategy", values="eur")
        wide = wide.reindex(columns=list(trs.STRATEGIES)).sort_index()
        both = wide[list(trs.BASE)].dropna()
        n_compared = int((both.index.get_level_values("source") == "live").sum())
        wide = wide.dropna()
        curve = [
            ReserveRecordPoint(
                source=source,
                day=str(pd.Timestamp(day).date()),
                **{s: round(float(v), 2) for s, v in row.items()},
            )
            for (source, day), row in wide.iterrows()
        ]
    keep = sorted(plans["day"].unique(), reverse=True)[:BATTERY_RECENT_DAYS] if len(plans) else []
    rank = {s: i for i, s in enumerate(trs.STRATEGIES)}
    if not scores.empty:
        scores = scores.sort_values("strategy", key=lambda c: c.map(rank), kind="stable")
    money = ("eur", *trs.PARTS)
    return ReserveRecordResponse(
        built_at=_meta_val("refreshed_at_track_record"),
        build_error=_meta_val("track_record_reserve_build_error") or None,
        strategies=list(trs.STRATEGIES),
        opponent=trs.OPPONENT,
        verdict_days=trs.VERDICT_DAYS,
        min_paired_days=trs.MIN_PAIRED_DAYS,
        first_day=str(pd.Timestamp(plans["day"].min()).date()) if len(plans) else None,
        n_compared=n_compared,
        n_missed=_missed_days(plans["day"]) if len(plans) else 0,
        latest_day=str(pd.Timestamp(plans["day"].max()).date()) if len(plans) else None,
        energy=[
            ReserveEnergyDay(
                source=str(r.source),
                day=str(pd.Timestamp(r.day).date()),
                status=str(r.status),
                **{
                    k: _float(getattr(r, k))
                    for k in ("margin", "eur", "income", "refill", "costs", "sold")
                },
            )
            for r in energy.itertuples(index=False)
        ],
        energy_verdict_days=trs.ENERGY_VERDICT_DAYS,
        recent=[
            ReserveRecordDay(
                strategy=str(r.strategy),
                day=str(pd.Timestamp(r.day).date()),
                issued_at=str(r.issued_at),
                status=str(r.status),
                **{k: _float(getattr(r, k)) for k in money},
                n_fcr=_tr_int(r.n_fcr),
                n_afrr=_tr_int(r.n_afrr),
                sold=str(r.sold).split(",") if pd.notna(r.sold) else [],
                pairs_logged=None if pd.isna(r.pairs_logged) else bool(r.pairs_logged),
            )
            for r in (live[live["day"].isin(keep)] if keep else live.iloc[:0]).itertuples(
                index=False
            )
        ],
        scores=[
            ReserveRecordScore(
                source=str(r.source),
                strategy=str(r.strategy),
                first_day=str(pd.Timestamp(r.first_day).date()),
                last_day=str(pd.Timestamp(r.last_day).date()),
                n_days=int(r.n_days),
                **{
                    k: float(getattr(r, k)) for k in ("eur_day", "fcr_day", "afrr_day", "pairs_day")
                },
                **{k: _float(getattr(r, k)) for k in ("gap_day", "gap_lo", "gap_hi")},
            )
            for r in scores.itertuples(index=False)
        ],
        curve=curve,
        backtest_run_id=db.scalar(
            "SELECT max(run_id) FROM track_record_reserve_days WHERE source = 'backtest'"
        ),
    )


@app.get("/api/track-record/gas-storage", response_model=GasRecordResponse)
def track_record_gas_storage():
    """US weekly gas storage forecast: newest forecast, recent weeks, live and backtest scores."""
    live = db.query(
        "SELECT * FROM track_record_gas_weeks WHERE source = 'live' ORDER BY week_ending DESC"
    )
    history = db.query(
        "SELECT * FROM track_record_gas_weeks WHERE model = ? QUALIFY row_number() OVER "
        "(PARTITION BY region, week_ending ORDER BY source DESC) = 1 "  # 'live' sorts last
        "AND dense_rank() OVER (ORDER BY week_ending DESC) <= ? ORDER BY region, week_ending",
        [GR_HEADLINE, GR_HISTORY_WEEKS],
    )
    scores = db.query("SELECT * FROM track_record_gas_scores ORDER BY source, scope")
    run_id = db.scalar("SELECT max(run_id) FROM track_record_gas_weeks WHERE source = 'backtest'")
    main_live = live[live["model"] == GR_HEADLINE] if not live.empty else live
    latest = live[live["week_ending"] == live["week_ending"].iloc[0]] if not live.empty else live
    rank = {m: i for i, m in enumerate(GR_MODELS)}
    if not scores.empty:
        scores = scores.sort_values("model", key=lambda s: s.map(rank), kind="stable")
    return GasRecordResponse(
        built_at=_meta_val("refreshed_at_track_record"),
        build_error=_meta_val("track_record_gas_build_error") or None,
        unit=GR_UNIT,
        headline=GR_HEADLINE,
        baseline=GR_BASELINE,
        min_paired_weeks=GR_MIN_PAIRED_WEEKS,
        models=list(GR_MODELS),
        regions=list(GR_REGIONS),
        n_issued=0 if live.empty else int(main_live["week_ending"].nunique()),
        n_scored=0
        if live.empty
        else int(main_live.loc[main_live["status"] == "scored", "week_ending"].nunique()),
        first_issue=None if live.empty else str(live["issued_at"].min()),
        latest=_gas_weeks(latest),
        history=_gas_weeks(history),
        scores=[
            GasRecordScore(
                **{k: str(getattr(r, k)) for k in ("source", "scope", "region", "model")},
                first_week=str(pd.Timestamp(r.first_week).date()),
                last_week=str(pd.Timestamp(r.last_week).date()),
                n_weeks=int(r.n_weeks),
                paired_n=_tr_int(r.paired_n),
                **{k: float(getattr(r, k)) for k in ("crps", "mae", "bias", "cov80", "cov98")},
                crps_diff=_float(r.crps_diff),
                dm_p=_float(r.dm_p),
            )
            for r in scores.itertuples(index=False)
        ],
        backtest_run_id=run_id,
    )


HUB_CALLS_RECENT = 60


@app.get("/api/track-record/hub-calls", response_model=HubCallsResponse)
def track_record_hub_calls():
    """The hub's own calls (the /spreads fair-value reading) as logged on the forecast ledger.

    Empty-but-valid before the first call; ``build_error`` says when the build failed instead.
    """
    summary = db.query("SELECT * FROM hub_calls_summary ORDER BY zone = 'ALL' DESC, zone, strength")
    backtest = db.query("SELECT * FROM hub_calls_backtest ORDER BY zone, min_lag")
    recent = db.query(
        "SELECT * FROM hub_calls_ledger ORDER BY target_date DESC, zone LIMIT ?", [HUB_CALLS_RECENT]
    )
    first_issue = db.scalar("SELECT min(issued_at) FROM hub_calls_ledger")
    return HubCallsResponse(
        built_at=_meta_val("refreshed_at_hub_calls"),
        build_error=_meta_val("hub_calls_build_error") or None,
        min_scored=HC_MIN_SCORED,
        first_issue=None if first_issue is None else str(first_issue),
        summary=[
            HubCallSummaryRow(
                zone=str(r.zone),
                strength=str(r.strength),
                n_calls=int(r.n_calls),
                n_scored=int(r.n_scored),
                n_pending=int(r.n_pending),
                n_expired=int(r.n_expired),
                **{
                    k: _float(getattr(r, k))
                    for k in (
                        "hit_rate",
                        "hit_lo",
                        "hit_hi",
                        "expected_hit",
                        "naive_hit",
                        "mean_edge",
                        "median_edge",
                        "mean_lag",
                    )
                },
            )
            for r in summary.itertuples(index=False)
        ],
        backtest=[
            HubCallBacktestRow(
                zone=str(r.zone),
                min_lag=int(r.min_lag),
                mean_lag=float(r.mean_lag),
                n_calls=int(r.n_calls),
                hit_rate=float(r.hit_rate),
                expected_hit=float(r.expected_hit),
                naive_hit=float(r.naive_hit),
                mean_edge=float(r.mean_edge),
                median_edge=float(r.median_edge),
                first_day=str(pd.Timestamp(r.first_day).date()),
                last_day=str(pd.Timestamp(r.last_day).date()),
            )
            for r in backtest.itertuples(index=False)
        ],
        backtest_run_id=None if backtest.empty else str(backtest["run_id"].iloc[0]),
        recent=[
            HubCallRow(
                zone=str(r.zone),
                issued_at=str(r.issued_at),
                ref_date=str(pd.Timestamp(r.ref_date).date()),
                target_date=str(pd.Timestamp(r.target_date).date()),
                lag_days=int(r.lag_days),
                reading=str(r.reading),
                direction=str(r.direction),
                zscore=float(r.zscore),
                ref_price=float(r.ref_price),
                status=str(r.status),
                target_price=_float(r.target_price),
                change=_float(r.change),
                hit=None if pd.isna(r.hit) else bool(r.hit),
                counted=bool(r.counted),
            )
            for r in recent.itertuples(index=False)
        ],
    )


@app.get("/api/track-record/imbalance-calls", response_model=ImbalanceCallsResponse)
def track_record_imbalance_calls():
    """The next-day imbalance direction as logged on the forecast ledger, beside its backtest.

    Empty-but-valid before the first call; ``build_error`` says when the build failed instead.
    """
    summary = db.query("SELECT * FROM imbalance_calls_summary")
    backtest = db.query(
        "SELECT * FROM imbalance_calls_backtest ORDER BY period = 'all' DESC, period"
    )
    recent = db.query(
        "SELECT * FROM imbalance_calls_ledger ORDER BY target_date DESC LIMIT ?", [HUB_CALLS_RECENT]
    )
    scores = ("hit_rate", "weekday_hit", "brier", "brier_weekday")
    s = None if summary.empty else summary.iloc[0]
    return ImbalanceCallsResponse(
        built_at=_meta_val("refreshed_at_imbalance_calls"),
        build_error=_meta_val("imbalance_calls_build_error") or None,
        min_scored=IC_MIN_SCORED,
        summary=None
        if s is None
        else ImbalanceCallSummary(
            **{k: int(s[k]) for k in ("n_calls", "n_scored", "n_pending", "n_expired")},
            **{k: _float(s[k]) for k in (*scores, "hit_lo", "hit_hi")},
        ),
        backtest=[
            ImbalanceCallBacktestRow(
                period=str(r.period),
                n_calls=int(r.n_calls),
                diff_lo=float(r.diff_lo),
                diff_hi=float(r.diff_hi),
                first_day=str(pd.Timestamp(r.first_day).date()),
                last_day=str(pd.Timestamp(r.last_day).date()),
                **{k: _float(getattr(r, k)) for k in scores},
            )
            for r in backtest.itertuples(index=False)
        ],
        backtest_run_id=None if backtest.empty else str(backtest["run_id"].iloc[0]),
        recent=[
            ImbalanceCallRow(
                target_date=str(pd.Timestamp(r.target_date).date()),
                issued_at=str(r.issued_at),
                direction=str(r.direction),
                p_above=float(r.p_above),
                p_weekday=float(r.p_weekday),
                status=str(r.status),
                excess=_float(r.excess),
                hit=None if pd.isna(r.hit) else bool(r.hit),
                weekday_hit=None if pd.isna(r.weekday_hit) else bool(r.weekday_hit),
            )
            for r in recent.itertuples(index=False)
        ],
    )


@app.get("/api/track-record/heat-calls", response_model=HeatCallsResponse)
def track_record_heat_calls():
    """The nuclear heat alert as logged on the forecast ledger, beside its replay.

    Empty-but-valid before the first call (none is issued from October to April);
    ``build_error`` says when the build failed instead.
    """
    summary = db.query("SELECT * FROM heat_calls_summary")
    backtest = db.query(
        "SELECT * FROM heat_calls_backtest ORDER BY scope = 'all' DESC, scope = 'year' DESC, key"
    )
    recent = db.query(
        "SELECT * FROM heat_calls_ledger WHERE alert OR cut "
        "ORDER BY target_date DESC, plant_code LIMIT ?",
        [HUB_CALLS_RECENT],
    )
    counts = ("n_scored", "n_cut", "n_alert", "n_ref", "n_hit", "n_ref_hit")
    scores = ("precision", "recall", "csi", "ref_precision", "ref_recall", "ref_csi")
    s = None if summary.empty else summary.iloc[0]
    return HeatCallsResponse(
        built_at=_meta_val("refreshed_at_heat_calls"),
        build_error=_meta_val("heat_calls_build_error") or None,
        min_events=HEAT_MIN_EVENTS,
        summary=None
        if s is None
        else HeatCallSummary(
            **{k: int(s[k]) for k in (*counts, "n_calls", "n_pending", "n_expired")},
            **{k: _float(s[k]) for k in scores},
        ),
        backtest=[
            HeatCallBacktestRow(
                scope=str(r.scope),
                key=str(r.key),
                first_day=str(pd.Timestamp(r.first_day).date()),
                last_day=str(pd.Timestamp(r.last_day).date()),
                **{k: int(getattr(r, k)) for k in counts},
                **{k: _float(getattr(r, k)) for k in (*scores, "diff_lo", "diff_hi")},
            )
            for r in backtest.itertuples(index=False)
        ],
        backtest_run_id=None if backtest.empty else str(backtest["run_id"].iloc[0]),
        recent=[
            HeatCallRow(
                target_date=str(pd.Timestamp(r.target_date).date()),
                plant_code=str(r.plant_code),
                issued_at=str(r.issued_at),
                level=str(r.level),
                alert=bool(r.alert),
                reference=bool(r.reference),
                temp_max_c=float(r.temp_max_c),
                river_c=float(r.river_c),
                status=str(r.status),
                cut=None if pd.isna(r.cut) else bool(r.cut),
            )
            for r in recent.itertuples(index=False)
        ],
    )


#: The headline model, then the previous one (until the first blend row reaches the snapshot).
TR_DEFAULT_EXPLAIN_MODELS = ("blend_wx_hb", "gbm_wx_q_cal")


def _tr_pick_model(model: str | None, available: list[str]) -> str | None:
    """Explicit model (404 if not a desk model), else the headline model, else the first
    model in desk order that has data, else None."""
    if model is not None:
        if model not in TR_MODELS:
            raise HTTPException(
                status_code=404, detail=f"unknown model {model!r}; known: {', '.join(TR_MODELS)}"
            )
        return model
    for m in TR_DEFAULT_EXPLAIN_MODELS:
        if m in available:
            return m
    return available[0] if available else None


def _tr_blend_weights(
    model: str, day: str, issued_at: str, ts_utc: list[str]
) -> TrackRecordBlendWeights | None:
    """Component weights of a blended forecast at its median, aligned on ``ts_utc``.

    None for a model that is not a blend, and for weights that do not match the hours."""
    raw = db.scalar(
        "SELECT prediction FROM track_record_ledger "
        "WHERE model = ? AND delivery_day = ? AND issued_at = ? ORDER BY ledger_id DESC LIMIT 1",
        [model, day, issued_at],
    )
    pred = json.loads(raw) if isinstance(raw, str) else {}
    b = pred.get("blend")
    if not b:
        return None
    by_ts = dict(zip(pred["ts_utc"], b["median_weights"], strict=False))
    weights = [by_ts.get(ts) for ts in ts_utc]
    if any(w is None or len(w) != len(b["components"]) for w in weights):
        return None
    return TrackRecordBlendWeights(components=b["components"], weights=weights)


@app.get("/api/track-record/explain", response_model=TrackRecordExplain)
def track_record_explain(
    model: str | None = Query(
        None, description="desk model; default the headline, else the first with an explanation"
    ),
    day: str | None = Query(
        None, description="delivery day YYYY-MM-DD; default the latest explained"
    ),
):
    """Why one issued forecast is what it is: the base term and one contribution per feature
    family, per hour, read from ``track_record_explain`` (never computed here).

    200 with an empty payload when nothing is explained (the normal state before the first
    explained live issue, and on a database that predates the table); 404 for a model that is
    not a desk model or a day that model has no explanation for. When a day has been issued
    more than once the latest issue is served.
    """
    av = db.query(
        "SELECT model, delivery_day FROM track_record_explain GROUP BY model, delivery_day"
    )
    by_model: dict[str, list[str]] = {}
    for r in av.itertuples(index=False):
        by_model.setdefault(str(r.model), []).append(str(pd.Timestamp(r.delivery_day).date()))
    order = [m for m in TR_MODELS if m in by_model]
    available = [
        TrackRecordExplainModel(model=m, days=sorted(by_model[m], reverse=True)) for m in order
    ]
    chosen = _tr_pick_model(model, order)
    empty = TrackRecordExplain(
        built_at=_meta_val("refreshed_at_track_record"),
        unit=TR_EXPLAIN_UNIT,
        model=chosen,
        day=None,
        issued_at=None,
        families=[],
        hours=[],
        available=available,
    )
    days = sorted(by_model.get(chosen, []), reverse=True) if chosen else []
    if day is not None and day not in days:
        raise HTTPException(
            status_code=404,
            detail=f"no explanation of {chosen!r} for {day!r}; days: {', '.join(days) or 'none'}",
        )
    if not days:
        return empty
    use = day or days[0]
    df = db.query(
        "SELECT issued_at, ts_utc, family, family_idx, eur FROM track_record_explain "
        "WHERE model = ? AND delivery_day = ? "
        "QUALIFY issued_at = max(issued_at) OVER () ORDER BY ts_utc, family_idx",
        [chosen, use],
    )
    if df.empty:  # pragma: no cover - the availability query just saw this day
        return empty
    fams = [
        str(f)
        for f in df.loc[df["family_idx"] >= 0, ["family", "family_idx"]]
        .drop_duplicates()
        .sort_values("family_idx")["family"]
    ]
    hours = []
    for ts, g in df.groupby("ts_utc", sort=True):
        by = dict(zip(g["family"], g["eur"], strict=True))
        base = float(by["base"])
        contrib = [float(by[f]) for f in fams]
        hours.append(
            TrackRecordExplainHour(
                ts_utc=str(ts), base=base, contrib=contrib, forecast=base + sum(contrib)
            )
        )
    issued_at = str(df["issued_at"].iloc[0])
    return empty.model_copy(
        update={
            "day": use,
            "issued_at": issued_at,
            "families": fams,
            "hours": hours,
            "blend": _tr_blend_weights(chosen, use, issued_at, [h.ts_utc for h in hours]),
        }
    )


@app.get("/api/track-record/importance", response_model=TrackRecordImportance)
def track_record_importance(
    model: str | None = Query(
        None,
        description="desk model; default the headline, else the first with an importance table",
    ),
):
    """Which families moved the forecast, on average, over the latest backtest run: mean
    absolute and mean signed contribution per family, for each day subset (all, working,
    saturday, sunday, holiday, bridge, next_to_holiday, scarcity, negative, one per delivery
    year), with the number of hours behind it. 200 with an empty payload when none is stored.
    """
    df = db.query(
        "SELECT model, subset, family, family_idx, mean_abs_eur, mean_eur, n_hours "
        "FROM track_record_importance ORDER BY model, family_idx"
    )
    order = [m for m in TR_MODELS if m in set(df["model"])] if not df.empty else []
    chosen = _tr_pick_model(model, order)
    subsets: list[TrackRecordImportanceSubset] = []
    fams: list[str] = []
    if chosen in order:
        own = df[df["model"] == chosen]
        fams = [str(f) for f in own.drop_duplicates("family").sort_values("family_idx")["family"]]
        names = set(own["subset"])
        years = sorted(n for n in names if n not in TR_SUBSETS)
        for name in (*TR_SUBSETS, *years):
            part = own[own["subset"] == name].sort_values("family_idx")
            if part.empty:
                continue
            subsets.append(
                TrackRecordImportanceSubset(
                    subset=name,
                    n_hours=int(part["n_hours"].max()),
                    rows=[
                        TrackRecordImportanceRow(
                            family=str(r.family),
                            mean_abs_eur=float(r.mean_abs_eur),
                            mean_eur=float(r.mean_eur),
                        )
                        for r in part.itertuples(index=False)
                    ],
                )
            )
    return TrackRecordImportance(
        built_at=_meta_val("refreshed_at_track_record"),
        unit=TR_EXPLAIN_UNIT,
        model=chosen,
        families=fams,
        subsets=subsets,
        available=order,
    )


@app.get("/api/hedge", response_model=HedgeResponse)
def hedge():
    """TTF hedging-policy backtest for a flat industrial consumer (built by refresh.py).

    Every policy is evaluated on the same delivery months; see analytics/hedge.py for the
    policy definitions, the monthly index and what is not modelled.
    """
    as_of = _meta_val("refreshed_at_spreads")
    summary = db.query("SELECT * FROM hedge_summary")
    monthly = db.query(
        "SELECT policy, delivery_month, cost, spot, budget FROM hedge_monthly "
        "ORDER BY delivery_month"
    )
    yearly = db.query(
        "SELECT policy, year, cost, spot, budget FROM hedge_yearly WHERE n_months = 12 "
        "ORDER BY year"
    )
    if summary.empty or monthly.empty:
        return HedgeResponse(as_of=as_of, policies=[], months=[], years=[])

    policies = [
        HedgePolicy(
            policy=str(r.policy),
            family=str(r.family),
            horizon_m=int(r.horizon_m),
            ratio=float(r.ratio),
            label=str(r.label),
            mean_cost=_float(r.mean_cost),
            std_cost=_float(r.std_cost),
            max_cost=_float(r.max_cost),
            min_cost=_float(r.min_cost),
            vs_spot=_float(r.vs_spot),
            max_year_vs_budget=_float(r.max_year_vs_budget),
            mean_year_vs_budget=_float(r.mean_year_vs_budget),
            n_months=None if pd.isna(r.n_months) else int(r.n_months),
        )
        for r in summary.itertuples()
    ]

    def pivot(df: pd.DataFrame, key: str) -> list[tuple]:
        out = []
        for k, g in df.groupby(key, sort=True):
            costs = {
                str(p): round(float(c), 4) for p, c in zip(g["policy"], g["cost"], strict=True)
            }
            out.append((k, float(g["spot"].iloc[0]), float(g["budget"].iloc[0]), costs))
        return out

    months = [
        HedgeMonth(
            delivery_month=str(pd.Timestamp(k).date()),
            spot=round(s, 4),
            budget=round(b, 4),
            costs=c,
        )
        for k, s, b, c in pivot(monthly, "delivery_month")
    ]
    years = (
        [
            HedgeYear(year=int(k), spot=round(s, 4), budget=round(b, 4), costs=c)
            for k, s, b, c in pivot(yearly, "year")
        ]
        if not yearly.empty
        else []
    )
    return HedgeResponse(as_of=as_of, policies=policies, months=months, years=years)


@app.get("/api/hedge/purchases", response_model=HedgePurchasesResponse)
def hedge_purchases(
    policy: str = Query(..., max_length=32),
    delivery_month: str = Query(..., pattern=r"^\d{4}-\d{2}-01$"),
):
    """The trades one policy made to fix one delivery month, with that month's index."""
    known = db.query("SELECT policy FROM hedge_summary WHERE policy = ?", [policy])
    if known.empty:
        raise HTTPException(status_code=404, detail=f"unknown hedge policy {policy!r}")
    spot_df = db.query(
        "SELECT spot FROM hedge_monthly WHERE policy = ? AND delivery_month = CAST(? AS DATE)",
        [policy, delivery_month],
    )
    if spot_df.empty:
        raise HTTPException(status_code=404, detail=f"no delivery month {delivery_month}")
    df = db.query(
        "SELECT trade_date, price, share FROM hedge_purchases "
        "WHERE policy = ? AND delivery_month = CAST(? AS DATE) ORDER BY trade_date",
        [policy, delivery_month],
    )
    purchases = [
        HedgePurchase(
            trade_date=str(pd.Timestamp(r.trade_date).date()),
            price=round(float(r.price), 4),
            share=float(r.share),
        )
        for r in df.itertuples()
    ]
    return HedgePurchasesResponse(
        policy=policy,
        delivery_month=delivery_month,
        spot=_float(spot_df["spot"].iloc[0]),
        purchases=purchases,
    )


@app.get("/api/prices/curve/snapshots", response_model=TtfCurveSnapshotsResponse)
def prices_curve_snapshots():
    """TTF forward curve at 4 historical dates (today, -30d, -180d, -365d) for shift comparison."""
    df = db.query(
        """
        SELECT snapshot_label, contract, settlement, tenor_type, sort_key
        FROM ttf_curve_snapshots
        WHERE tenor_type IN ('Q1','Q2','Q3','Q4','WIN','SUM','CAL')
        ORDER BY snapshot_label, sort_key
        """
    )
    if df.empty:
        return TtfCurveSnapshotsResponse(rows=[])
    rows = [
        TtfCurveSnapshotRow(
            snapshot_label=str(r.snapshot_label),
            contract=str(r.contract),
            settlement=float(r.settlement),
            tenor_type=str(r.tenor_type),
            sort_key=int(r.sort_key),
        )
        for r in df.itertuples()
    ]
    return TtfCurveSnapshotsResponse(rows=rows)


_MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@app.get("/api/prices/seasonality", response_model=TtfSeasonalityResponse)
def prices_seasonality():
    """TTF monthly seasonality: historical distribution (min/p25/median/p75/max) per calendar month.

    Excludes years with fewer than 10 trading days in a given month (thin data).
    Current-month value is added from the most recent TTF price.
    """
    df = db.query("""
        WITH latest AS (
            SELECT MONTH(price_date) AS month, ttf_eur_mwh
            FROM prices_daily
            WHERE ttf_eur_mwh IS NOT NULL
            ORDER BY price_date DESC
            LIMIT 1
        )
        SELECT
            MONTH(p.price_date)                                        AS month,
            YEAR(p.price_date)                                         AS year,
            PERCENTILE_CONT(0.0) WITHIN GROUP (ORDER BY p.ttf_eur_mwh)  AS p0,
            PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY p.ttf_eur_mwh) AS p25,
            PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY p.ttf_eur_mwh)  AS p50,
            PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY p.ttf_eur_mwh) AS p75,
            PERCENTILE_CONT(1.0) WITHIN GROUP (ORDER BY p.ttf_eur_mwh)  AS p100,
            COUNT(*) AS n,
            ANY_VALUE(l.month) AS latest_month,
            ANY_VALUE(l.ttf_eur_mwh) AS latest_price
        FROM prices_daily p
        LEFT JOIN latest l ON TRUE
        WHERE p.ttf_eur_mwh IS NOT NULL
        GROUP BY 1, 2
        HAVING COUNT(*) >= 10
        ORDER BY 1, 2
    """)
    current_month = (
        int(df.iloc[0]["latest_month"])
        if not df.empty and df.iloc[0]["latest_month"] is not None
        else None
    )
    current_price = (
        float(df.iloc[0]["latest_price"])
        if not df.empty and df.iloc[0]["latest_price"] is not None
        else None
    )

    # Aggregate across years: min of p0s, max of p100s, percentile of medians
    agg: dict[int, dict] = {}
    for r in df.itertuples():
        m = int(r.month)
        if m not in agg:
            agg[m] = {
                "p0_vals": [],
                "p25_vals": [],
                "p50_vals": [],
                "p75_vals": [],
                "p100_vals": [],
                "n_years": 0,
            }
        agg[m]["p0_vals"].append(float(r.p0))
        agg[m]["p25_vals"].append(float(r.p25))
        agg[m]["p50_vals"].append(float(r.p50))
        agg[m]["p75_vals"].append(float(r.p75))
        agg[m]["p100_vals"].append(float(r.p100))
        agg[m]["n_years"] += 1

    months: list[TtfSeasonalMonth] = []
    for m in range(1, 13):
        if m not in agg:
            months.append(
                TtfSeasonalMonth(
                    month=m,
                    label=_MONTH_LABELS[m - 1],
                    n_years=0,
                    current=current_price if m == current_month else None,
                )
            )
            continue
        a = agg[m]
        months.append(
            TtfSeasonalMonth(
                month=m,
                label=_MONTH_LABELS[m - 1],
                min=round(min(a["p0_vals"]), 2),
                p25=round(statistics.median(a["p25_vals"]), 2),
                median=round(statistics.median(a["p50_vals"]), 2),
                p75=round(statistics.median(a["p75_vals"]), 2),
                max=round(max(a["p100_vals"]), 2),
                current=round(current_price, 2)
                if m == current_month and current_price is not None
                else None,
                n_years=a["n_years"],
            )
        )

    return TtfSeasonalityResponse(
        current_month=current_month or 0,
        months=months,
    )


@app.get("/api/prices/ttf-winter-premium", response_model=TtfWinterPremiumResponse)
def prices_ttf_winter_premium():
    """TTF winter premium history: year-by-year seasonal spread on a gas-year basis.

    Gas year Y: winter = Nov(Y-1) through Mar(Y); summer = Apr(Y) through Oct(Y).
    A positive premium means winter gas is more expensive than summer (normal).
    A negative premium (2022, 2026 YTD) means summer spot is elevated above winter.
    """

    def _compute():
        WINDOW_DAYS = 365 * 10  # pull full history
        df = db.query(
            f"""
            WITH tagged AS (
                SELECT
                    price_date,
                    ttf_eur_mwh,
                    MONTH(price_date) AS m,
                    CASE WHEN MONTH(price_date) >= 11
                         THEN YEAR(price_date) + 1
                         ELSE YEAR(price_date) END AS gas_year,
                    CASE WHEN MONTH(price_date) IN (11, 12, 1, 2, 3)
                         THEN 'winter' ELSE 'summer' END AS season
                FROM prices_daily
                WHERE ttf_eur_mwh IS NOT NULL
                  AND price_date >= CURRENT_DATE - INTERVAL {WINDOW_DAYS} DAY
            ),
            agg AS (
                SELECT gas_year,
                       AVG(CASE WHEN season = 'winter' THEN ttf_eur_mwh END) AS winter_avg,
                       AVG(CASE WHEN season = 'summer' THEN ttf_eur_mwh END) AS summer_avg,
                       COUNT(CASE WHEN season = 'winter' THEN 1 END) AS winter_n,
                       COUNT(CASE WHEN season = 'summer' THEN 1 END) AS summer_n
                FROM tagged
                GROUP BY gas_year
            )
            SELECT * FROM agg
            ORDER BY gas_year
            """,
        )

        today = date.today()
        # Current gas year: Nov(Y-1)-Oct(Y), so if month >= 11 it's next year
        current_gas_year = today.year + 1 if today.month >= 11 else today.year

        # A gas year is complete only if Oct of that year has passed
        # (i.e., today is Nov 1+ of that gas year or later)
        def is_complete(gas_year: int) -> bool:
            # Gas year Y is complete when we are past Oct 31 of year Y
            return (today.year > gas_year) or (today.year == gas_year and today.month > 10)

        years = []
        for _, row in df.iterrows():
            gy = int(row["gas_year"])
            w = float(row["winter_avg"]) if row["winter_avg"] is not None else None
            s = float(row["summer_avg"]) if row["summer_avg"] is not None else None
            prem = (w - s) if (w is not None and s is not None) else None
            years.append(
                TtfWinterPremiumYear(
                    gas_year=gy,
                    winter_avg=round(w, 2) if w is not None else None,
                    summer_avg=round(s, 2) if s is not None else None,
                    premium=round(prem, 2) if prem is not None else None,
                    winter_n=int(row["winter_n"]),
                    summer_n=int(row["summer_n"]),
                    is_partial=not is_complete(gy),
                )
            )

        # Pre-crisis baseline (gas years 2019-2020, full and calm)
        pre_crisis = [
            y.premium for y in years if y.gas_year in (2019, 2020) and y.premium is not None
        ]
        avg_pre_crisis = round(sum(pre_crisis) / len(pre_crisis), 2) if pre_crisis else None

        return TtfWinterPremiumResponse(
            years=years,
            avg_premium_pre_crisis=avg_pre_crisis,
            current_gas_year=current_gas_year,
            as_of=today.isoformat(),
        )

    return _cached_compute("ttf_winter_premium", _compute, ttl=3600)


@app.get("/api/spreads/re-merit-order", response_model=ReMeritOrderResponse)
def spreads_re_merit_order():
    """Renewable penetration vs price merit order (cannibalization curve).

    For each fundamental zone, bins daily renewable generation (% of total) into
    decile buckets and computes the average/p25/p75 power price in each bucket.
    Shows how increasing RE drives prices toward zero and below, and how the
    congestion-driven price floor differs by zone.
    """

    def _compute():
        # RE bins: 0-10, 10-20, ..., 70+
        BINS = [0, 10, 20, 30, 40, 50, 60, 70, 100]
        BIN_LABELS = ["0-10", "10-20", "20-30", "30-40", "40-50", "50-60", "60-70", "70+"]
        BIN_MIDS = [5, 15, 25, 35, 45, 55, 65, 80]

        df = db.query(
            """
            SELECT g.zone, g.renewable_pct, p.base_eur
            FROM generation_daily g
            JOIN power_daily p ON p.zone = g.zone AND p.price_date = g.gen_date
            WHERE g.zone IN ('DE-LU', 'FR', 'NL', 'IT-NORD', 'BE')
              AND g.total_mw > 0
              AND g.renewable_pct IS NOT NULL
              AND p.base_eur IS NOT NULL
            """,
        )

        if df.empty:
            return ReMeritOrderResponse(zones=[], as_of=date.today().isoformat())

        import numpy as np  # noqa: PLC0415
        import pandas as pd  # noqa: PLC0415

        # Assign bin index
        bin_edges = BINS
        df["bin_idx"] = pd.cut(
            df["renewable_pct"],
            bins=bin_edges,
            labels=False,
            include_lowest=True,
        )

        zones_out = []
        for zone in ["DE-LU", "FR", "NL", "IT-NORD", "BE"]:
            zdf = df[df["zone"] == zone].copy()
            if len(zdf) < 10:
                continue

            # Pearson correlation
            corr = float(zdf["renewable_pct"].corr(zdf["base_eur"]))

            # Per-bin stats
            bins_out = []
            for i, label in enumerate(BIN_LABELS):
                bdf = zdf[zdf["bin_idx"] == i]
                if len(bdf) == 0:
                    bins_out.append(
                        ReMeritOrderBin(
                            re_bin=label,
                            re_mid=BIN_MIDS[i],
                            mean_price=None,
                            p25_price=None,
                            p75_price=None,
                            count=0,
                        )
                    )
                    continue
                prices = bdf["base_eur"].values
                bins_out.append(
                    ReMeritOrderBin(
                        re_bin=label,
                        re_mid=BIN_MIDS[i],
                        mean_price=round(float(np.mean(prices)), 1),
                        p25_price=round(float(np.percentile(prices, 25)), 1),
                        p75_price=round(float(np.percentile(prices, 75)), 1),
                        count=int(len(bdf)),
                    )
                )

            zones_out.append(
                ReMeritOrderZone(
                    zone=zone,
                    correlation=round(corr, 3),
                    bins=bins_out,
                )
            )

        return ReMeritOrderResponse(
            zones=zones_out,
            as_of=date.today().isoformat(),
        )

    return _cached_compute("re_merit_order", _compute, ttl=3600)


@app.get("/api/spreads/neg-price-annual", response_model=NegPriceAnnualResponse)
def spreads_neg_price_annual():
    """Year-by-year total negative-price hours per fundamental zone.

    Sums neg_hours from power_daily across each calendar year. The current
    (partial) year is annualized: projected = total * 365 / days_observed.
    Zones: DE-LU, FR, NL, IT-NORD, BE.
    """
    ZONES = ["DE-LU", "FR", "NL", "IT-NORD", "BE"]

    df = db.query(
        f"""
        SELECT
            zone,
            YEAR(price_date)    AS yr,
            SUM(neg_hours)      AS total_neg_hours,
            COUNT(*)            AS days_observed
        FROM power_daily
        WHERE zone IN ({", ".join(f"'{z}'" for z in ZONES)})
          AND neg_hours IS NOT NULL
        GROUP BY zone, yr
        ORDER BY zone, yr
        """
    )
    if df.empty:
        return NegPriceAnnualResponse(
            zones=[], current_year=date.today().year, as_of=date.today().isoformat()
        )

    current_year = date.today().year
    zones_out: list[NegPriceAnnualZone] = []
    for zone in ZONES:
        zdf = df[df["zone"] == zone].sort_values("yr")
        years_out: list[NegPriceAnnualYear] = []
        for _, row in zdf.iterrows():
            yr = int(row["yr"])
            total = int(row["total_neg_hours"])
            days = int(row["days_observed"])
            is_partial = yr == current_year
            projected: int | None = None
            if is_partial and days > 0:
                projected = round(total * 365 / days)
            years_out.append(
                NegPriceAnnualYear(
                    year=yr,
                    total_neg_hours=total,
                    days_observed=days,
                    is_partial=is_partial,
                    projected_full_year=projected,
                )
            )
        zones_out.append(NegPriceAnnualZone(zone=zone, years=years_out))

    return NegPriceAnnualResponse(
        zones=zones_out,
        current_year=current_year,
        as_of=date.today().isoformat(),
    )


@app.get("/api/spreads/zone-dispersion", response_model=ZoneDispersionResponse)
def spreads_zone_dispersion():
    """Monthly cross-zone price dispersion across DE-LU, FR, NL, IT-NORD, BE.

    Each month: standard deviation and range of daily base prices across the 5
    fundamental zones. Rising std = market fragmentation (congestion); falling
    std = market integration. Full history available in power_daily.
    """
    ZONES = ["DE-LU", "FR", "NL", "IT-NORD", "BE"]

    df = db.query(
        f"""
        WITH daily_stats AS (
            SELECT price_date,
                   STDDEV(base_eur)           AS std_eur,
                   MAX(base_eur) - MIN(base_eur) AS range_eur,
                   AVG(base_eur)              AS avg_eur
            FROM power_daily
            WHERE zone IN ({", ".join(f"'{z}'" for z in ZONES)})
              AND base_eur IS NOT NULL
            GROUP BY price_date
            HAVING COUNT(*) = {len(ZONES)}
        )
        SELECT
            STRFTIME(price_date, '%Y-%m')     AS month,
            ROUND(AVG(std_eur), 2)            AS std_eur,
            ROUND(AVG(range_eur), 2)          AS range_eur,
            ROUND(AVG(avg_eur), 2)            AS avg_eur,
            COUNT(*)                          AS n_days
        FROM daily_stats
        GROUP BY month
        ORDER BY month
        """
    )
    if df.empty:
        return ZoneDispersionResponse(
            months=[],
            avg_std_2025=None,
            avg_std_2026_ytd=None,
            peak_month=None,
            peak_std=None,
            as_of=date.today().isoformat(),
        )

    months_out = [
        ZoneDispersionMonth(
            month=str(row["month"]),
            std_eur=float(row["std_eur"]),
            range_eur=float(row["range_eur"]),
            avg_eur=float(row["avg_eur"]),
            n_days=int(row["n_days"]),
        )
        for _, row in df.iterrows()
    ]

    std_2025 = df[df["month"].str.startswith("2025")]["std_eur"]
    avg_std_2025 = float(std_2025.mean()) if not std_2025.empty else None

    std_2026 = df[df["month"].str.startswith("2026")]["std_eur"]
    avg_std_2026_ytd = float(std_2026.mean()) if not std_2026.empty else None

    peak_row = df.loc[df["std_eur"].idxmax()] if not df.empty else None
    peak_month = str(peak_row["month"]) if peak_row is not None else None
    peak_std = float(peak_row["std_eur"]) if peak_row is not None else None

    return ZoneDispersionResponse(
        months=months_out,
        avg_std_2025=avg_std_2025,
        avg_std_2026_ytd=avg_std_2026_ytd,
        peak_month=peak_month,
        peak_std=peak_std,
        as_of=date.today().isoformat(),
    )


@app.get("/api/spreads/peak-offpeak-trend", response_model=PeakOffpeakResponse)
def spreads_peak_offpeak_trend():
    """Monthly peak vs off-peak DA price spread per zone: the EU duck curve.

    peak = the exchange Peak product (Mon-Fri 08:00-20:00 local), offpeak = the other hours
    of those same weekdays, as stored in power_daily; weekends have no peak and drop out. A
    negative spread (peak < offpeak)
    indicates solar inversion: midday is cheaper than overnight.
    Zones: DE-LU, FR, NL, IT-NORD.
    """
    ZONES = ["DE-LU", "FR", "NL", "IT-NORD"]

    df = db.query(
        f"""
        SELECT
            STRFTIME(price_date, '%Y-%m')     AS month,
            zone,
            ROUND(AVG(peak_eur), 2)           AS peak_eur,
            ROUND(AVG(offpeak_eur), 2)        AS offpeak_eur,
            ROUND(AVG(peak_eur - offpeak_eur), 2) AS spread_eur,
            COUNT(*)                          AS n_days
        FROM power_daily
        WHERE zone IN ({", ".join(f"'{z}'" for z in ZONES)})
          AND peak_eur IS NOT NULL AND offpeak_eur IS NOT NULL
        GROUP BY month, zone
        ORDER BY month, zone
        """
    )
    if df.empty:
        return PeakOffpeakResponse(
            data=[],
            zones=ZONES,
            inversion_onset={},
            current_spread={},
            as_of=date.today().isoformat(),
        )

    points = [
        PeakOffpeakPoint(
            month=str(row["month"]),
            zone=str(row["zone"]),
            peak_eur=float(row["peak_eur"]),
            offpeak_eur=float(row["offpeak_eur"]),
            spread_eur=float(row["spread_eur"]),
        )
        for _, row in df.iterrows()
    ]

    # First month where spread < 0 per zone (duck curve inversion onset)
    inversion_onset: dict[str, str | None] = {}
    current_spread: dict[str, float | None] = {}
    for zone in ZONES:
        zdf = df[df["zone"] == zone].sort_values("month")
        inverted = zdf[zdf["spread_eur"] < 0]
        inversion_onset[zone] = str(inverted.iloc[0]["month"]) if not inverted.empty else None
        current_spread[zone] = float(zdf.iloc[-1]["spread_eur"]) if not zdf.empty else None

    return PeakOffpeakResponse(
        data=points,
        zones=ZONES,
        inversion_onset=inversion_onset,
        current_spread=current_spread,
        as_of=date.today().isoformat(),
    )


@app.get("/api/prices/regime", response_model=PriceRegimeResponse)
def prices_regime():
    """Rolling 30d TTF/EUA realized volatility and 90d TTF-EUA Pearson correlation.

    Volatility = rolling std of absolute daily price changes * sqrt(252), in native units
    (EUR/MWh for TTF, EUR/tCO2 for EUA). Correlation uses a 90-day rolling window.
    """
    df = db.query("""
        WITH diffs AS (
            SELECT price_date,
                   ttf_eur_mwh,
                   eua_eur_t,
                   ttf_eur_mwh - LAG(ttf_eur_mwh) OVER (ORDER BY price_date) AS dtf,
                   eua_eur_t   - LAG(eua_eur_t)   OVER (ORDER BY price_date) AS deua
            FROM prices_daily
            WHERE ttf_eur_mwh IS NOT NULL
              AND eua_eur_t IS NOT NULL
        )
        SELECT
            price_date::VARCHAR AS price_date,
            STDDEV(dtf)  OVER (ORDER BY price_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
                * SQRT(252.0)    AS ttf_vol_30d,
            STDDEV(deua) OVER (ORDER BY price_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
                * SQRT(252.0)    AS eua_vol_30d,
            CORR(ttf_eur_mwh, eua_eur_t) OVER (ORDER BY price_date ROWS BETWEEN 89 PRECEDING AND CURRENT ROW)
                                 AS ttf_eua_corr_90d
        FROM diffs
        WHERE dtf IS NOT NULL
        ORDER BY price_date
    """)
    if df is None or df.empty:
        return PriceRegimeResponse(rows=[])

    rows = [
        PriceRegimePoint(
            price_date=str(r.price_date),
            ttf_vol_30d=_float(r.ttf_vol_30d),
            eua_vol_30d=_float(r.eua_vol_30d),
            ttf_eua_corr_90d=_float(r.ttf_eua_corr_90d),
        )
        for r in df.itertuples()
    ]
    return PriceRegimeResponse(rows=rows)


@app.get("/api/prices/storage-ttf", response_model=StorageTtfFundamentalResponse)
def prices_storage_ttf():
    """EU gas storage deviation vs TTF front-month fundamental scatter.

    The EU gas storage fill relative to the trailing 5-year average is the primary
    fundamental driver of TTF price direction:
    - When storage is below the 5yr average (negative deviation), scarcity premium pushes TTF up.
    - When storage is above average, injection economics cap TTF (arbitrage: inject now, sell forward).

    This relationship is the basis of the gas storage option valuation (the intrinsic value of an
    EU underground storage facility equals the expected gain from buy-low/inject / sell-high/withdraw
    cycles, which scales with TTF backwardation driven by the storage scarcity).

    Returns:
    - scatter: daily (storage_dev, ttf, season, date) from 2019-01-01 to latest joined date.
      Storage deviation = EU fill_pct minus 5yr avg fill for that day-of-year.
    - rolling_corr: rolling 90-day Pearson(storage_dev, TTF) to show how tight the link is.
    - OLS regression coefficients alpha + beta (EUR/MWh per pp of storage deviation).
    - current point + OLS-implied fair value + residual (how far above/below OLS today).
    """
    import numpy as np

    CORR_WINDOW = 90
    df = db.query("""
        WITH storage_vs_avg AS (
            SELECT
                sh.gas_day AS dt,
                sh.full_pct - ss.avg5 AS storage_dev
            FROM storage_history sh
            JOIN storage_seasonal ss
                ON ss.country = 'EU'
                AND ss.doy = EXTRACT(doy FROM sh.gas_day)::SMALLINT
            WHERE sh.country = 'EU'
        )
        SELECT
            p.price_date AS dt,
            s.storage_dev,
            p.ttf_eur_mwh AS ttf,
            EXTRACT(month FROM p.price_date) AS month_num
        FROM prices_daily p
        JOIN storage_vs_avg s ON s.dt = p.price_date
        WHERE p.ttf_eur_mwh IS NOT NULL
          AND s.storage_dev IS NOT NULL
        ORDER BY p.price_date
    """)
    if df is None or len(df) < 60:
        raise HTTPException(status_code=503, detail="Insufficient data for storage-TTF analysis")

    def _season(m: int) -> str:
        if m in (12, 1, 2):
            return "winter"
        if m in (3, 4, 5):
            return "spring"
        if m in (6, 7, 8):
            return "summer"
        return "autumn"

    df["season"] = df["month_num"].astype(int).map(_season)
    df["dt"] = df["dt"].astype(str)

    x = df["storage_dev"].to_numpy()
    y = df["ttf"].to_numpy()
    mask = np.isfinite(x) & np.isfinite(y)
    x_m, y_m = x[mask], y[mask]

    full_pearson = float(np.corrcoef(x_m, y_m)[0, 1]) if len(x_m) > 2 else 0.0

    # OLS
    xb = np.vstack([np.ones(len(x_m)), x_m]).T
    ols_coef = np.linalg.lstsq(xb, y_m, rcond=None)[0]
    ols_alpha = float(ols_coef[0])
    ols_beta = float(ols_coef[1])

    # Rolling Pearson using pandas
    import pandas as pd

    s_dev = pd.Series(x, name="storage_dev")
    s_ttf = pd.Series(y, name="ttf")
    roll_corr = s_dev.rolling(CORR_WINDOW, min_periods=30).corr(s_ttf).dropna()
    rolling_corr = [
        StorageTtfRollingCorrPoint(date=df["dt"].iloc[i], corr=round(float(v), 3))
        for i, v in roll_corr.items()
    ]

    # Scatter (cap to last 5 years to keep payload manageable; ~1800 points)
    scatter_df = df.tail(1825)
    scatter = [
        StorageTtfScatterPoint(
            date=r.dt,
            storage_dev=round(float(r.storage_dev), 2),
            ttf=round(float(r.ttf), 2),
            season=r.season,
        )
        for r in scatter_df.itertuples()
        if np.isfinite(r.storage_dev) and np.isfinite(r.ttf)
    ]

    # Current
    latest = df.iloc[-1]
    cur_dev = float(latest["storage_dev"])
    cur_ttf = float(latest["ttf"])
    cur_pred = ols_alpha + ols_beta * cur_dev
    cur_resid = cur_ttf - cur_pred

    return StorageTtfFundamentalResponse(
        scatter=scatter,
        rolling_corr=rolling_corr,
        full_pearson=round(full_pearson, 3),
        ols_alpha=round(ols_alpha, 2),
        ols_beta=round(ols_beta, 3),
        current_date=str(latest["dt"]),
        current_storage_dev=round(cur_dev, 2),
        current_ttf=round(cur_ttf, 2),
        current_predicted_ttf=round(cur_pred, 2),
        current_residual=round(cur_resid, 2),
        corr_window=CORR_WINDOW,
    )


@app.get("/api/spreads/gas-power-passthrough", response_model=GasPowerPassThroughResponse)
def spreads_gas_power_passthrough():
    """Rolling 90-day multivariate OLS: power = alpha + beta_ttf * TTF + beta_eua * EUA.

    Measures how much a 1 EUR/MWh change in TTF (or EUA) translates into power prices
    across FUNDAMENTAL_ZONES. When beta_ttf approaches 1/CCGT_efficiency (2.04), the zone
    is pricing as gas-marginal. When beta_ttf drops and beta_eua rises, the zone has
    shifted to a coal-marginal or carbon-dominated pricing regime. This quantifies the
    FSS regime transition detected in Phase 71.
    """

    def _compute():
        import numpy as np

        from quant_lib.power.spreads import PRESET_MARKET_DATA

        CCGT_EFFICIENCY = PRESET_MARKET_DATA["gas_ccgt"].efficiency
        THEORY_BETA = 1.0 / CCGT_EFFICIENCY
        ROLLING_WINDOW = 90
        FUNDAMENTAL_ZONES_LOCAL = ["DE-LU", "FR", "NL", "IT-NORD", "BE"]

        def ols_two(x1, x2, y):
            A = np.column_stack([np.ones(len(y)), x1, x2])
            coefs, _, _, _ = np.linalg.lstsq(A, y, rcond=None)
            return float(coefs[1]), float(coefs[2])

        result_zones = []
        latest_date = None

        for zone in FUNDAMENTAL_ZONES_LOCAL:
            df = db.query(
                """
                SELECT p.price_date, p.base_eur AS power,
                       pr.ttf_eur_mwh AS ttf, pr.eua_eur_t AS eua
                FROM power_daily p
                JOIN prices_daily pr ON p.price_date = pr.price_date
                WHERE p.zone = ?
                  AND p.base_eur IS NOT NULL
                  AND pr.ttf_eur_mwh IS NOT NULL
                  AND pr.eua_eur_t IS NOT NULL
                ORDER BY p.price_date
            """,
                [zone],
            )

            if df is None or len(df) < ROLLING_WINDOW + 30:
                continue

            dates = df["price_date"].values
            ttf = df["ttf"].values
            eua = df["eua"].values
            power = df["power"].values

            series = []
            for i in range(ROLLING_WINDOW, len(df)):
                sl = slice(i - ROLLING_WINDOW, i)
                bt, be = ols_two(ttf[sl], eua[sl], power[sl])
                series.append(
                    PassThroughPoint(
                        date=str(dates[i]),
                        beta_ttf=round(bt, 4),
                        beta_eua=round(be, 4),
                    )
                )

            if not series:
                continue

            fs_ttf, fs_eua = ols_two(ttf, eua, power)
            r90_ttf, r90_eua = ols_two(ttf[-90:], eua[-90:], power[-90:])

            result_zones.append(
                PassThroughZone(
                    zone=zone,
                    series=series,
                    full_sample_beta_ttf=round(fs_ttf, 4),
                    full_sample_beta_eua=round(fs_eua, 4),
                    recent_90d_beta_ttf=round(r90_ttf, 4),
                    recent_90d_beta_eua=round(r90_eua, 4),
                    theory_beta_ttf=round(THEORY_BETA, 4),
                )
            )

            if latest_date is None:
                latest_date = str(dates[-1])

        return GasPowerPassThroughResponse(
            zones=result_zones,
            theory_beta_ttf=round(THEORY_BETA, 4),
            ccgt_efficiency=CCGT_EFFICIENCY,
            rolling_window=ROLLING_WINDOW,
            as_of=latest_date or "",
        )

    return _cached_compute("gas_power_passthrough", _compute, ttl=3600)


@app.get("/api/prices/lng-arb", response_model=LngArbResponse)
def prices_lng_arb():
    """TTF vs Henry Hub spread: the transatlantic LNG arbitrage indicator.

    When EU TTF prices exceed US Henry Hub by more than the all-in LNG cost (liquefaction
    + shipping + regasification, approximately 11-13 EUR/MWh or 3-4 USD/MMBtu), US LNG
    exports to Europe are economic and LNG tankers divert to EU terminals. This is the
    primary mechanism by which EU gas prices are capped (above breakeven, US exports
    increase; below breakeven, LNG diverts to Asia).

    The breakeven assumption (12 EUR/MWh) represents an approximate mid-estimate of
    the full-chain cost: liquefaction contract + spot LNG vessel freight (~1 USD/MMBtu)
    + EU regasification (~0.5 EUR/MWh). The actual breakeven depends on vessel availability,
    contract type (tolling vs merchant), and port congestion; 12 EUR/MWh is a working
    central estimate for order-of-magnitude analysis.

    Henry Hub prices are converted to EUR/MWh using the daily EUR/USD FX rate (from NBP
    conversion pipeline) and the gas energy conversion 1 MMBtu = 0.293 MWh.

    This metric closes the P69 (storage-TTF) narrative loop: when the LNG arb spread is
    wide, US LNG exports flow to EU in sufficient quantity to partially offset the storage
    deficit, explaining why TTF has not spiked as much as pure storage OLS would imply.
    """
    BREAKEVEN_EUR_MWH = 12.0

    df = db.query(
        """
        SELECT price_date, ttf_eur_mwh,
               hh_eur_mwh,
               ttf_eur_mwh - hh_eur_mwh AS arb_spread,
               ttf_eur_mwh - hh_eur_mwh - ? AS arb_net
        FROM prices_daily
        WHERE ttf_eur_mwh IS NOT NULL
          AND hh_eur_mwh IS NOT NULL
        ORDER BY price_date
    """,
        [BREAKEVEN_EUR_MWH],
    )

    if df is None or len(df) < 30:
        raise HTTPException(status_code=503, detail="Insufficient data for LNG arb indicator")

    rows = [
        LngArbPoint(
            date=str(r.price_date),
            ttf=round(float(r.ttf_eur_mwh), 2),
            hh_eur=round(float(r.hh_eur_mwh), 2),
            arb_spread=round(float(r.arb_spread), 2),
            arb_net=round(float(r.arb_net), 2),
        )
        for r in df.itertuples()
    ]

    import numpy as np

    full_arb = np.array([r.arb_spread for r in rows])
    one_year_rows = rows[-365:] if len(rows) >= 365 else rows
    one_year_arb = np.array([r.arb_spread for r in one_year_rows])

    latest = rows[-1]
    return LngArbResponse(
        rows=rows,
        breakeven_cost=BREAKEVEN_EUR_MWH,
        current_date=latest.date,
        current_ttf=latest.ttf,
        current_hh_eur=latest.hh_eur,
        current_arb_spread=latest.arb_spread,
        current_arb_net=latest.arb_net,
        current_lng_economic=bool(latest.arb_net > 0),
        avg_arb_spread_1y=round(float(one_year_arb.mean()), 2),
        avg_arb_spread_full=round(float(full_arb.mean()), 2),
        pct_time_economic_1y=round(float((one_year_arb > BREAKEVEN_EUR_MWH).mean() * 100), 1),
        pct_time_economic_full=round(float((full_arb > BREAKEVEN_EUR_MWH).mean() * 100), 1),
    )


@app.get("/api/spreads/regime-conditional-pnl", response_model=RegimeConditionalResponse)
def spreads_regime_conditional_pnl():
    """Signal P&L split by fuel-switching regime (gas marginal vs coal marginal).

    The FSS (fuel-switching spread = CSS - CDS) determines the marginal fuel for power
    generation at each date. All 5 FUNDAMENTAL_ZONES show a robust pattern:
    the nonlinear fade signal achieves significantly higher Sharpe in coal-marginal periods
    than in gas-marginal periods. This is because the TTF-based fundamental model creates
    a systematic downward bias in predicted power prices when coal (not gas) is marginal,
    giving the fade signal a consistent edge.

    The portfolio-level Sharpe (equal-weighted, OOS) splits as:
    coal-marginal ~4.2 vs gas-marginal ~1.7 when first run (Phase 71). These are signal-quality
    figures, not returns: the day-ahead index cannot be held across delivery days. The coal
    regime also coincided with the highest zone correlation (P68 concentration 0.695).

    Returns per-zone Sharpe/avg-daily/n by regime, plus portfolio-level aggregates,
    current regime, and current FSS value.
    """
    result, meta = _frozen("frozen_regime_conditional_pnl", "")
    if not result or not result.get("zones"):
        raise _frozen_unavailable("regime conditional pnl")

    def _stats(d: dict | None) -> RegimeStats | None:
        if d is None:
            return None
        return RegimeStats(**d)

    zone_rows = [
        RegimeConditionalZoneRow(
            zone=z["zone"],
            gas=_stats(z["regimes"].get("gas")),
            coal=_stats(z["regimes"].get("coal")),
            transition=_stats(z["regimes"].get("transition")),
        )
        for z in result["zones"]
    ]
    port = result.get("portfolio", {})
    return RegimeConditionalResponse(
        built_at=meta["built_at"],
        as_of=result["as_of"],
        current_regime=result["current_regime"],
        current_fss=result["current_fss"],
        fss_threshold=result["fss_threshold"],
        zones=zone_rows,
        portfolio_gas=_stats(port.get("gas")),
        portfolio_coal=_stats(port.get("coal")),
        portfolio_transition=_stats(port.get("transition")),
    )


@app.get("/api/prices/eua-seasonality", response_model=EuaSeasonalityResponse)
def prices_eua_seasonality():
    """EU ETS calendar seasonality: monthly realized volatility and average EUA price.

    The EU ETS has a well-known compliance calendar:
    - January: New annual free allowances are allocated to industrial installations.
    - March: Verified emissions from the prior year are published (companies know if they
      are long or short allowances).
    - April 30: Annual surrender deadline - companies must surrender EUAs equal to their
      verified emissions. If short, they must buy; if long, they can sell or bank.
    - This typically creates elevated volatility in Q1 (Jan-Apr) and especially March-April
      as compliance buyers and sellers are most active.

    Returns monthly aggregates computed over all available history and current market metrics
    including 30-day realized volatility vs historical seasonal expectation.
    """

    def _compute():
        import numpy as np

        df = db.query("""
            WITH daily_ret AS (
                SELECT price_date,
                       eua_eur_t,
                       LN(eua_eur_t / LAG(eua_eur_t) OVER (ORDER BY price_date)) AS log_ret,
                       MONTH(price_date) AS month_num,
                       STRFTIME(price_date, '%b') AS month_abbr
                FROM prices_daily
                WHERE eua_eur_t IS NOT NULL
            )
            SELECT month_num, month_abbr,
                   AVG(eua_eur_t) AS avg_eua,
                   STDDEV(log_ret) * SQRT(252) * 100 AS ann_vol_pct,
                   COUNT(*) AS n
            FROM daily_ret
            WHERE log_ret IS NOT NULL
            GROUP BY month_num, month_abbr
            ORDER BY month_num
        """)

        if df is None or len(df) == 0:
            raise HTTPException(status_code=503, detail="No EUA data available")

        monthly = [
            EuaMonthlySeasonalPoint(
                month_num=int(r.month_num),
                month=str(r.month_abbr),
                avg_eua=round(float(r.avg_eua), 2),
                ann_vol_pct=round(float(r.ann_vol_pct), 2),
                n=int(r.n),
            )
            for r in df.itertuples()
        ]

        # Current state
        latest_df = db.query("""
            SELECT price_date, eua_eur_t, MONTH(price_date) AS month_num,
                   LN(eua_eur_t / LAG(eua_eur_t) OVER (ORDER BY price_date)) AS log_ret
            FROM prices_daily
            WHERE eua_eur_t IS NOT NULL
            ORDER BY price_date
        """)

        if latest_df is None or len(latest_df) < 30:
            raise HTTPException(status_code=503, detail="Insufficient data")

        latest = latest_df.iloc[-1]
        rolling_30d = latest_df.tail(30)["log_ret"].dropna()
        roll_vol = float(rolling_30d.std() * np.sqrt(252) * 100) if len(rolling_30d) > 2 else 0.0

        # Days to April 30 (next surrender deadline)
        from datetime import date

        today = date.today()
        # Find next April 30
        apr30 = date(today.year, 4, 30)
        if today > apr30:
            apr30 = date(today.year + 1, 4, 30)
        days_to_surrender = (apr30 - today).days

        historical_avg_vol = float(df["ann_vol_pct"].mean())
        mar_row = df[df["month_num"] == 3]
        historical_march_vol = (
            float(mar_row["ann_vol_pct"].values[0]) if len(mar_row) > 0 else historical_avg_vol
        )

        return EuaSeasonalityResponse(
            monthly=monthly,
            current_month=int(latest.month_num),
            current_eua=round(float(latest.eua_eur_t), 2),
            current_rolling_30d_vol=round(roll_vol, 2),
            days_to_surrender=days_to_surrender,
            surrender_month="Apr",
            historical_march_vol=round(historical_march_vol, 2),
            historical_avg_vol=round(historical_avg_vol, 2),
        )

    return _cached_compute("eua_seasonality", _compute, ttl=3600)


@app.get("/api/prices/us-gas-storage", response_model=UsStorageResponse)
def prices_us_gas_storage():
    """EIA US natural gas storage by region vs 5-year seasonal range.

    Shows the US storage surplus/deficit which is the primary driver of Henry Hub
    prices and hence the transatlantic LNG arbitrage spread (see /api/prices/lng-arb).
    When US storage is above the 5yr average, HH prices are suppressed and the US-EU
    LNG arbitrage widens, incentivizing more US LNG exports to Europe.

    Data: EIA weekly working gas in storage (Form EIA-912), 5 regions (East, Midwest,
    Mountain, South Central, Pacific). The 5yr seasonal range provides context for how unusual
    the current level is relative to the storage cycle.

    The us_storage_* tables hold the five regions AND EIA's own US-48 total, so nothing here
    sums over rows. The totals and the history are the US-48 row: summing the regions would
    also get min5/max5 wrong, since the regions do not hit their extremes in the same year.
    """
    latest_df = db.query("""
        SELECT region, week_date::VARCHAR AS week_date, value_bcf, week_change_bcf, yoy_bcf,
               vs_avg5_bcf, vs_avg5_pct, implied_fill_pct,
               avg5_bcf, min5_bcf, max5_bcf
        FROM us_storage_latest
        ORDER BY region
    """)
    is_total = latest_df["region"] == "US-48" if not latest_df.empty else None
    if is_total is None or not is_total.any():
        raise HTTPException(status_code=503, detail="US storage data unavailable")
    total = latest_df[is_total].iloc[0]

    # Regional breakdown
    regions = [
        UsStorageRegionPoint(
            region=str(r.region),
            value_bcf=round(float(r.value_bcf), 1),
            avg5_bcf=round(float(r.avg5_bcf), 1),
            min5_bcf=round(float(r.min5_bcf), 1),
            max5_bcf=round(float(r.max5_bcf), 1),
            vs_avg5_pct=round(float(r.vs_avg5_pct), 2),
            implied_fill_pct=round(float(r.implied_fill_pct), 2),
        )
        for r in latest_df[~is_total].itertuples()
    ]

    # US-48 over the last 2 years
    hist_df = db.query("""
        SELECT week_date::VARCHAR AS week_date, value_bcf AS total_bcf
        FROM us_storage_history
        WHERE region = 'US-48' AND week_date >= CURRENT_DATE - INTERVAL 2 YEAR
        ORDER BY week_date
    """)
    history = []
    if hist_df is not None and len(hist_df) > 0:
        history = [
            UsStorageHistPoint(week_date=str(r.week_date), total_bcf=round(float(r.total_bcf), 1))
            for r in hist_df.itertuples()
        ]

    # Latest HH price for context
    hh_df = db.query("""
        SELECT hh_usd_mmbtu FROM prices_daily
        WHERE hh_usd_mmbtu IS NOT NULL ORDER BY price_date DESC LIMIT 1
    """)
    hh_price = (
        float(hh_df.iloc[0]["hh_usd_mmbtu"]) if hh_df is not None and len(hh_df) > 0 else None
    )

    # EU side of the transatlantic comparison
    eu_df = db.query("""
        SELECT gas_day::VARCHAR AS gas_day, vs_avg5_pct
        FROM storage_latest
        WHERE country = 'EU' AND vs_avg5_pct IS NOT NULL
        LIMIT 1
    """)
    eu = eu_df.iloc[0] if not eu_df.empty else None

    return UsStorageResponse(
        week_date=str(total["week_date"]),
        total_bcf=round(float(total["value_bcf"]), 1),
        avg5_bcf=round(float(total["avg5_bcf"]), 1),
        min5_bcf=round(float(total["min5_bcf"]), 1),
        max5_bcf=round(float(total["max5_bcf"]), 1),
        vs_avg5_pct=round(float(total["vs_avg5_pct"]), 2),
        implied_fill_pct=round(float(total["implied_fill_pct"]), 2),
        regions=regions,
        history=history,
        hh_usd_mmbtu=round(hh_price, 2) if hh_price is not None else None,
        eu_vs_avg5_pp=round(float(eu["vs_avg5_pct"]), 1) if eu is not None else None,
        eu_gas_day=str(eu["gas_day"]) if eu is not None else None,
    )


@app.get("/api/prices/fuel-switching-eua", response_model=FuelSwitchingEuaResponse)
def prices_fuel_switching_eua():
    """Fuel-switching EUA indicator: the carbon price at which gas and coal are equally competitive.

    CSS = CDS (gas and coal equally economic) when:
        TTF/GAS_EFF + EUA*GAS_EF = coal_eur_mwh/COAL_EFF + EUA*COAL_EF
        EUA_switch = (TTF/0.49 - coal_eur_mwh/0.36) / (COAL_EF - GAS_EF)
                   = (TTF/0.49 - coal_eur_mwh/0.36) / 0.596

    - EUA_actual > EUA_switching: gas is cheaper -> gas marginal (CSS > CDS, FSS > 0)
    - EUA_actual < EUA_switching: coal is cheaper -> coal marginal (CSS < CDS, FSS < 0)
    - The gap (EUA_actual - EUA_switching) is the "EUA premium to fuel switch" and is the
      most direct expression of the EU power sector's fuel-mix regime in carbon-price space.

    Uses pre-computed coal_eur_mwh from spreads_daily (includes EUR/USD FX correction).
    Returns time series from 2021-10 (when EUA data starts) to present.
    """
    from quant_lib.power.spreads import PRESET_MARKET_DATA

    gas, coal = PRESET_MARKET_DATA["gas_ccgt"], PRESET_MARKET_DATA["hard_coal"]
    # Same algebra as the docstring, constants from the preset (0.49, 0.36, 0.96 - 0.3709).
    switch = (
        f"(ttf / {gas.efficiency!r} - coal_eur_mwh / {coal.efficiency!r}) "
        f"/ {coal.ef_t_per_mwh_e - gas.ef_t_per_mwh_e!r}"
    )
    df = db.query(f"""
        SELECT
            price_date,
            eua,
            {switch} AS eua_switching,
            eua - {switch} AS eua_premium
        FROM spreads_daily
        WHERE ttf IS NOT NULL
          AND eua IS NOT NULL
          AND coal_eur_mwh IS NOT NULL
          AND coal_eur_mwh > 0
        ORDER BY price_date
    """)
    if df is None or len(df) < 10:
        raise HTTPException(status_code=503, detail="Insufficient data for fuel-switching EUA")

    def _regime(premium: float) -> str:
        if premium > 2:
            return "gas"
        if premium < -2:
            return "coal"
        return "transition"

    rows = [
        FuelSwitchingEuaPoint(
            date=str(r.price_date),
            eua_actual=round(float(r.eua), 2),
            eua_switching=round(float(r.eua_switching), 2),
            eua_premium=round(float(r.eua_premium), 2),
            regime=_regime(float(r.eua_premium)),
        )
        for r in df.itertuples()
        if _float(r.eua_switching) is not None
    ]

    latest = rows[-1]
    last_90 = rows[-90:] if len(rows) >= 90 else rows
    days_gas = sum(1 for r in last_90 if r.regime == "gas")
    days_coal = sum(1 for r in last_90 if r.regime == "coal")

    return FuelSwitchingEuaResponse(
        rows=rows,
        current_eua_actual=latest.eua_actual,
        current_eua_switching=latest.eua_switching,
        current_eua_premium=latest.eua_premium,
        current_regime=latest.regime,
        eua_gap_to_switch=round(latest.eua_switching - latest.eua_actual, 2),
        days_gas_regime=days_gas,
        days_coal_regime=days_coal,
    )


@app.get("/api/generation/map", response_model=GenMapResponse)
def generation_map(date: date | None = None):
    """Renewable % and fuel summary per bidding zone. ?date=YYYY-MM-DD for historical days."""
    _fuel_select = (
        "solar AS solar_mw, wind AS wind_mw, hydro AS hydro_mw, "
        "gas AS gas_mw, coal AS coal_mw, nuclear AS nuclear_mw, "
        "biomass AS biomass_mw, geothermal AS geothermal_mw, "
        "oil AS oil_mw, other AS other_mw, total_mw"
    )
    if date:
        df = db.query(
            f"""
            SELECT zone, gen_date::VARCHAR AS gen_date, renewable_pct, {_fuel_select}
            FROM generation_daily
            WHERE gen_date = ?
            ORDER BY zone
            """,
            [date],
        )
        if df.empty:
            raise HTTPException(status_code=404, detail=f"No generation data for {date}")
    else:
        df = db.query(f"""
            SELECT zone, gen_date::VARCHAR AS gen_date, renewable_pct, {_fuel_select}
            FROM generation_latest
            ORDER BY zone
        """)
        if df.empty:
            raise HTTPException(status_code=503, detail="generation data not yet available")

    date_range = db.query(
        "SELECT MIN(gen_date)::VARCHAR AS min_date, MAX(gen_date)::VARCHAR AS max_date FROM generation_daily"
    )
    min_date = (
        str(date_range.iloc[0]["min_date"])
        if not date_range.empty and date_range.iloc[0]["min_date"] is not None
        else None
    )
    max_date = (
        str(date_range.iloc[0]["max_date"])
        if not date_range.empty and date_range.iloc[0]["max_date"] is not None
        else None
    )

    as_of = _meta_val("refreshed_at_power")
    zones = [
        GenMapItem(
            zone=str(r.zone),
            gen_date=_iso(r.gen_date),
            renewable_pct=_float(r.renewable_pct),
            solar_mw=_float(r.solar_mw),
            wind_mw=_float(r.wind_mw),
            hydro_mw=_float(r.hydro_mw),
            gas_mw=_float(r.gas_mw),
            coal_mw=_float(r.coal_mw),
            nuclear_mw=_float(r.nuclear_mw),
            biomass_mw=_float(r.biomass_mw),
            geothermal_mw=_float(r.geothermal_mw),
            oil_mw=_float(r.oil_mw),
            other_mw=_float(r.other_mw),
            total_mw=_float(r.total_mw),
        )
        for r in df.itertuples()
    ]
    return GenMapResponse(as_of=as_of, zones=zones, min_date=min_date, max_date=max_date)


_FUEL_COLS = (
    "biomass",
    "coal",
    "gas",
    "geothermal",
    "hydro",
    "nuclear",
    "oil",
    "other",
    "solar",
    "wind",
)


@app.get("/api/generation/zone/{zone_id}", response_model=GenZoneResponse)
def generation_zone(zone_id: str):
    """Hourly fuel mix (last 10 days) and daily renewable trend (2Y) for a zone."""
    zone_id = zone_id.upper()

    latest_df = db.query(
        """
        SELECT gen_date::VARCHAR AS gen_date, renewable_pct, total_mw,
               biomass, coal, gas, geothermal, hydro, nuclear, oil, other, solar, wind
        FROM generation_latest WHERE zone = ?
        """,
        [zone_id],
    )
    if latest_df.empty:
        raise HTTPException(status_code=404, detail=f"Zone {zone_id!r} not found")

    lr = latest_df.iloc[0]
    fuel_vals = {k: (_float(lr[k]) or 0.0) for k in _FUEL_COLS}
    dominant_fuel = max(fuel_vals, key=lambda k: fuel_vals[k]) if fuel_vals else None

    hourly_df = db.query(
        """
        SELECT ts::VARCHAR AS ts, biomass, coal, gas, geothermal, hydro, nuclear, oil, other, solar, wind
        FROM generation_hourly_recent
        WHERE zone = ?
        ORDER BY ts
        """,
        [zone_id],
    )
    hourly = [
        GenHourlyPoint(
            ts=str(r.ts),
            biomass=_float(r.biomass),
            coal=_float(r.coal),
            gas=_float(r.gas),
            geothermal=_float(r.geothermal),
            hydro=_float(r.hydro),
            nuclear=_float(r.nuclear),
            oil=_float(r.oil),
            other=_float(r.other),
            solar=_float(r.solar),
            wind=_float(r.wind),
        )
        for r in (hourly_df.itertuples() if not hourly_df.empty else [])
    ]

    daily_df = db.query(
        """
        SELECT gen_date::VARCHAR AS gen_date, renewable_pct,
               solar, wind, hydro, gas, coal, nuclear, biomass, geothermal, oil, other, total_mw
        FROM generation_daily
        WHERE zone = ? AND gen_date >= current_date - interval '2 years'
        ORDER BY gen_date
        """,
        [zone_id],
    )
    daily = [
        GenDailyPoint(
            gen_date=str(r.gen_date),
            renewable_pct=_float(r.renewable_pct),
            solar=_float(r.solar),
            wind=_float(r.wind),
            hydro=_float(r.hydro),
            gas=_float(r.gas),
            coal=_float(r.coal),
            nuclear=_float(r.nuclear),
            biomass=_float(r.biomass),
            geothermal=_float(r.geothermal),
            oil=_float(r.oil),
            other=_float(r.other),
            total_mw=_float(r.total_mw),
        )
        for r in (daily_df.itertuples() if not daily_df.empty else [])
    ]

    return GenZoneResponse(
        zone=zone_id,
        gen_date=_iso(lr["gen_date"]),
        renewable_pct=_float(lr["renewable_pct"]),
        total_mw=_float(lr["total_mw"]),
        dominant_fuel=dominant_fuel,
        hourly=hourly,
        daily=daily,
    )


def _float(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
        return None if pd.isna(f) else round(f, 4)
    except (TypeError, ValueError):
        return None


@app.get("/api/island/{zone_id}", response_model=IslandResponse)
def island_zone(zone_id: str):
    """Supply mix for a non-interconnected island system (currently FR-COR only).

    These zones have no market price, so this endpoint is what the zone panel shows in
    place of price analytics: subsea cable flow, the local oil fleet that load-follows
    behind it, and cable share of total supply.

    `daily` is padded across the EDF source gap with all-null rows. Do not filter them
    out: they are what stops a chart from drawing a straight line over 19 absent months.
    """
    zone_id = zone_id.upper()

    latest_df = db.query(
        """
        SELECT zone,
               gen_date::VARCHAR   AS gen_date,
               data_start::VARCHAR AS data_start,
               data_end::VARCHAR   AS data_end,
               net_import_mw, local_gen_mw, oil_mw, renewable_mw, total_supply_mw,
               import_share_pct, renewable_share_pct,
               max_import_mw, peak_supply_mw, gap_days
        FROM island_latest
        WHERE zone = ?
        """,
        [zone_id],
    )
    if latest_df.empty:
        raise HTTPException(status_code=404, detail=f"No island data for zone {zone_id!r}")
    lr = latest_df.iloc[0]

    daily_df = db.query(
        """
        SELECT gen_date::VARCHAR AS gen_date,
               net_import_mw, min_import_mw, max_import_mw,
               local_gen_mw, oil_mw, renewable_mw, total_supply_mw,
               import_share_pct, renewable_share_pct
        FROM island_daily
        WHERE zone = ?
        ORDER BY gen_date
        """,
        [zone_id],
    )
    hourly_df = db.query(
        """
        SELECT ts::VARCHAR AS ts, net_import_mw, oil_mw, renewable_mw, total_supply_mw
        FROM island_hourly_recent
        WHERE zone = ?
        ORDER BY ts
        """,
        [zone_id],
    )
    profile_df = db.query(
        """
        SELECT hour, net_import_mw, oil_mw, renewable_mw, import_share_pct, n_days
        FROM island_hourly_profile
        WHERE zone = ?
        ORDER BY hour
        """,
        [zone_id],
    )

    return IslandResponse(
        zone=zone_id,
        gen_date=str(lr["gen_date"]) if lr["gen_date"] is not None else None,
        net_import_mw=_float(lr["net_import_mw"]),
        local_gen_mw=_float(lr["local_gen_mw"]),
        oil_mw=_float(lr["oil_mw"]),
        renewable_mw=_float(lr["renewable_mw"]),
        total_supply_mw=_float(lr["total_supply_mw"]),
        import_share_pct=_float(lr["import_share_pct"]),
        renewable_share_pct=_float(lr["renewable_share_pct"]),
        max_import_mw=_float(lr["max_import_mw"]),
        peak_supply_mw=_float(lr["peak_supply_mw"]),
        data_start=str(lr["data_start"]) if lr["data_start"] is not None else None,
        data_end=str(lr["data_end"]) if lr["data_end"] is not None else None,
        gap_days=int(lr["gap_days"]) if pd.notna(lr["gap_days"]) else None,
        profile_days=(int(profile_df.iloc[0]["n_days"]) if not profile_df.empty else None),
        daily=[
            IslandDailyPoint(
                gen_date=str(r.gen_date),
                net_import_mw=_float(r.net_import_mw),
                min_import_mw=_float(r.min_import_mw),
                max_import_mw=_float(r.max_import_mw),
                local_gen_mw=_float(r.local_gen_mw),
                oil_mw=_float(r.oil_mw),
                renewable_mw=_float(r.renewable_mw),
                total_supply_mw=_float(r.total_supply_mw),
                import_share_pct=_float(r.import_share_pct),
                renewable_share_pct=_float(r.renewable_share_pct),
            )
            for r in (daily_df.itertuples() if not daily_df.empty else [])
        ],
        hourly=[
            IslandHourlyPoint(
                ts=str(r.ts),
                net_import_mw=_float(r.net_import_mw),
                oil_mw=_float(r.oil_mw),
                renewable_mw=_float(r.renewable_mw),
                total_supply_mw=_float(r.total_supply_mw),
            )
            for r in (hourly_df.itertuples() if not hourly_df.empty else [])
        ],
        profile=[
            IslandProfilePoint(
                hour=int(r.hour),
                net_import_mw=_float(r.net_import_mw),
                oil_mw=_float(r.oil_mw),
                renewable_mw=_float(r.renewable_mw),
                import_share_pct=_float(r.import_share_pct),
            )
            for r in (profile_df.itertuples() if not profile_df.empty else [])
        ],
    )


@app.get("/api/generation/zone/{zone_id}/capacity", response_model=GenCapacityResponse)
def generation_zone_capacity(zone_id: str):
    """Daily wind/solar capacity factors for a zone (2Y, rolling on full history).

    CF = daily_avg_mw / installed_mw (ENTSO-E annual snapshot, forward-filled).
    Returns the most recent installed_mw as top-level context stats.
    """
    zone_id = zone_id.upper()
    df = db.query(
        """
        SELECT gen_date::VARCHAR AS gen_date,
               wind_cf, solar_cf,
               wind_mw, solar_mw,
               wind_installed_mw, solar_installed_mw
        FROM capacity_factors_daily
        WHERE zone = ?
          AND gen_date >= current_date - interval '2 years'
        ORDER BY gen_date
        """,
        [zone_id],
    )
    if df.empty:
        raise HTTPException(status_code=404, detail=f"No capacity factor data for zone {zone_id!r}")

    # Most recent installed MW for header stats
    latest = df.iloc[-1]

    daily = [
        CapacityFactorPoint(
            gen_date=str(r.gen_date),
            wind_cf=_float(r.wind_cf),
            solar_cf=_float(r.solar_cf),
            wind_mw=_float(r.wind_mw),
            solar_mw=_float(r.solar_mw),
            wind_installed_mw=_float(r.wind_installed_mw),
            solar_installed_mw=_float(r.solar_installed_mw),
        )
        for r in df.itertuples()
    ]

    return GenCapacityResponse(
        zone=zone_id,
        wind_installed_mw=_float(latest["wind_installed_mw"]),
        solar_installed_mw=_float(latest["solar_installed_mw"]),
        daily=daily,
    )


@app.get("/api/generation/trends", response_model=GenTrendsResponse)
def generation_trends():
    """Annual average renewable % per zone from 2021 onwards.

    Excludes 2020 (only 1 day per zone) and partial years are included as-is.
    Zones sorted descending by their most recent full-year RE%.
    """
    df = db.query("""
        WITH agg AS (
            SELECT zone,
                   YEAR(gen_date) AS year,
                   AVG(renewable_pct) AS renewable_pct,
                   COUNT(*) AS n
            FROM generation_daily
            WHERE renewable_pct IS NOT NULL
              AND YEAR(gen_date) >= 2021
            GROUP BY zone, YEAR(gen_date)
        )
        SELECT zone, year, renewable_pct
        FROM agg
        WHERE n >= 30
        ORDER BY zone, year
    """)

    if df is None or df.empty:
        return GenTrendsResponse(zones=[], years=[], rows=[])

    years_set = sorted(df["year"].unique().tolist())

    # Sort zones by their latest available year's RE%
    latest_re: dict[str, float] = {}
    for r in df.itertuples():
        latest_re[r.zone] = _float(r.renewable_pct) or 0.0
    zones_sorted = sorted(latest_re.keys(), key=lambda z: latest_re[z], reverse=True)

    rows = [
        GenAnnualRow(
            zone=r.zone, year=int(r.year), renewable_pct=round(_float(r.renewable_pct) or 0.0, 1)
        )
        for r in df.itertuples()
    ]

    return GenTrendsResponse(zones=zones_sorted, years=years_set, rows=rows)


@app.get("/api/generation/eu/annual", response_model=EuAnnualFuelResponse)
def generation_eu_annual():
    """EU-aggregate annual average generation mix by fuel type (2021-present).

    Uses AVG(daily_mw) per zone per year then sums across all zones, so mixed
    15-min and hourly resolution in the source data does not inflate totals.
    Excludes 2020 (only 1 day of data for most zones).
    """
    df = db.query("""
        WITH zone_year AS (
            SELECT zone,
                   YEAR(gen_date) AS year,
                   AVG(solar)    AS solar_mw,
                   AVG(wind)     AS wind_mw,
                   AVG(nuclear)  AS nuclear_mw,
                   AVG(hydro)    AS hydro_mw,
                   AVG(gas)      AS gas_mw,
                   AVG(coal)     AS coal_mw,
                   AVG(biomass)  AS biomass_mw,
                   AVG(other)    AS other_mw,
                   COUNT(*)      AS n
            FROM generation_daily
            WHERE YEAR(gen_date) >= 2021
            GROUP BY zone, YEAR(gen_date)
            HAVING COUNT(*) >= 30
        )
        SELECT year,
               SUM(solar_mw)    AS solar_mw,
               SUM(wind_mw)     AS wind_mw,
               SUM(nuclear_mw)  AS nuclear_mw,
               SUM(hydro_mw)    AS hydro_mw,
               SUM(gas_mw)      AS gas_mw,
               SUM(coal_mw)     AS coal_mw,
               SUM(biomass_mw)  AS biomass_mw,
               SUM(other_mw)    AS other_mw,
               COUNT(DISTINCT zone) AS zones
        FROM zone_year
        GROUP BY year
        ORDER BY year
    """)

    if df is None or df.empty:
        return EuAnnualFuelResponse(rows=[])

    rows = [
        EuAnnualFuelRow(
            year=int(r.year),
            solar_mw=round(_float(r.solar_mw) or 0.0, 0),
            wind_mw=round(_float(r.wind_mw) or 0.0, 0),
            nuclear_mw=round(_float(r.nuclear_mw) or 0.0, 0),
            hydro_mw=round(_float(r.hydro_mw) or 0.0, 0),
            gas_mw=round(_float(r.gas_mw) or 0.0, 0),
            coal_mw=round(_float(r.coal_mw) or 0.0, 0),
            biomass_mw=round(_float(r.biomass_mw) or 0.0, 0),
            other_mw=round(_float(r.other_mw) or 0.0, 0),
            zones=int(r.zones),
        )
        for r in df.itertuples()
    ]
    return EuAnnualFuelResponse(rows=rows)


@app.get("/api/generation/eu/monthly", response_model=GenMonthlyResponse)
def generation_eu_monthly():
    """EU-aggregate monthly renewable % and fuel breakdown (Jan 2021 to present).

    Uses zone-average daily MW then sums across zones, then expresses each fuel
    as a share of total generation. Includes months with >=20 zone-days of data.
    """
    df = db.query("""
        WITH zone_month AS (
            SELECT zone,
                   YEAR(gen_date)  AS year,
                   MONTH(gen_date) AS month,
                   AVG(solar)     AS solar_mw,
                   AVG(wind)      AS wind_mw,
                   AVG(nuclear)   AS nuclear_mw,
                   AVG(hydro)     AS hydro_mw,
                   AVG(gas)       AS gas_mw,
                   AVG(coal)      AS coal_mw,
                   AVG(biomass)   AS biomass_mw,
                   AVG(other)     AS other_mw,
                   COUNT(*)       AS n_days
            FROM generation_daily
            WHERE YEAR(gen_date) >= 2021 AND total_mw > 0
            GROUP BY zone, YEAR(gen_date), MONTH(gen_date)
            HAVING COUNT(*) >= 15
        ),
        monthly_agg AS (
            SELECT year, month,
                   SUM(solar_mw)   AS solar,
                   SUM(wind_mw)    AS wind,
                   SUM(nuclear_mw) AS nuclear,
                   SUM(hydro_mw)   AS hydro,
                   SUM(gas_mw)     AS gas,
                   SUM(coal_mw)    AS coal,
                   SUM(biomass_mw) AS biomass,
                   SUM(other_mw)   AS other,
                   COUNT(DISTINCT zone) AS n_zones
            FROM zone_month
            GROUP BY year, month
            HAVING COUNT(DISTINCT zone) >= 5
        )
        SELECT year, month, n_zones,
               solar + wind + hydro + biomass AS renewables,
               solar, wind, nuclear, gas, coal,
               solar + wind + nuclear + hydro + gas + coal + biomass + other AS total
        FROM monthly_agg
        ORDER BY year, month
    """)
    if df is None or df.empty:
        return GenMonthlyResponse(rows=[])

    def pct(num, denom):
        if num is None or denom is None or denom == 0:
            return None
        return round(float(num) / float(denom) * 100, 1)

    rows = [
        GenMonthlyRow(
            year=int(r.year),
            month=int(r.month),
            renewable_pct=pct(r.renewables, r.total),
            solar_pct=pct(r.solar, r.total),
            wind_pct=pct(r.wind, r.total),
            nuclear_pct=pct(r.nuclear, r.total),
            gas_pct=pct(r.gas, r.total),
            coal_pct=pct(r.coal, r.total),
            n_zones=int(r.n_zones),
        )
        for r in df.itertuples()
    ]
    return GenMonthlyResponse(rows=rows)


# The newest day that is a picture of Europe: zones reporting at least 90% of the installed wind
# and solar seen in the last 30 days. MAX(gen_date) alone is the day of the fastest zone, which is
# Corsica (30 MW of wind): "EU wind 0%, 0 GW installed" on 2026-12-17.
_CF_LATEST_CTE = """
    latest AS (
        SELECT MAX(gen_date) AS d FROM (
            SELECT gen_date, mw, MAX(mw) OVER () AS full_mw FROM (
                SELECT gen_date,
                       SUM(CASE WHEN wind_mw IS NULL THEN 0 ELSE COALESCE(wind_installed_mw, 0) END
                           + CASE WHEN solar_mw IS NULL THEN 0
                                  ELSE COALESCE(solar_installed_mw, 0) END) AS mw
                FROM capacity_factors_daily
                WHERE gen_date >= (SELECT MAX(gen_date) FROM capacity_factors_daily)
                                  - INTERVAL 30 DAYS
                GROUP BY gen_date
            )
        ) WHERE mw >= 0.9 * full_mw
    )
"""


@app.get("/api/generation/eu/cf-latest", response_model=EuCfLatestResponse)
def generation_eu_cf_latest():
    """EU-aggregate wind and solar capacity factor for the most recent day, with same-month 5yr avg and percentile rank."""
    today_df = db.query(f"""
        WITH {_CF_LATEST_CTE}
        SELECT
            gen_date::VARCHAR AS gen_date,
            SUM(wind_mw) / NULLIF(SUM(wind_installed_mw) FILTER (WHERE wind_mw IS NOT NULL), 0) AS wind_cf,
            SUM(solar_mw) / NULLIF(SUM(solar_installed_mw) FILTER (WHERE solar_mw IS NOT NULL), 0) AS solar_cf,
            SUM(wind_installed_mw) / 1e3  AS wind_installed_gw,
            SUM(solar_installed_mw) / 1e3 AS solar_installed_gw
        FROM capacity_factors_daily, latest
        WHERE gen_date = latest.d AND wind_installed_mw > 0
        GROUP BY gen_date
    """)
    if today_df is None or today_df.empty:
        return EuCfLatestResponse(
            gen_date=None,
            wind_cf=None,
            solar_cf=None,
            wind_installed_gw=None,
            solar_installed_gw=None,
            wind_cf_month_avg=None,
            solar_cf_month_avg=None,
            wind_cf_month_pct_rank=None,
            solar_cf_month_pct_rank=None,
        )

    r = today_df.iloc[0]
    gen_date = str(r["gen_date"])
    wind_cf = _float(r["wind_cf"])
    solar_cf = _float(r["solar_cf"])
    current_month = int(gen_date[5:7])

    hist_df = db.query(
        """
        WITH daily_eu AS (
            SELECT
                gen_date,
                SUM(wind_mw) / NULLIF(SUM(wind_installed_mw) FILTER (WHERE wind_mw IS NOT NULL), 0) AS wind_cf,
                SUM(solar_mw) / NULLIF(SUM(solar_installed_mw) FILTER (WHERE solar_mw IS NOT NULL), 0) AS solar_cf
            FROM capacity_factors_daily
            WHERE wind_installed_mw > 0
              AND YEAR(gen_date) >= 2021
              AND YEAR(gen_date) < YEAR(CURRENT_DATE)
            GROUP BY gen_date
        )
        SELECT
            AVG(CASE WHEN MONTH(gen_date) = ? THEN wind_cf END)  AS wind_avg,
            AVG(CASE WHEN MONTH(gen_date) = ? THEN solar_cf END) AS solar_avg,
            COUNT(CASE WHEN MONTH(gen_date) = ? THEN 1 END) AS n
        FROM daily_eu
    """,
        [current_month, current_month, current_month],
    )

    rank_df = db.query(
        """
        WITH daily_eu AS (
            SELECT
                gen_date,
                SUM(wind_mw) / NULLIF(SUM(wind_installed_mw) FILTER (WHERE wind_mw IS NOT NULL), 0) AS wind_cf,
                SUM(solar_mw) / NULLIF(SUM(solar_installed_mw) FILTER (WHERE solar_mw IS NOT NULL), 0) AS solar_cf
            FROM capacity_factors_daily
            WHERE wind_installed_mw > 0
              AND YEAR(gen_date) >= 2021
              AND YEAR(gen_date) < YEAR(CURRENT_DATE)
              AND MONTH(gen_date) = ?
            GROUP BY gen_date
        )
        SELECT
            PERCENT_RANK() OVER (ORDER BY wind_cf) AS wind_rank,
            PERCENT_RANK() OVER (ORDER BY solar_cf) AS solar_rank,
            wind_cf, solar_cf
        FROM daily_eu
        ORDER BY ABS(wind_cf - ?) + ABS(solar_cf - ?) LIMIT 1
    """,
        [current_month, wind_cf or 0.0, solar_cf or 0.0],
    )

    wind_avg = (
        _float(hist_df.iloc[0]["wind_avg"]) if hist_df is not None and not hist_df.empty else None
    )
    solar_avg = (
        _float(hist_df.iloc[0]["solar_avg"]) if hist_df is not None and not hist_df.empty else None
    )
    wind_rank = (
        _float(rank_df.iloc[0]["wind_rank"]) if rank_df is not None and not rank_df.empty else None
    )
    solar_rank = (
        _float(rank_df.iloc[0]["solar_rank"]) if rank_df is not None and not rank_df.empty else None
    )

    return EuCfLatestResponse(
        gen_date=gen_date,
        wind_cf=round(wind_cf * 100, 1) if wind_cf is not None else None,
        solar_cf=round(solar_cf * 100, 1) if solar_cf is not None else None,
        wind_installed_gw=round(_float(r["wind_installed_gw"]) or 0.0, 0),
        solar_installed_gw=round(_float(r["solar_installed_gw"]) or 0.0, 0),
        wind_cf_month_avg=round(wind_avg * 100, 1) if wind_avg is not None else None,
        solar_cf_month_avg=round(solar_avg * 100, 1) if solar_avg is not None else None,
        wind_cf_month_pct_rank=round((wind_rank or 0.0) * 100, 0),
        solar_cf_month_pct_rank=round((solar_rank or 0.0) * 100, 0),
    )


@app.get("/api/generation/zones/cf", response_model=ZoneCfResponse)
def generation_zones_cf():
    """Per-zone wind and solar capacity factor for the most recent date with data."""
    df = db.query(f"""
        WITH {_CF_LATEST_CTE}
        SELECT c.zone,
               c.gen_date::VARCHAR AS gen_date,
               c.wind_cf,
               c.solar_cf,
               c.wind_installed_mw,
               c.solar_installed_mw
        FROM capacity_factors_daily c
        JOIN latest ON c.gen_date = latest.d
        WHERE c.wind_installed_mw > 0 OR c.solar_installed_mw > 0
        ORDER BY (c.wind_cf * c.wind_installed_mw + c.solar_cf * c.solar_installed_mw)
               / NULLIF(c.wind_installed_mw + c.solar_installed_mw, 0) DESC
    """)
    if df is None or df.empty:
        return ZoneCfResponse(gen_date=None, rows=[])
    gen_date = str(df.iloc[0]["gen_date"])
    rows = [
        ZoneCfRow(
            zone=str(r["zone"]),
            gen_date=str(r["gen_date"]),
            wind_cf=round(_float(r["wind_cf"]) * 100, 1)
            if _float(r["wind_cf"]) is not None
            else None,
            solar_cf=round(_float(r["solar_cf"]) * 100, 1)
            if _float(r["solar_cf"]) is not None
            else None,
            wind_installed_mw=_float(r["wind_installed_mw"]),
            solar_installed_mw=_float(r["solar_installed_mw"]),
        )
        for _, r in df.iterrows()
    ]
    return ZoneCfResponse(gen_date=gen_date, rows=rows)


@app.get("/api/generation/eu/price-re", response_model=EuPriceReResponse)
def generation_eu_price_re():
    """EU daily average power price vs EU renewable penetration (merit order effect).

    Simple average across all zones with >=10 zones reporting that day. A day is left out when the
    zones whose generation is not fully published usually make more than 2% of the total.
    RE% = (wind + solar + hydro) / total, weighted by each zone's total_mw.
    """
    df = db.query("""
        WITH power_avg AS (
            SELECT price_date,
                   AVG(base_eur) AS eu_avg_eur
            FROM power_daily
            WHERE base_eur IS NOT NULL
            GROUP BY price_date
            HAVING COUNT(DISTINCT zone) >= 10
        ),
        usual AS (
            SELECT zone, AVG(total_mw) AS usual_mw FROM generation_daily GROUP BY zone
        ),
        gen_re AS (
            SELECT gen_date,
                   SUM(wind + solar + hydro) FILTER (WHERE total_mw IS NOT NULL)
                       / NULLIF(SUM(total_mw), 0) * 100 AS re_pct
            FROM generation_daily JOIN usual USING (zone)
            GROUP BY gen_date
            HAVING COUNT(DISTINCT zone) >= 10
               AND COALESCE(SUM(usual_mw) FILTER (WHERE total_mw IS NULL), 0)
                   <= 0.02 * SUM(usual_mw)
        )
        SELECT p.price_date::VARCHAR AS price_date,
               p.eu_avg_eur,
               g.re_pct
        FROM power_avg p
        JOIN gen_re g ON g.gen_date = p.price_date
        ORDER BY p.price_date
    """)
    if df is None or df.empty:
        return EuPriceReResponse(rows=[])
    rows = [
        EuPriceRePoint(
            price_date=str(r["price_date"]),
            eu_avg_eur=round(_float(r["eu_avg_eur"]) or 0.0, 1),
            re_pct=round(_float(r["re_pct"]) or 0.0, 1),
        )
        for _, r in df.iterrows()
    ]
    return EuPriceReResponse(rows=rows)


@app.get("/api/generation/eu/carbon-intensity", response_model=EuCiDailyResponse)
def generation_eu_carbon_intensity():
    """EU-aggregate daily carbon intensity (gCO2/kWh) plus RE% and fossil% for the last 2 years.

    Uses standard IPCC emission factors (gCO2/kWh): coal=820, gas=490, oil=650.
    Only dates with >=5 reporting zones included to avoid incomplete aggregates, and not those where
    the zones whose generation is not fully published usually make more than 2% of the total.
    """
    df = db.query("""
        WITH usual AS (
            SELECT zone, AVG(total_mw) AS usual_mw FROM generation_daily GROUP BY zone
        ),
        unknown AS (
            SELECT gen_date
            FROM generation_daily JOIN usual USING (zone)
            GROUP BY gen_date
            HAVING SUM(usual_mw) FILTER (WHERE total_mw IS NULL) > 0.02 * SUM(usual_mw)
        ),
        daily_eu AS (
            SELECT gen_date,
                SUM(coal * 820 + gas * 490 + oil * 650) / NULLIF(SUM(total_mw), 0) AS ci,
                SUM(solar + wind + hydro + biomass) / NULLIF(SUM(total_mw), 0) * 100 AS re_pct,
                SUM(coal + gas + oil) / NULLIF(SUM(total_mw), 0) * 100 AS fossil_pct,
                COUNT(DISTINCT zone) AS n_zones
            FROM generation_daily
            WHERE total_mw > 0 AND gen_date >= CURRENT_DATE - INTERVAL '2 years'
              AND gen_date NOT IN (SELECT gen_date FROM unknown)
            GROUP BY gen_date
            HAVING COUNT(DISTINCT zone) >= 5
        )
        SELECT gen_date::VARCHAR AS gen_date,
               ROUND(ci, 1) AS ci,
               ROUND(re_pct, 1) AS re_pct,
               ROUND(fossil_pct, 1) AS fossil_pct
        FROM daily_eu
        ORDER BY gen_date
    """)
    if df is None or df.empty:
        return EuCiDailyResponse(rows=[])

    rows = [
        EuCiDailyPoint(
            gen_date=str(r.gen_date),
            ci_gco2_kwh=_float(r.ci),
            re_pct=_float(r.re_pct),
            fossil_pct=_float(r.fossil_pct),
        )
        for r in df.itertuples()
    ]
    return EuCiDailyResponse(rows=rows)


@app.get("/api/imbalance", response_model=ImbalanceResponse)
def imbalance():
    """German reBAP imbalance settlement price: latest snapshot, 10-day 15-min series, 2Y daily aggs."""
    as_of = _meta_val("refreshed_at_imbalance")

    latest_df = db.query("SELECT * FROM imbalance_latest LIMIT 1")
    latest = None
    if not latest_df.empty:
        r = latest_df.iloc[0]
        latest = ImbalanceLatest(
            current_ts=str(r["current_ts"]),
            rebap_eur_mwh=_float(r["rebap_eur_mwh"]),
            today_mean=_float(r["today_mean"]),
            today_min=_float(r["today_min"]),
            today_max=_float(r["today_max"]),
        )

    recent_df = db.query(
        "SELECT ts::VARCHAR AS ts, rebap_eur_mwh FROM imbalance_recent ORDER BY ts"
    )
    recent = [
        ImbalanceRecentPoint(ts=str(r.ts), rebap_eur_mwh=_float(r.rebap_eur_mwh))
        for r in recent_df.itertuples()
    ]

    daily_df = db.query(
        "SELECT price_date::VARCHAR AS price_date, mean_eur, min_eur, max_eur FROM imbalance_daily ORDER BY price_date"
    )
    daily = [
        ImbalanceDailyPoint(
            price_date=str(r.price_date),
            mean_eur=_float(r.mean_eur),
            min_eur=_float(r.min_eur),
            max_eur=_float(r.max_eur),
        )
        for r in daily_df.itertuples()
    ]

    return ImbalanceResponse(as_of=as_of, latest=latest, recent=recent, daily=daily)


@app.get("/api/imbalance/estimate", response_model=ImbalanceEstimateResponse)
def imbalance_estimate():
    """The TSOs' estimate of the reBAP: yesterday's and today's quarter-hours, the days not settled yet, the gap by year.

    ``rows`` come from the recorder's file, minutes old, the rest from the snapshot. ``polled_at``
    is None when the file is missing or unreadable.
    """
    latest = imb_est.read_latest(imbalance_estimate_path()) or {"polled_at": None, "rows": []}
    daily = db.query(
        "SELECT price_date::VARCHAR AS price_date, mean_eur, n FROM imbalance_estimate_daily ORDER BY price_date"
    )
    gap = db.query("SELECT * FROM imbalance_estimate_gap ORDER BY scope, year DESC")
    return ImbalanceEstimateResponse(
        polled_at=latest["polled_at"],
        rows=[
            ImbalanceEstimatePoint(ts=ts, est_eur_mwh=eur, status=status)
            for ts, eur, status in latest["rows"]
        ],
        daily=[ImbalanceEstimateDay(**r) for r in daily.to_dict("records")],
        gap=[ImbalanceEstimateGap(**r) for r in gap.to_dict("records")],
        build_error=_meta_val("imbalance_estimate_build_error") or None,
    )


@app.get("/api/imbalance/profile", response_model=ImbalanceProfileResponse)
def imbalance_profile():
    """90-day average reBAP profile by CET hour (0-23): avg/p25/p75/neg_pct."""
    df = db.query(
        "SELECT hour, avg_eur, p25_eur, p75_eur, neg_pct FROM imbalance_hourly_profile ORDER BY hour"
    )
    if df is None or df.empty:
        return ImbalanceProfileResponse(days=90, rows=[])
    rows = [
        ImbalanceHourlyPoint(
            hour=int(r.hour),
            avg_eur=_float(r.avg_eur),
            p25_eur=_float(r.p25_eur),
            p75_eur=_float(r.p75_eur),
            neg_pct=_float(r.neg_pct),
        )
        for r in df.itertuples()
    ]
    return ImbalanceProfileResponse(days=90, rows=rows)


@app.get("/api/imbalance/monthly", response_model=ImbalanceMonthlyResponse)
def imbalance_monthly():
    """Monthly reBAP statistics for YoY comparison (year, month, avg/p25/p75/neg_pct)."""
    df = db.query(
        """
        SELECT
            CAST(EXTRACT('year' FROM price_date) AS INTEGER) AS year,
            CAST(EXTRACT('month' FROM price_date) AS INTEGER) AS month,
            ROUND(AVG(mean_eur), 1) AS avg_eur,
            ROUND(PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY mean_eur), 1) AS p25_eur,
            ROUND(PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY mean_eur), 1) AS p75_eur,
            ROUND(100.0 * SUM(CASE WHEN mean_eur < 0 THEN 1 ELSE 0 END) / COUNT(*), 1) AS neg_pct,
            CAST(COUNT(*) AS INTEGER) AS n_days
        FROM imbalance_daily
        WHERE mean_eur IS NOT NULL
        GROUP BY year, month
        ORDER BY year, month
        """
    )
    if df is None or df.empty:
        return ImbalanceMonthlyResponse(rows=[])
    rows = [
        ImbalanceMonthlyRow(
            year=int(r.year),
            month=int(r.month),
            avg_eur=_float(r.avg_eur),
            p25_eur=_float(r.p25_eur),
            p75_eur=_float(r.p75_eur),
            neg_pct=_float(r.neg_pct),
            n_days=int(r.n_days),
        )
        for r in df.itertuples()
    ]
    return ImbalanceMonthlyResponse(rows=rows)


@app.get("/api/imbalance/dispatch", response_model=BatteryResponse)
def imbalance_dispatch():
    """Oracle battery dispatch for trailing 30 days of reBAP prices (1 MW / 2 MWh)."""
    hourly_df = db.query(
        "SELECT ts::VARCHAR AS ts, rebap_price, charge_mw, discharge_mw, soc_mwh, cumulative_pnl_eur "
        "FROM battery_dispatch_recent ORDER BY ts"
    )
    summary_df = db.query("SELECT key, value FROM battery_summary")

    hourly = [
        BatteryHourlyPoint(
            ts=str(r.ts),
            rebap_price=_float(r.rebap_price),
            charge_mw=_float(r.charge_mw),
            discharge_mw=_float(r.discharge_mw),
            soc_mwh=_float(r.soc_mwh),
            cumulative_pnl_eur=_float(r.cumulative_pnl_eur),
        )
        for r in hourly_df.itertuples()
    ]

    summary = None
    if not summary_df.empty:
        kv = dict(zip(summary_df["key"], summary_df["value"], strict=True))
        summary = BatterySummary(
            total_pnl_eur=float(kv["total_pnl_eur"]) if "total_pnl_eur" in kv else None,
            n_charge_hours=int(kv["n_charge_hours"]) if "n_charge_hours" in kv else None,
            n_discharge_hours=int(kv["n_discharge_hours"]) if "n_discharge_hours" in kv else None,
            avg_spread_captured_eur=float(kv["avg_spread_captured_eur"])
            if "avg_spread_captured_eur" in kv
            else None,
            avg_buy_price_eur=float(kv["avg_buy_price_eur"]) if "avg_buy_price_eur" in kv else None,
            avg_sell_price_eur=float(kv["avg_sell_price_eur"])
            if "avg_sell_price_eur" in kv
            else None,
            trailing_days=int(kv["trailing_days"]) if "trailing_days" in kv else None,
            days_failed=int(kv["days_failed"]) if "days_failed" in kv else None,
        )

    return BatteryResponse(
        as_of=_meta_val("refreshed_at_imbalance"),
        summary=summary,
        hourly=hourly,
    )


@app.get("/api/imbalance/signal", response_model=RebapSignalResponse)
def imbalance_signal():
    """Walk-forward OLS reBAP excess-vs-trend signal.

    Features (all in the D-1 gate-closure information set):
      wind_fc_d      D DA wind forecast (published D-1)
      rebap_dev_lag1 D-1 deviation of reBAP from its 5-day trailing mean
      nrv_dev_lag1   D-1 deviation of NRV-Saldo from its 5-day trailing mean

    Walk-forward OLS (252-day window, 1-day OOS), P&L net of 2 EUR/MWh round-trip cost,
    booked on the excess (not the level) - see `analytics.imbalance.build_rebap_signal`. Frozen
    by the refresh job.
    """
    result, meta = _frozen("frozen_rebap_signal", "")
    if not result:
        raise _frozen_unavailable("reBAP signal")

    def perf(d):
        return RebapSignalPerfBlock(
            sharpe=d.get("sharpe"),
            cum_pnl=d["cum_pnl"],
            max_dd_eur=d["max_dd_eur"],
        )

    def coef_stab(d):
        return RebapCoefStability(mean=d["mean"], std=d["std"], cv=d.get("cv"))

    c = result["coef"]
    return RebapSignalResponse(
        as_of=meta["as_of"],
        built_at=meta["built_at"],
        n_oos=result["n_oos"],
        accuracy_pct=result["accuracy_pct"],
        naive_accuracy_pct=result["naive_accuracy_pct"],
        weekday_accuracy_pct=result["weekday_accuracy_pct"],
        naive_pos_rate_pct=result["naive_pos_rate_pct"],
        cost_per_mwh=result["cost_per_mwh"],
        model=perf(result["model"]),
        naive_excess=perf(result["naive_excess"]),
        structural_long=perf(result["structural_long"]),
        coef=RebapSignalCoef(
            wind_fc_d=coef_stab(c["wind_fc_d"]),
            rebap_dev_lag1=coef_stab(c["rebap_dev_lag1"]),
            nrv_dev_lag1=coef_stab(c["nrv_dev_lag1"]),
        ),
        equity_curve=[RebapEquityPoint(**p) for p in result["equity_curve"]],
        signal_today=RebapSignalToday(**result["signal_today"])
        if result.get("signal_today")
        else None,
    )


@app.get("/api/generation/eu/hourly", response_model=EuGenHourlyResponse)
def generation_eu_hourly():
    """EU-34 aggregate generation by fuel type, last 48h at hourly resolution.

    Averages 15-min actuals per zone per hour then sums across zones.
    Only hours with >= 28 zones reporting are included (filters early/late incomplete hours), and
    not those where the zones with an unpublished fuel usually make more than 2% of the total. The
    48 hours end at the last hour kept.
    """
    df = db.query("""
        WITH hourly_zone AS (
            SELECT zone,
                   DATE_TRUNC('hour', ts AT TIME ZONE 'UTC') AS hour_utc,
                   AVG(wind)     AS wind,
                   AVG(solar)    AS solar,
                   AVG(hydro)    AS hydro,
                   AVG(nuclear)  AS nuclear,
                   AVG(gas)      AS gas,
                   AVG(coal)     AS coal,
                   AVG(biomass)  AS biomass,
                   AVG(geothermal + oil + other) AS other
            FROM generation_hourly_recent
            GROUP BY zone, DATE_TRUNC('hour', ts AT TIME ZONE 'UTC')
        ),
        usual AS (
            SELECT zone, AVG(total_mw) AS usual_mw FROM generation_daily GROUP BY zone
        ),
        totals AS (
            SELECT h.*, usual_mw,
                   wind + solar + hydro + nuclear + gas + coal + biomass + other AS total
            FROM hourly_zone h LEFT JOIN usual USING (zone)
        ),
        complete AS (
            SELECT hour_utc
            FROM totals
            GROUP BY hour_utc
            HAVING COUNT(DISTINCT zone) >= 28
               AND COALESCE(SUM(usual_mw) FILTER (WHERE total IS NULL), 0) <= 0.02 * SUM(usual_mw)
        )
        SELECT STRFTIME(hour_utc, '%Y-%m-%dT%H:00Z') AS ts,
               ROUND(SUM(wind), 0)     AS wind,
               ROUND(SUM(solar), 0)    AS solar,
               ROUND(SUM(hydro), 0)    AS hydro,
               ROUND(SUM(nuclear), 0)  AS nuclear,
               ROUND(SUM(gas), 0)      AS gas,
               ROUND(SUM(coal), 0)     AS coal,
               ROUND(SUM(biomass), 0)  AS biomass,
               ROUND(SUM(other), 0)    AS other_fuel,
               COUNT(DISTINCT zone)    AS n_zones
        FROM hourly_zone
        WHERE hour_utc IN (SELECT hour_utc FROM complete)
          AND hour_utc > (SELECT MAX(hour_utc) - INTERVAL 48 HOURS FROM complete)
        GROUP BY hour_utc
        ORDER BY hour_utc
    """)
    if df is None or df.empty:
        return EuGenHourlyResponse(rows=[])
    rows = [
        EuGenHourlyPoint(
            ts=str(r.ts),
            wind=_float(r.wind),
            solar=_float(r.solar),
            hydro=_float(r.hydro),
            nuclear=_float(r.nuclear),
            gas=_float(r.gas),
            coal=_float(r.coal),
            biomass=_float(r.biomass),
            other_fuel=_float(r.other_fuel),
            n_zones=int(r.n_zones) if r.n_zones is not None else None,
        )
        for r in df.itertuples()
    ]
    return EuGenHourlyResponse(rows=rows)


@app.get("/api/power/hourly-profile-eu", response_model=EuDuckCurveResponse)
def power_hourly_profile_eu():
    """EU aggregate hourly price profile (30-day trailing average across all 34 zones)."""
    df = db.query("""
        SELECT hour,
               ROUND(AVG(avg_eur), 1)  AS avg_eur,
               ROUND(AVG(p25_eur), 1)  AS p25_eur,
               ROUND(AVG(p75_eur), 1)  AS p75_eur,
               ROUND(AVG(neg_pct), 1)  AS neg_pct,
               COUNT(DISTINCT zone)    AS n_zones
        FROM power_hourly_profiles
        GROUP BY hour
        ORDER BY hour
    """)
    if df is None or df.empty:
        return EuDuckCurveResponse(rows=[])
    rows = [
        EuDuckCurvePoint(
            hour=int(r.hour),
            avg_eur=_float(r.avg_eur),
            p25_eur=_float(r.p25_eur),
            p75_eur=_float(r.p75_eur),
            neg_pct=_float(r.neg_pct),
            n_zones=int(r.n_zones) if r.n_zones is not None else None,
        )
        for r in df.itertuples()
    ]
    return EuDuckCurveResponse(rows=rows)


@app.get("/api/generation/capacity-annual", response_model=CapacityAnnualResponse)
def generation_capacity_annual():
    """EU-27 aggregate installed wind + solar capacity by year (GW).

    The newest year is left out until the zones that have reported in it hold nearly all of the
    capacity of the year before: on 1 January a few islands alone would read as a collapse.
    """
    df = db.query("""
        SELECT zone,
               YEAR(gen_date) AS yr,
               FIRST(wind_installed_mw  ORDER BY gen_date) AS wind_mw,
               FIRST(solar_installed_mw ORDER BY gen_date) AS solar_mw
        FROM capacity_factors_daily
        GROUP BY zone, YEAR(gen_date)
    """)
    if df is None or df.empty:
        return CapacityAnnualResponse(rows=[])
    newest = df["yr"].max()
    before = df[df["yr"] == newest - 1].set_index("zone")[["wind_mw", "solar_mw"]].sum(axis=1)
    reported = before[before.index.isin(df.loc[df["yr"] == newest, "zone"])]
    if reported.sum() < 0.95 * before.sum():
        df = df[df["yr"] < newest]
    rows = [
        CapacityAnnualRow(
            yr=int(yr),
            wind_gw=round(float(d["wind_mw"].sum()) / 1000, 1),
            solar_gw=round(float(d["solar_mw"].sum()) / 1000, 1),
            n_zones=len(d),
        )
        for yr, d in df.groupby("yr")
    ]
    return CapacityAnnualResponse(rows=rows)


@app.get("/api/power/neg-hours-monthly", response_model=NegHoursMonthlyResponse)
def power_neg_hours_monthly():
    """Monthly negative price hour % for ES, FR, DE-LU, NL and EU average."""
    df = db.query("""
        SELECT DATE_TRUNC('month', price_date)::DATE::VARCHAR AS month,
               ROUND(AVG(neg_hours) / 24.0 * 100, 1)                                      AS eu_avg,
               ROUND(AVG(CASE WHEN zone = 'ES'    THEN neg_hours END) / 24.0 * 100, 1)    AS es,
               ROUND(AVG(CASE WHEN zone = 'FR'    THEN neg_hours END) / 24.0 * 100, 1)    AS fr,
               ROUND(AVG(CASE WHEN zone = 'DE-LU' THEN neg_hours END) / 24.0 * 100, 1)    AS de,
               ROUND(AVG(CASE WHEN zone = 'NL'    THEN neg_hours END) / 24.0 * 100, 1)    AS nl
        FROM power_daily
        GROUP BY DATE_TRUNC('month', price_date)
        ORDER BY 1
    """)
    if df is None or df.empty:
        return NegHoursMonthlyResponse(rows=[])
    rows = [
        NegHoursMonthlyRow(
            month=str(r.month)[:7],
            eu_avg=_float(r.eu_avg),
            es=_float(r.es),
            fr=_float(r.fr),
            de=_float(r.de),
            nl=_float(r.nl),
        )
        for r in df.itertuples()
    ]
    return NegHoursMonthlyResponse(rows=rows)


@app.get("/api/power/neg-hours-zones", response_model=NegHoursZoneResponse)
def power_neg_hours_zones():
    """30-day negative price hour % for every zone, ranked descending."""
    df = db.query("""
        SELECT zone,
               ROUND(AVG(neg_hours) / 24.0 * 100, 1) AS neg_pct_30d,
               COUNT(*) AS n_days
        FROM power_daily
        WHERE price_date >= (SELECT MAX(price_date) - INTERVAL 30 DAYS FROM power_daily)
        GROUP BY zone
        ORDER BY neg_pct_30d DESC
    """)
    if df is None or df.empty:
        return NegHoursZoneResponse(window_days=30, rows=[])
    rows = [
        NegHoursZoneRow(
            zone=str(r.zone),
            neg_pct_30d=float(r.neg_pct_30d),
            n_days=int(r.n_days),
        )
        for r in df.itertuples()
    ]
    return NegHoursZoneResponse(window_days=30, rows=rows)


@app.get("/api/generation/zone-price-re-corr", response_model=ZonePriceReCorrResponse)
def generation_zone_price_re_corr():
    """Per-zone Pearson correlation of daily base price vs renewable %, trailing 365 days."""
    df = db.query("""
        SELECT pd.zone,
               ROUND(CORR(gd.renewable_pct, pd.base_eur)::REAL, 3) AS corr,
               ROUND(AVG(pd.base_eur)::REAL, 1)                     AS avg_price_eur,
               ROUND(AVG(gd.renewable_pct)::REAL, 1)                AS avg_re_pct,
               COUNT(*)::INT                                         AS n_days
        FROM power_daily pd
        JOIN generation_daily gd ON pd.zone = gd.zone AND pd.price_date = gd.gen_date
        WHERE pd.price_date >= (SELECT MAX(price_date) FROM power_daily) - INTERVAL 365 DAYS
        GROUP BY pd.zone
        HAVING COUNT(*) > 100
        ORDER BY corr
    """)
    if df is None or df.empty:
        return ZonePriceReCorrResponse(window_days=365, rows=[])
    rows = [
        ZonePriceReCorrRow(
            zone=str(r.zone),
            corr=float(r.corr),
            avg_price_eur=float(r.avg_price_eur),
            avg_re_pct=float(r.avg_re_pct),
            n_days=int(r.n_days),
        )
        for r in df.itertuples()
    ]
    return ZonePriceReCorrResponse(window_days=365, rows=rows)


@app.get("/api/generation/eu/monthly-fuel-mix", response_model=MonthlyFuelMixResponse)
def generation_eu_monthly_fuel_mix():
    """EU-34 monthly average fuel share (%) across all years with data, for seasonality view."""
    df = db.query("""
        SELECT EXTRACT('month' FROM gen_date)::INT AS month,
               ROUND(AVG(solar)   / NULLIF(AVG(total_mw), 0) * 100, 1) AS solar_pct,
               ROUND(AVG(wind)    / NULLIF(AVG(total_mw), 0) * 100, 1) AS wind_pct,
               ROUND(AVG(nuclear) / NULLIF(AVG(total_mw), 0) * 100, 1) AS nuclear_pct,
               ROUND(AVG(hydro)   / NULLIF(AVG(total_mw), 0) * 100, 1) AS hydro_pct,
               ROUND(AVG(gas)     / NULLIF(AVG(total_mw), 0) * 100, 1) AS gas_pct,
               ROUND(AVG(coal)    / NULLIF(AVG(total_mw), 0) * 100, 1) AS coal_pct,
               ROUND(AVG(biomass) / NULLIF(AVG(total_mw), 0) * 100, 1) AS biomass_pct,
               ROUND(AVG(COALESCE(oil, 0) + COALESCE(geothermal, 0) + COALESCE(other, 0))
                     / NULLIF(AVG(total_mw), 0) * 100, 1)               AS other_pct
        FROM generation_daily
        WHERE gen_date >= '2022-01-01'::DATE AND total_mw IS NOT NULL
        GROUP BY EXTRACT('month' FROM gen_date)
        ORDER BY 1
    """)
    if df is None or df.empty:
        return MonthlyFuelMixResponse(rows=[])
    rows = [
        MonthlyFuelMixRow(
            month=int(r.month),
            solar_pct=float(r.solar_pct or 0),
            wind_pct=float(r.wind_pct or 0),
            nuclear_pct=float(r.nuclear_pct or 0),
            hydro_pct=float(r.hydro_pct or 0),
            gas_pct=float(r.gas_pct or 0),
            coal_pct=float(r.coal_pct or 0),
            biomass_pct=float(r.biomass_pct or 0),
            other_pct=float(r.other_pct or 0),
        )
        for r in df.itertuples()
    ]
    return MonthlyFuelMixResponse(rows=rows)


@app.get("/api/power/hourly-profiles-all", response_model=ZoneHourlyProfilesResponse)
def power_hourly_profiles_all():
    """30-day trailing hourly average DA price and neg-price % for all 34 zones (816 rows)."""
    df = db.query("""
        SELECT zone,
               hour,
               ROUND(avg_eur, 1)  AS avg_eur,
               ROUND(neg_pct, 1)  AS neg_pct
        FROM power_hourly_profiles
        ORDER BY zone, hour
    """)
    if df is None or df.empty:
        return ZoneHourlyProfilesResponse(rows=[])
    rows = [
        ZoneHourlyProfileRow(
            zone=str(r.zone),
            hour=int(r.hour),
            avg_eur=_float(r.avg_eur),
            neg_pct=_float(r.neg_pct),
        )
        for r in df.itertuples()
    ]
    return ZoneHourlyProfilesResponse(rows=rows)


@app.get("/api/generation/zone-ttf-corr", response_model=ZoneTtfCorrResponse)
def generation_zone_ttf_corr():
    """Per-zone Pearson correlation of daily base price vs TTF gas price, trailing 365 days.

    Measures gas-price passthrough: high positive r means gas sets the price (IT-NORD);
    negative r means renewable oversupply drives the market (ES, FR, EE).
    """
    df = db.query("""
        SELECT pd.zone,
               ROUND(CORR(pd.base_eur, pr.ttf_eur_mwh)::REAL, 3) AS corr,
               COUNT(*)::INT                                        AS n_days
        FROM power_daily pd
        JOIN prices_daily pr ON pd.price_date = pr.price_date
        WHERE pd.price_date >= (SELECT MAX(price_date) FROM power_daily) - INTERVAL 365 DAYS
          AND pr.ttf_eur_mwh IS NOT NULL
        GROUP BY pd.zone
        HAVING COUNT(*) > 100
        ORDER BY corr DESC
    """)
    if df is None or df.empty:
        return ZoneTtfCorrResponse(window_days=365, rows=[])
    rows = [
        ZoneTtfCorrRow(
            zone=str(r.zone),
            corr=float(r.corr),
            n_days=int(r.n_days),
        )
        for r in df.itertuples()
    ]
    return ZoneTtfCorrResponse(window_days=365, rows=rows)


@app.get("/api/generation/zone-carbon-intensity", response_model=ZoneCarbonIntensityResponse)
def generation_zone_carbon_intensity():
    """Per-zone average carbon intensity (gCO2/kWh), trailing 90 days.

    Uses simplified emission factors: coal 820 gCO2/kWh, gas 490 gCO2/kWh.
    Hydro, wind, solar, nuclear treated as zero. Ranked highest to lowest.
    """
    df = db.query("""
        SELECT zone,
               ROUND(AVG(CASE WHEN total_mw > 0
                          THEN (COALESCE(coal, 0) * 820 + COALESCE(gas, 0) * 490) / total_mw
                          ELSE NULL END)::REAL, 0) AS ci_g_kwh,
               ROUND(AVG(renewable_pct)::REAL, 1)  AS avg_re_pct,
               COUNT(*)::INT                        AS n_days
        FROM generation_daily
        WHERE gen_date >= (SELECT MAX(gen_date) FROM generation_daily) - INTERVAL 90 DAYS
          AND total_mw > 0
        GROUP BY zone
        HAVING COUNT(*) >= 30
        ORDER BY ci_g_kwh DESC
    """)
    if df is None or df.empty:
        return ZoneCarbonIntensityResponse(window_days=90, rows=[])
    rows = [
        ZoneCarbonIntensityRow(
            zone=str(r.zone),
            ci_g_kwh=float(r.ci_g_kwh or 0),
            avg_re_pct=float(r.avg_re_pct or 0),
            n_days=int(r.n_days),
        )
        for r in df.itertuples()
    ]
    return ZoneCarbonIntensityResponse(window_days=90, rows=rows)


@app.get("/api/generation/forecast-accuracy", response_model=ForecastAccuracyResponse)
def generation_forecast_accuracy():
    """Per-zone wind and solar DA forecast accuracy, trailing 90 days.

    Mean absolute error (MAE) in MW and as % of installed capacity.
    Higher % = more volatile/uncertain generation (bigger grid management challenge).
    Sorted by wind_mae_pct descending.
    """
    df = db.query("""
        SELECT
            zone,
            wind_mae_mw,
            wind_avg_mw,
            solar_mae_mw,
            solar_avg_mw,
            wind_installed_mw,
            solar_installed_mw,
            wind_mae_pct,
            solar_mae_pct,
            n_hours
        FROM forecast_accuracy
        ORDER BY wind_mae_pct DESC NULLS LAST
    """)
    if df is None or df.empty:
        return ForecastAccuracyResponse(window_days=90, rows=[])
    rows = [
        ForecastAccuracyRow(
            zone=str(r.zone),
            wind_mae_mw=float(r.wind_mae_mw)
            if r.wind_mae_mw is not None
            and not (isinstance(r.wind_mae_mw, float) and math.isnan(r.wind_mae_mw))
            else None,
            wind_avg_mw=float(r.wind_avg_mw)
            if r.wind_avg_mw is not None
            and not (isinstance(r.wind_avg_mw, float) and math.isnan(r.wind_avg_mw))
            else None,
            solar_mae_mw=float(r.solar_mae_mw)
            if r.solar_mae_mw is not None
            and not (isinstance(r.solar_mae_mw, float) and math.isnan(r.solar_mae_mw))
            else None,
            solar_avg_mw=float(r.solar_avg_mw)
            if r.solar_avg_mw is not None
            and not (isinstance(r.solar_avg_mw, float) and math.isnan(r.solar_avg_mw))
            else None,
            wind_installed_mw=float(r.wind_installed_mw)
            if r.wind_installed_mw is not None
            and not (isinstance(r.wind_installed_mw, float) and math.isnan(r.wind_installed_mw))
            else None,
            solar_installed_mw=float(r.solar_installed_mw)
            if r.solar_installed_mw is not None
            and not (isinstance(r.solar_installed_mw, float) and math.isnan(r.solar_installed_mw))
            else None,
            wind_mae_pct=float(r.wind_mae_pct)
            if r.wind_mae_pct is not None
            and not (isinstance(r.wind_mae_pct, float) and math.isnan(r.wind_mae_pct))
            else None,
            solar_mae_pct=float(r.solar_mae_pct)
            if r.solar_mae_pct is not None
            and not (isinstance(r.solar_mae_pct, float) and math.isnan(r.solar_mae_pct))
            else None,
            n_hours=int(r.n_hours),
        )
        for r in df.itertuples()
    ]
    return ForecastAccuracyResponse(window_days=90, rows=rows)


# Country -> (ref_zone, all_zones) for cross-zone spread chart
_COUNTRY_SPREAD_CONFIG: dict[str, tuple[str, list[str]]] = {
    "IT": ("IT-NORD", ["IT-CNOR", "IT-CSUD", "IT-SUD", "IT-SICI", "IT-SARD", "IT-CALA"]),
    "NO": ("NO-5", ["NO-1", "NO-2", "NO-3", "NO-4"]),
    "SE": ("SE-3", ["SE-1", "SE-2", "SE-4"]),
    "DK": ("DK-1", ["DK-2"]),
}


@app.get("/api/power/cross-zone-spreads", response_model=CrossZoneSpreadResponse)
def power_cross_zone_spreads(country: str = "IT", window_days: int = 90):
    """Daily spread of each sub-zone vs the reference zone.

    country: IT | NO | SE | DK (default IT).
    window_days: trailing days (default 90, max 730).
    For IT: each zone minus IT-NORD. Positive = premium, negative = discount.
    For NO: each zone minus NO-5 (south hub). Reflects hydro dispatch geography.
    For SE: each zone minus SE-3 (Stockholm, largest load center).
    For DK: DK-2 minus DK-1.
    """
    country = country.upper()
    if country not in _COUNTRY_SPREAD_CONFIG:
        raise HTTPException(
            status_code=400, detail=f"Unknown country '{country}'. Use: IT, NO, SE, DK"
        )
    window_days = max(30, min(730, window_days))

    ref_zone, other_zones = _COUNTRY_SPREAD_CONFIG[country]
    all_zones = [ref_zone] + other_zones
    placeholders = ", ".join(f"'{z}'" for z in all_zones)

    df = db.query(f"""
        SELECT price_date, zone, base_eur
        FROM power_daily
        WHERE zone IN ({placeholders})
          AND price_date >= current_date - INTERVAL '{window_days} days'
          AND base_eur IS NOT NULL
        ORDER BY price_date, zone
    """)

    if df is None or df.empty:
        return CrossZoneSpreadResponse(
            ref_zone=ref_zone, country=country, window_days=window_days, zones=other_zones, rows=[]
        )

    pivot = df.pivot_table(index="price_date", columns="zone", values="base_eur")
    if ref_zone not in pivot.columns:
        return CrossZoneSpreadResponse(
            ref_zone=ref_zone, country=country, window_days=window_days, zones=other_zones, rows=[]
        )

    ref_col = pivot[ref_zone]
    rows: list[CrossZoneSpreadPoint] = []
    present_zones: list[str] = []
    for z in other_zones:
        if z not in pivot.columns:
            continue
        present_zones.append(z)
        spread = (pivot[z] - ref_col).dropna()
        for date_val, spread_val in spread.items():
            rows.append(
                CrossZoneSpreadPoint(
                    price_date=pd.Timestamp(date_val).strftime("%Y-%m-%d"),
                    zone=z,
                    spread_eur=round(float(spread_val), 2),
                )
            )

    rows.sort(key=lambda r: (r.price_date, r.zone))
    return CrossZoneSpreadResponse(
        ref_zone=ref_zone,
        country=country,
        window_days=window_days,
        zones=present_zones,
        rows=rows,
    )


# ---- US natural gas storage -----------------------------------------------


def _float_us(v) -> float | None:
    try:
        f = float(v)
        return None if (f != f) else round(f, 2)
    except (TypeError, ValueError):
        return None


@app.get("/api/us-gas/map", response_model=UsStorageMapResponse)
def us_gas_map():
    """US EIA regional storage snapshot: all 5 regions + US-48 aggregate."""
    rows_raw = db.query(
        """
        SELECT region, week_date::VARCHAR AS week_date, value_bcf, week_change_bcf,
               yoy_bcf, vs_avg5_bcf, vs_avg5_pct, implied_fill_pct,
               avg5_bcf, min5_bcf, max5_bcf
        FROM us_storage_latest
        ORDER BY region
        """
    )

    rows = [
        UsStorageLatestRow(
            region=r.region,
            week_date=str(r.week_date),
            value_bcf=_float_us(r.value_bcf),
            week_change_bcf=_float_us(r.week_change_bcf),
            yoy_bcf=_float_us(r.yoy_bcf),
            vs_avg5_bcf=_float_us(r.vs_avg5_bcf),
            vs_avg5_pct=_float_us(r.vs_avg5_pct),
            implied_fill_pct=_float_us(r.implied_fill_pct),
            avg5_bcf=_float_us(r.avg5_bcf),
            min5_bcf=_float_us(r.min5_bcf),
            max5_bcf=_float_us(r.max5_bcf),
        )
        for r in rows_raw.itertuples()
    ]

    as_of = _meta_val("refreshed_at_gas") or datetime.now(UTC).isoformat()
    return UsStorageMapResponse(as_of=as_of, rows=rows)


@app.get("/api/us-gas/region/{region}", response_model=UsStorageRegionResponse)
def us_gas_region(region: str):
    """Drill-down: full weekly history + seasonal band for one EIA region."""
    latest_df = db.query(
        """
        SELECT region, week_date::VARCHAR AS week_date, value_bcf, week_change_bcf,
               yoy_bcf, vs_avg5_bcf, vs_avg5_pct, implied_fill_pct,
               avg5_bcf, min5_bcf, max5_bcf
        FROM us_storage_latest
        WHERE region = ?
        LIMIT 1
        """,
        [region],
    )

    if latest_df.empty:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail=f"Region '{region}' not found")

    r = latest_df.iloc[0]
    latest = UsStorageLatestRow(
        region=str(r["region"]),
        week_date=str(r["week_date"]),
        value_bcf=_float_us(r["value_bcf"]),
        week_change_bcf=_float_us(r["week_change_bcf"]),
        yoy_bcf=_float_us(r["yoy_bcf"]),
        vs_avg5_bcf=_float_us(r["vs_avg5_bcf"]),
        vs_avg5_pct=_float_us(r["vs_avg5_pct"]),
        implied_fill_pct=_float_us(r["implied_fill_pct"]),
        avg5_bcf=_float_us(r["avg5_bcf"]),
        min5_bcf=_float_us(r["min5_bcf"]),
        max5_bcf=_float_us(r["max5_bcf"]),
    )

    hist_raw = db.query(
        """
        SELECT week_date::VARCHAR AS week_date, value_bcf
        FROM us_storage_history
        WHERE region = ?
        ORDER BY week_date
        """,
        [region],
    )

    history = [
        UsStorageWeekPoint(week_date=str(h.week_date), value_bcf=_float_us(h.value_bcf))
        for h in hist_raw.itertuples()
    ]

    seas_raw = db.query(
        """
        SELECT week_of_year, avg5, min5, max5
        FROM us_storage_seasonal
        WHERE region = ?
        ORDER BY week_of_year
        """,
        [region],
    )

    seasonal = [
        UsStorageSeasonalPoint(
            week_of_year=int(s.week_of_year),
            avg5=_float_us(s.avg5),
            min5=_float_us(s.min5),
            max5=_float_us(s.max5),
        )
        for s in seas_raw.itertuples()
    ]

    return UsStorageRegionResponse(
        region=region,
        latest=latest,
        history=history,
        seasonal=seasonal,
    )


@app.get("/api/us-gas/pace", response_model=UsPaceResponse)
def us_gas_pace():
    """US-48 storage in its season: injection (April to October) or withdrawal (November to March).

    The latest level, this week's change against the 5-year average change, and the end of
    season if the remaining weeks follow the 5-year average (``analytics.us_gas.pace_stats``),
    with 26 weeks of history and the 5-year band for the chart.
    """
    # Last 26 weeks of US-48 history joined with seasonal band
    hist_df = db.query("""
        SELECT h.week_date::VARCHAR AS week_date,
               h.value_bcf,
               s.avg5,
               s.min5,
               s.max5
        FROM us_storage_history h
        LEFT JOIN us_storage_seasonal s
          ON s.region = h.region
         AND s.week_of_year = WEEKOFYEAR(h.week_date)
        WHERE h.region = 'US-48'
          AND h.week_date >= current_date - INTERVAL '26 weeks'
        ORDER BY h.week_date
    """)
    if hist_df is None or hist_df.empty:
        raise HTTPException(status_code=503, detail="US gas storage data not available")

    seas = db.query("SELECT week_of_year, avg5 FROM us_storage_seasonal WHERE region = 'US-48'")
    seasonal = {int(r.week_of_year): float(r.avg5) for r in seas.itertuples() if pd.notna(r.avg5)}
    hist_df = hist_df.dropna(subset=["value_bcf"])
    p = pace_stats(
        [
            (date.fromisoformat(str(d)[:10]), float(v))
            for d, v in zip(hist_df.week_date, hist_df.value_bcf, strict=True)
        ],
        seasonal,
    )
    history = [
        UsPaceWeekPoint(
            week_date=str(r.week_date)[:10],
            value_bcf=_float_us(r.value_bcf),
            avg5=_float_us(r.avg5),
            min5=_float_us(r.min5),
            max5=_float_us(r.max5),
        )
        for r in hist_df.itertuples()
    ]
    band = db.query(
        "SELECT week_of_year, avg5, min5, max5 FROM us_storage_seasonal WHERE region = 'US-48'"
    ).set_index("week_of_year")
    for d, v in p["projection"]:
        w = int(d.isocalendar()[1])
        b = band.loc[w] if w in band.index else None
        history.append(
            UsPaceWeekPoint(
                week_date=d.isoformat(),
                value_bcf=None,
                avg5=None if b is None else _float_us(b["avg5"]),
                min5=None if b is None else _float_us(b["min5"]),
                max5=None if b is None else _float_us(b["max5"]),
                projected=v,
            )
        )
    stats = UsPaceStats(**{k: v for k, v in p.items() if k != "projection"}, history=history)
    return UsPaceResponse(us48=stats)


# ---------------------------------------------------------------------------
# US power generation mix
# ---------------------------------------------------------------------------


@app.get("/api/us-power/mix", response_model=UsPowerMixResponse)
def us_power_mix():
    """Current generation mix by EIA grid region (latest complete hour)."""
    df = db.query(
        "SELECT period, region, region_name, fueltype, fuel_name, value_mwh FROM us_power_latest ORDER BY region, fueltype"
    )

    if df.empty:
        return UsPowerMixResponse(as_of="", regions=[])

    # Group by region
    from collections import defaultdict

    by_region: dict[str, list] = defaultdict(list)
    meta: dict[str, tuple[str, str]] = {}
    for _, row in df.iterrows():
        region = row["region"]
        by_region[region].append(
            (row["fueltype"], row["fuel_name"], float(row["value_mwh"] or 0.0))
        )
        if region not in meta:
            meta[region] = (row["region_name"], row["period"])

    REGION_ORDER = ["TEX", "MISO", "MIDA", "SE", "CAL", "NW", "CAR", "FLA", "SW", "ISNE"]
    ordered_regions = [r for r in REGION_ORDER if r in by_region]
    ordered_regions += [r for r in sorted(by_region) if r not in REGION_ORDER]

    region_list: list[UsPowerRegionLatest] = []
    as_of = ""
    for region in ordered_regions:
        fuel_rows = by_region[region]
        region_name, period = meta[region]
        if not as_of:
            as_of = period
        total_mwh = sum(v for _, _, v in fuel_rows)
        ng_mwh = sum(v for ft, _, v in fuel_rows if ft == "NG")
        ng_pct = round(100.0 * ng_mwh / total_mwh, 1) if total_mwh > 0 else 0.0
        fuels = [
            UsPowerFuelPoint(fueltype=ft, fuel_name=fn, value_mwh=round(v, 0))
            for ft, fn, v in sorted(fuel_rows, key=lambda x: -x[2])
        ]
        region_list.append(
            UsPowerRegionLatest(
                region=region,
                region_name=region_name,
                period=period,
                fuels=fuels,
                ng_mwh=round(ng_mwh, 0),
                ng_pct=ng_pct,
                total_mwh=round(total_mwh, 0),
            )
        )

    return UsPowerMixResponse(as_of=as_of, regions=region_list)


@app.get("/api/us-power/history/{region}", response_model=UsPowerHistoryResponse)
def us_power_history(region: str):
    """Last 48h hourly NG and total generation for a given EIA region."""
    df = db.query(
        "SELECT period, region_name, fueltype, value_mwh FROM us_power_hourly WHERE region = ? ORDER BY period",
        [region],
    )

    if df.empty:
        raise HTTPException(status_code=404, detail=f"No data for region {region}")

    region_name = df["region_name"].iloc[0]

    from collections import defaultdict

    by_period: dict[str, dict[str, float]] = defaultdict(lambda: {"ng": 0.0, "total": 0.0})
    for _, row in df.iterrows():
        p = row["period"]
        v = float(row["value_mwh"] or 0.0)
        by_period[p]["total"] += v
        if row["fueltype"] == "NG":
            by_period[p]["ng"] += v

    hourly = [
        UsPowerHourlyPoint(
            period=p,
            ng_mwh=round(d["ng"], 0),
            total_mwh=round(d["total"], 0),
            ng_pct=round(100.0 * d["ng"] / d["total"], 1) if d["total"] > 0 else 0.0,
        )
        for p, d in sorted(by_period.items())
    ]
    return UsPowerHistoryResponse(region=region, region_name=region_name, hourly=hourly)


@app.get("/api/us-power/plants", response_model=UsNgPlantsResponse)
def us_ng_plants(min_mw: float = 0.0, state: str | None = None):
    """Operating US natural gas power plants with coordinates (cleanview + EIA).

    Query params:
      min_mw  - filter to plants with nameplate_mw >= this value (default 0)
      state   - filter to a two-letter state abbreviation (e.g. TX)
    """
    sql = "SELECT plant_id, name, state, county, lat, lon, nameplate_mw, entity_name, ba_code, op_year, gen_gwh, category, cleanview_url FROM us_ng_plants WHERE lat IS NOT NULL AND lon IS NOT NULL"
    params: list = []
    if min_mw > 0:
        sql += " AND nameplate_mw >= ?"
        params.append(min_mw)
    if state:
        sql += " AND state = ?"
        params.append(state.upper())
    sql += " ORDER BY nameplate_mw DESC NULLS LAST"

    df = db.query(sql, params or None)
    if df.empty:
        return UsNgPlantsResponse(count=0, plants=[])

    plants = [
        UsNgPlant(
            plant_id=int(row["plant_id"]),
            name=str(row["name"]),
            state=str(row["state"]),
            county=str(row["county"]),
            lat=float(row["lat"]),
            lon=float(row["lon"]),
            nameplate_mw=float(row["nameplate_mw"]) if row["nameplate_mw"] is not None else None,
            entity_name=str(row["entity_name"]),
            ba_code=str(row["ba_code"]),
            op_year=int(row["op_year"]) if row["op_year"] is not None else None,
            gen_gwh=float(row["gen_gwh"]) if row["gen_gwh"] is not None else None,
            category=str(row["category"]),
            cleanview_url=str(row["cleanview_url"]),
        )
        for _, row in df.iterrows()
    ]
    return UsNgPlantsResponse(count=len(plants), plants=plants)


@app.get("/api/spreads/fundamental-model", response_model=FundamentalModelResponse)
def spreads_fundamental_model(zone: str = "DE-LU"):
    """OLS fundamental value model: DA price ~ TTF + EUA + wind% + solar%.

    Returns coefficients, fitted values, residuals, and rolling 30-day z-score
    of the residual (the mean-reversion signal). Available zones: DE-LU, FR, NL,
    IT-NORD, BE.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_fundamental_model", zone)

    if not result:
        raise _frozen_unavailable("fundamental model")

    coef = result["coefficients"]
    return FundamentalModelResponse(
        built_at=meta["built_at"],
        as_of=meta["as_of"],
        zone=result["zone"],
        coefficients=FundamentalCoefficients(
            intercept=coef["intercept"],
            ttf_eur_mwh=coef["ttf_eur_mwh"],
            eua_eur_t=coef["eua_eur_t"],
            wind_pct=coef["wind_pct"],
            solar_pct=coef["solar_pct"],
            r2=coef["r2"],
            n=coef["n"],
        ),
        series=[
            FundamentalPoint(
                price_date=p["price_date"],
                actual=p["actual"],
                fitted=p["fitted"],
                residual=p["residual"],
                zscore=p["zscore"],
            )
            for p in result["series"]
        ],
        current=FundamentalCurrent(
            actual=result["current"]["actual"],
            fitted=result["current"]["fitted"],
            residual=result["current"]["residual"],
            zscore=result["current"]["zscore"],
            pct_rank_1yr=result["current"]["pct_rank_1yr"],
            half_life_days=result["current"].get("half_life_days"),
        ),
        rolling_coefs=[RollingCoefPoint(**rc) for rc in result.get("rolling_coefs", [])],
    )


@app.get("/api/spreads/signal-snapshot", response_model=SignalSnapshotResponse)
def spreads_signal_snapshot():
    """Current fundamental z-score for all modelled zones (DE-LU/FR/NL/IT-NORD/BE).

    A compact signal snapshot sorted by absolute z-score descending, frozen by the refresh
    job from the per-zone OLS fundamental model. Used to show a cross-zone signal dashboard
    without requiring 5 separate API calls.
    """
    cached, meta = _frozen("frozen_signal_snapshot", "")
    if not cached:
        raise _frozen_unavailable("signal snapshot")
    rows = [SignalSnapshotRow(**r) for r in cached["rows"]]
    return SignalSnapshotResponse(as_of=cached["as_of"], built_at=meta["built_at"], rows=rows)


@app.get("/api/spreads/fundamental-backtest", response_model=FundamentalBacktestResponse)
def spreads_fundamental_backtest(zone: str = "DE-LU"):
    """Backtest of the fundamental z-score mean-reversion signal.

    Position = clip(-z, -1, 1): short when price is above fundamental value,
    long when below. P&L = position(t-1) × price_change(t). Reports Sharpe,
    hit rate, and max drawdown split between in-sample (trailing 365d, used
    to fit the OLS model) and out-of-sample (all earlier data).
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_fundamental_backtest", zone)
    if not result:
        raise _frozen_unavailable("fundamental backtest")

    stats = result["stats"]
    return FundamentalBacktestResponse(
        built_at=meta["built_at"],
        as_of=meta["as_of"],
        zone=result["zone"],
        equity=[BacktestEquityPoint(**p) for p in result["equity"]],
        stats=BacktestStats(
            sharpe_oos=stats.get("sharpe_oos"),
            sharpe_is=stats.get("sharpe_is"),
            sharpe_all=stats.get("sharpe_all"),
            hit_rate_pct=stats["hit_rate_pct"],
            hit_rate_oos_pct=stats["hit_rate_oos_pct"],
            max_dd_eur=stats["max_dd_eur"],
            n_oos=stats["n_oos"],
            n_is=stats["n_is"],
            avg_daily_pnl=stats["avg_daily_pnl"],
            pnl_std=stats["pnl_std"],
        ),
    )


@app.get("/api/spreads/wind-price-analysis", response_model=WindPriceAnalysisResponse)
def spreads_wind_price_analysis(zone: str = "DE-LU"):
    """Wind penetration vs DA price nonlinearity analysis.

    Bins days by wind% and shows median/mean/std price and OLS fundamental-model
    residual per bin. Exposes the convexity OLS misses: the price premium at very
    low wind (0-5%) is far larger than the linear coefficient implies, which is
    the empirical motivation for nonlinear ML models.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_wind_price_analysis", zone)
    if not result:
        raise _frozen_unavailable("wind price analysis")

    interp = result["interpretation"]
    return WindPriceAnalysisResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        bins=[WindPriceBin(**b) for b in result["bins"]],
        interpretation=WindPriceInterpretation(
            nonlinear_premium_eur=interp["nonlinear_premium_eur"],
            cv_low_wind_pct=interp["cv_low_wind_pct"],
            cv_high_wind_pct=interp["cv_high_wind_pct"],
        ),
    )


@app.get("/api/spreads/nonlinear-model", response_model=NonlinearModelResponse)
def spreads_nonlinear_model(zone: str = "DE-LU"):
    """Walk-forward linear vs nonlinear fair-value model comparison.

    Both models regress DA base price on TTF, EUA, wind%, solar%. The nonlinear model
    adds a low-wind hinge, squared wind/solar, and a TTF x wind interaction (OLS, no
    extra dependency). Evaluation is strictly out-of-sample (daily refit, predict next
    day). Reports OOS RMSE/MAE/R2 overall and split by wind regime, quantifying whether
    the low-wind convexity the wind-price analysis surfaces is actually capturable.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_nonlinear_model", zone)
    if not result:
        raise _frozen_unavailable("nonlinear model")

    def _regime(d):
        return ModelMetricsByRegime(
            overall=ModelFitMetrics(**d["overall"]),
            low_wind=ModelFitMetrics(**d["low_wind"]),
            high_wind=ModelFitMetrics(**d["high_wind"]),
        )

    return NonlinearModelResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        n_oos=result["n_oos"],
        knot_pct=result["knot_pct"],
        hinge_coef_eur_per_pp=result["hinge_coef_eur_per_pp"],
        linear=_regime(result["linear"]),
        nonlinear=_regime(result["nonlinear"]),
        improvement=NonlinearImprovement(**result["improvement"]),
        scatter=[NonlinearScatterPoint(**p) for p in result["scatter"]],
    )


@app.get("/api/spreads/nonlinear-backtest", response_model=NonlinearBacktestResponse)
def spreads_nonlinear_backtest(zone: str = "DE-LU"):
    """Compare the linear and nonlinear residual signals OOS on a P&L proxy.

    Closes the loop on the nonlinear fair-value model: Phase 42 showed it recovers the
    low-wind premium in RMSE terms; this asks whether that gives a better
    signal. Both models are refit walk-forward (daily, OOS), their OOS residuals turned
    into a rolling-z-score contrarian signal, and traded with identical accounting so the
    only difference between the two equity curves is the fair-value model. Reports Sharpe,
    hit-rate, cumulative P&L and max drawdown for each, plus the low-wind-regime split
    where the nonlinear edge should concentrate.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_nonlinear_backtest", zone)
    if not result:
        raise _frozen_unavailable("nonlinear backtest")

    return NonlinearBacktestResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        n_eval=result["n_eval"],
        signal_window=result["signal_window"],
        knot_pct=result["knot_pct"],
        source=result["source"],
        linear=BacktestModelStats(**result["linear"]),
        nonlinear=BacktestModelStats(**result["nonlinear"]),
        improvement=NonlinearBacktestImprovement(**result["improvement"]),
        lookahead=LookaheadPremium(**result["lookahead"]) if result.get("lookahead") else None,
        equity=[NonlinearBacktestEquityPoint(**p) for p in result["equity"]],
    )


@app.get("/api/spreads/nonlinear-cost-robustness", response_model=CostRobustnessResponse)
def spreads_nonlinear_cost_robustness(zone: str = "DE-LU"):
    """Charge transaction costs against the linear vs nonlinear residual signals.

    Phase 43 reported a *gross* Sharpe edge for the nonlinear signal on DE-LU. The signal
    is a continuous daily-rebalanced fade, so it turns over a lot - this sweeps a round-trip
    cost (EUR/MWh per unit of |position change|) and reports each model's net Sharpe and net
    cumulative P&L across the grid, plus the break-even cost at which the nonlinear edge over
    linear disappears. The P&L is a signal-quality proxy, not a return a desk could earn.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_nonlinear_cost_robustness", zone)
    if not result:
        raise _frozen_unavailable("nonlinear cost robustness")

    return CostRobustnessResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        n_eval=result["n_eval"],
        avg_turnover_linear=result["avg_turnover_linear"],
        avg_turnover_nonlinear=result["avg_turnover_nonlinear"],
        gross=CostRobustnessGross(**result["gross"]),
        breakeven_cost_sharpe=result["breakeven_cost_sharpe"],
        breakeven_cost_cum=result["breakeven_cost_cum"],
        sweep=[CostSweepPoint(**p) for p in result["sweep"]],
    )


@app.get("/api/spreads/nonlinear-edge-by-zone", response_model=EdgeByZoneResponse)
def spreads_nonlinear_edge_by_zone():
    """Cross-zone dose-response: does the nonlinear edge scale with wind penetration?

    The nonlinear arc (P42-P44) was demonstrated on DE-LU with FR as the null. This tests
    the central claim cross-sectionally - running the same walk-forward backtest on every
    fundamental zone and reporting each zone's Sharpe edge (nonlinear - linear), gross and
    net of a fixed transaction cost, against its mean wind penetration. The thesis predicts
    a positive slope; the fitted line and Pearson correlation say whether it holds.
    """
    result, meta = _frozen("frozen_nonlinear_edge_by_zone", "")
    if not result:
        raise _frozen_unavailable("nonlinear edge by zone")

    return EdgeByZoneResponse(
        built_at=meta["built_at"],
        as_of=meta["as_of"],
        cost=result["cost"],
        zones=[EdgeByZoneRow(**z) for z in result["zones"]],
        slope=result["slope"],
        intercept=result["intercept"],
        corr=result["corr"],
        dose_response_holds=result["dose_response_holds"],
    )


@app.get("/api/spreads/regime-aware-backtest", response_model=RegimeAwareBacktestResponse)
def spreads_regime_aware_backtest(zone: str = "DE-LU"):
    """Condition the residual fade on the live wind regime to recover the drought loss.

    Both the linear and nonlinear fades (P43) stay negative-Sharpe below the low-wind knot:
    a mean-reversion fade is structurally wrong when renewable scarcity persists and prices
    trend. This third book keeps the nonlinear contrarian fade in the normal/high-wind
    regime but flips to momentum (rolling-z trend of recent price changes) in the sub-knot
    drought regime - everything else (walk-forward refit, accounting, P44 cost) identical, so
    the only change is the position map inside the drought. Reports Sharpe / drawdown / hit
    rate / cum P&L for all three books, with the Sharpe split into the sub-knot vs normal
    regime, and whether conditioning on the regime recovers the drought loss.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_regime_aware_backtest", zone)
    if not result:
        raise _frozen_unavailable("regime aware backtest")

    return RegimeAwareBacktestResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        n_eval=result["n_eval"],
        signal_window=result["signal_window"],
        mom_window=result["mom_window"],
        source=result["source"],
        drought_pctile=result["drought_pctile"],
        drought_thr_pct=result["drought_thr_pct"],
        cost=result["cost"],
        linear=RegimeBookStats(**result["linear"]),
        nonlinear=RegimeBookStats(**result["nonlinear"]),
        regime_aware=RegimeBookStats(**result["regime_aware"]),
        recovers_drought=result["recovers_drought"],
        equity=[RegimeAwareEquityPoint(**p) for p in result["equity"]],
    )


@app.get("/api/spreads/enriched-model", response_model=EnrichedModelResponse)
def spreads_enriched_model(zone: str = "DE-LU"):
    """Does enriching the nonlinear fair value with residual demand + dTTF help?

    Phase 47 fixed the look-ahead by driving the fair value off day-ahead forecasts. This
    adds two more gate-closure factors - residual demand (forecast load minus forecast
    wind/solar, GW) and the day-over-day TTF change - and compares the enriched nonlinear
    design against the P47 baseline, walk-forward and OOS, on both fit (RMSE) and proxy
    Sharpe (faded residual, net of the P44 cost), plus the walk-forward stability of the new
    coefficients. Nuclear% is excluded: the A69 day-ahead forecast carries only wind/solar,
    so realised nuclear would reintroduce look-ahead.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_enriched_model", zone)
    if not result:
        raise _frozen_unavailable("enriched model")

    return EnrichedModelResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        n_oos=result["n_oos"],
        source=result["source"],
        knot_pct=result["knot_pct"],
        baseline=EnrichedModelStats(**result["baseline"]),
        enriched=EnrichedModelStats(**result["enriched"]),
        improvement=EnrichedModelImprovement(**result["improvement"]),
        coef=EnrichedModelCoef(
            residual_demand_gw=EnrichedFactorStability(**result["coef"]["residual_demand_gw"]),
            ttf_change=EnrichedFactorStability(**result["coef"]["ttf_change"]),
            nuclear_lag1_gw=EnrichedFactorStability(**result["coef"]["nuclear_lag1_gw"]),
        ),
        factors_added=result["factors_added"],
        factors_deferred=result["factors_deferred"],
    )


@app.get("/api/spreads/nuclear-wind-interaction", response_model=NuclearWindInteractionResponse)
def spreads_nuclear_wind_interaction(zone: str = "FR"):
    """Does a nuclear_lag1 * wind_pct interaction term add marginal R2 over the enriched model?

    Phase 57 hypothesis: when D-1 nuclear output is low AND day-ahead wind is high, the DA
    price crashes more than the P48+P54 additive enriched-OLS predicts. Tests whether the
    interaction term nuclear_lag1_gw * wind_pct / 100 has a stable positive coefficient and
    is justified by information criteria (mean ΔAIC < -2 across the walk-forward window).
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_nuclear_wind_interaction", zone)
    if not result:
        raise _frozen_unavailable("nuclear wind interaction")

    return NuclearWindInteractionResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        n_oos=result["n_oos"],
        source=result["source"],
        knot_pct=result["knot_pct"],
        enriched=EnrichedModelStats(**result["enriched"]),
        interaction=EnrichedModelStats(**result["interaction"]),
        improvement=EnrichedModelImprovement(**result["improvement"]),
        coef=NuclearWindCoef(**result["coef"]),
        aic_delta_mean=result["aic_delta_mean"],
        bic_delta_mean=result["bic_delta_mean"],
        justified=result["justified"],
    )


@app.get("/api/spreads/gbm-model", response_model=GbmModelResponse)
def spreads_gbm_model(zone: str = "DE-LU"):
    """Gradient-boosted fair value vs the hinge OLS and the linear baseline.

    Tests whether a LightGBM learner on the raw factor set beats the one-coefficient
    low-wind hinge or just adds variance. All three models refit on the same block cadence
    and predict out-of-sample; reports OOS RMSE (overall + low-wind) and proxy Sharpe
    (faded residual net of the P44 cost) for each, plus the GBM's gain feature importance
    and a wind partial-dependence curve to read its low-wind behaviour against the hinge.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_gbm_model", zone)
    if not result:
        raise _frozen_unavailable("gbm model")

    return GbmModelResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result.get("as_of"),
        n_oos=result["n_oos"],
        source=result["source"],
        knot_pct=result["knot_pct"],
        refit_every=result["refit_every"],
        linear=EnrichedModelStats(**result["linear"]),
        hinge=EnrichedModelStats(**result["hinge"]),
        gbm=EnrichedModelStats(**result["gbm"]),
        importance=[GbmImportanceRow(**r) for r in result["importance"]],
        partial_wind=[GbmPartialPoint(**p) for p in result["partial_wind"]],
    )


@app.get("/api/spreads/portfolio-backtest", response_model=PortfolioBacktestResponse)
def spreads_portfolio_backtest():
    """Cross-zone portfolio of the per-zone nonlinear fades, with Euler risk attribution.

    The capstone of the /spreads signal arc: combine the canonical per-zone signal (the P47
    nonlinear residual fade, net of the P44 cost) into one book and decompose its risk.
    Reports two weightings - a rolling inverse-vol book whose weights are formed only from
    past P&L (genuinely OOS, the headline) and the full-sample inverse-vol overlay (ex-post
    reference, used for the Euler risk attribution and diversification ratio) - the portfolio
    Sharpe / drawdown vs the single-zone DE-LU book, and a deflated Sharpe ratio that haircuts
    the OOS Sharpe for the arc's multiple testing.
    """
    result, meta = _frozen("frozen_portfolio_backtest", "")
    if not result:
        raise _frozen_unavailable("portfolio backtest")

    return PortfolioBacktestResponse(
        built_at=meta["built_at"],
        as_of=result.get("as_of"),
        n_days=result["n_days"],
        cost=result["cost"],
        weighting=result["weighting"],
        weighting_oos=result["weighting_oos"],
        zones=[PortfolioZoneRow(**z) for z in result["zones"]],
        portfolio=PortfolioStats(**result["portfolio"]),
        portfolio_oos=PortfolioStats(**result["portfolio_oos"]),
        de_lu=PortfolioStats(**result["de_lu"]) if result.get("de_lu") else None,
        diversification_ratio=result["diversification_ratio"],
        significance=PortfolioSignificance(
            n_trials=result["significance"]["n_trials"],
            portfolio_oos=DeflatedSharpe(**result["significance"]["portfolio_oos"]),
            de_lu=DeflatedSharpe(**result["significance"]["de_lu"])
            if result["significance"].get("de_lu")
            else None,
            bootstrap_portfolio_oos=BootstrapSharpeCI(
                **result["significance"]["bootstrap_portfolio_oos"]
            )
            if result["significance"].get("bootstrap_portfolio_oos")
            else None,
            bootstrap_de_lu=BootstrapSharpeCI(**result["significance"]["bootstrap_de_lu"])
            if result["significance"].get("bootstrap_de_lu")
            else None,
        ),
        equity=[PortfolioEquityPoint(**p) for p in result["equity"]],
    )


@app.get("/api/spreads/residual-mean-reversion", response_model=ResidualMeanReversionResponse)
def spreads_residual_mean_reversion():
    """Validate the premise of the fade: is the OOS fair-value residual mean-reverting?

    The whole signal arc (P43-P52) bets that the nonlinear residual (actual DA price minus the
    hinge fair value) reverts to zero. This tests that directly per zone with three independent
    diagnostics - OU half-life, the Lo-MacKinlay variance-ratio test, and the variance-scaling
    Hurst exponent - and flags a zone mean-reverting only when all three agree.
    """
    result, meta = _frozen("frozen_residual_mean_reversion", "")
    if not result or not result.get("zones"):
        raise _frozen_unavailable("residual mean reversion")

    return ResidualMeanReversionResponse(
        built_at=meta["built_at"],
        as_of=meta["as_of"],
        zones=[ResidualMeanReversionRow(**z) for z in result["zones"]],
        n_zones=result["n_zones"],
        n_mean_reverting=result["n_mean_reverting"],
    )


@app.get("/api/power/cf-map", response_model=CfMapResponse)
def power_cf_map():
    """Latest wind and solar capacity factors for all zones.

    Returns wind_cf and solar_cf (0-1 fractions of installed capacity) per zone.
    Low wind_cf indicates wind drought - empirically associated with elevated DA prices
    via the fundamental value model (wind_pct coefficient is strongly negative).
    """
    df = db.query(f"""
        WITH {_CF_LATEST_CTE}
        SELECT
            c.zone,
            c.gen_date::VARCHAR AS gen_date,
            c.wind_cf,
            c.solar_cf,
            c.wind_mw,
            c.solar_mw,
            c.wind_installed_mw,
            c.solar_installed_mw
        FROM capacity_factors_daily c
        JOIN latest l ON c.gen_date = l.d
        ORDER BY c.zone
    """)
    if df is None or df.empty:
        return CfMapResponse(gen_date=None, rows=[])

    rows = [
        CfMapRow(
            zone=str(r.zone),
            gen_date=str(r.gen_date),
            wind_cf=_float(r.wind_cf),
            solar_cf=_float(r.solar_cf),
            wind_mw=_float(r.wind_mw),
            solar_mw=_float(r.solar_mw),
            wind_installed_mw=_float(r.wind_installed_mw),
            solar_installed_mw=_float(r.solar_installed_mw),
        )
        for r in df.itertuples()
    ]
    gen_date = rows[0].gen_date if rows else None
    return CfMapResponse(gen_date=gen_date, rows=rows)


@app.get("/api/market-pulse", response_model=MarketPulseResponse)
def market_pulse():
    """Single aggregated snapshot of the key EU energy market numbers for the landing page."""
    # Commodity prices (latest 2 rows for day-over-day delta)
    px = db.query("""
        SELECT price_date::VARCHAR AS price_date, ttf_eur_mwh, eua_eur_t
        FROM prices_daily
        WHERE ttf_eur_mwh IS NOT NULL
        ORDER BY price_date DESC
        LIMIT 2
    """)
    ttf_latest = _float(px.iloc[0]["ttf_eur_mwh"]) if px is not None and not px.empty else None
    ttf_prev = _float(px.iloc[1]["ttf_eur_mwh"]) if px is not None and len(px) > 1 else None
    ttf_d1 = (
        round(ttf_latest - ttf_prev, 2) if ttf_latest is not None and ttf_prev is not None else None
    )

    eua_latest = _float(px.iloc[0]["eua_eur_t"]) if px is not None and not px.empty else None
    eua_prev = _float(px.iloc[1]["eua_eur_t"]) if px is not None and len(px) > 1 else None
    eua_d1 = (
        round(eua_latest - eua_prev, 2) if eua_latest is not None and eua_prev is not None else None
    )

    as_of = str(px.iloc[0]["price_date"]) if px is not None and not px.empty else "unknown"

    # EU aggregate gas storage
    st = db.query("""
        SELECT full_pct, vs_avg5_pct
        FROM storage_latest
        WHERE country = 'EU'
        LIMIT 1
    """)
    eu_storage_pct = _float(st.iloc[0]["full_pct"]) if st is not None and not st.empty else None
    eu_storage_vs_avg5 = (
        _float(st.iloc[0]["vs_avg5_pct"]) if st is not None and not st.empty else None
    )

    # DE-LU DA base price
    pw = db.query("""
        SELECT base_eur, vs_30d_pct
        FROM power_latest
        WHERE zone = 'DE-LU'
        LIMIT 1
    """)
    de_lu_price = _float(pw.iloc[0]["base_eur"]) if pw is not None and not pw.empty else None
    de_lu_vs_30d_pct = _float(pw.iloc[0]["vs_30d_pct"]) if pw is not None and not pw.empty else None

    # Multi-zone spreads (latest date for the 5 fundamental zones)
    sp = db.query("""
        SELECT zone, css, cds, regime_threshold
        FROM multi_zone_spreads
        WHERE price_date = (SELECT MAX(price_date) FROM multi_zone_spreads)
          AND zone IN ('DE-LU', 'FR', 'NL', 'IT-NORD', 'BE')
        ORDER BY zone
    """)
    spreads: list[MarketPulseSpread] = []
    if sp is not None and not sp.empty:
        spreads = [
            MarketPulseSpread(
                zone=str(r.zone),
                css=_float(r.css),
                cds=_float(r.cds),
                regime=str(r.regime_threshold) if r.regime_threshold else None,
            )
            for r in sp.itertuples()
        ]

    # German reBAP: mean of the last settled day, about two weeks back, so it goes with its date
    im = db.query("SELECT current_ts, today_mean FROM imbalance_latest LIMIT 1")
    rebap_today_mean = _float(im.iloc[0]["today_mean"]) if im is not None and not im.empty else None

    # Fair-value z-score signal for each zone: frozen by the refresh job (empty if unbuilt).
    _sig_raw, _sig_meta = _frozen("frozen_market_pulse_signal", "")
    _sig_raw = _sig_raw or []
    signal: list[MarketPulseSignal] = [MarketPulseSignal(**s) for s in _sig_raw]

    return MarketPulseResponse(
        as_of=as_of,
        ttf_eur_mwh=ttf_latest,
        ttf_d1=ttf_d1,
        eua_eur_t=eua_latest,
        eua_d1=eua_d1,
        eu_storage_pct=eu_storage_pct,
        eu_storage_vs_avg5=eu_storage_vs_avg5,
        de_lu_price=de_lu_price,
        de_lu_vs_30d_pct=de_lu_vs_30d_pct,
        spreads=spreads,
        rebap_today_mean=rebap_today_mean,
        rebap_date=str(im.iloc[0]["current_ts"])[:10] if rebap_today_mean is not None else None,
        signal=signal,
        signal_built_at=_sig_meta.get("built_at"),
    )


@app.get("/api/brief", response_model=BriefResponse)
def brief():
    """The daily brief written by the last refresh; empty but valid when there is none."""
    row = db.query("SELECT payload, built_at FROM daily_brief")
    if row.empty:
        err = db.query("SELECT value FROM meta WHERE key = 'brief_build_error'")
        return BriefResponse(error="" if err.empty else str(err.iloc[0]["value"]))
    return BriefResponse(
        **json.loads(row.iloc[0]["payload"]), built_at=str(row.iloc[0]["built_at"])
    )


@app.get("/api/spreads/holding-period", response_model=HoldingPeriodResponse)
def spreads_holding_period(zone: str = "DE-LU"):
    """Nonlinear signal Sharpe vs holding period (1, 2, 3, 5, 7, 10 days).

    Tests whether the daily-rebalanced signal (k=1) is optimal given the OU half-lives
    from Phase 53, or whether amortising the transaction cost over a longer holding period
    improves the net Sharpe. At k days, the cost per day is EDGE_NET_COST/k and the signal
    has decayed toward the OU equilibrium by factor exp(-k*ln2/half_life).

    ``best_k`` is chosen after seeing the results, and the k > 1 Sharpes are overstated: they
    annualise overlapping k-day returns as if the days were independent.
    """
    zone = zone.upper()
    if zone not in FUNDAMENTAL_ZONES:
        raise HTTPException(status_code=400, detail=f"Zone must be one of {FUNDAMENTAL_ZONES}")

    result, meta = _frozen("frozen_holding_period", zone)
    if not result:
        raise _frozen_unavailable("holding period")

    return HoldingPeriodResponse(
        built_at=meta["built_at"],
        as_of=meta["as_of"],
        zone=result["zone"],
        cost=result["cost"],
        signal_window=result["signal_window"],
        best_k=result["best_k"],
        best_sharpe_net=result["best_sharpe_net"],
        periods=[
            HoldingPeriodRow(
                k=p["k"],
                n_periods=p["n_periods"],
                sharpe_gross=p.get("sharpe_gross"),
                sharpe_net=p.get("sharpe_net"),
                avg_daily_gross=p.get("avg_daily_gross"),
                avg_daily_net=p.get("avg_daily_net"),
                max_dd=p.get("max_dd"),
            )
            for p in result["periods"]
        ],
    )


@app.get("/api/spreads/signal-posture", response_model=SignalPostureResponse)
def spreads_signal_posture():
    """Today's fair-value reading for each fundamental zone.

    RICH = the day-ahead price is above the model, CHEAP = below, FAIR = |z| < 0.5; MILD from
    0.5 and STRONG from 1.0. The rule is the same in every wind regime: the drought-to-momentum
    switch it carried until 2026-12-12 had been retracted in Phase 47. It describes a residual
    and is not a position, since the day-ahead index cannot be held across delivery days.
    """
    result, meta = _frozen("frozen_signal_posture", "")
    if not result or not result.get("zones"):
        raise _frozen_unavailable("signal posture")

    return SignalPostureResponse(
        built_at=meta["built_at"],
        as_of=result.get("as_of"),
        zones=[ZonePostureRow(**z) for z in result["zones"]],
        n_rich=result["n_rich"],
        n_cheap=result["n_cheap"],
        n_fair=result["n_fair"],
        systematic=result["systematic"],
        systematic_note=result.get("systematic_note"),
    )


@app.get("/api/imbalance/rebap-zscore-correlation", response_model=RebapZscoreCorrelationResponse)
def imbalance_rebap_zscore_correlation():
    """Cross-market correlation: DE-LU fair-value z-score vs German reBAP daily mean.

    Quantifies how the DA market signal (power above/below fundamental fair value)
    relates to the real-time balancing market (reBAP). Both are driven by the same
    underlying factor - renewable output shortfall vs expectations. This endpoint
    returns the full correlation profile: Pearson and Spearman r, rolling 60-day
    correlation series, raw scatter, and a z-score quintile dose-response showing
    mean reBAP per z-score bucket.
    """
    result, meta = _frozen("frozen_rebap_zscore_correlation", "")
    if not result or result.get("n", 0) < 30:
        raise _frozen_unavailable("rebap zscore correlation")

    return RebapZscoreCorrelationResponse(
        built_at=meta["built_at"],
        as_of=meta["as_of"],
        n=result["n"],
        pearson_r=result["pearson_r"],
        spearman_r=result["spearman_r"],
        corr_window=result["corr_window"],
        rolling=[RebapZscoreRollingPoint(**r) for r in result["rolling"]],
        scatter=[RebapZscoreScatterPoint(**r) for r in result["scatter"]],
        dose_response=[RebapZscoreDoseBucket(**r) for r in result["dose_response"]],
    )


@app.get("/api/spreads/storage-factor-test", response_model=StorageFactorTestResponse)
def spreads_storage_factor_test(zone: str = "DE-LU"):
    """EU gas storage deviation as a fundamental factor: does it add information beyond TTF?

    Walk-forward test of whether adding EU gas storage fill% vs 5yr seasonal average
    improves the enriched nonlinear OLS fair-value model (P48+P54, 12 terms) by AIC,
    OOS RMSE, or proxy Sharpe. The key question: does gas scarcity/abundance (measured
    by inventory vs seasonal norm) predict DA power price residuals through a channel beyond
    what TTF spot already captures?

    Returns AIC verdict, coefficient stability, rolling correlation between storage deviation
    and the baseline enriched residual, and a scatter of the raw relationship.
    """
    result, meta = _frozen("frozen_storage_factor_test", zone.upper())
    if not result or result.get("n_oos", 0) < 30:
        raise _frozen_unavailable(f"storage factor test ({zone})")

    return StorageFactorTestResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result["as_of"],
        n_oos=result["n_oos"],
        source=result["source"],
        aic_delta_mean=result["aic_delta_mean"],
        bic_delta_mean=result["bic_delta_mean"],
        justified=result["justified"],
        pearson_r=result.get("pearson_r"),
        enriched=StorageFactorStats(**result["enriched"]),
        extended=StorageFactorStats(**result["extended"]),
        improvement=StorageFactorImprovementStats(**result["improvement"]),
        coef=StorageFactorCoef(**result["coef"]),
        rolling_corr=[StorageFactorRollingPoint(**r) for r in result["rolling_corr"]],
        scatter=[StorageFactorScatterPoint(**r) for r in result["scatter"]],
        current_storage_dev=result.get("current_storage_dev"),
        current_residual=result.get("current_residual"),
        corr_window=result["corr_window"],
    )


@app.get("/api/spreads/load-error-factor-test", response_model=LoadErrorFactorTestResponse)
def spreads_load_error_factor_test(zone: str = "DE-LU"):
    """D-1 load forecast error as a demand-side fundamental factor: does it add info beyond supply factors?

    Walk-forward test of whether D-1 load forecast error (actual load[t-1] - forecast load[t-1])
    improves the enriched nonlinear OLS fair-value model (P48+P54, 12 terms). Tests the
    demand-side channel: does yesterday's demand surprise predict today's DA price residual?

    Returns AIC verdict, coefficient stability, rolling correlation, and scatter.
    """
    result, meta = _frozen("frozen_load_error_factor_test", zone.upper())
    if not result or result.get("n_oos", 0) < 30:
        raise _frozen_unavailable(f"load error factor test ({zone})")

    return LoadErrorFactorTestResponse(
        built_at=meta["built_at"],
        zone=result["zone"],
        as_of=result["as_of"],
        n_oos=result["n_oos"],
        source=result["source"],
        aic_delta_mean=result["aic_delta_mean"],
        bic_delta_mean=result["bic_delta_mean"],
        justified=result["justified"],
        pearson_r=result.get("pearson_r"),
        enriched=StorageFactorStats(**result["enriched"]),
        extended=StorageFactorStats(**result["extended"]),
        improvement=StorageFactorImprovementStats(**result["improvement"]),
        coef=StorageFactorCoef(**result["coef"]),
        rolling_corr=[LoadErrorRollingPoint(**r) for r in result["rolling_corr"]],
        scatter=[LoadErrorScatterPoint(**r) for r in result["scatter"]],
        current_load_err=result.get("current_load_err"),
        current_residual=result.get("current_residual"),
        corr_window=result["corr_window"],
    )


@app.get("/api/spreads/zone-signal-correlations", response_model=ZoneSignalCorrelationResponse)
def spreads_zone_signal_correlations():
    """Pairwise signal correlations across the 5 fundamental zones.

    Computes the OOS nonlinear z-score for each zone and measures their pairwise
    Pearson correlations over the full OOS window and the last 30 days. The average
    pairwise 30d correlation is the portfolio concentration metric: when high (>0.65)
    the 5-zone portfolio is effectively one directional trade, not 5 independent positions.

    Returns the full correlation matrix, rolling concentration time series, and the top
    pairs ranked by largest full-sample vs current-30d divergence.
    """
    result, meta = _frozen("frozen_zone_signal_correlations", "")
    if not result or result.get("n_oos", 0) < 30:
        raise _frozen_unavailable("zone signal correlations")

    return ZoneSignalCorrelationResponse(
        built_at=meta["built_at"],
        zones=result["zones"],
        n_oos=result["n_oos"],
        as_of=result["as_of"],
        corr_full=result["corr_full"],
        corr_30d=result["corr_30d"],
        concentration_full=result["concentration_full"],
        concentration_30d=result["concentration_30d"],
        concentration_alert=result["concentration_alert"],
        concentration_threshold=result["concentration_threshold"],
        rolling_concentration=[ZoneSignalCorrPoint(**p) for p in result["rolling_concentration"]],
        pairs=[
            ZoneSignalPair(
                zone_a=p["zone_a"],
                zone_b=p["zone_b"],
                full_pearson=p["full_pearson"],
                current_30d=p["current_30d"],
                series=[ZoneSignalPairSeries(**s) for s in p["series"]],
            )
            for p in result["pairs"]
        ],
        current_zscores=result["current_zscores"],
    )


@app.get("/api/spreads/price-variance-decomp", response_model=PriceVarianceDecompResponse)
def spreads_price_variance_decomp():
    """EU power price variance decomposition by fundamental driver.

    Uses linear OLS (same as fundamental model) to attribute each zone's price variance
    to TTF gas price, EUA carbon price, wind share, solar share, and residual. Attribution
    is computed via the Pratt decomposition: att_i = beta_i * cov(Xi, Y) / var(Y), which
    partitions R-squared exactly. Residual = 1 - R2 and captures nuclear, hydro, congestion,
    and demand shocks not explained by the four fundamental factors.

    Key finding (last 365 days): DE-LU is 64% wind-driven; IT-NORD is 53% gas-price-driven;
    FR has 52% residual (nuclear availability dominates). Confirms the structural split between
    gas-marginal (IT-NORD) and renewable-marginal (DE-LU) zones visible in the pass-through
    coefficient analysis.
    """

    def _compute():
        from datetime import date as _date

        import numpy as np

        WINDOW_DAYS = 365
        FUNDAMENTAL_ZONES_LOCAL = ["DE-LU", "FR", "NL", "IT-NORD", "BE"]

        rows: list[PriceVarianceZoneRow] = []
        as_of = str(_date.today())

        for zone in FUNDAMENTAL_ZONES_LOCAL:
            df = db.query(
                f"""
                SELECT p.base_eur AS power,
                       pr.ttf_eur_mwh AS ttf,
                       pr.eua_eur_t AS eua,
                       g.wind / NULLIF(g.total_mw, 0) * 100 AS wind_pct,
                       g.solar / NULLIF(g.total_mw, 0) * 100 AS solar_pct
                FROM power_daily p
                JOIN prices_daily pr ON pr.price_date = p.price_date
                JOIN generation_daily g ON g.zone = p.zone AND g.gen_date = p.price_date
                WHERE p.zone = ?
                  AND p.base_eur IS NOT NULL AND pr.ttf_eur_mwh IS NOT NULL
                  AND pr.eua_eur_t IS NOT NULL AND g.wind IS NOT NULL
                  AND g.solar IS NOT NULL AND g.total_mw > 0
                  AND p.price_date >= CURRENT_DATE - INTERVAL {WINDOW_DAYS} DAY
                ORDER BY p.price_date
                """,
                [zone],
            )
            if df is None or len(df) < 30:
                continue

            Y = df["power"].values.astype(float)
            ttf = df["ttf"].values.astype(float)
            eua = df["eua"].values.astype(float)
            wind = df["wind_pct"].values.astype(float)
            solar = df["solar_pct"].values.astype(float)

            X = np.column_stack([np.ones(len(Y)), ttf, eua, wind, solar])
            coefs, _, _, _ = np.linalg.lstsq(X, Y, rcond=None)
            b_ttf, b_eua, b_wind, b_solar = coefs[1:]

            var_Y = float(np.var(Y))
            if var_Y < 1e-10:
                continue

            cov_ttf = float(np.cov(ttf, Y)[0, 1])
            cov_eua = float(np.cov(eua, Y)[0, 1])
            cov_wind = float(np.cov(wind, Y)[0, 1])
            cov_solar = float(np.cov(solar, Y)[0, 1])

            att_ttf = float(b_ttf * cov_ttf / var_Y)
            att_eua = float(b_eua * cov_eua / var_Y)
            att_wind = float(b_wind * cov_wind / var_Y)
            att_solar = float(b_solar * cov_solar / var_Y)
            r2 = att_ttf + att_eua + att_wind + att_solar
            att_residual = float(1.0 - r2)

            rows.append(
                PriceVarianceZoneRow(
                    zone=zone,
                    n=len(df),
                    att_ttf=round(att_ttf, 4),
                    att_eua=round(att_eua, 4),
                    att_wind=round(att_wind, 4),
                    att_solar=round(att_solar, 4),
                    att_residual=round(att_residual, 4),
                    r2=round(r2, 4),
                )
            )

        return PriceVarianceDecompResponse(
            zones=rows,
            window_days=WINDOW_DAYS,
            as_of=as_of,
        )

    return _cached_compute("price_variance_decomp", _compute, ttl=3600)


@app.get("/api/spreads/congestion-premium", response_model=CongestionPremiumResponse)
def spreads_congestion_premium():
    """Interconnection congestion premium: price spread attributable to grid capacity constraints.

    For each active fundamental-zone border, computes:
      - Average utilization %
      - Days saturated (>90%)
      - Spread when saturated vs free (<50%) = congestion premium

    Focus border: FR -> IT-NORD (most significant in EU power market). The NTC is consistently
    at 95-100% utilization; the 43 EUR/MWh congestion premium (spread_saturated -
    spread_free) means Italian consumers pay 43 EUR/MWh more than French consumers
    specifically because of grid capacity constraints, not fundamental fuel cost differences.
    The premium widened to 88 EUR/MWh in June 2026 (summer cooling demand spike + spring
    French nuclear maintenance outages).
    """

    def _compute():
        from datetime import date as _date

        FUNDAMENTAL_ZONES_LOCAL = ["DE-LU", "FR", "BE", "NL", "IT-NORD"]
        FOCUS = ("FR", "IT-NORD")
        as_of_date = str(_date.today())

        zones_ph = ", ".join(f"'{z}'" for z in FUNDAMENTAL_ZONES_LOCAL)

        border_df = db.query(
            f"""
            SELECT c.from_zone, c.to_zone,
                   AVG(c.utilization_pct) AS avg_util,
                   SUM(CASE WHEN c.utilization_pct > 90 THEN 1 ELSE 0 END) AS days_saturated,
                   COUNT(*) AS n_days,
                   AVG(CASE WHEN c.utilization_pct > 90 THEN ABS(pf.base_eur - pt.base_eur) END) AS spread_saturated,
                   AVG(CASE WHEN c.utilization_pct <= 50 THEN ABS(pf.base_eur - pt.base_eur) END) AS spread_free,
                   AVG(ABS(pf.base_eur - pt.base_eur)) AS spread_avg
            FROM congestion_daily c
            JOIN power_daily pf ON pf.zone = c.from_zone AND pf.price_date = c.price_date
            JOIN power_daily pt ON pt.zone = c.to_zone AND pt.price_date = c.price_date
            WHERE c.from_zone IN ({zones_ph}) AND c.to_zone IN ({zones_ph})
              AND pf.base_eur IS NOT NULL AND pt.base_eur IS NOT NULL
            GROUP BY c.from_zone, c.to_zone
            HAVING COUNT(*) >= 30
            ORDER BY AVG(ABS(pf.base_eur - pt.base_eur)) DESC
            """
        )

        borders: list[CongestionPremiumRow] = []
        if border_df is not None:
            for r in border_df.itertuples():
                sat = float(r.spread_saturated) if r.spread_saturated is not None else None
                free = float(r.spread_free) if r.spread_free is not None else None
                premium = (sat - free) if (sat is not None and free is not None) else None
                borders.append(
                    CongestionPremiumRow(
                        from_zone=str(r.from_zone),
                        to_zone=str(r.to_zone),
                        avg_util_pct=round(float(r.avg_util), 1),
                        days_saturated=int(r.days_saturated or 0),
                        n_days=int(r.n_days),
                        pct_saturated=round(float(r.days_saturated or 0) / int(r.n_days) * 100, 1),
                        spread_saturated=round(sat, 1) if sat is not None else None,
                        spread_free=round(free, 1) if free is not None else None,
                        spread_avg=round(float(r.spread_avg), 1),
                        congestion_premium=round(premium, 1) if premium is not None else None,
                    )
                )

        # Focus border scatter (daily utilization vs spread)
        scatter_df = db.query(
            """
            SELECT c.price_date::VARCHAR AS price_date,
                   c.utilization_pct,
                   ABS(pf.base_eur - pt.base_eur) AS spread_eur
            FROM congestion_daily c
            JOIN power_daily pf ON pf.zone = ? AND pf.price_date = c.price_date
            JOIN power_daily pt ON pt.zone = ? AND pt.price_date = c.price_date
            WHERE c.from_zone = ? AND c.to_zone = ?
              AND pf.base_eur IS NOT NULL AND pt.base_eur IS NOT NULL
            ORDER BY c.price_date
            """,
            [FOCUS[0], FOCUS[1], FOCUS[0], FOCUS[1]],
        )
        scatter: list[CongestionScatterPoint] = []
        if scatter_df is not None:
            for r in scatter_df.itertuples():
                scatter.append(
                    CongestionScatterPoint(
                        price_date=str(r.price_date),
                        utilization_pct=round(float(r.utilization_pct), 1),
                        spread_eur=round(float(r.spread_eur), 1),
                    )
                )

        # Monthly trend for focus border
        monthly_df = db.query(
            """
            SELECT DATE_TRUNC('month', c.price_date)::VARCHAR AS month,
                   AVG(ABS(pf.base_eur - pt.base_eur)) AS avg_spread,
                   AVG(c.utilization_pct) AS avg_util
            FROM congestion_daily c
            JOIN power_daily pf ON pf.zone = ? AND pf.price_date = c.price_date
            JOIN power_daily pt ON pt.zone = ? AND pt.price_date = c.price_date
            WHERE c.from_zone = ? AND c.to_zone = ?
              AND pf.base_eur IS NOT NULL AND pt.base_eur IS NOT NULL
            GROUP BY DATE_TRUNC('month', c.price_date)
            ORDER BY month
            """,
            [FOCUS[0], FOCUS[1], FOCUS[0], FOCUS[1]],
        )
        monthly: list[CongestionMonthlyPoint] = []
        if monthly_df is not None:
            for r in monthly_df.itertuples():
                monthly.append(
                    CongestionMonthlyPoint(
                        month=str(r.month)[:10],
                        avg_spread=round(float(r.avg_spread), 1),
                        avg_util=round(float(r.avg_util), 1),
                    )
                )

        # Current focus border stats (latest available day)
        focus_current = next(
            (b for b in borders if b.from_zone == FOCUS[0] and b.to_zone == FOCUS[1]), None
        )
        current_scatter = scatter[-1] if scatter else None

        return CongestionPremiumResponse(
            borders=borders,
            focus_border=f"{FOCUS[0]}-{FOCUS[1]}",
            focus_scatter=scatter,
            focus_monthly=monthly,
            focus_premium=focus_current.congestion_premium if focus_current else None,
            focus_current_spread=current_scatter.spread_eur if current_scatter else None,
            focus_current_util=current_scatter.utilization_pct if current_scatter else None,
            as_of=as_of_date,
        )

    return _cached_compute("congestion_premium", _compute, ttl=3600)


# ---------------------------------------------------------------------------
# Hydro reservoir endpoints (Phase 84)
# ---------------------------------------------------------------------------


@app.get("/api/hydro/map", response_model=HydroMapResponse)
def hydro_map():
    """Latest hydro reservoir level per country, for the choropleth."""
    rows_df = db.query(
        "SELECT country, week_date, stored_twh, vs_avg5_pct, yoy_pct, rank5yr_pct FROM hydro_reservoir_latest ORDER BY stored_twh DESC"
    )
    countries = (
        [
            HydroCountryLatest(
                country=r.country,
                week_date=str(r.week_date),
                stored_twh=_float(r.stored_twh),
                vs_avg5_pct=_float(r.vs_avg5_pct),
                yoy_pct=_float(r.yoy_pct),
                rank5yr_pct=_float(r.rank5yr_pct),
            )
            for r in rows_df.itertuples()
        ]
        if not rows_df.empty
        else []
    )
    return HydroMapResponse(countries=countries, refreshed_at=_meta_val("refreshed_at_hydro"))


@app.get("/api/hydro/country/{cc}", response_model=HydroCountryResponse)
def hydro_country(cc: str):
    """Reservoir history and the five-year seasonal band for one country."""
    import datetime as _dt

    cc = cc.upper()
    latest_df = db.query(
        "SELECT country, week_date, stored_twh, vs_avg5_pct, yoy_pct, rank5yr_pct FROM hydro_reservoir_latest WHERE country = ?",
        [cc],
    )
    if latest_df.empty:
        raise HTTPException(status_code=404, detail=f"Hydro country not found: {cc}")

    r = latest_df.iloc[0]
    latest = HydroCountryLatest(
        country=cc,
        week_date=str(r["week_date"]),
        stored_twh=_float(r["stored_twh"]),
        vs_avg5_pct=_float(r["vs_avg5_pct"]),
        yoy_pct=_float(r["yoy_pct"]),
        rank5yr_pct=_float(r["rank5yr_pct"]),
    )

    current_year = _dt.datetime.now(_dt.UTC).year
    hist_df = db.query(
        """
        SELECT week_date::VARCHAR AS week_date, stored_twh
        FROM hydro_reservoir_history
        WHERE country = ? AND YEAR(week_date::DATE) >= ?
        ORDER BY week_date
        """,
        [cc, current_year - 1],
    )
    history = (
        [
            HydroHistPoint(week_date=str(row.week_date), stored_twh=_float(row.stored_twh))
            for row in hist_df.itertuples()
        ]
        if not hist_df.empty
        else []
    )

    seasonal_df = db.query(
        "SELECT week_of_year, avg5_twh, min5_twh, max5_twh FROM hydro_reservoir_seasonal WHERE country = ? ORDER BY week_of_year",
        [cc],
    )
    seasonal = (
        [
            HydroSeasonalPoint(
                week_of_year=int(row.week_of_year),
                avg5_twh=_float(row.avg5_twh),
                min5_twh=_float(row.min5_twh),
                max5_twh=_float(row.max5_twh),
            )
            for row in seasonal_df.itertuples()
        ]
        if not seasonal_df.empty
        else []
    )

    return HydroCountryResponse(country=cc, history=history, seasonal=seasonal, latest=latest)


@app.get("/api/hydro/price-balance", response_model=HydroBalanceResponse)
def hydro_price_balance():
    """Reservoir balance (vs 5yr seasonal norm) vs weekly DA price, per country.

    Quantifies the hydrological-balance price fundamental: a strongly negative
    correlation marks a hydro-set market (low reservoirs -> high prices); near
    zero marks a thermally-set market where reservoir levels do not move price.
    """
    summary_df = db.query(
        """
        SELECT country, n_weeks, corr, corr_diff, r2, slope_eur_per_pct, latest_week,
               current_balance_pct, current_price_eur, fitted_price_eur, residual_eur
        FROM hydro_price_balance_summary
        ORDER BY corr
        """
    )
    countries = (
        [
            HydroBalanceCountry(
                country=r.country,
                n_weeks=int(r.n_weeks),
                corr=_float(r.corr),
                corr_diff=_float(r.corr_diff),
                r2=_float(r.r2),
                slope_eur_per_pct=_float(r.slope_eur_per_pct),
                latest_week=str(r.latest_week),
                current_balance_pct=_float(r.current_balance_pct),
                current_price_eur=_float(r.current_price_eur),
                fitted_price_eur=_float(r.fitted_price_eur),
                residual_eur=_float(r.residual_eur),
            )
            for r in summary_df.itertuples()
        ]
        if not summary_df.empty
        else []
    )

    series_df = db.query(
        "SELECT country, week_date, balance_pct, price_eur FROM hydro_price_balance_series ORDER BY country, week_date"
    )
    series = (
        [
            HydroBalancePoint(
                country=r.country,
                week_date=str(r.week_date),
                balance_pct=_float(r.balance_pct),
                price_eur=_float(r.price_eur),
            )
            for r in series_df.itertuples()
        ]
        if not series_df.empty
        else []
    )

    return HydroBalanceResponse(
        countries=countries, series=series, refreshed_at=_meta_val("refreshed_at_hydro")
    )
