"""Wave 2 migration guards: battery on quant-lib, local delivery day, lagged fuel join."""

from __future__ import annotations

import datetime as dt
import math

import duckdb
import numpy as np
import pandas as pd
import pytest
from analytics import battery as bat
from analytics import power as pw
from analytics.fundamental import FUEL_MAX_STALE_DAYS, _fetch_fundamental_features

from quant_lib.opt import SolverStatusError
from quant_lib.power import spreads as sp


def _hourly_utc(day_local: str, prices: list[float]) -> pd.DataFrame:
    """Hourly UTC-naive frame for one Berlin delivery day starting at local midnight."""
    start = pd.Timestamp(day_local, tz="Europe/Berlin").tz_convert("UTC").tz_localize(None)
    idx = pd.date_range(start, periods=len(prices), freq="h")
    return pd.DataFrame({"hour_ts": idx, "price": prices})


def test_oracle_dispatch_two_price_day_matches_closed_form():
    # 12 h at 10, 12 h at 100. Usable energy 1.8 MWh (SOC 0.2..2.0), eta = 0.92 per leg:
    # charge 1.8/eta, discharge 1.8*eta, degradation 28 on discharged energy.
    eta = math.sqrt(bat.ROUNDTRIP_EFF)
    expected = 100 * 1.8 * eta - 10 * 1.8 / eta - 28 * 1.8 * eta
    df, failed = bat._oracle_dispatch(_hourly_utc("2026-06-10", [10.0] * 12 + [100.0] * 12))
    assert failed == 0
    assert len(df) == 24
    assert df["cumulative_pnl_eur"].iloc[-1] == pytest.approx(expected, abs=0.05)


def test_oracle_dispatch_below_breakeven_spread_does_nothing():
    # spread 20 < 28/eta + loss: no trade, P&L exactly zero
    df, failed = bat._oracle_dispatch(_hourly_utc("2026-06-10", [50.0] * 12 + [70.0] * 12))
    assert failed == 0
    assert df["cumulative_pnl_eur"].iloc[-1] == pytest.approx(0.0, abs=1e-9)


def test_oracle_dispatch_fall_back_day_has_25_hours():
    df, failed = bat._oracle_dispatch(_hourly_utc("2026-10-25", [20.0] * 12 + [90.0] * 13))
    assert failed == 0
    assert len(df) == 25


def test_oracle_dispatch_partial_utc_edge_day_is_skipped_not_zero():
    full = _hourly_utc("2026-06-10", [10.0] * 12 + [100.0] * 12)
    partial = _hourly_utc("2026-06-11", [10.0] * 7)
    df, failed = bat._oracle_dispatch(pd.concat([full, partial], ignore_index=True))
    assert failed == 0
    assert len(df) == 24


def test_failed_solve_is_skipped_and_counted_never_a_zero_day(monkeypatch):
    def boom(*a, **k):
        raise SolverStatusError("Infeasible")

    monkeypatch.setattr(bat, "solve_day", boom)
    df, failed = bat._oracle_dispatch(_hourly_utc("2026-06-10", [10.0] * 12 + [100.0] * 12))
    assert failed == 1
    assert df.empty
    summary = bat._summarize(df, failed)
    assert dict(zip(summary["key"], summary["value"], strict=True)) == {"days_failed": "1"}


def test_summary_reports_days_failed_with_the_other_keys():
    df, _ = bat._oracle_dispatch(_hourly_utc("2026-06-10", [10.0] * 12 + [100.0] * 12))
    kv = dict(zip(*bat._summarize(df, 2).T.to_numpy(), strict=True))
    assert kv["days_failed"] == "2"
    assert float(kv["total_pnl_eur"]) > 0


def test_power_daily_cuts_at_local_midnight_and_peak_is_local():
    # 2026-06-01 22:00 UTC = 2026-06-02 00:00 CEST -> belongs to June 2.
    ts = pd.date_range("2026-06-01 22:00", periods=24, freq="h")
    price = np.arange(24, dtype=float)  # local hour h has price h
    raw = pd.DataFrame({"zone": "DE-LU", "ts": ts, "price_eur_mwh": price})
    out = pw._build_daily(raw)
    assert list(out["price_date"]) == [dt.date(2026, 6, 2)]
    # peak = local hours 8..19 -> prices 8..19, mean 13.5 (a UTC cut would give 10..21 -> 15.5)
    assert out["peak_eur"].iloc[0] == pytest.approx(13.5)


