#!/usr/bin/env python
"""energy-refresh: rebuild energy_hub.duckdb from the market_data PostgreSQL DB.

Usage:
    python scripts/refresh.py              # run ingest then rebuild
    python scripts/refresh.py --skip-ingest  # rebuild only (for tests / no fresh ingest)

Exit codes: 0 = ok, 1 = rebuild failed (ingest failures are warnings only).
"""

# The analytics imports below have to follow the sys.path.insert that puts
# backend/ on the path, so they cannot move to the top of the file.
# ruff: noqa: E402

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, datetime
from multiprocessing import get_context
from pathlib import Path

import duckdb
import pandas as pd
from loguru import logger

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENERGY_DB = BACKEND_DIR / "data" / "energy_hub.duckdb"
ENERGY_DB_TMP = BACKEND_DIR / "data" / "energy_hub_new.duckdb"
ENERGY_DB_TS = BACKEND_DIR / "data" / "energy_hub.duckdb.ts"
MARKET_DATA_DIR = Path(__file__).resolve().parents[3] / "market-data"
MARKET_DATA_VENV = MARKET_DATA_DIR / ".venv" / "bin" / "python"

# Import analytics modules (script lives in scripts/, analytics one level up in backend/)
sys.path.insert(0, str(BACKEND_DIR))
from analytics.battery import build_battery_tables
from analytics.brief import finish_snapshot as finish_brief
from analytics.congestion import build_congestion_tables
from analytics.divergence import build_divergence_tables
from analytics.flows import build_flows_tables
from analytics.freshness import assess, build_freshness
from analytics.frozen import freeze_snapshot
from analytics.gas import build_facilities_table, build_storage_tables
from analytics.gas_flows import build_gas_flows_tables
from analytics.generation import build_generation_tables, compute_forecast_accuracy
from analytics.heat_calls import finish_snapshot as finish_heat_calls
from analytics.heat_cuts import build_heat_cuts
from analytics.heat_risk import build_heat_risk_tables
from analytics.hedge import build_hedge_tables
from analytics.hub_calls import finish_snapshot
from analytics.hydro import build_hydro_tables
from analytics.hydro_balance import build_hydro_price_balance
from analytics.imbalance import build_imbalance_tables
from analytics.imbalance_calls import finish_snapshot as finish_imbalance_calls
from analytics.imbalance_estimate import TABLE_SCHEMAS as IMBALANCE_ESTIMATE_SCHEMAS
from analytics.imbalance_estimate import build_imbalance_estimate_tables
from analytics.island import build_island_tables
from analytics.lng import build_lng_tables
from analytics.power import build_power_correlations, build_power_tables
from analytics.spreads import build_spreads_tables
from analytics.track_record import TABLE_SCHEMAS as TRACK_RECORD_SCHEMAS
from analytics.track_record import build_track_record_tables, empty_tables
from analytics.track_record_battery import TABLE_SCHEMAS as BATTERY_RECORD_SCHEMAS
from analytics.track_record_battery import build_battery_record_tables
from analytics.track_record_gas import TABLE_SCHEMAS as GAS_RECORD_SCHEMAS
from analytics.track_record_gas import build_gas_record_tables
from analytics.track_record_reserve import TABLE_SCHEMAS as RESERVE_RECORD_SCHEMAS
from analytics.track_record_reserve import build_reserve_record_tables
from analytics.track_record_yardstick import TABLE_SCHEMAS as YARDSTICK_SCHEMAS
from analytics.track_record_yardstick import build_yardstick_tables
from analytics.us_gas import build_us_storage_tables
from analytics.us_plants import build_us_plants_table
from analytics.us_power import build_us_power_tables

# Fetchers run before every rebuild, inside one time budget (INGEST_BUDGET_S), so order decides
# what is lost when ENTSO-E is slow: every other source first, then ENTSO-E. From 2026-12-10 to
# 12-17 the ENTSO-E steps stood in the middle and used the budget up on most runs; the sources
# after them were skipped, among them Corsica, which EDF deletes after 14 days. Within ENTSO-E,
# gen-full goes before the border fetchers: the nightly ingest also runs those, never gen-full.
#
# NOT in this list on purpose:
#   smard-imbalance-de - disabled fetcher, raises on call. SMARD module 4169 is the
#     DE/LU day-ahead price, not reBAP. Superseded by rebap-de (Netztransparenz).
# Sources fetched at the same time, one lane per service: the lanes ask different servers, so a slow
# one holds up only its own. In a lane, fetchers run in order. One after another, all of it took 13 to
# 23 min a run (2026-12-23 to 12-28).
_GAS_STORAGE = [
    "agsi",
    "agsi-facilities",
    "alsi",
    "alsi-facilities",
]
_OTHER = [
    "ttf",
    "nbp",
    "eia-natgas",
    "eia-natgas-storage",
    "eua-carbon",
    # EEX primary auctions set the EUA level (load_eua_calibrated_daily rescales CO2.L)
    "eex-eua-auctions",
    "coal-api2",
    # Corsica (FR-COR) is not an ENTSO-E zone, so entso-e-gen-full never sees it. EDF's
    # realtime feed keeps only a rolling 14-day window, so this must run at least once a
    # fortnight or the intervening days are lost for good.
    "edf-sei-corsica",
    # Great Britain is not an ENTSO-E zone since Brexit: prices from Elexon (converted at
    # the ECB fixing, so ecb-fx must run with them), generation mix from NESO.
    "ecb-fx",
    "gb-market-index",
    "gb-generation",
    "entsog",
    "rebap-de",
    # Same table (imbalance_prices_de.nrv_mw), feeds build_rebap_signal's nrv_dev_lag1
    # feature (see docs/ROADMAP.md Phase 87). Must run alongside rebap-de or nrv_mean_mw
    # goes stale while the reBAP columns next to it keep updating.
    "nrv-saldo-de",
    "worldmonitor",
    # Out by 11:45 Brussels, for /track-record's comparison with outside models.
    "energybench",
]
# ENTSO-E answers in 15-20 s whatever the load and allows 400 requests a minute. Each fetcher asks for 8
# series at once, so two lanes make at most 16, some 60 a minute.
# The nightly ingest covers ntc and scheduled, so what only runs here goes before them.
_ENTSOE = ["entso-e-prices", "entso-e-gen-full"]
_ENTSOE_2 = [
    "entso-e-gen-forecast",
    "entso-e-load",
    "entso-e-hydro",
    "entso-e-ntc",
    "entso-e-scheduled",
]
INGEST_LANES = [_GAS_STORAGE, _OTHER, _ENTSOE, _ENTSOE_2]
INGEST_FETCHERS = [f for lane in INGEST_LANES for f in lane]

# Options of a fetcher that is not run bare. The nightly ingest stops before today's delivery, so the
# zones read on /spreads next to DE-LU (which has its own half-hourly timer in market-data) were a
# trading day behind it. --ahead 1 asks for today and tomorrow. The load forecasts of NL, BE and FR
# already come from market-data's neighbour-load timer.
INGEST_ARGS = {
    "entso-e-gen-forecast": [
        *("--zone", "NL", "--zone", "BE", "--zone", "FR", "--zone", "IT-NORD"),
        *("--ahead", "1"),
    ],
    "entso-e-load": ["--zone", "IT-NORD", "--kind", "forecast", "--ahead", "1"],
}

# Per-fetcher subprocess timeouts in seconds. Anything unlisted gets DEFAULT_INGEST_TIMEOUT.
DEFAULT_INGEST_TIMEOUT = 600
# Ceilings for pathological cases, not expected durations. ENTSO-E answers 429 with a
# [60, 120, 240, 480]s backoff ladder (see _RATE_LIMIT_BACKOFF), so a fetcher that gets
# rate-limited can legitimately sit for ~15 min per chunk without being stuck. Keep every
# value under the unit's TimeoutStartSec (3600s) or it can never fire.
INGEST_TIMEOUTS = {
    # 45 zones, ~4 days each since the progress-marker fix - normally under a minute.
    # Was 10800 back when a broken marker made this re-fetch from 2021 on every run.
    "entso-e-gen-full": 1800,
    # Both walk every border pair and regularly ran past the old flat 600s ceiling,
    # which silently left the congestion tables a day behind the price tables.
    "entso-e-ntc": 1800,
    "entso-e-scheduled": 1800,
}


