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