def test_market_data_preset_reproduces_the_old_hard_coded_spreads():
    gas, coal = sp.PRESET_MARKET_DATA["gas_ccgt"], sp.PRESET_MARKET_DATA["hard_coal"]
    power, ttf, coal_mwh, eua = 95.0, 36.0, 12.0, 70.0
    assert sp.clean_spark(power, ttf, eua, gas) == pytest.approx(
        power - ttf / 0.49 - eua * 0.364, rel=1e-12
    )
    assert sp.clean_dark(power, coal_mwh, eua, coal) == pytest.approx(
        power - coal_mwh / 0.36 - eua * 0.96, rel=1e-12
    )
    assert coal.ef_t_per_mwh_e - gas.ef_t_per_mwh_e == pytest.approx(0.596, rel=1e-12)


@pytest.fixture
def lag_con():
    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE power_daily(zone VARCHAR, price_date DATE, base_eur DOUBLE)")
    con.execute("CREATE TABLE prices_daily(price_date DATE, ttf_eur_mwh DOUBLE, eua_eur_t DOUBLE)")
    con.execute(
        "CREATE TABLE generation_forecast_daily(zone VARCHAR, gen_date DATE, wind_pct DOUBLE, "
        "solar_pct DOUBLE, load_fc_mw DOUBLE, nuclear_lag1_gw DOUBLE)"
    )
    # Fri 2026-06-05 .. Mon 2026-06-08 power; fuel only on weekdays, value = day of month
    for d in (5, 6, 7, 8):
        day = dt.date(2026, 6, d)
        con.execute("INSERT INTO power_daily VALUES ('DE-LU', ?, 100.0)", [day])
        con.execute(
            "INSERT INTO generation_forecast_daily VALUES ('DE-LU', ?, 20, 10, 50000, 0)", [day]
        )
    for d in (3, 4, 5, 8):
        con.execute("INSERT INTO prices_daily VALUES (?, ?, ?)", [dt.date(2026, 6, d), d, d * 10])
    con.execute("INSERT INTO power_daily VALUES ('DE-LU', DATE '2026-07-20', 100.0)")
    con.execute(
        "INSERT INTO generation_forecast_daily VALUES ('DE-LU', DATE '2026-07-20', 20, 10, 5e4, 0)"
    )
    yield con
    con.close()


def test_fuel_join_lags_one_day_and_keeps_only_trading_days(lag_con):
    df = _fetch_fundamental_features(lambda sql, p: lag_con.execute(sql, p).df(), "DE-LU")
    got = {r.price_date.date(): r.ttf_eur_mwh for r in df.itertuples()}
    assert got[dt.date(2026, 6, 5)] == 4  # Fri takes Thu's close, not its own
    assert got[dt.date(2026, 6, 8)] == 5  # Mon takes Fri, not Monday's own close (8)
    # no weekend rows: the sample is the days with a same-day fuel print
    assert dt.date(2026, 6, 6) not in got and dt.date(2026, 6, 7) not in got


def test_fuel_join_drops_a_day_whose_last_close_is_too_stale(lag_con):
    df = _fetch_fundamental_features(lambda sql, p: lag_con.execute(sql, p).df(), "DE-LU")
    assert dt.date(2026, 7, 20) not in {d.date() for d in df["price_date"]}
    assert FUEL_MAX_STALE_DAYS == 7


def test_oracle_dispatch_respects_the_cycle_cap_on_a_volatile_day():
    prices = ([10.0] * 3 + [300.0] * 3) * 4  # four full-swing cycles are profitable
    df, failed = bat._oracle_dispatch(_hourly_utc("2026-06-10", prices))
    cap = bat.MAX_CYCLES_DAY * bat.CAPACITY_MWH
    assert failed == 0
    assert df["charge_mw"].sum() == pytest.approx(cap, abs=1e-3)  # binding
    assert df["discharge_mw"].sum() <= cap + 1e-6