# Wall-clock budget for the whole ingest phase. The per-fetcher ceilings add up to far more
# than the unit's TimeoutStartSec=3600, so when ENTSO-E degrades (599s from 2026-12-07,
# about 120 s lost per failed chunk) the fetches ate the hour and systemd killed the unit
# before the rebuild: the site stayed on the 2026-12-08 14:19 snapshot for two days. The
# build phase itself takes ~2 min (14:18:16 -> 14:19:40 on 2026-12-08); 45 min of fetching
# leaves it 15 min. Past the deadline the remaining fetchers are skipped (logged) and the
# rebuild runs on whatever the DB already holds.
INGEST_BUDGET_S = 2700


# Two runs a day. A source that failed or was skipped on the last four fails the unit, after the
# rebuild, so that alert-email reports it; then once a week. Until 2026-12-23 it was only a warning
# in the journal, and the border steps were cut short on every run for weeks.
INGEST_ALERT_AFTER = 4
INGEST_ALERT_EVERY = 14


def run_ingest(fetcher: str, timeout: float | None = None) -> str | None:
    """Run market-data ingest.py for one fetcher. Returns None if OK, else what went wrong.

    ``timeout`` caps the fetcher's own ceiling (used to keep the phase inside its budget).
    """
    try:
        fetch_timeout = INGEST_TIMEOUTS.get(fetcher, DEFAULT_INGEST_TIMEOUT)
        if timeout is not None:
            fetch_timeout = min(fetch_timeout, timeout)
        result = subprocess.run(
            [str(MARKET_DATA_VENV), "ingest.py", fetcher, *INGEST_ARGS.get(fetcher, [])],
            cwd=str(MARKET_DATA_DIR),
            capture_output=True,
            text=True,
            timeout=fetch_timeout,
        )
        if result.returncode != 0:
            logger.warning(f"ingest {fetcher} exited {result.returncode}: {result.stderr[:500]}")
            last = result.stderr.strip().splitlines()[-1:] or [f"exit {result.returncode}"]
            return last[0]
        logger.info(f"ingest {fetcher}: OK")
        return None
    except subprocess.TimeoutExpired:
        logger.warning(f"ingest {fetcher}: timed out after {fetch_timeout:.0f}s")
        return f"timed out after {fetch_timeout:.0f}s"
    except Exception as e:
        logger.warning(f"ingest {fetcher}: {e!r}")
        return repr(e)


def run_ingest_phase(
    fetchers: list[str],
    budget_s: float = INGEST_BUDGET_S,
    run: Callable[..., str | None] = run_ingest,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, str]:
    """Run each fetcher in order inside one wall-clock budget; return those that failed, with why.

    A fetcher starts only if at least 60 s of budget remain, and its timeout is cut to what
    remains, so the phase can never outlive the budget by more than process teardown.
    """
    deadline = clock() + budget_s
    failed: dict[str, str] = {}
    skipped: list[str] = []
    for fetcher in fetchers:
        remaining = deadline - clock()
        if remaining < 60:
            skipped.append(fetcher)
            failed[fetcher] = "skipped, the ingest budget was spent"
            continue
        error = run(fetcher, timeout=remaining)
        if error is not None:
            failed[fetcher] = error
    if skipped:
        logger.warning(
            f"ingest budget of {budget_s:.0f}s spent; skipped {len(skipped)} fetchers: "
            + ", ".join(skipped)
        )
    return failed


def run_ingest_lanes(
    lanes: list[list[str]] | None = None,
    budget_s: float = INGEST_BUDGET_S,
    run: Callable[..., str | None] = run_ingest,
) -> dict[str, str]:
    """Run the lanes at the same time, each inside the whole budget; return all that failed."""
    lanes = INGEST_LANES if lanes is None else lanes
    with ThreadPoolExecutor(len(lanes), thread_name_prefix="ingest") as pool:
        done = pool.map(lambda lane: run_ingest_phase(lane, budget_s, run), lanes)
        return {fetcher: why for failed in done for fetcher, why in failed.items()}


def ingest_alert(failed: dict[str, str], n_sources: int) -> str:
    """Record this run's failures and return what to alert about, or an empty string."""
    from loaders import run_health

    failing = run_health.record("energy-refresh", failed)
    if run_health.broken(len(failed), n_sources):
        return f"{len(failed)} of {n_sources} sources failed: {', '.join(failed)}"
    names = run_health.repeated(failing, INGEST_ALERT_AFTER, INGEST_ALERT_EVERY)
    return f"still failing:\n{run_health.alert_text(failing, names)}" if names else ""


