"""Wave 2 migration guards: battery on quant-lib, local delivery day, lagged fuel join."""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd
import pytest
from analytics import battery as bat
from analytics import power as pw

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


def test_power_daily_weekend_has_no_peak_and_offpeak_is_all_hours():
    # Saturday 2026-06-06 local: EEX Peak is Mon-Fri only, so no peak price that day.
    ts = pd.date_range("2026-06-05 22:00", periods=24, freq="h")
    raw = pd.DataFrame({"zone": "DE-LU", "ts": ts, "price_eur_mwh": np.arange(24, dtype=float)})
    out = pw._build_daily(raw)
    assert list(out["price_date"]) == [dt.date(2026, 6, 6)]
    assert pd.isna(out["peak_eur"].iloc[0])
    assert out["offpeak_eur"].iloc[0] == pytest.approx(11.5)  # mean of 0..23


def test_power_daily_gb_bank_holiday_is_offpeak_but_stays_peak_for_de():
    # Monday 2026-08-31 is the English summer bank holiday, not a German holiday. London
    # 07:00-19:00 always equals Berlin 08:00-20:00, so the holiday is the only difference.
    ts = pd.date_range("2026-08-30 22:00", periods=24, freq="h")
    price = np.arange(24, dtype=float)
    raw = pd.concat(
        [pd.DataFrame({"zone": z, "ts": ts, "price_eur_mwh": price}) for z in ("GB", "DE-LU")]
    )
    out = pw._build_daily(raw).set_index("zone")
    assert pd.isna(out.loc["GB", "peak_eur"])
    assert out.loc["GB", "offpeak_eur"] == pytest.approx(11.5)
    assert out.loc["DE-LU", "peak_eur"] == pytest.approx(13.5)


def test_market_data_preset_reproduces_the_hand_written_spreads():
    gas, coal = sp.PRESET_MARKET_DATA["gas_ccgt"], sp.PRESET_MARKET_DATA["hard_coal"]
    power, ttf, coal_mwh, eua = 95.0, 36.0, 12.0, 70.0
    assert sp.clean_spark(power, ttf, eua, gas) == pytest.approx(
        power - ttf / 0.49 - eua * 0.181764 / 0.49, rel=1e-12
    )
    assert sp.clean_dark(power, coal_mwh, eua, coal) == pytest.approx(
        power - coal_mwh / 0.36 - eua * 0.96, rel=1e-12
    )
    assert coal.ef_t_per_mwh_e - gas.ef_t_per_mwh_e == pytest.approx(
        0.96 - 0.181764 / 0.49, rel=1e-12
    )


def test_oracle_dispatch_respects_the_cycle_cap_on_a_volatile_day():
    prices = ([10.0] * 3 + [300.0] * 3) * 4  # four full-swing cycles are profitable
    df, failed = bat._oracle_dispatch(_hourly_utc("2026-06-10", prices))
    cap = bat.MAX_CYCLES_DAY * bat.CAPACITY_MWH
    assert failed == 0
    assert df["charge_mw"].sum() == pytest.approx(cap, abs=1e-3)  # binding
    assert df["discharge_mw"].sum() <= cap + 1e-6
