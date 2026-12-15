"""US gas storage regions: EIA's series codes, and the states each region is drawn with.

Expected values are EIA's own: series names from ir.eia.gov/ngs/wngsr.json, states from
ir.eia.gov/ngs/notes.html, stocks from the report for the week ending 2026-12-04.
"""

import json
from pathlib import Path

import pandas as pd
import pytest
from analytics import us_gas

GEOJSON = Path(__file__).resolve().parents[2] / "frontend/public/geo/us_gas_regions.geojson"

EIA_SERIES = {
    "NW2_EPG0_SWO_R48_BCF": "US-48",
    "NW2_EPG0_SWO_R31_BCF": "East",
    "NW2_EPG0_SWO_R32_BCF": "Midwest",
    "NW2_EPG0_SWO_R33_BCF": "South Central",
    "NW2_EPG0_SWO_R34_BCF": "Mountain",
    "NW2_EPG0_SWO_R35_BCF": "Pacific",
}
EIA_STATES = {
    "East": "CT DC DE FL GA MA MD ME NC NH NJ NY OH PA RI SC VA VT WV",
    "Midwest": "IA IL IN KY MI MN MO TN WI",
    "South Central": "AL AR KS LA MS OK TX",
    "Mountain": "AZ CO ID MT ND NE NM NV SD UT WY",
    "Pacific": "CA OR WA",
}


@pytest.fixture(scope="module")
def drawn_regions() -> dict[str, dict]:
    features = json.loads(GEOJSON.read_text())["features"]
    return {f["properties"]["region"]: f["properties"] for f in features}


def test_series_region_matches_eia_names():
    assert us_gas.SERIES_REGION == EIA_SERIES


def test_build_storage_tables_names_each_region_stock_as_eia_does(monkeypatch):
    stocks = {"R48": 3811, "R31": 904, "R32": 1085, "R33": 1269, "R34": 256, "R35": 297}
    raw = pd.DataFrame(
        [("2026-12-04", f"NW2_EPG0_SWO_{code}_BCF", bcf) for code, bcf in stocks.items()],
        columns=["week_date", "series", "value_bcf"],
    )

    class Conn:
        def close(self):
            pass

    monkeypatch.setattr(us_gas, "get_read_conn", Conn)
    monkeypatch.setattr(us_gas, "_query", lambda *_: raw)

    tables = us_gas.build_us_storage_tables()

    expected = {
        "US-48": 3811,
        "East": 904,
        "Midwest": 1085,
        "South Central": 1269,
        "Mountain": 256,
        "Pacific": 297,
    }
    for name in ("us_storage_latest", "us_storage_history"):
        assert tables[name].set_index("region")["value_bcf"].to_dict() == expected


def test_map_geojson_draws_each_region_with_eia_states(drawn_regions):
    assert {r: " ".join(p["states"]) for r, p in drawn_regions.items()} == EIA_STATES


def test_map_geojson_series_ids_match_eia_names(drawn_regions):
    assert {p["series_id"]: r for r, p in drawn_regions.items()} == {
        s: r for s, r in EIA_SERIES.items() if r != "US-48"
    }


# ------------------------------------------------------------------ pace in the season


def _flat_seasonal(start_week: int, start_level: float, step: float) -> dict[int, float]:
    """5-year average that changes by ``step`` Bcf a week from ``start_week`` round the year."""
    out, level = {}, start_level
    for k in range(52):
        out[(start_week - 1 + k) % 52 + 1] = level
        level += step
    return out


def test_pace_season_follows_eia_april_to_october():
    from datetime import date

    from analytics.us_gas import pace_season

    assert pace_season(date(2026, 4, 3)) == ("injection", date(2026, 10, 31))
    assert pace_season(date(2026, 10, 30)) == ("injection", date(2026, 10, 31))
    assert pace_season(date(2026, 11, 6)) == ("withdrawal", date(2027, 3, 31))
    assert pace_season(date(2027, 2, 5)) == ("withdrawal", date(2027, 3, 31))


def test_pace_in_winter_projects_to_end_of_march_with_the_average_draw():
    """4 December 2026 (ISO week 49) at 3,811 Bcf; the average draws 100 a week. The season's last
    report is 26 March 2027, 16 weeks on; 2026 has an ISO week 53, which reads week 52, so the
    average falls 15 steps: 1,500 Bcf, to 2,311."""
    from datetime import date

    from analytics.us_gas import pace_stats

    seas = _flat_seasonal(48, 3700.0, -100.0)  # week 49 at 3,600
    p = pace_stats([(date(2026, 11, 27), 3834.0), (date(2026, 12, 4), 3811.0)], seas)
    assert p["season"] == "withdrawal" and p["end_date"] == "2027-03-31"
    assert p["weeks_left"] == 16
    assert p["current_rate_bcf_w"] == -23.0 and p["seasonal_rate_bcf_w"] == -100.0
    assert p["avg_end_bcf"] == 3600.0 - 15 * 100
    assert p["projected_end_bcf"] == 3811.0 - 15 * 100
    assert [v for _, v in p["projection"]][:2] == [3711.0, 3611.0]
    assert p["projection"][-1] == (date(2027, 3, 26), 2311.0)


def test_pace_in_summer_does_not_extrapolate_one_weeks_change():
    """A record +150 Bcf week in June must not be carried forward: the projection uses the average."""
    from datetime import date

    from analytics.us_gas import pace_stats

    seas = _flat_seasonal(22, 2440.0, 60.0)  # week 23 (5 June 2026) at 2,500
    p = pace_stats([(date(2026, 5, 29), 2450.0), (date(2026, 6, 5), 2600.0)], seas)
    assert p["season"] == "injection" and p["current_rate_bcf_w"] == 150.0
    assert p["weeks_left"] == 21
    assert p["projected_end_bcf"] == 2600.0 + 21 * 60
    assert p["projected_end_bcf"] - p["avg_end_bcf"] == 100.0  # the head start, not 21 x 90


def test_pace_week_53_reads_week_52_and_a_single_report_has_no_rate():
    from datetime import date

    from analytics.us_gas import pace_stats

    seas = _flat_seasonal(1, 3000.0, -10.0)  # week 52 = 2490
    p = pace_stats([(date(2026, 12, 31), 2500.0)], seas)  # ISO week 53
    assert p["current_rate_bcf_w"] is None
    assert p["projected_end_bcf"] == 2500.0 + seas[12] - seas[52]  # last report 25 March


def test_pace_endpoint_shape(client):
    r = client.get("/api/us-gas/pace")
    assert r.status_code == 200, r.text
    p = r.json()["us48"]
    assert p["season"] in {"injection", "withdrawal"}
    proj = [h for h in p["history"] if h["projected"] is not None]
    assert len(proj) <= p["weeks_left"] and all(h["value_bcf"] is None for h in proj)
    if proj and p["projected_end_bcf"] is not None:
        assert (
            proj[-1]["projected"] == pytest.approx(p["projected_end_bcf"], abs=0.2)
            or len(proj) < p["weeks_left"]
        )