def rebuild() -> None:
    """Rebuild energy_hub.duckdb into a temp file and atomically swap it in."""
    # The two longest steps (90 s and 70 s of the 280 s) need nothing from the others: each gets a
    # process of its own, and its result is collected below, where the step used to run.
    pool = ProcessPoolExecutor(2, mp_context=get_context("spawn"))
    track_record = pool.submit(build_track_record_tables)
    generation = pool.submit(build_generation_tables)
    pool.shutdown(wait=False)

    logger.info("Building storage tables from market_data (PostgreSQL)...")
    storage_tables = build_storage_tables()

    logger.info("Building LNG terminal tables from market_data (PostgreSQL)...")
    lng_tables = build_lng_tables()

    logger.info("Building nuclear heat risk tables from Open-Meteo...")
    heat_risk_tables = build_heat_risk_tables()
    heat_cuts, heat_cuts_polled_at = build_heat_cuts()

    logger.info("Building UGS facilities reference table...")
    facilities_df = build_facilities_table()

    logger.info("Building power tables from market_data (PostgreSQL)...")
    power_tables = build_power_tables()

    logger.info("Building 30d power zone correlation matrix...")
    power_corr = build_power_correlations(power_tables["power_daily"])

    logger.info("Building cross-zone price divergence tables...")
    divergence_tables = build_divergence_tables(power_tables["power_daily"])

    logger.info("Building spreads/prices tables from market_data (PostgreSQL)...")
    spreads_tables = build_spreads_tables()

    logger.info("Building TTF hedging-policy backtest from market_data (PostgreSQL)...")
    try:
        hedge_tables = build_hedge_tables()
    except Exception as exc:  # a data hole must not take the whole refresh down
        logger.warning(f"hedge backtest failed, tables left empty: {exc!r}")
        hedge_tables = {}

    logger.info("Collecting the forecast-desk track record from market_data (PostgreSQL)...")
    track_record_error = ""
    try:
        track_record_tables = track_record.result()
    except Exception as exc:
        track_record_error = repr(exc)  # a ledger or scoring problem must not take the refresh down
        logger.warning(f"track record failed, tables left empty: {exc!r}")
        track_record_tables = empty_tables()
    gas_record_error = ""
    try:
        gas_record_tables = build_gas_record_tables()
    except Exception as exc:
        gas_record_error = repr(exc)
        logger.warning(f"gas storage record failed, tables left empty: {exc!r}")
        gas_record_tables = {}
    battery_record_error = ""
    try:
        battery_record_tables = build_battery_record_tables()
    except Exception as exc:
        battery_record_error = repr(exc)
        logger.warning(f"battery record failed, tables left empty: {exc!r}")
        battery_record_tables = {}
    reserve_record_error = ""
    try:
        reserve_record_tables = build_reserve_record_tables()
    except Exception as exc:
        reserve_record_error = repr(exc)
        logger.warning(f"reserve battery record failed, tables left empty: {exc!r}")
        reserve_record_tables = {}
    imbalance_estimate_error = ""
    try:
        imbalance_estimate_tables = build_imbalance_estimate_tables()
    except Exception as exc:
        imbalance_estimate_error = repr(exc)
        logger.warning(f"imbalance estimate failed, tables left empty: {exc!r}")
        imbalance_estimate_tables = {}
    yardstick_error = ""
    try:
        yardstick_tables = build_yardstick_tables()
    except Exception as exc:
        yardstick_error = repr(exc)
        logger.warning(f"EnergyBench comparison failed, table left empty: {exc!r}")
        yardstick_tables = {}

    logger.info("Building cross-border flows from market_data (PostgreSQL)...")
    flows_tables = build_flows_tables()

    logger.info("Collecting the generation mix from market_data (PostgreSQL)...")
    generation_tables = generation.result()

    logger.info("Building island (FR-COR) system tables from market_data (PostgreSQL)...")
    island_tables = build_island_tables()

    logger.info("Building wind/solar forecast accuracy from market_data (PostgreSQL)...")
    forecast_accuracy_df = compute_forecast_accuracy(window_days=90)

    logger.info("Building ENTSOG physical gas flows from market_data (PostgreSQL)...")
    gas_flows_tables = build_gas_flows_tables()

    logger.info("Building power congestion (NTC vs scheduled) from market_data (PostgreSQL)...")
    congestion_tables = build_congestion_tables()

    logger.info("Building German reBAP imbalance tables from market_data (PostgreSQL)...")
    imbalance_tables = build_imbalance_tables()

    logger.info("Building battery oracle dispatch tables...")
    battery_tables = build_battery_tables()

    logger.info("Building US natural gas storage tables from market_data (PostgreSQL)...")
    us_storage_tables = build_us_storage_tables()

    logger.info("Building US power generation mix from EIA API...")
    eia_key = _read_eia_key()
    us_power_tables = (
        build_us_power_tables(eia_key)
        if eia_key
        else {"us_power_hourly": pd.DataFrame(), "us_power_latest": pd.DataFrame()}
    )

    logger.info("Building hydro reservoir tables from market_data (PostgreSQL)...")
    hydro_tables = build_hydro_tables()

    logger.info("Building hydro balance vs price tables from market_data (PostgreSQL)...")
    hydro_balance_tables = build_hydro_price_balance()

    logger.info("Loading US NG power plants dataset (cleanview + EIA-860)...")
    us_plants_df = build_us_plants_table()

    # Write to a fresh temp file so we never contend with the API's read-only
    # thread-local connections on energy_hub.duckdb.  Atomic rename at the end
    # means the API always serves a fully-consistent snapshot.
    ENERGY_DB.parent.mkdir(exist_ok=True)
    if ENERGY_DB_TMP.exists():
        ENERGY_DB_TMP.unlink()
    conn = duckdb.connect(str(ENERGY_DB_TMP))
    try:
        conn.execute("BEGIN TRANSACTION")

        _write_storage(conn, storage_tables)
        _write_lng(conn, lng_tables)
        _write_facilities(conn, facilities_df)
        _write_power(conn, power_tables)
        _write_power_correlations(conn, power_corr)
        _write_divergence(conn, divergence_tables)
        _write_spreads(conn, spreads_tables)
        _write_hedge(conn, hedge_tables)
        _write_track_record(conn, track_record_tables)
        _write_track_record(conn, gas_record_tables, GAS_RECORD_SCHEMAS)
        _write_track_record(conn, battery_record_tables, BATTERY_RECORD_SCHEMAS)
        _write_track_record(conn, reserve_record_tables, RESERVE_RECORD_SCHEMAS)
        _write_track_record(conn, yardstick_tables, YARDSTICK_SCHEMAS)
        _write_track_record(conn, imbalance_estimate_tables, IMBALANCE_ESTIMATE_SCHEMAS)
        _write_flows(conn, flows_tables)
        _write_generation(conn, generation_tables)
        _write_island(conn, island_tables)
        _write_capacity_factors(conn, generation_tables)
        _write_forecast_accuracy(conn, forecast_accuracy_df)
        _write_gas_flows(conn, gas_flows_tables)
        _write_congestion(conn, congestion_tables)
        _write_imbalance(conn, imbalance_tables)
        _write_battery(conn, battery_tables)
        _write_us_storage(conn, us_storage_tables)
        _write_us_power(conn, us_power_tables)
        _write_us_plants(conn, us_plants_df)
        _write_hydro(conn, hydro_tables)
        _write_hydro_balance(conn, hydro_balance_tables)
        _write_heat_risk(conn, heat_risk_tables)
        _write_heat_cuts(conn, heat_cuts)

        now_iso = datetime.now(UTC).isoformat()
        conn.execute("CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_gas", now_iso])
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_gas_flows", now_iso]
        )
        conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_lng", now_iso])
        conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_power", now_iso])
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_congestion", now_iso]
        )
        conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_spreads", now_iso])
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_imbalance", now_iso]
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_us_power", now_iso]
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_heat_risk", now_iso]
        )
        # Empty when EDF's notices could not be read: no row must then not read as "no cut".
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            ["heat_cuts_polled_at", heat_cuts_polled_at.isoformat() if heat_cuts_polled_at else ""],
        )
        conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_hydro", now_iso])
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)", ["refreshed_at_track_record", now_iso]
        )
        # An empty track record must not read as "no forecasts yet" when the build failed.
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            ["track_record_build_error", track_record_error],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            ["track_record_gas_build_error", gas_record_error],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            ["track_record_battery_build_error", battery_record_error],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            ["track_record_reserve_build_error", reserve_record_error],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            ["track_record_yardstick_build_error", yardstick_error],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            ["imbalance_estimate_build_error", imbalance_estimate_error],
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        conn.close()
        ENERGY_DB_TMP.unlink(missing_ok=True)
        raise
    # After the commit: an error while measuring must not abort the transaction above.
    _write_freshness(conn)
    conn.close()

    # Second pass (Wave 3): freeze the model results the API serves, built from the market
    # tables just committed, into the same temp file. A model failure is logged and leaves
    # empty frozen tables with an error marker rather than losing this rebuild.
    try:
        frozen_error = freeze_snapshot(ENERGY_DB_TMP)
    except Exception:  # the marker could not be written: the file is unusable
        ENERGY_DB_TMP.unlink(missing_ok=True)
        raise
    if frozen_error:
        logger.warning(f"frozen tables empty after build failure: {frozen_error}")

    # Third pass (Phase 91): the hub's own calls. Issue today's readings to the forecast ledger
    # (before the swap, so a call is never logged after the page that shows it), settle the ones
    # whose target day is now in power_daily, and write the hub_calls_* tables. Its errors are
    # caught inside (empty tables, meta.hub_calls_build_error); only an unusable file raises.
    try:
        hub_calls_error = finish_snapshot(ENERGY_DB_TMP, power_tables["power_daily"])
        imbalance_calls_error = finish_imbalance_calls(ENERGY_DB_TMP)
        heat_calls_error = finish_heat_calls(
            ENERGY_DB_TMP, heat_risk_tables["nuclear_heat_risk_trend"]
        )
    except Exception:
        ENERGY_DB_TMP.unlink(missing_ok=True)
        raise
    if hub_calls_error:
        logger.warning(f"hub calls tables empty after failure: {hub_calls_error}")
    if imbalance_calls_error:
        logger.warning(f"imbalance calls tables empty after failure: {imbalance_calls_error}")
    if heat_calls_error:
        logger.warning(f"heat calls tables empty after failure: {heat_calls_error}")

    # Last pass (Phase 92): the daily brief, from the tables above and the calls just issued. The
    # one step that calls the Claude API, once, and only if the key is in place; any failure there
    # gives the template text, any other an empty table and meta.brief_build_error.
    try:
        finish_brief(ENERGY_DB_TMP)
    except Exception:
        ENERGY_DB_TMP.unlink(missing_ok=True)
        raise

    # Atomic swap: replace the live DB with the freshly built temp file.
    # On Linux this is a single rename(2) syscall - fully atomic.
    os.replace(ENERGY_DB_TMP, ENERGY_DB)
    # Write a sidecar timestamp so db.py thread-local connections can detect
    # the swap and reopen the file on the next request.
    ENERGY_DB_TS.write_text(now_iso)
    logger.info(f"energy_hub.duckdb rebuilt at {now_iso}")


