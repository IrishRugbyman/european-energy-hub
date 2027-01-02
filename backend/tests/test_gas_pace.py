"""Storage pace by season, and the net-flow norm it is compared with."""

from __future__ import annotations

from datetime import date

import duckdb
import pandas as pd
import pytest
from analytics.gas import _build_eu_aggregate, _build_injection_seasonal, _build_latest
from analytics.heat_risk import _alert
from app import main
from app.main import (
    WindowBest,
    _fill_window,
    _met_this_year,
    _pace_date,
    _pace_on_track,
    _storage_season,
    _window_best,
)


@pytest.mark.parametrize(
    ("day", "season"),
    [
        (date(2026, 10, 31), "injection"),
        (date(2026, 11, 1), "withdrawal"),
        (date(2027, 3, 31), "withdrawal"),
        (date(2027, 4, 1), "injection"),
    ],
)
def test_storage_season_boundaries(day, season):
    assert _storage_season(day) == season


@pytest.mark.parametrize(
    ("season", "gap", "required", "rate", "expected"),
    [
        ("withdrawal", 40.0, 1900.0, -3800.0, None),
        ("injection", 40.0, 1900.0, 2000.0, True),
        ("injection", 40.0, 1900.0, 1800.0, False),
        ("injection", 40.0, 1900.0, -50.0, False),
        ("injection", -1.0, None, -50.0, True),
        ("injection", None, None, 100.0, None),
    ],
)
def test_pace_on_track(season, gap, required, rate, expected):
    assert _pace_on_track(season, gap, required, rate) is expected


def test_pace_on_track_in_october_once_the_target_was_met():
    # 89.5% on 20 October after 90.2% on the 8th: the rule asks for one day, and it has had it
    assert _pace_on_track("injection", 0.5, 40.0, -50.0) is False
    assert _pace_on_track("injection", 0.5, 40.0, -50.0, met=True) is True


@pytest.mark.parametrize(
    ("day", "pace", "window_year"),
    [
        (date(2026, 9, 30), date(2026, 11, 1), 2025),
        (date(2026, 10, 1), date(2026, 11, 1), 2026),
        (date(2026, 11, 1), date(2027, 11, 1), 2026),
        (date(2027, 1, 2), date(2027, 11, 1), 2026),
    ],
)
def test_pace_date_and_legal_window(day, pace, window_year):
    assert _pace_date(day) == pace
    assert _fill_window(day) == (date(window_year, 10, 1), date(window_year, 12, 1))


@pytest.mark.parametrize(
    ("best", "met"),
    [
        (WindowBest(90.0, date(2026, 10, 8)), True),
        (WindowBest(89.9, date(2026, 10, 8)), False),
        (
            WindowBest(95.3, date(2025, 10, 21)),
            False,
        ),  # last year's success says nothing of this one
        (None, False),
    ],
)
def test_target_met_only_by_a_day_of_the_same_year(best, met):
    assert _met_this_year(best, date(2026, 11, 1)) is met


def _store(monkeypatch, rows):
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE storage_history "
        "(country VARCHAR, gas_day DATE, full_pct REAL, working_gas_volume REAL)"
    )
    con.executemany("INSERT INTO storage_history VALUES (?, ?, ?, ?)", rows)
    monkeypatch.setattr(main.db, "query", lambda sql, params=None: con.execute(sql, params).df())


WINDOW = (date(2026, 10, 1), date(2026, 12, 1))


def test_window_best_ignores_days_outside_the_window(monkeypatch):
    _store(
        monkeypatch,
        [
            ("FR", "2026-09-30", 99.0, 100.0),
            ("FR", "2026-10-01", 74.0, 100.0),
            ("FR", "2026-10-27", 75.0, 100.0),
            ("FR", "2026-12-02", 98.0, 100.0),
            ("DK", "2026-12-01", 91.0, 1.0),
        ],
    )
    best = _window_best(WINDOW)
    assert best["FR"] == WindowBest(75.0, date(2026, 10, 27))
    assert best["DK"] == WindowBest(91.0, date(2026, 12, 1))


def test_eu_total_leaves_ukraine_out():
    # (90 * 300 + 70 * 100) / 400 = 85; Ukraine's 400 TWh at 30% would make it 57.5
    day = date(2026, 10, 27)
    eu = _build_eu_aggregate(
        pd.DataFrame(
            {
                "country": ["DE", "FR", "UA"],
                "gas_day": [day] * 3,
                "full_pct": [90.0, 70.0, 30.0],
                "injection": [5.0, 1.0, 40.0],
                "withdrawal": [2.0, 1.0, 0.0],
                "working_gas_volume": [300.0, 100.0, 400.0],
            }
        )
    )
    assert len(eu) == 1
    row = eu.iloc[0]
    assert row["full_pct"] == pytest.approx(85.0)
    assert (row["injection"], row["withdrawal"], row["working_gas_volume"]) == (6.0, 3.0, 400.0)


def test_latest_leaves_out_a_country_silent_for_over_two_weeks():
    # Britain's last reading, 91% in December 2020, was on the map as today's level
    rows = [
        ("GB", "2020-12-30", 91.3),
        ("FR", "2026-12-31", 62.0),
        ("LV", "2026-12-17", 40.0),  # 14 days behind: late, still current
        ("SE", "2026-12-16", 80.0),  # 15 days
    ]
    df = pd.DataFrame(rows, columns=["country", "gas_day", "full_pct"]).assign(
        injection=0.0, withdrawal=0.0, working_gas_volume=10.0
    )
    seasonal = pd.DataFrame(columns=["country", "doy", "avg5", "min5", "max5"])
    assert list(_build_latest(df, seasonal)["country"]) == ["FR", "LV"]


def test_injection_seasonal_is_net_of_withdrawal():
    last = date.today().year - 1
    df = pd.DataFrame(
        {
            "country": "EU",
            "gas_day": [date(last - 1, 1, 10), date(last, 1, 10)],
            "injection": [500.0, 700.0],
            "withdrawal": [4500.0, 2700.0],
        }
    )
    row = _build_injection_seasonal(df).iloc[0]
    assert (row["avg_gwh_d"], row["p25_gwh_d"], row["p75_gwh_d"]) == (-3000.0, -3500.0, -2500.0)


@pytest.mark.parametrize(
    ("river", "month", "level"), [(None, 7, "unknown"), (None, 12, "normal"), (5.0, 7, "normal")]
)
def test_heat_alert_without_a_reading_is_unknown_in_season(river, month, level):
    assert _alert(river, month) == level
