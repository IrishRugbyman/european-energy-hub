"""Storage pace by season, and the net-flow norm it is compared with."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from analytics.gas import _build_injection_seasonal
from analytics.heat_risk import _alert
from app.main import _pace_on_track, _storage_season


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