def _write_freshness(conn: duckdb.DuckDBPyConnection) -> None:
    """Record how recent each source is (analytics/freshness.py), read from the new snapshot.

    Failing to measure must not lose the rebuild, nor read as "everything is fresh": the table
    stays empty and the API reports the error, which the pages show.
    """
    conn.execute("""
        CREATE OR REPLACE TABLE data_freshness (
            dataset VARCHAR, source VARCHAR, label VARCHAR, dim VARCHAR,
            latest DATE, max_lag_days INTEGER, zone_lag_days INTEGER
        )
    """)
    from loaders._base import _query, get_read_conn

    error = ""
    try:
        market = get_read_conn()
        try:
            rows = build_freshness(
                lambda sql: conn.execute(sql).df(), lambda sql: _query(market, sql)
            )
        finally:
            market.close()
        conn.register("_fresh", rows)
        conn.execute("INSERT INTO data_freshness SELECT * FROM _fresh")
        conn.unregister("_fresh")
        old = [r for r in assess(rows, datetime.now(UTC).date()) if r["stale"] or r["behind"]]
        for r in old:
            zones = ", ".join(f"{b['name']} {b['latest']}" for b in r["behind"])
            logger.warning(f"old data on {r['dataset']}: {r['label']} {zones or r['latest']}")
    except Exception as exc:
        error = repr(exc)
        logger.warning(f"data freshness not measured: {error}")
    conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ["freshness_build_error", error])


def _write_storage(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    history = tables["storage_history"]
    seasonal = tables["storage_seasonal"]
    latest = tables["storage_latest"]
    injection_seasonal = tables.get("storage_injection_seasonal")

    conn.execute("""
        CREATE OR REPLACE TABLE storage_history (
            country VARCHAR,
            gas_day DATE,
            full_pct REAL,
            injection REAL,
            withdrawal REAL,
            working_gas_volume REAL
        )
    """)
    if not history.empty:
        conn.register("_h", history)
        conn.execute("INSERT INTO storage_history SELECT * FROM _h")

    conn.execute("""
        CREATE OR REPLACE TABLE storage_seasonal (
            country VARCHAR,
            doy SMALLINT,
            avg5 REAL,
            min5 REAL,
            max5 REAL
        )
    """)
    if not seasonal.empty:
        conn.register("_s", seasonal)
        conn.execute("INSERT INTO storage_seasonal SELECT * FROM _s")

    conn.execute("""
        CREATE OR REPLACE TABLE storage_latest (
            country VARCHAR,
            gas_day DATE,
            full_pct REAL,
            d7_pct REAL,
            vs_avg5_pct REAL,
            yoy_pct REAL,
            injection REAL,
            withdrawal REAL,
            working_gas_volume REAL
        )
    """)
    if not latest.empty:
        conn.register("_l", latest)
        conn.execute("INSERT INTO storage_latest SELECT * FROM _l")

    conn.execute("""
        CREATE OR REPLACE TABLE storage_injection_seasonal (
            country  VARCHAR,
            doy      SMALLINT,
            avg_gwh_d REAL,
            p25_gwh_d REAL,
            p75_gwh_d REAL
        )
    """)
    n_inj_seas = 0
    if injection_seasonal is not None and not injection_seasonal.empty:
        conn.register("_is", injection_seasonal)
        conn.execute("INSERT INTO storage_injection_seasonal SELECT * FROM _is")
        n_inj_seas = len(injection_seasonal)

    logger.info(
        f"storage: {len(history)} history rows, {len(seasonal)} seasonal rows, "
        f"{len(latest)} latest rows, {n_inj_seas} injection-seasonal rows"
    )


def _write_lng(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    latest = tables.get("lng_latest", pd.DataFrame())
    trend = tables.get("lng_trend", pd.DataFrame())
    seasonal = tables.get("lng_seasonal", pd.DataFrame())
    history = tables.get("lng_history", pd.DataFrame())

    conn.execute("""
        CREATE OR REPLACE TABLE lng_latest (
            country             VARCHAR,
            gas_day             DATE,
            inventory_gwh       REAL,
            sendout_gwh         REAL,
            dtmi_gwh            REAL,
            dtrs_gwh            REAL,
            fill_pct            REAL,
            sendout_util_pct    REAL,
            d7_sendout_gwh      REAL,
            vs_avg5_sendout     REAL,
            avg5_sendout        REAL
        )
    """)
    if not latest.empty:
        conn.execute(
            "INSERT INTO lng_latest SELECT country, gas_day, inventory_gwh, sendout_gwh, dtmi_gwh, dtrs_gwh, fill_pct, sendout_util_pct, d7_sendout_gwh, vs_avg5_sendout, avg5_sendout FROM latest"
        )

    conn.execute("""
        CREATE OR REPLACE TABLE lng_trend (
            gas_day         DATE,
            inventory_gwh   REAL,
            sendout_gwh     REAL,
            dtmi_gwh        REAL,
            dtrs_gwh        REAL,
            fill_pct        REAL,
            sendout_util_pct REAL,
            avg5_sendout    REAL
        )
    """)
    if not trend.empty:
        conn.execute(
            "INSERT INTO lng_trend SELECT gas_day, inventory_gwh, sendout_gwh, dtmi_gwh, dtrs_gwh, fill_pct, sendout_util_pct, avg5_sendout FROM trend"
        )

    conn.execute("""
        CREATE OR REPLACE TABLE lng_seasonal (
            country         VARCHAR,
            doy             SMALLINT,
            avg5_sendout    REAL,
            min5_sendout    REAL,
            max5_sendout    REAL,
            avg5_fill       REAL,
            min5_fill       REAL,
            max5_fill       REAL
        )
    """)
    if not seasonal.empty:
        conn.execute(
            "INSERT INTO lng_seasonal SELECT country, doy, avg5_sendout, min5_sendout, max5_sendout, avg5_fill, min5_fill, max5_fill FROM seasonal"
        )

    conn.execute("""
        CREATE OR REPLACE TABLE lng_history (
            country             VARCHAR,
            gas_day             DATE,
            inventory_gwh       REAL,
            sendout_gwh         REAL,
            dtmi_gwh            REAL,
            dtrs_gwh            REAL,
            fill_pct            REAL,
            sendout_util_pct    REAL
        )
    """)
    if not history.empty:
        conn.execute(
            "INSERT INTO lng_history SELECT country, gas_day, inventory_gwh, sendout_gwh, dtmi_gwh, dtrs_gwh, fill_pct, sendout_util_pct FROM history"
        )

    logger.info(
        f"LNG: {len(latest)} latest rows, {len(trend)} trend rows, {len(seasonal)} seasonal rows"
    )


def _write_facilities(conn: duckdb.DuckDBPyConnection, df) -> None:
    conn.execute("""
        CREATE OR REPLACE TABLE storage_facilities (
            id           VARCHAR,
            name         VARCHAR,
            operator     VARCHAR,
            country      VARCHAR,
            lat          REAL,
            lon          REAL,
            capacity_twh REAL,
            fill_pct     REAL
        )
    """)
    if not df.empty:
        conn.register("_fac", df)
        conn.execute("INSERT INTO storage_facilities SELECT * FROM _fac")
    n_with_fill = int(df["fill_pct"].notna().sum()) if not df.empty else 0
    logger.info(f"facilities: {len(df)} UGS sites, {n_with_fill} with per-facility fill")


def _write_power(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    daily = tables["power_daily"]
    hourly = tables["power_hourly_recent"]
    latest = tables["power_latest"]
    profiles = tables.get("power_hourly_profiles")

    conn.execute("""
        CREATE OR REPLACE TABLE power_daily (
            zone VARCHAR,
            price_date DATE,
            base_eur REAL,
            peak_eur REAL,
            offpeak_eur REAL,
            day_range_eur REAL,
            neg_hours SMALLINT,
            min_eur REAL,
            max_eur REAL
        )
    """)
    if not daily.empty:
        conn.register("_pd", daily)
        conn.execute(
            "INSERT INTO power_daily (zone, price_date, base_eur, peak_eur, offpeak_eur, day_range_eur, neg_hours, min_eur, max_eur) "
            "SELECT zone, price_date, base_eur, peak_eur, offpeak_eur, day_range_eur, neg_hours, min_eur, max_eur FROM _pd"
        )

    conn.execute("""
        CREATE OR REPLACE TABLE power_hourly_recent (
            zone VARCHAR,
            ts TIMESTAMP,
            price_eur_mwh REAL
        )
    """)
    if not hourly.empty:
        conn.register("_ph", hourly)
        conn.execute("INSERT INTO power_hourly_recent SELECT * FROM _ph")

    conn.execute("""
        CREATE OR REPLACE TABLE power_latest (
            zone VARCHAR,
            price_date DATE,
            base_eur REAL,
            peak_eur REAL,
            vs_30d_pct REAL,
            day_range_eur REAL,
            neg_hours SMALLINT,
            pct_rank_2yr REAL
        )
    """)
    if not latest.empty:
        conn.register("_pl", latest)
        conn.execute("INSERT INTO power_latest SELECT * FROM _pl")

    conn.execute("""
        CREATE OR REPLACE TABLE power_hourly_profiles (
            zone VARCHAR,
            hour TINYINT,
            avg_eur REAL,
            p25_eur REAL,
            p75_eur REAL,
            neg_pct REAL
        )
    """)
    if profiles is not None and not profiles.empty:
        conn.register("_pp", profiles)
        conn.execute("INSERT INTO power_hourly_profiles SELECT * FROM _pp")

    n_profiles = len(profiles) if profiles is not None else 0
    logger.info(
        f"power: {len(daily)} daily rows, {len(hourly)} hourly-recent rows, "
        f"{len(latest)} latest rows, {n_profiles} hourly-profile rows"
    )


def _write_power_correlations(conn: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> None:
    conn.execute("""
        CREATE OR REPLACE TABLE power_correlation_30d (
            zone_a VARCHAR,
            zone_b VARCHAR,
            correlation REAL
        )
    """)
    if not df.empty:
        conn.register("_pc", df)
        conn.execute("INSERT INTO power_correlation_30d SELECT * FROM _pc")
    logger.info(f"power correlations: {len(df)} zone-pair rows")


def _write_spreads(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    spreads = tables["spreads_daily"]
    prices = tables["prices_daily"]
    multi = tables.get("multi_zone_spreads")
    ttf_curve = tables.get("ttf_curve")
    ttf_snapshots = tables.get("ttf_curve_snapshots")

    conn.execute("""
        CREATE OR REPLACE TABLE spreads_daily (
            price_date DATE,
            power_de REAL,
            ttf REAL,
            eua REAL,
            coal_eur_mwh REAL,
            css REAL,
            cds REAL,
            fss REAL,
            regime_threshold VARCHAR,
            disruption_bcm REAL
        )
    """)
    if not spreads.empty:
        conn.register("_sp", spreads)
        conn.execute("INSERT INTO spreads_daily SELECT * FROM _sp")

    conn.execute("""
        CREATE OR REPLACE TABLE prices_daily (
            price_date DATE,
            ttf_eur_mwh REAL,
            eua_eur_t REAL,
            coal_usd_t REAL,
            hh_usd_mmbtu REAL,
            nbp_eur_mwh REAL,
            hh_eur_mwh REAL
        )
    """)
    if not prices.empty:
        conn.register("_pr", prices)
        conn.execute("INSERT INTO prices_daily SELECT * FROM _pr")

    conn.execute("""
        CREATE OR REPLACE TABLE multi_zone_spreads (
            price_date DATE,
            zone VARCHAR,
            power_eur_mwh REAL,
            css REAL,
            cds REAL,
            fss REAL,
            regime_threshold VARCHAR
        )
    """)
    n_multi = 0
    if multi is not None and not multi.empty:
        conn.register("_mz", multi)
        conn.execute("INSERT INTO multi_zone_spreads SELECT * FROM _mz")
        n_multi = len(multi)

    conn.execute("""
        CREATE OR REPLACE TABLE ttf_curve_latest (
            contract    VARCHAR,
            settlement  REAL,
            tenor_type  VARCHAR,
            sort_key    INTEGER
        )
    """)
    n_curve = 0
    if ttf_curve is not None and not ttf_curve.empty:
        conn.register("_tc", ttf_curve)
        conn.execute("INSERT INTO ttf_curve_latest SELECT * FROM _tc")
        n_curve = len(ttf_curve)

    conn.execute("""
        CREATE OR REPLACE TABLE ttf_curve_snapshots (
            snapshot_label VARCHAR,
            contract       VARCHAR,
            settlement     REAL,
            tenor_type     VARCHAR,
            sort_key       INTEGER
        )
    """)
    n_snaps = 0
    if ttf_snapshots is not None and not ttf_snapshots.empty:
        conn.register("_ts", ttf_snapshots)
        conn.execute("INSERT INTO ttf_curve_snapshots SELECT * FROM _ts")
        n_snaps = len(ttf_snapshots)

    logger.info(
        f"spreads: {len(spreads)} daily rows, prices: {len(prices)} daily rows, "
        f"multi-zone: {n_multi} rows, ttf-curve: {n_curve} contracts, ttf-snapshots: {n_snaps} rows"
    )


_HEDGE_SCHEMAS = {
    "hedge_summary": """
        policy VARCHAR, family VARCHAR, horizon_m INTEGER, ratio REAL, label VARCHAR,
        mean_cost REAL, std_cost REAL, max_cost REAL, min_cost REAL, vs_spot REAL,
        max_year_vs_budget REAL, mean_year_vs_budget REAL, n_months INTEGER""",
    "hedge_monthly": """
        policy VARCHAR, delivery_month DATE, days INTEGER, cost REAL, spot REAL, budget REAL""",
    "hedge_yearly": """
        policy VARCHAR, year INTEGER, cost REAL, spot REAL, budget REAL, n_months INTEGER""",
    "hedge_purchases": """
        policy VARCHAR, delivery_month DATE, trade_date DATE, price REAL, share DOUBLE""",
}


def _write_hedge(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    """Hedging backtest tables; always created, empty when the build failed."""
    counts = {}
    for name, cols in _HEDGE_SCHEMAS.items():
        conn.execute(f"CREATE OR REPLACE TABLE {name} ({cols})")
        df = tables.get(name)
        if df is not None and not df.empty:
            names = [c.split()[0] for c in cols.replace("\n", " ").split(",")]
            conn.register("_h", df[names])
            conn.execute(f"INSERT INTO {name} SELECT * FROM _h")
            conn.unregister("_h")
            counts[name] = len(df)
    logger.info(f"hedge: {counts or 'no data'}")


def _write_track_record(
    conn: duckdb.DuckDBPyConnection, tables: dict, schemas: dict[str, str] = TRACK_RECORD_SCHEMAS
) -> None:
    """Forecast-desk track-record tables; always created, empty before the first scored day."""
    counts = {}
    for name, cols in schemas.items():
        conn.execute(f"CREATE OR REPLACE TABLE {name} ({cols})")
        df = tables.get(name)
        if df is not None and not df.empty:
            names = [c.split()[0] for c in cols.replace("\n", " ").split(",")]
            conn.register("_t", df[names])
            conn.execute(f"INSERT INTO {name} SELECT * FROM _t")
            conn.unregister("_t")
            counts[name] = len(df)
    logger.info(f"track record: {counts or 'no rows yet'}")


def _write_gas_flows(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    latest = tables["gas_flows_latest"]
    daily = tables["gas_flows_daily"]

    conn.execute("""
        CREATE OR REPLACE TABLE gas_flows_latest (
            country VARCHAR,
            period_date DATE,
            entry_gwh_d REAL,
            exit_gwh_d REAL,
            net_gwh_d REAL
        )
    """)
    if not latest.empty:
        conn.register("_gfl", latest)
        conn.execute("INSERT INTO gas_flows_latest SELECT * FROM _gfl")

    conn.execute("""
        CREATE OR REPLACE TABLE gas_flows_daily (
            country VARCHAR,
            period_date DATE,
            entry_gwh_d REAL,
            exit_gwh_d REAL,
            net_gwh_d REAL
        )
    """)
    if not daily.empty:
        conn.register("_gfd", daily)
        conn.execute("INSERT INTO gas_flows_daily SELECT * FROM _gfd")

    logger.info(f"gas flows: {len(latest)} latest rows, {len(daily)} daily rows")


def _write_congestion(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    latest = tables["congestion_latest"]
    daily = tables["congestion_daily"]
    cols = "from_zone VARCHAR, to_zone VARCHAR, price_date DATE, ntc_mw REAL, scheduled_mw REAL, utilization_pct REAL"

    conn.execute(f"CREATE OR REPLACE TABLE congestion_latest ({cols})")
    if not latest.empty:
        conn.register("_cl", latest)
        conn.execute("INSERT INTO congestion_latest SELECT * FROM _cl")

    conn.execute(f"CREATE OR REPLACE TABLE congestion_daily ({cols})")
    if not daily.empty:
        conn.register("_cd", daily)
        conn.execute("INSERT INTO congestion_daily SELECT * FROM _cd")

    logger.info(f"congestion: {len(latest)} latest border pairs, {len(daily)} daily rows")


def _write_generation(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    fuel_cols = "biomass REAL, coal REAL, gas REAL, geothermal REAL, hydro REAL, nuclear REAL, oil REAL, other REAL, solar REAL, wind REAL"

    # generation_latest
    gen = tables["generation_latest"]
    conn.execute(f"""
        CREATE OR REPLACE TABLE generation_latest (
            zone VARCHAR, gen_date DATE, {fuel_cols}, renewable_pct REAL, total_mw REAL
        )
    """)
    if not gen.empty:
        conn.register("_gen", gen)
        conn.execute("INSERT INTO generation_latest SELECT * FROM _gen")

    # generation_daily
    daily = tables.get("generation_daily", gen.__class__())
    conn.execute(f"""
        CREATE OR REPLACE TABLE generation_daily (
            zone VARCHAR, gen_date DATE, {fuel_cols}, renewable_pct REAL, total_mw REAL
        )
    """)
    if not daily.empty:
        conn.register("_gen_daily", daily)
        conn.execute("INSERT INTO generation_daily SELECT * FROM _gen_daily")

    # generation_hourly_recent
    hourly = tables.get("generation_hourly_recent", gen.__class__())
    conn.execute(f"""
        CREATE OR REPLACE TABLE generation_hourly_recent (
            zone VARCHAR, ts TIMESTAMPTZ, {fuel_cols}
        )
    """)
    if not hourly.empty:
        conn.register("_gen_hourly", hourly)
        conn.execute("INSERT INTO generation_hourly_recent SELECT * FROM _gen_hourly")

    # generation_forecast_daily (no-look-ahead DA-forecast wind/solar penetration)
    fcast = tables.get("generation_forecast_daily", gen.__class__())
    conn.execute("""
        CREATE OR REPLACE TABLE generation_forecast_daily (
            zone VARCHAR, gen_date DATE,
            wind_pct REAL, solar_pct REAL,
            wind_pct_actual REAL, solar_pct_actual REAL,
            load_fc_mw REAL, load_actual_mw REAL,
            nuclear_lag1_gw REAL
        )
    """)
    if not fcast.empty:
        conn.register("_gen_fcast", fcast)
        conn.execute("INSERT INTO generation_forecast_daily SELECT * FROM _gen_fcast")

    logger.info(
        f"generation: {len(gen)} latest rows, {len(daily)} daily rows, {len(hourly)} hourly rows, "
        f"{len(fcast)} forecast-daily rows"
    )


def _write_island(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    """Island (non-interconnected) system tables - currently FR-COR only.

    `island_daily.net_import_mw` is deliberately nullable and the table is padded across
    the EDF source gap, so a NULL row means "no data published", not "zero flow".
    """
    daily = tables["island_daily"]
    conn.execute("""
        CREATE OR REPLACE TABLE island_daily (
            zone VARCHAR, gen_date DATE,
            net_import_mw REAL, min_import_mw REAL, max_import_mw REAL,
            local_gen_mw REAL, oil_mw REAL, renewable_mw REAL, total_supply_mw REAL,
            import_share_pct REAL, renewable_share_pct REAL
        )
    """)
    if not daily.empty:
        conn.register("_island_daily", daily)
        conn.execute("INSERT INTO island_daily SELECT * FROM _island_daily")

    hourly = tables["island_hourly_recent"]
    conn.execute("""
        CREATE OR REPLACE TABLE island_hourly_recent (
            zone VARCHAR, ts TIMESTAMP,
            net_import_mw REAL, oil_mw REAL, renewable_mw REAL, total_supply_mw REAL
        )
    """)
    if not hourly.empty:
        conn.register("_island_hourly", hourly)
        conn.execute("INSERT INTO island_hourly_recent SELECT * FROM _island_hourly")

    profile = tables["island_hourly_profile"]
    conn.execute("""
        CREATE OR REPLACE TABLE island_hourly_profile (
            zone VARCHAR, hour INTEGER,
            net_import_mw REAL, oil_mw REAL, renewable_mw REAL,
            import_share_pct REAL, n_days INTEGER
        )
    """)
    if not profile.empty:
        conn.register("_island_profile", profile)
        conn.execute("INSERT INTO island_hourly_profile SELECT * FROM _island_profile")

    latest = tables["island_latest"]
    conn.execute("""
        CREATE OR REPLACE TABLE island_latest (
            zone VARCHAR, gen_date DATE,
            net_import_mw REAL, local_gen_mw REAL, oil_mw REAL, renewable_mw REAL,
            total_supply_mw REAL, import_share_pct REAL, renewable_share_pct REAL,
            max_import_mw REAL, peak_supply_mw REAL,
            data_start DATE, data_end DATE, gap_days INTEGER
        )
    """)
    if not latest.empty:
        conn.register("_island_latest", latest)
        conn.execute("INSERT INTO island_latest SELECT * FROM _island_latest")

    logger.info(
        f"island: {len(latest)} zones, {len(daily)} daily rows, {len(hourly)} hourly rows, "
        f"{len(profile)} profile rows"
    )


def _write_capacity_factors(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    cf = tables.get("capacity_factors_daily")
    conn.execute("""
        CREATE OR REPLACE TABLE capacity_factors_daily (
            zone              VARCHAR,
            gen_date          DATE,
            wind_cf           REAL,
            solar_cf          REAL,
            wind_mw           REAL,
            solar_mw          REAL,
            wind_installed_mw REAL,
            solar_installed_mw REAL
        )
    """)
    if cf is not None and not cf.empty:
        conn.register("_cf", cf)
        conn.execute("INSERT INTO capacity_factors_daily SELECT * FROM _cf")
    logger.info(f"capacity_factors: {len(cf) if cf is not None else 0} rows")


def _write_imbalance(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    recent = tables["imbalance_recent"]
    daily = tables["imbalance_daily"]
    latest = tables["imbalance_latest"]

    conn.execute("""
        CREATE OR REPLACE TABLE imbalance_recent (
            ts TIMESTAMP,
            rebap_eur_mwh REAL
        )
    """)
    if not recent.empty:
        conn.register("_ir", recent)
        conn.execute("INSERT INTO imbalance_recent SELECT * FROM _ir")

    conn.execute("""
        CREATE OR REPLACE TABLE imbalance_daily (
            price_date DATE,
            mean_eur REAL,
            min_eur REAL,
            max_eur REAL,
            count INTEGER,
            nrv_mean_mw REAL
        )
    """)
    if not daily.empty:
        conn.register("_id", daily)
        conn.execute("INSERT INTO imbalance_daily SELECT * FROM _id")

    conn.execute("""
        CREATE OR REPLACE TABLE imbalance_latest (
            current_ts TIMESTAMP,
            rebap_eur_mwh REAL,
            today_mean REAL,
            today_min REAL,
            today_max REAL
        )
    """)
    if not latest.empty:
        conn.register("_il", latest)
        conn.execute("INSERT INTO imbalance_latest SELECT * FROM _il")

    hourly_profile = tables.get("imbalance_hourly_profile")
    conn.execute("""
        CREATE OR REPLACE TABLE imbalance_hourly_profile (
            hour TINYINT,
            avg_eur REAL,
            p25_eur REAL,
            p75_eur REAL,
            neg_pct REAL
        )
    """)
    if hourly_profile is not None and not hourly_profile.empty:
        conn.register("_ihp", hourly_profile)
        conn.execute("INSERT INTO imbalance_hourly_profile SELECT * FROM _ihp")

    logger.info(
        f"imbalance: {len(recent)} recent rows, {len(daily)} daily rows, "
        f"{len(hourly_profile) if hourly_profile is not None else 0} profile rows"
    )


def _write_battery(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    dispatch = tables["battery_dispatch_recent"]
    summary = tables["battery_summary"]
    conn.execute("""
        CREATE OR REPLACE TABLE battery_dispatch_recent (
            ts TIMESTAMP,
            rebap_price REAL,
            charge_mw REAL,
            discharge_mw REAL,
            soc_mwh REAL,
            cumulative_pnl_eur REAL
        )
    """)
    if not dispatch.empty:
        conn.register("_bdr", dispatch)
        conn.execute("INSERT INTO battery_dispatch_recent SELECT * FROM _bdr")
    conn.execute("""
        CREATE OR REPLACE TABLE battery_summary (
            key VARCHAR PRIMARY KEY,
            value VARCHAR
        )
    """)
    if not summary.empty:
        conn.register("_bs", summary)
        conn.execute("INSERT INTO battery_summary SELECT * FROM _bs")
    logger.info(f"battery: {len(dispatch)} hourly rows, P&L from summary")


def _write_divergence(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    latest = tables["divergence_latest"]
    hist = tables["divergence_30d"]
    _DIVERG_COLS = "(from_zone VARCHAR, to_zone VARCHAR, price_date DATE, from_price REAL, to_price REAL, diff_eur_mwh REAL)"
    conn.execute(f"CREATE OR REPLACE TABLE divergence_latest {_DIVERG_COLS}")
    if not latest.empty:
        conn.register("_dvl", latest)
        conn.execute("INSERT INTO divergence_latest SELECT * FROM _dvl")
    conn.execute(f"CREATE OR REPLACE TABLE divergence_30d {_DIVERG_COLS}")
    if not hist.empty:
        conn.register("_dvh", hist)
        conn.execute("INSERT INTO divergence_30d SELECT * FROM _dvh")
    logger.info(f"divergence: {len(latest)} border pairs, {len(hist)} history rows")


def _write_flows(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    borders = tables["borders_daily"]
    conn.execute("""
        CREATE OR REPLACE TABLE borders_daily (
            price_date DATE,
            from_zone VARCHAR,
            to_zone VARCHAR,
            net_flow_mw REAL
        )
    """)
    if not borders.empty:
        conn.register("_bd", borders)
        conn.execute("INSERT INTO borders_daily SELECT * FROM _bd")
    logger.info(f"flows: {len(borders)} border-day rows")


def _write_forecast_accuracy(conn: duckdb.DuckDBPyConnection, df) -> None:  # type: ignore[type-arg]
    conn.execute("""
        CREATE OR REPLACE TABLE forecast_accuracy (
            zone               VARCHAR,
            wind_mae_mw        REAL,
            wind_avg_mw        REAL,
            solar_mae_mw       REAL,
            solar_avg_mw       REAL,
            wind_installed_mw  REAL,
            solar_installed_mw REAL,
            wind_mae_pct       REAL,
            solar_mae_pct      REAL,
            n_hours            INTEGER
        )
    """)
    if df is not None and not df.empty:
        conn.register("_fa", df)
        cols = [
            "zone",
            "wind_mae_mw",
            "wind_avg_mw",
            "solar_mae_mw",
            "solar_avg_mw",
            "wind_installed_mw",
            "solar_installed_mw",
            "wind_mae_pct",
            "solar_mae_pct",
            "n_hours",
        ]
        conn.execute(f"INSERT INTO forecast_accuracy SELECT {', '.join(cols)} FROM _fa")
    logger.info(f"forecast_accuracy: {len(df) if df is not None else 0} rows")


def _write_us_plants(conn: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> None:
    conn.execute("""
        CREATE OR REPLACE TABLE us_ng_plants (
            plant_id      INTEGER,
            name          VARCHAR,
            state         VARCHAR,
            county        VARCHAR,
            lat           REAL,
            lon           REAL,
            nameplate_mw  REAL,
            entity_name   VARCHAR,
            ba_code       VARCHAR,
            op_year       INTEGER,
            gen_gwh       REAL,
            category      VARCHAR,
            cleanview_url VARCHAR
        )
    """)
    if df is not None and not df.empty:
        conn.register("_unp", df)
        conn.execute(
            "INSERT INTO us_ng_plants SELECT plant_id, name, state, county, lat, lon, nameplate_mw, entity_name, ba_code, op_year, gen_gwh, category, cleanview_url FROM _unp"
        )
    n = len(df) if df is not None else 0
    logger.info(f"us_ng_plants: {n} plants")


def _read_eia_key() -> str | None:
    """Read EIA_API_KEY from the market-data .env file."""
    env_path = MARKET_DATA_DIR / ".env"
    try:
        for line in env_path.read_text().splitlines():
            if line.startswith("EIA_API_KEY="):
                return line.split("=", 1)[1].strip()
    except Exception as exc:
        logger.warning(f"Could not read EIA key: {exc!r}")
    return None


def _write_us_power(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    hourly = tables.get("us_power_hourly")
    latest = tables.get("us_power_latest")

    conn.execute("""
        CREATE OR REPLACE TABLE us_power_hourly (
            period      VARCHAR,
            region      VARCHAR,
            region_name VARCHAR,
            fueltype    VARCHAR,
            fuel_name   VARCHAR,
            value_mwh   REAL
        )
    """)
    if hourly is not None and not hourly.empty:
        conn.register("_uph", hourly)
        conn.execute("INSERT INTO us_power_hourly SELECT * FROM _uph")

    conn.execute("""
        CREATE OR REPLACE TABLE us_power_latest (
            period      VARCHAR,
            region      VARCHAR,
            region_name VARCHAR,
            fueltype    VARCHAR,
            fuel_name   VARCHAR,
            value_mwh   REAL
        )
    """)
    if latest is not None and not latest.empty:
        conn.register("_upl", latest)
        conn.execute("INSERT INTO us_power_latest SELECT * FROM _upl")

    n = len(latest) if latest is not None else 0
    logger.info(f"us_power: {n} latest rows")


def _write_us_storage(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    latest = tables.get("us_storage_latest")
    history = tables.get("us_storage_history")
    seasonal = tables.get("us_storage_seasonal")

    conn.execute("""
        CREATE OR REPLACE TABLE us_storage_latest (
            region          VARCHAR,
            week_date       DATE,
            value_bcf       REAL,
            week_change_bcf REAL,
            yoy_bcf         REAL,
            vs_avg5_bcf     REAL,
            vs_avg5_pct     REAL,
            implied_fill_pct REAL,
            avg5_bcf        REAL,
            min5_bcf        REAL,
            max5_bcf        REAL
        )
    """)
    if latest is not None and not latest.empty:
        conn.register("_usl", latest)
        conn.execute("INSERT INTO us_storage_latest SELECT * FROM _usl")

    conn.execute("""
        CREATE OR REPLACE TABLE us_storage_history (
            region     VARCHAR,
            week_date  DATE,
            value_bcf  REAL
        )
    """)
    if history is not None and not history.empty:
        conn.register("_ush", history)
        conn.execute("INSERT INTO us_storage_history SELECT * FROM _ush")

    conn.execute("""
        CREATE OR REPLACE TABLE us_storage_seasonal (
            region       VARCHAR,
            week_of_year SMALLINT,
            avg5         REAL,
            min5         REAL,
            max5         REAL
        )
    """)
    if seasonal is not None and not seasonal.empty:
        conn.register("_uss", seasonal)
        conn.execute("INSERT INTO us_storage_seasonal SELECT * FROM _uss")

    n = len(latest) if latest is not None else 0
    logger.info(f"us_storage: {n} region-latest rows")


def _write_hydro(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    history = tables["hydro_reservoir_history"]
    seasonal = tables["hydro_reservoir_seasonal"]
    latest = tables["hydro_reservoir_latest"]

    conn.execute("""
        CREATE OR REPLACE TABLE hydro_reservoir_history (
            country VARCHAR, week_date DATE, stored_twh REAL
        )
    """)
    if not history.empty:
        conn.register("_hydro_history", history)
        conn.execute("INSERT INTO hydro_reservoir_history SELECT * FROM _hydro_history")
        conn.unregister("_hydro_history")

    conn.execute("""
        CREATE OR REPLACE TABLE hydro_reservoir_seasonal (
            country VARCHAR, week_of_year SMALLINT,
            avg5_twh REAL, min5_twh REAL, max5_twh REAL
        )
    """)
    if not seasonal.empty:
        conn.register("_hydro_seasonal", seasonal)
        conn.execute("INSERT INTO hydro_reservoir_seasonal SELECT * FROM _hydro_seasonal")
        conn.unregister("_hydro_seasonal")

    conn.execute("""
        CREATE OR REPLACE TABLE hydro_reservoir_latest (
            country VARCHAR, week_date VARCHAR, stored_twh REAL,
            vs_avg5_pct REAL, yoy_pct REAL, rank5yr_pct REAL
        )
    """)
    if not latest.empty:
        conn.register("_hydro_latest", latest)
        conn.execute("INSERT INTO hydro_reservoir_latest SELECT * FROM _hydro_latest")
        conn.unregister("_hydro_latest")

    logger.info("hydro tables written")


def _write_hydro_balance(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    summary = tables.get("hydro_price_balance_summary", pd.DataFrame())
    series = tables.get("hydro_price_balance_series", pd.DataFrame())

    conn.execute("""
        CREATE OR REPLACE TABLE hydro_price_balance_summary (
            country VARCHAR, n_weeks INTEGER, corr REAL, corr_diff REAL, r2 REAL,
            slope_eur_per_pct REAL, latest_week VARCHAR,
            current_balance_pct REAL, current_price_eur REAL,
            fitted_price_eur REAL, residual_eur REAL
        )
    """)
    if not summary.empty:
        conn.register("_hydro_bal_sum", summary)
        conn.execute("INSERT INTO hydro_price_balance_summary SELECT * FROM _hydro_bal_sum")
        conn.unregister("_hydro_bal_sum")

    conn.execute("""
        CREATE OR REPLACE TABLE hydro_price_balance_series (
            country VARCHAR, week_date VARCHAR, balance_pct REAL, price_eur REAL
        )
    """)
    if not series.empty:
        conn.register("_hydro_bal_ser", series)
        conn.execute("INSERT INTO hydro_price_balance_series SELECT * FROM _hydro_bal_ser")
        conn.unregister("_hydro_bal_ser")

    logger.info("hydro balance tables written")


def _write_heat_cuts(conn: duckdb.DuckDBPyConnection, cuts: pd.DataFrame) -> None:
    conn.execute("""
        CREATE OR REPLACE TABLE nuclear_heat_cuts (
            notice_id    VARCHAR,
            plant_code   VARCHAR,
            unit_name    VARCHAR,
            start_ts     TIMESTAMPTZ,
            end_ts       TIMESTAMPTZ,
            available_mw REAL,
            nominal_mw   REAL
        )
    """)
    if not cuts.empty:
        conn.register("_hc", cuts)
        conn.execute("INSERT INTO nuclear_heat_cuts SELECT * FROM _hc")


def _write_heat_risk(conn: duckdb.DuckDBPyConnection, tables: dict) -> None:
    latest = tables.get("nuclear_heat_risk_latest", pd.DataFrame())
    trend = tables.get("nuclear_heat_risk_trend", pd.DataFrame())
    seasonal = tables.get("nuclear_heat_risk_seasonal", pd.DataFrame())

    conn.execute("""
        CREATE OR REPLACE TABLE nuclear_heat_risk_latest (
            plant_code          VARCHAR,
            plant_name          VARCHAR,
            river               VARCHAR,
            capacity_mw         INTEGER,
            lat                 REAL,
            lon                 REAL,
            obs_date            DATE,
            temp_max_c          REAL,
            avg5_temp_c         REAL,
            anomaly_c           REAL,
            alert_level         VARCHAR,
            days_above_35_last5 INTEGER,
            peak_fc_temp_c      REAL,
            peak_fc_date        DATE,
            fc_alert_level      VARCHAR,
            implied_river_c     REAL,
            river_limit_c       REAL,
            summer_limit_c      REAL
        )
    """)
    if not latest.empty:
        conn.register("_hr_l", latest)
        conn.execute("""
            INSERT INTO nuclear_heat_risk_latest
            SELECT plant_code, plant_name, river, capacity_mw, lat, lon,
                   obs_date::DATE, temp_max_c, avg5_temp_c, anomaly_c,
                   alert_level, days_above_35_last5, peak_fc_temp_c,
                   peak_fc_date::DATE, fc_alert_level,
                   implied_river_c, river_limit_c, summer_limit_c
            FROM _hr_l
        """)

    conn.execute("""
        CREATE OR REPLACE TABLE nuclear_heat_risk_trend (
            plant_code  VARCHAR,
            plant_name  VARCHAR,
            river       VARCHAR,
            obs_date    DATE,
            temp_max_c  REAL,
            is_forecast BOOLEAN
        )
    """)
    if not trend.empty:
        conn.register("_hr_t", trend)
        conn.execute("""
            INSERT INTO nuclear_heat_risk_trend
            SELECT plant_code, plant_name, river,
                   obs_date::DATE, temp_max_c, is_forecast
            FROM _hr_t
        """)

    conn.execute("""
        CREATE OR REPLACE TABLE nuclear_heat_risk_seasonal (
            plant_code  VARCHAR,
            doy         SMALLINT,
            avg5        REAL,
            min5        REAL,
            max5        REAL
        )
    """)
    if not seasonal.empty:
        conn.register("_hr_s", seasonal)
        conn.execute("""
            INSERT INTO nuclear_heat_risk_seasonal
            SELECT plant_code, doy::SMALLINT, avg5, min5, max5
            FROM _hr_s
        """)

    n_plants = len(latest) if not latest.empty else 0
    n_trend = len(trend) if not trend.empty else 0
    logger.info(f"heat_risk: {n_plants} plants, {n_trend} trend rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-ingest", action="store_true")
    args = parser.parse_args()
    try:
        failed = None if args.skip_ingest else run_ingest_lanes()
        rebuild()
        alert = "" if failed is None else ingest_alert(failed, len(INGEST_FETCHERS))
    except Exception as e:
        logger.error(f"refresh failed: {e!r}")
        sys.exit(1)
    if alert:
        logger.error(f"the site was rebuilt, but its sources need a look: {alert}")
        sys.exit(1)
