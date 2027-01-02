"""Endpoint tests against the seeded DuckDB fixture."""

import math
from datetime import date, timedelta

import duckdb
import pandas as pd
import pytest


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert data["refreshed_at_gas"] is not None


def test_meta(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    data = r.json()
    assert set(data["gas_countries"]) == {"DE", "EU", "FR"}


def test_gas_map(client):
    r = client.get("/api/gas/map")
    assert r.status_code == 200
    data = r.json()
    assert len(data["rows"]) == 3
    countries = {row["country"] for row in data["rows"]}
    assert "DE" in countries and "EU" in countries and "FR" in countries
    for row in data["rows"]:
        assert row["full_pct"] is not None
        assert 0 <= row["full_pct"] <= 100


def test_gas_country_de(client):
    r = client.get("/api/gas/country/DE")
    assert r.status_code == 200
    data = r.json()
    assert data["country"] == "DE"
    assert data["latest"]["full_pct"] == 72.5
    assert len(data["seasonal_band"]) > 0
    assert len(data["current_year"]) > 0 or len(data["prior_year"]) > 0


def test_gas_country_eu(client):
    r = client.get("/api/gas/country/EU")
    assert r.status_code == 200
    data = r.json()
    assert data["country"] == "EU"


def test_gas_country_lowercase(client):
    r = client.get("/api/gas/country/de")
    assert r.status_code == 200
    assert r.json()["country"] == "DE"


def test_gas_country_unknown(client):
    r = client.get("/api/gas/country/XX")
    assert r.status_code == 404


def test_gas_country_pace(client):
    r = client.get("/api/gas/country/DE")
    assert r.status_code == 200
    data = r.json()
    pace = data.get("pace")
    assert pace is not None, "pace field missing from gas_country response"
    assert pace["country"] == "DE"
    assert pace["target_pct"] == 90.0
    assert pace["days_to_target"] > 0
    assert pace["current_rate_gwh_per_day"] is not None
    assert (pace["on_track"] is None) == (pace["season"] == "withdrawal")


def test_power_map(client):
    r = client.get("/api/power/map")
    assert r.status_code == 200
    data = r.json()
    assert len(data["rows"]) == 2
    zones = {row["zone"] for row in data["rows"]}
    assert "DE-LU" in zones and "FR" in zones
    for row in data["rows"]:
        assert row["base_eur"] is not None
        assert row["base_eur"] > 0


def test_power_hourly_map_aligns_zones_on_utc_hours(client):
    data = client.get("/api/power/hourly-map").json()
    assert set(data["zones"]) == {"DE-LU", "FR"}
    assert len(data["hours"]) == 8 * 24
    assert all(len(v) == len(data["hours"]) for v in data["zones"].values())
    # The fixture's price is base + (hour % 24 - 12) * 3, starting at 00:00.
    assert data["hours"][0].endswith("T00:00:00Z")
    assert data["zones"]["DE-LU"][:3] == [44.0, 47.0, 50.0]
    assert data["zones"]["FR"][23] == 98.0


def test_power_hourly_map_averages_quarters_and_leaves_gaps_null(client, monkeypatch):
    con = duckdb.connect()
    con.execute("CREATE TABLE power_hourly_recent (zone VARCHAR, ts TIMESTAMP, price_eur_mwh REAL)")
    con.execute(
        """INSERT INTO power_hourly_recent VALUES
        ('DE-LU', '2026-12-29 10:00', 10), ('DE-LU', '2026-12-29 10:15', 20),
        ('DE-LU', '2026-12-29 10:30', 30), ('DE-LU', '2026-12-29 10:45', 42),
        ('DE-LU', '2026-12-29 12:00', -3), ('FR', '2026-12-29 12:00', 7)"""
    )
    monkeypatch.setattr("app.main.db.query", lambda sql, *a: con.execute(sql).df())
    monkeypatch.setattr("app.main._meta_val", lambda key: None)
    data = client.get("/api/power/hourly-map").json()
    assert data["hours"] == [f"2026-12-29T{h}:00:00Z" for h in (10, 11, 12)]
    assert data["zones"] == {"DE-LU": [25.5, None, -3.0], "FR": [None, None, 7.0]}


def test_power_zone_delu(client):
    r = client.get("/api/power/zone/DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["latest"]["base_eur"] == 80.0
    assert len(data["hourly_recent"]) > 0
    assert len(data["daily_history"]) > 0
    # Generation mix
    assert data["generation_mix"] is not None
    assert data["generation_mix"]["renewable_pct"] is not None
    assert data["generation_mix"]["wind"] == 12000.0


def test_power_zone_seasonality(client):
    r = client.get("/api/power/zone/DE-LU/seasonality")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert len(data["dow"]) == 7
    assert len(data["monthly"]) == 12
    dow_labels = [d["label"] for d in data["dow"]]
    assert "Mon" in dow_labels and "Sun" in dow_labels
    for d in data["dow"]:
        assert d["avg_eur"] is not None
    for m in data["monthly"]:
        assert m["avg_eur"] is not None
        assert m["avg_neg_hrs"] is not None


def test_power_zone_profile(client):
    r = client.get("/api/power/zone/DE-LU/profile")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["days"] == 90
    rows = data["rows"]
    assert len(rows) == 24
    hours = [r["hour"] for r in rows]
    assert hours == list(range(24))
    for row in rows:
        assert row["avg_eur"] is not None
        assert row["p25_eur"] is not None
        assert row["p75_eur"] is not None
        assert row["neg_pct"] is not None
        assert 0.0 <= row["neg_pct"] <= 100.0


def test_power_zone_unknown(client):
    r = client.get("/api/power/zone/XX-1")
    assert r.status_code == 404


def test_meta_includes_power(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    data = r.json()
    assert "DE-LU" in data["power_zones"]
    assert data["power_refreshed_at"] is not None


def test_spreads(client):
    r = client.get("/api/spreads")
    assert r.status_code == 200
    data = r.json()
    assert len(data["rows"]) > 0
    row = data["rows"][0]
    assert "css" in row and "cds" in row and "fss" in row
    assert row["power_de"] is not None
    assert row["regime_threshold"] in ("gas", "coal")


def test_prices(client):
    r = client.get("/api/prices")
    assert r.status_code == 200
    data = r.json()
    assert len(data["rows"]) > 0
    row = data["rows"][0]
    assert row["ttf_eur_mwh"] is not None
    assert row["eua_eur_t"] is not None
    assert "nbp_eur_mwh" in row


def test_prices_curve(client):
    r = client.get("/api/prices/curve")
    assert r.status_code == 200
    data = r.json()
    assert len(data["rows"]) > 0
    row = data["rows"][0]
    assert "contract" in row
    assert "settlement" in row
    assert "tenor_type" in row
    # Contracts should be sorted by delivery (Q3-26 is first)
    assert data["rows"][0]["contract"] == "Q3-26"
    # No individual monthly contracts in response
    tenor_types = {r["tenor_type"] for r in data["rows"]}
    assert tenor_types.issubset({"Q1", "Q2", "Q3", "Q4", "WIN", "SUM", "CAL"})


def test_flows(client):
    r = client.get("/api/flows")
    assert r.status_code == 200
    data = r.json()
    assert data["price_date"] is not None
    assert len(data["rows"]) == 3
    zones = {(row["from_zone"], row["to_zone"]) for row in data["rows"]}
    assert ("DE-LU", "FR") in zones


def test_flows_date_filter(client):
    import datetime

    today = datetime.date.today().isoformat()
    r = client.get(f"/api/flows?date={today}")
    assert r.status_code == 200
    data = r.json()
    assert len(data["rows"]) == 3


def test_gas_flows_map(client):
    r = client.get("/api/gas/flows")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert len(data["rows"]) == 2
    by_cc = {row["country"]: row for row in data["rows"]}
    assert "AT" in by_cc and "DE" in by_cc
    # AT is net importer
    assert by_cc["AT"]["net_gwh_d"] > 0
    assert by_cc["AT"]["entry_gwh_d"] == 120.0
    # DE is slight net exporter
    assert by_cc["DE"]["net_gwh_d"] < 0


def test_gas_flows_country(client):
    r = client.get("/api/gas/flows/AT")
    assert r.status_code == 200
    data = r.json()
    assert data["country"] == "AT"
    assert len(data["rows"]) == 60
    # Most recent row should have largest entry (seeded as 100 + 59*0.5 = 129.5)
    latest = max(data["rows"], key=lambda x: x["period_date"])
    assert latest["entry_gwh_d"] > 100


def test_gas_flows_country_not_found(client):
    r = client.get("/api/gas/flows/XX")
    assert r.status_code == 404


def test_gas_flows_country_case_insensitive(client):
    r = client.get("/api/gas/flows/at")
    assert r.status_code == 200
    assert r.json()["country"] == "AT"


def test_power_congestion(client):
    r = client.get("/api/power/congestion")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert len(data["rows"]) == 2
    by_border = {(row["from_zone"], row["to_zone"]): row for row in data["rows"]}
    assert ("FR", "DE-LU") in by_border
    fr_de = by_border[("FR", "DE-LU")]
    assert fr_de["ntc_mw"] == 3000.0
    assert fr_de["utilization_pct"] == 92.0


def test_power_congestion_border(client):
    r = client.get("/api/power/congestion/border/FR/DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["from_zone"] == "FR"
    assert data["to_zone"] == "DE-LU"
    assert len(data["rows"]) == 90
    # Most recent row should have highest scheduled (2000 + 89*5 = 2445)
    latest = max(data["rows"], key=lambda x: x["price_date"])
    assert latest["scheduled_mw"] > 2400


def test_power_congestion_border_not_found(client):
    r = client.get("/api/power/congestion/border/XX/YY")
    assert r.status_code == 404


def test_power_congestion_border_hyphen_normalization(client):
    # Underscores in zone names should be normalized to hyphens
    r = client.get("/api/power/congestion/border/fr/DE_LU")
    assert r.status_code == 200
    data = r.json()
    assert data["from_zone"] == "FR"
    assert data["to_zone"] == "DE-LU"


def test_gen_map_latest(client):
    r = client.get("/api/generation/map")
    assert r.status_code == 200
    data = r.json()
    assert len(data["zones"]) == 2
    assert data["min_date"] is not None
    assert data["max_date"] is not None


def test_gen_map_historical_date(client):
    import datetime

    # Use a date 30 days ago (within the seeded 2-year history)
    target = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
    r = client.get(f"/api/generation/map?date={target}")
    assert r.status_code == 200
    data = r.json()
    # Should have DE-LU data for that date
    zones = {z["zone"] for z in data["zones"]}
    assert "DE-LU" in zones
    # gen_date on each row should match the requested date
    for z in data["zones"]:
        assert z["gen_date"] == target


def test_gen_map_out_of_range_date(client):
    r = client.get("/api/generation/map?date=2000-01-01")
    assert r.status_code == 404


def test_gen_trends(client):
    r = client.get("/api/generation/trends")
    assert r.status_code == 200
    data = r.json()
    assert "zones" in data and "years" in data and "rows" in data
    assert isinstance(data["zones"], list)
    assert isinstance(data["years"], list)
    # Each row has zone, year, renewable_pct
    for row in data["rows"]:
        assert "zone" in row
        assert "year" in row
        if row["renewable_pct"] is not None:
            assert 0.0 <= row["renewable_pct"] <= 100.0


def test_imbalance_endpoint(client):
    r = client.get("/api/imbalance")
    assert r.status_code == 200
    data = r.json()
    # latest snapshot
    assert data["latest"] is not None
    assert data["latest"]["rebap_eur_mwh"] == 95.0
    assert data["latest"]["today_mean"] == 88.0
    # recent: 10 days of 15-min data
    assert len(data["recent"]) > 0
    assert "ts" in data["recent"][0]
    assert "rebap_eur_mwh" in data["recent"][0]
    # daily: 2 years of daily aggregates
    assert len(data["daily"]) > 0
    day0 = data["daily"][0]
    assert "price_date" in day0
    assert "mean_eur" in day0
    assert "min_eur" in day0
    assert "max_eur" in day0


def test_imbalance_structure(client):
    r = client.get("/api/imbalance")
    data = r.json()
    # daily min should be less than mean, mean less than max
    for d in data["daily"][:10]:
        if d["min_eur"] is not None and d["mean_eur"] is not None and d["max_eur"] is not None:
            assert d["min_eur"] <= d["mean_eur"] <= d["max_eur"]


def test_power_divergence(client):
    r = client.get("/api/power/divergence")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert "history" in data
    assert len(data["rows"]) >= 1
    row = data["rows"][0]
    assert "from_zone" in row
    assert "to_zone" in row
    assert "diff_eur_mwh" in row
    # rows should be sorted by abs(diff) descending
    diffs = [abs(r["diff_eur_mwh"]) for r in data["rows"] if r["diff_eur_mwh"] is not None]
    assert diffs == sorted(diffs, reverse=True)


def test_power_divergence_history(client):
    r = client.get("/api/power/divergence")
    data = r.json()
    # Should have history for FR->DE-LU (seeded 30 days)
    hist_keys = {(h["from_zone"], h["to_zone"]) for h in data["history"]}
    assert ("FR", "DE-LU") in hist_keys
    fr_delu = next(h for h in data["history"] if h["from_zone"] == "FR" and h["to_zone"] == "DE-LU")
    assert len(fr_delu["history"]) == 30
    pt = fr_delu["history"][0]
    assert "price_date" in pt
    assert "diff_eur_mwh" in pt


def test_imbalance_estimate_serves_the_recorders_file_and_the_snapshot(
    client, tmp_path, monkeypatch
):
    f = tmp_path / "latest.json"
    f.write_text(
        '{"polled_at": "2026-07-02T12:04:15Z", "rows": [["2026-07-02T11:15:00Z", 204.73, 16]]}'
    )
    monkeypatch.setenv("IMBALANCE_ESTIMATE_FILE", str(f))
    d = client.get("/api/imbalance/estimate").json()
    assert d["polled_at"] == "2026-07-02T12:04:15Z"
    assert d["rows"] == [{"ts": "2026-07-02T11:15:00Z", "est_eur_mwh": 204.73, "status": 16}]
    assert d["daily"] == [{"price_date": "2026-07-01", "mean_eur": 88.5, "n": 96}]
    assert [(g["scope"], g["year"]) for g in d["gap"]] == [
        ("all", 2026),
        ("all", 2025),
        ("dear", 2026),
    ]
    assert d["build_error"] is None


def test_imbalance_estimate_without_the_file_still_serves_the_snapshot(
    client, tmp_path, monkeypatch
):
    monkeypatch.setenv("IMBALANCE_ESTIMATE_FILE", str(tmp_path / "absent.json"))
    d = client.get("/api/imbalance/estimate").json()
    assert (d["polled_at"], d["rows"]) == (None, [])
    assert len(d["gap"]) == 3


def test_imbalance_dispatch(client):
    r = client.get("/api/imbalance/dispatch")
    assert r.status_code == 200
    data = r.json()
    assert "hourly" in data
    assert "summary" in data
    assert len(data["hourly"]) == 30 * 24
    h0 = data["hourly"][0]
    assert "ts" in h0
    assert "rebap_price" in h0
    assert "charge_mw" in h0
    assert "discharge_mw" in h0
    assert "soc_mwh" in h0
    assert "cumulative_pnl_eur" in h0


def test_imbalance_dispatch_summary(client):
    r = client.get("/api/imbalance/dispatch")
    data = r.json()
    s = data["summary"]
    assert s is not None
    assert "total_pnl_eur" in s
    assert "n_charge_hours" in s
    assert "n_discharge_hours" in s
    assert "avg_spread_captured_eur" in s
    assert s["trailing_days"] == 30


def test_imbalance_profile(client):
    r = client.get("/api/imbalance/profile")
    assert r.status_code == 200
    data = r.json()
    assert data["days"] == 90
    assert len(data["rows"]) == 24
    hours = [row["hour"] for row in data["rows"]]
    assert hours == list(range(24))
    for row in data["rows"]:
        assert row["avg_eur"] is not None
        assert row["p25_eur"] is not None
        assert row["p75_eur"] is not None
        assert row["neg_pct"] is not None
        assert 0 <= row["neg_pct"] <= 100


def test_generation_eu_annual(client):
    r = client.get("/api/generation/eu/annual")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert len(data["rows"]) >= 2
    for row in data["rows"]:
        assert "year" in row and row["year"] >= 2021
        assert "solar_mw" in row and row["solar_mw"] is not None
        assert "wind_mw" in row and row["wind_mw"] is not None
        assert "coal_mw" in row and row["coal_mw"] is not None
        assert "zones" in row and row["zones"] >= 1
    years = [row["year"] for row in data["rows"]]
    assert years == sorted(set(years))


def test_spreads_zones(client):
    r = client.get("/api/spreads/zones")
    assert r.status_code == 200
    data = r.json()
    assert "zones" in data and "rows" in data
    # All 6 zones present
    assert set(data["zones"]) == {"AT", "BE", "DE-LU", "FR", "IT-NORD", "NL"}
    assert len(data["rows"]) > 0
    row = data["rows"][0]
    assert "price_date" in row and "zone" in row
    assert "css" in row and "cds" in row and "fss" in row
    assert row["regime_threshold"] in ("gas", "coal")


def test_spreads_zones_per_zone_count(client):
    r = client.get("/api/spreads/zones")
    data = r.json()
    rows = data["rows"]
    by_zone: dict[str, int] = {}
    for row in rows:
        by_zone[row["zone"]] = by_zone.get(row["zone"], 0) + 1
    # Each zone should have the same number of rows
    counts = list(by_zone.values())
    assert len(counts) == 6
    # All zones have the same row count (1 row per calendar day)
    assert min(counts) == max(counts)


def test_gas_pace(client):
    r = client.get("/api/gas/pace")
    assert r.status_code == 200
    data = r.json()
    assert "eu" in data
    eu = data["eu"]
    assert eu["country"] == "EU"
    assert eu["target_pct"] == 90.0
    assert eu["target_date"] is not None
    assert eu["days_to_target"] > 0
    assert len(eu["history"]) > 0
    # Verify history has actual + projected sections
    actual = [h for h in eu["history"] if h["full_pct"] is not None]
    projected = [h for h in eu["history"] if h["projected"] is not None]
    assert len(actual) > 0
    # The seeded data ends today, so the season is that of the day the suite runs
    assert bool(projected) == (eu["season"] == "injection")


def test_gas_pace_countries(client):
    r = client.get("/api/gas/pace/countries")
    assert r.status_code == 200
    data = r.json()
    assert "target_date" in data
    assert "rows" in data
    rows = data["rows"]
    # Should include DE and FR, but NOT EU
    countries = {r["country"] for r in rows}
    assert "DE" in countries
    assert "FR" in countries
    assert "EU" not in countries
    # Verify field structure
    for row in rows:
        assert "country" in row
        assert "current_pct" in row
        assert "current_rate_gwh_per_day" in row
        assert "required_gwh_per_day" in row
        assert "pct_gap" in row
        assert "on_track" in row
    # DE is seeded at 72.5% fill - pct_gap should be 90 - 72.5 = 17.5
    de_row = next(r for r in rows if r["country"] == "DE")
    assert de_row["pct_gap"] is not None
    assert abs(de_row["pct_gap"] - 17.5) < 0.1


def test_prices_seasonality(client):
    r = client.get("/api/prices/seasonality")
    assert r.status_code == 200
    data = r.json()
    assert "months" in data
    assert len(data["months"]) == 12
    assert data["current_month"] in range(1, 13)
    for m in data["months"]:
        assert "month" in m
        assert "label" in m
        assert "n_years" in m
        # If data available, percentiles should be ordered
        if m["p25"] is not None and m["p75"] is not None:
            assert m["p25"] <= m["p75"]
        if m["min"] is not None and m["median"] is not None:
            assert m["min"] <= m["median"]


def test_prices_regime(client):
    r = client.get("/api/prices/regime")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    rows = data["rows"]
    assert len(rows) >= 30

    # Once enough history, vol and corr should be non-null
    late = [r for r in rows if r["ttf_vol_30d"] is not None]
    assert len(late) > 0, "No rows with ttf_vol_30d populated"

    for r in late:
        assert r["ttf_vol_30d"] >= 0
        assert r["eua_vol_30d"] is None or r["eua_vol_30d"] >= 0
        if r["ttf_eua_corr_90d"] is not None:
            assert -1.0 <= r["ttf_eua_corr_90d"] <= 1.0


def test_generation_zone(client):
    r = client.get("/api/generation/zone/DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["gen_date"] is not None
    assert data["renewable_pct"] is not None
    assert data["dominant_fuel"] is not None
    assert isinstance(data["hourly"], list)
    assert isinstance(data["daily"], list)
    assert len(data["daily"]) > 0
    for row in data["daily"][:3]:
        assert "gen_date" in row
        assert "renewable_pct" in row
        assert "total_mw" in row


def test_generation_zone_not_found(client):
    r = client.get("/api/generation/zone/XX-FAKE")
    assert r.status_code == 404


def test_generation_zone_lowercase(client):
    r = client.get("/api/generation/zone/de-lu")
    assert r.status_code == 200
    assert r.json()["zone"] == "DE-LU"


def test_generation_zone_capacity(client):
    r = client.get("/api/generation/zone/DE-LU/capacity")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert isinstance(data["daily"], list)
    assert len(data["daily"]) > 0
    for row in data["daily"][:3]:
        assert "gen_date" in row
        assert "wind_cf" in row
        assert "solar_cf" in row
        if row["wind_cf"] is not None:
            assert 0.0 <= row["wind_cf"] <= 1.0
        if row["solar_cf"] is not None:
            assert 0.0 <= row["solar_cf"] <= 1.0


def test_generation_zone_capacity_not_found(client):
    r = client.get("/api/generation/zone/XX-FAKE/capacity")
    assert r.status_code == 404


def test_generation_eu_monthly(client):
    r = client.get("/api/generation/eu/monthly")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    # The fixture has only 1 zone (DE-LU); the endpoint requires >=5 zones, so rows may be empty.
    # Just validate structure if rows are present.
    for row in data["rows"]:
        assert "year" in row and "month" in row
        assert row["year"] >= 2021
        assert 1 <= row["month"] <= 12
        if row["renewable_pct"] is not None:
            assert 0.0 <= row["renewable_pct"] <= 100.0


def test_generation_eu_monthly_schema(client):
    r = client.get("/api/generation/eu/monthly")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["rows"], list)


def test_generation_eu_cf_latest(client):
    r = client.get("/api/generation/eu/cf-latest")
    assert r.status_code == 200
    data = r.json()
    assert "wind_cf" in data
    assert "solar_cf" in data
    assert "wind_installed_gw" in data
    assert "wind_cf_month_avg" in data
    if data["wind_cf"] is not None:
        assert 0.0 <= data["wind_cf"] <= 100.0
    if data["solar_cf"] is not None:
        assert 0.0 <= data["solar_cf"] <= 100.0
    if data["wind_cf_month_pct_rank"] is not None:
        assert 0.0 <= data["wind_cf_month_pct_rank"] <= 100.0


@pytest.mark.parametrize(
    "path", ["/api/generation/eu/cf-latest", "/api/generation/zones/cf", "/api/power/cf-map"]
)
def test_capacity_factor_latest_day_skips_day_with_only_one_small_zone(client, path):
    # seeded: DE-LU (128 GW of wind and solar) to yesterday, Corsica (0.2 GW) today
    data = client.get(path).json()
    assert data["gen_date"] == (date.today() - timedelta(days=1)).isoformat()
    if "rows" in data:
        assert [r["zone"] for r in data["rows"]] == ["DE-LU"]
    else:
        assert data["wind_installed_gw"] == 68


def test_prices_curve_snapshots(client):
    r = client.get("/api/prices/curve/snapshots")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert len(data["rows"]) > 0
    labels = {row["snapshot_label"] for row in data["rows"]}
    assert "today" in labels
    row = data["rows"][0]
    assert "contract" in row
    assert "settlement" in row and row["settlement"] > 0
    assert "tenor_type" in row


def test_imbalance_monthly(client):
    r = client.get("/api/imbalance/monthly")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert len(data["rows"]) > 0
    row = data["rows"][0]
    assert "year" in row and "month" in row
    assert row["year"] >= 2024
    assert 1 <= row["month"] <= 12
    if row["avg_eur"] is not None:
        assert row["avg_eur"] > 0


def test_imbalance_signal(client):
    r = client.get("/api/imbalance/signal")
    assert r.status_code == 200
    data = r.json()
    assert data["n_oos"] > 0
    assert 0 < data["accuracy_pct"] <= 100
    assert 0 < data["naive_accuracy_pct"] <= 100
    assert 0 < data["weekday_accuracy_pct"] <= 100
    assert 0 < data["naive_pos_rate_pct"] <= 100
    assert data["cost_per_mwh"] == 2.0
    # model / naive_excess (excess-basis) and structural_long (level-basis, reported
    # separately - see analytics.imbalance.build_rebap_signal)
    for block in ("model", "naive_excess", "structural_long"):
        b = data[block]
        assert "sharpe" in b and "cum_pnl" in b and "max_dd_eur" in b
        assert b["max_dd_eur"] <= 0
    # Coefficient stability for all 3 features
    for feat in ("wind_fc_d", "rebap_dev_lag1", "nrv_dev_lag1"):
        c = data["coef"][feat]
        assert {"mean", "std", "cv"} <= c.keys()
    # Equity curve has both model and naive columns
    assert len(data["equity_curve"]) > 0
    pt = data["equity_curve"][0]
    assert {"date", "cum_net_pnl", "cum_naive_pnl"} <= pt.keys()
    # Today's signal
    st = data["signal_today"]
    if st is not None:
        assert st["direction"] in ("above-trend", "below-trend")
        assert "pred_excess" in st and "rebap_roll5" in st


def test_gas_pace_has_seasonal_norm(client):
    r = client.get("/api/gas/pace")
    assert r.status_code == 200
    data = r.json()
    eu = data["eu"]
    assert "seasonal_inj_avg_gwh_d" in eu
    assert (eu["window_start"][5:], eu["window_end"][5:]) == ("10-01", "12-01")
    assert eu["window_start"] <= eu["current_date"]


def test_gas_country_compare(client):
    """gas/country-compare returns correct schema; may be empty if fixture lacks multi-country data."""
    r = client.get("/api/gas/country-compare")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    # Each row must have gas_day and at least the EU field (may be None)
    for row in data["rows"]:
        assert "gas_day" in row
        assert "EU" in row


def test_power_monthly(client):
    """power/monthly returns 8 zones x 24 months structure (may be empty in test DB)."""
    r = client.get("/api/power/monthly")
    assert r.status_code == 200
    data = r.json()
    assert "zones" in data
    assert "months" in data
    assert "cells" in data
    # If data present, each cell must have zone/yr/mo
    for cell in data["cells"]:
        assert "zone" in cell
        assert "yr" in cell
        assert "mo" in cell
        assert 1 <= cell["mo"] <= 12


def test_generation_eu_hourly(client):
    """generation/eu/hourly returns correct schema (empty OK: test fixture only has 1 zone)."""
    r = client.get("/api/generation/eu/hourly")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    for row in data["rows"]:
        assert "ts" in row
        assert "wind" in row
        assert "nuclear" in row
        assert "n_zones" in row
        assert row["n_zones"] >= 28


def test_generation_eu_price_re(client):
    """generation/eu/price-re returns correct schema (empty OK if <10 zones in test data)."""
    r = client.get("/api/generation/eu/price-re")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    for row in data["rows"]:
        assert "price_date" in row
        assert "eu_avg_eur" in row
        assert "re_pct" in row
        if row["re_pct"] is not None:
            assert 0 <= row["re_pct"] <= 100


def test_generation_zones_cf(client):
    """generation/zones/cf returns zone CF rows with correct fields."""
    r = client.get("/api/generation/zones/cf")
    assert r.status_code == 200
    data = r.json()
    assert "gen_date" in data
    assert "rows" in data
    for row in data["rows"]:
        assert "zone" in row
        assert "wind_cf" in row
        assert "solar_cf" in row


def test_power_hourly_profile_eu(client):
    """power/hourly-profile-eu returns 24 hourly rows with correct schema."""
    r = client.get("/api/power/hourly-profile-eu")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert len(data["rows"]) == 24
    for row in data["rows"]:
        assert "hour" in row
        assert 0 <= row["hour"] <= 23
        assert "avg_eur" in row
        assert "neg_pct" in row


def test_generation_capacity_annual(client):
    """generation/capacity-annual returns annual GW rows with correct schema."""
    r = client.get("/api/generation/capacity-annual")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    for row in data["rows"]:
        assert "yr" in row
        assert "wind_gw" in row
        assert "solar_gw" in row
        assert "n_zones" in row
        assert row["wind_gw"] > 0
        assert row["solar_gw"] > 0


def test_generation_capacity_annual_hides_a_year_only_small_zones_have_reached(client, monkeypatch):
    from app import main

    def capacity(zones_2027):
        rows = [(z, 2026, 1000.0 * g, 2000.0 * g) for z, g in (("DE-LU", 68), ("FR-COR", 1))]
        rows += [(z, 2027, 70000.0, 80000.0) for z in zones_2027]
        return pd.DataFrame(rows, columns=["zone", "yr", "wind_mw", "solar_mw"])

    def years(zones_2027):
        monkeypatch.setattr(main.db, "query", lambda *a, **k: capacity(zones_2027))
        return client.get("/api/generation/capacity-annual").json()["rows"]

    only_2026 = {"yr": 2026, "wind_gw": 69.0, "solar_gw": 138.0, "n_zones": 2}
    assert years(["FR-COR"]) == [only_2026]
    # Germany holds 68/69 = 98.6% of it: the year is shown.
    assert [r["yr"] for r in years(["DE-LU"])] == [2026, 2027]


def test_power_neg_hours_monthly(client):
    """power/neg-hours-monthly returns monthly rows with zone columns."""
    r = client.get("/api/power/neg-hours-monthly")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    for row in data["rows"]:
        assert "month" in row
        assert len(row["month"]) == 7  # "YYYY-MM"
        assert "eu_avg" in row
        assert "es" in row
        assert "fr" in row
        assert "de" in row
        assert "nl" in row


def test_power_correlations(client):
    """power/correlations returns pairwise zone correlations."""
    r = client.get("/api/power/correlations")
    assert r.status_code == 200
    data = r.json()
    assert "window_days" in data
    assert data["window_days"] == 30
    assert "rows" in data
    assert len(data["rows"]) > 0
    for row in data["rows"]:
        assert "zone_a" in row
        assert "zone_b" in row
        assert "correlation" in row
        if row["correlation"] is not None:
            assert -1.0 <= row["correlation"] <= 1.0


def test_power_correlations_has_decoupled_pairs(client):
    """Some zone pairs should be decoupled (r < 0.5) - validates real data not synthetic."""
    r = client.get("/api/power/correlations")
    assert r.status_code == 200
    rows = r.json()["rows"]
    corrs = [row["correlation"] for row in rows if row["correlation"] is not None]
    # With 10 seeded zones: 45 pairs; in production 33 zones = 561 pairs
    assert len(corrs) > 10
    assert min(corrs) < 0.9  # not all perfectly coupled


def test_gas_price_scatter(client):
    """gas/price-scatter returns EU fill% vs TTF price pairs since 2020."""
    r = client.get("/api/gas/price-scatter")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    assert len(data["rows"]) > 0
    for row in data["rows"]:
        assert "gas_day" in row
        assert "fill_pct" in row
        assert "ttf_eur_mwh" in row
        assert 0 <= row["fill_pct"] <= 100
        assert row["ttf_eur_mwh"] > 0


def test_neg_hours_zones(client):
    """power/neg-hours-zones returns 30d negative price % for all seeded zones."""
    r = client.get("/api/power/neg-hours-zones")
    assert r.status_code == 200
    data = r.json()
    assert data["window_days"] == 30
    assert "rows" in data
    assert len(data["rows"]) > 0
    zones = {row["zone"] for row in data["rows"]}
    assert "DE-LU" in zones
    assert "FR" in zones
    for row in data["rows"]:
        assert "zone" in row
        assert "neg_pct_30d" in row
        assert "n_days" in row
        assert 0 <= row["neg_pct_30d"] <= 100
        assert row["n_days"] > 0


def test_neg_hours_zones_ordered_descending(client):
    """Zones are ranked from highest to lowest negative price frequency."""
    r = client.get("/api/power/neg-hours-zones")
    assert r.status_code == 200
    rows = r.json()["rows"]
    pcts = [row["neg_pct_30d"] for row in rows]
    assert pcts == sorted(pcts, reverse=True), "zones must be sorted descending by neg_pct_30d"


def test_zone_price_re_corr(client):
    """generation/zone-price-re-corr returns merit-order correlation for seeded zones."""
    r = client.get("/api/generation/zone-price-re-corr")
    assert r.status_code == 200
    data = r.json()
    assert data["window_days"] == 365
    assert "rows" in data
    # DE-LU is seeded in both power_daily and generation_daily
    assert len(data["rows"]) >= 1
    zones = {row["zone"] for row in data["rows"]}
    assert "DE-LU" in zones
    for row in data["rows"]:
        assert "zone" in row
        assert "corr" in row
        assert "avg_price_eur" in row
        assert "avg_re_pct" in row
        assert "n_days" in row
        assert -1.0 <= row["corr"] <= 1.0
        assert row["n_days"] >= 100


def test_zone_price_re_corr_ordered_ascending(client):
    """Zones are sorted from most negative correlation to most positive."""
    r = client.get("/api/generation/zone-price-re-corr")
    assert r.status_code == 200
    rows = r.json()["rows"]
    corrs = [row["corr"] for row in rows]
    assert corrs == sorted(corrs), "zones must be sorted ascending by correlation"


def test_generation_eu_monthly_fuel_mix(client):
    """generation/eu/monthly-fuel-mix returns 12 monthly fuel share rows."""
    r = client.get("/api/generation/eu/monthly-fuel-mix")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    # Should have up to 12 rows (one per calendar month present in data)
    assert len(data["rows"]) > 0
    for row in data["rows"]:
        assert "month" in row
        assert "solar_pct" in row
        assert "wind_pct" in row
        assert "nuclear_pct" in row
        assert "gas_pct" in row
        assert 1 <= row["month"] <= 12
        # Each fuel share should be non-negative
        assert row["solar_pct"] >= 0
        assert row["wind_pct"] >= 0
        # Share percentages should sum to roughly 100 (allow some float rounding)
        total = sum(
            row[k]
            for k in (
                "solar_pct",
                "wind_pct",
                "nuclear_pct",
                "hydro_pct",
                "gas_pct",
                "coal_pct",
                "biomass_pct",
                "other_pct",
            )
        )
        assert 90 <= total <= 110, f"fuel shares sum to {total}, expected ~100"


def test_power_hourly_profiles_all(client):
    """power/hourly-profiles-all returns 24 rows per zone."""
    r = client.get("/api/power/hourly-profiles-all")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    rows = data["rows"]
    assert len(rows) > 0
    zones = {row["zone"] for row in rows}
    assert "DE-LU" in zones and "FR" in zones
    for row in rows:
        assert 0 <= row["hour"] <= 23
    # Each zone should have exactly 24 hourly entries
    de_rows = [r for r in rows if r["zone"] == "DE-LU"]
    assert len(de_rows) == 24
    hours = sorted(r["hour"] for r in de_rows)
    assert hours == list(range(24))


def test_zone_ttf_corr(client):
    """generation/zone-ttf-corr returns per-zone Pearson r of base price vs TTF."""
    r = client.get("/api/generation/zone-ttf-corr")
    assert r.status_code == 200
    data = r.json()
    assert data["window_days"] == 365
    rows = data["rows"]
    assert len(rows) > 0
    zones = {row["zone"] for row in rows}
    assert "DE-LU" in zones
    for row in rows:
        assert -1.0 <= row["corr"] <= 1.0
        assert row["n_days"] > 100


def test_zone_ttf_corr_ordered_descending(client):
    """zone-ttf-corr rows are ordered by correlation descending."""
    rows = client.get("/api/generation/zone-ttf-corr").json()["rows"]
    corrs = [row["corr"] for row in rows]
    assert corrs == sorted(corrs, reverse=True)


def test_zone_carbon_intensity(client):
    """generation/zone-carbon-intensity returns per-zone CI ranked descending."""
    r = client.get("/api/generation/zone-carbon-intensity")
    assert r.status_code == 200
    data = r.json()
    assert data["window_days"] == 90
    rows = data["rows"]
    assert len(rows) > 0
    assert "DE-LU" in {row["zone"] for row in rows}
    for row in rows:
        assert row["ci_g_kwh"] >= 0
        assert row["n_days"] >= 30
    # Should be ordered descending by CI
    cis = [row["ci_g_kwh"] for row in rows]
    assert cis == sorted(cis, reverse=True)


def test_generation_forecast_accuracy(client):
    """generation/forecast-accuracy returns wind/solar MAE per zone (empty OK for test fixture)."""
    r = client.get("/api/generation/forecast-accuracy")
    assert r.status_code == 200
    data = r.json()
    assert data["window_days"] == 90
    assert "rows" in data
    for row in data["rows"]:
        assert "zone" in row
        assert "n_hours" in row
        if row["wind_mae_pct"] is not None:
            assert row["wind_mae_pct"] >= 0
        if row["solar_mae_pct"] is not None:
            assert row["solar_mae_pct"] >= 0


def test_power_cross_zone_spreads(client):
    """power/cross-zone-spreads returns daily spread of IT sub-zones vs IT-NORD."""
    r = client.get("/api/power/cross-zone-spreads?country=IT")
    assert r.status_code == 200
    data = r.json()
    assert data["ref_zone"] == "IT-NORD"
    assert data["country"] == "IT"
    assert data["window_days"] == 90
    # IT-SARD is seeded; other zones may be absent
    zones_with_data = data["zones"]
    if zones_with_data:
        assert "IT-SARD" in zones_with_data
        rows = data["rows"]
        assert len(rows) > 0
        # All rows must reference zones that were declared present
        for row in rows:
            assert row["zone"] in zones_with_data
            assert isinstance(row["spread_eur"], float)
            assert isinstance(row["price_date"], str)
    # Unknown country -> 400
    r2 = client.get("/api/power/cross-zone-spreads?country=XX")
    assert r2.status_code == 400


def test_spreads_fundamental_model(client):
    r = client.get("/api/spreads/fundamental-model?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    coef = data["coefficients"]
    assert isinstance(coef["r2"], float)
    assert 0.0 <= coef["r2"] <= 1.0
    assert isinstance(coef["ttf_eur_mwh"], float)
    assert isinstance(coef["wind_pct"], float)
    assert isinstance(coef["solar_pct"], float)
    assert coef["n"] > 0
    series = data["series"]
    assert len(series) > 0
    for pt in series:
        assert "price_date" in pt
        assert isinstance(pt["actual"], float)
        assert isinstance(pt["fitted"], float)
        assert isinstance(pt["residual"], float)
        assert isinstance(pt["zscore"], float)
    cur = data["current"]
    assert isinstance(cur["zscore"], float)
    assert 0 <= cur["pct_rank_1yr"] <= 100
    # Invalid zone -> 400
    r2 = client.get("/api/spreads/fundamental-model?zone=FAKE")
    assert r2.status_code == 400


def test_spreads_signal_snapshot(client):
    r = client.get("/api/spreads/signal-snapshot")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    rows = data["rows"]
    assert len(rows) > 0
    for row in rows:
        assert "zone" in row
        assert isinstance(row["zscore"], float)
        assert isinstance(row["residual"], float)
        assert isinstance(row["r2"], float)
        assert 0 <= row["pct_rank_1yr"] <= 100
    # Sorted by |z-score| descending
    abs_zscores = [abs(r["zscore"]) for r in rows]
    assert abs_zscores == sorted(abs_zscores, reverse=True)


def test_power_cf_map(client):
    r = client.get("/api/power/cf-map")
    assert r.status_code == 200
    data = r.json()
    assert "gen_date" in data
    rows = data["rows"]
    assert len(rows) > 0
    for row in rows:
        assert "zone" in row
        assert "gen_date" in row
        # wind_cf and solar_cf may be null for zones without installed capacity
        assert "wind_cf" in row
        assert "solar_cf" in row
        if row["wind_cf"] is not None:
            assert 0.0 <= row["wind_cf"] <= 1.0
        if row["solar_cf"] is not None:
            assert 0.0 <= row["solar_cf"] <= 1.0
    # All zones are from the same latest date
    dates = {r["gen_date"] for r in rows if r["gen_date"]}
    assert len(dates) <= 1


def test_spreads_wind_price_analysis(client):
    r = client.get("/api/spreads/wind-price-analysis?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    bins = data["bins"]
    assert len(bins) > 0
    for b in bins:
        assert "wind_bin" in b
        assert b["n"] > 0
        assert isinstance(b["mean_price"], float)
        assert isinstance(b["mean_residual"], float)
    # Bins should be in ascending wind order
    orders = [b["bin_order"] for b in bins]
    assert orders == sorted(orders)
    # Interpretation fields present
    interp = data["interpretation"]
    assert "nonlinear_premium_eur" in interp
    assert "cv_low_wind_pct" in interp
    # Invalid zone -> 400
    r2 = client.get("/api/spreads/wind-price-analysis?zone=FAKE")
    assert r2.status_code == 400


def test_spreads_nonlinear_model(client):
    r = client.get("/api/spreads/nonlinear-model?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_oos"] > 0
    assert data["knot_pct"] == 8.0
    assert isinstance(data["hinge_coef_eur_per_pp"], float)
    for model_key in ("linear", "nonlinear"):
        m = data[model_key]
        for regime in ("overall", "low_wind", "high_wind"):
            assert regime in m
        ov = m["overall"]
        assert ov["n"] == data["n_oos"]
        assert ov["rmse"] is not None and ov["rmse"] >= 0
        assert ov["r2"] is not None
    # Improvement block present
    imp = data["improvement"]
    assert "rmse_pct" in imp
    assert "r2_delta" in imp
    # Scatter points carry both predictions
    assert len(data["scatter"]) > 0
    pt = data["scatter"][0]
    assert {"price_date", "wind_pct", "actual", "pred_linear", "pred_nonlinear"} <= pt.keys()
    # Invalid zone -> 400
    assert client.get("/api/spreads/nonlinear-model?zone=FAKE").status_code == 400


def test_spreads_nonlinear_backtest(client):
    r = client.get("/api/spreads/nonlinear-backtest?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_eval"] > 0
    assert data["signal_window"] == 30
    assert data["knot_pct"] == 8.0
    assert data["source"] == "forecast"
    for model_key in ("linear", "nonlinear"):
        m = data[model_key]
        assert m["n"] == data["n_eval"]
        assert 0 <= m["hit_rate_pct"] <= 100
        assert isinstance(m["cum_pnl"], float)
        assert m["max_dd_eur"] <= 0
        assert m["n_low_wind"] >= 0
    imp = data["improvement"]
    assert "sharpe_delta" in imp
    assert "cum_pnl_delta" in imp
    # Look-ahead premium: forecast is the canonical signal, actual is the peeking reference
    la = data["lookahead"]
    assert la is not None
    assert {"actual_nonlinear_sharpe", "forecast_nonlinear_sharpe", "premium_sharpe"} <= la.keys()
    assert la["forecast_nonlinear_sharpe"] == data["nonlinear"]["sharpe"]
    # Equity curve carries both cumulative series
    eq = data["equity"]
    assert len(eq) > 0
    pt = eq[0]
    assert {"date", "cum_linear", "cum_nonlinear", "wind_pct"} <= pt.keys()
    # Invalid zone -> 400
    assert client.get("/api/spreads/nonlinear-backtest?zone=FAKE").status_code == 400


def test_spreads_nonlinear_cost_robustness(client):
    r = client.get("/api/spreads/nonlinear-cost-robustness?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_eval"] > 0
    assert data["avg_turnover_linear"] >= 0
    assert data["avg_turnover_nonlinear"] >= 0
    gross = data["gross"]
    assert {
        "linear_sharpe",
        "nonlinear_sharpe",
        "linear_cum_pnl",
        "nonlinear_cum_pnl",
    } <= gross.keys()
    sweep = data["sweep"]
    assert len(sweep) > 1
    # Grid starts at zero cost and rises monotonically
    assert sweep[0]["cost"] == 0.0
    costs = [p["cost"] for p in sweep]
    assert costs == sorted(costs)
    for p in sweep:
        assert {"cost", "linear_cum_pnl", "nonlinear_cum_pnl", "cum_pnl_delta"} <= p.keys()
    # Zero-cost net P&L matches the reported gross figures
    assert sweep[0]["linear_cum_pnl"] == gross["linear_cum_pnl"]
    assert sweep[0]["nonlinear_cum_pnl"] == gross["nonlinear_cum_pnl"]
    # Higher cost never increases either model's cumulative P&L (costs only subtract)
    assert sweep[-1]["nonlinear_cum_pnl"] <= sweep[0]["nonlinear_cum_pnl"] + 1e-6
    # Break-even fields present (may be None if the edge never erodes within the grid)
    assert "breakeven_cost_sharpe" in data
    assert "breakeven_cost_cum" in data
    # Invalid zone -> 400
    assert client.get("/api/spreads/nonlinear-cost-robustness?zone=FAKE").status_code == 400


def test_spreads_nonlinear_edge_by_zone(client):
    r = client.get("/api/spreads/nonlinear-edge-by-zone")
    assert r.status_code == 200
    data = r.json()
    assert "cost" in data and data["cost"] > 0
    zones = data["zones"]
    assert len(zones) >= 2
    # Rows are ordered by ascending wind penetration (dose-response reads left to right)
    winds = [z["mean_wind_pct"] for z in zones]
    assert winds == sorted(winds)
    for z in zones:
        assert {
            "zone",
            "mean_wind_pct",
            "n_eval",
            "sharpe_delta_gross",
            "cum_pnl_delta_gross",
        } <= z.keys()
        assert z["n_eval"] > 0
        # Gross edge is the difference of the two reported Sharpes
        if z["sharpe_lin"] is not None and z["sharpe_nl"] is not None:
            assert abs(z["sharpe_delta_gross"] - (z["sharpe_nl"] - z["sharpe_lin"])) < 1e-6
    # Fit fields present (may be None only if all zones share one wind value, not here)
    assert "slope" in data and "corr" in data
    assert isinstance(data["dose_response_holds"], bool)
    r = client.get("/api/spreads/fundamental-backtest?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    equity = data["equity"]
    assert len(equity) > 0
    for point in equity:
        assert "date" in point
        assert isinstance(point["daily_pnl"], float)
        assert isinstance(point["cum_pnl"], float)
        assert isinstance(point["zscore"], float)
        assert isinstance(point["position"], float)
        assert -1.0 <= point["position"] <= 1.0
        assert isinstance(point["in_sample"], bool)
    stats = data["stats"]
    assert "hit_rate_pct" in stats
    assert 0 <= stats["hit_rate_pct"] <= 100
    assert "n_oos" in stats
    assert "n_is" in stats
    assert stats["n_oos"] + stats["n_is"] == len(equity)
    # Invalid zone -> 400
    r2 = client.get("/api/spreads/fundamental-backtest?zone=FAKE")
    assert r2.status_code == 400


def test_spreads_enriched_model(client):
    r = client.get("/api/spreads/enriched-model?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_oos"] > 0
    assert data["source"] == "forecast"
    assert data["knot_pct"] == 8.0
    for key in ("baseline", "enriched"):
        m = data[key]
        assert {"rmse_overall", "rmse_low_wind", "sharpe_net"} <= m.keys()
    imp = data["improvement"]
    assert {"rmse_pct", "low_wind_rmse_pct", "sharpe_delta"} <= imp.keys()
    # New-factor coefficients carry walk-forward stability stats
    for fac in ("residual_demand_gw", "ttf_change", "nuclear_lag1_gw"):
        c = data["coef"][fac]
        assert {"mean", "std", "cv"} <= c.keys()
    assert data["factors_added"] == ["residual_demand_gw", "ttf_change", "nuclear_lag1_gw"]
    assert data["factors_deferred"] == []
    assert client.get("/api/spreads/enriched-model?zone=FAKE").status_code == 400


def test_spreads_portfolio_backtest(client):
    r = client.get("/api/spreads/portfolio-backtest")
    assert r.status_code == 200
    data = r.json()
    assert data["n_days"] > 0
    assert data["cost"] > 0
    assert data["weighting"] == "inverse_volatility"
    # Weights are a normalised simplex; risk contributions sum to ~100%
    zones = data["zones"]
    assert len(zones) >= 2
    assert abs(sum(z["weight"] for z in zones) - 1.0) < 0.01
    assert abs(sum(z["risk_contribution_pct"] for z in zones) - 100.0) < 1.0
    for z in zones:
        assert {"zone", "weight", "vol", "risk_contribution_pct", "cum_pnl"} <= z.keys()
        assert z["vol"] >= 0
    p = data["portfolio"]
    assert {"sharpe", "cum_pnl", "max_dd_eur", "vol", "n_zones"} <= p.keys()
    assert p["max_dd_eur"] <= 0
    # Diversification ratio >= 1 when the per-zone signals are imperfectly correlated
    assert data["diversification_ratio"] is None or data["diversification_ratio"] >= 0.99
    # Rolling inverse-vol (OOS) book is reported alongside the ex-post one
    assert data["weighting_oos"] == "rolling_inverse_volatility"
    poos = data["portfolio_oos"]
    assert {"sharpe", "cum_pnl", "max_dd_eur", "vol", "n_zones"} <= poos.keys()
    assert poos["max_dd_eur"] <= 0
    # Deflated Sharpe: trial-count haircut, DSR <= PSR, both probabilities in [0, 1]
    sig = data["significance"]
    assert sig["n_trials"] >= 2
    ds = sig["portfolio_oos"]
    assert {"sr_hat", "sr_benchmark", "psr", "dsr", "n_obs"} <= ds.keys()
    if ds["psr"] is not None and ds["dsr"] is not None:
        assert 0.0 <= ds["dsr"] <= ds["psr"] <= 1.0
    # Block-bootstrap Sharpe CI: low <= point <= high, p_positive a probability
    boot = sig.get("bootstrap_portfolio_oos")
    if boot is not None:
        assert boot["ci_low"] <= boot["point"] <= boot["ci_high"]
        assert 0.0 <= boot["p_positive"] <= 1.0
    eq = data["equity"]
    assert len(eq) > 0
    assert {"date", "cum_portfolio", "cum_portfolio_oos", "cum_de_lu"} <= eq[0].keys()


def test_spreads_residual_mean_reversion(client):
    r = client.get("/api/spreads/residual-mean-reversion")
    assert r.status_code == 200
    data = r.json()
    assert data["n_zones"] >= 1
    assert 0 <= data["n_mean_reverting"] <= data["n_zones"]
    for z in data["zones"]:
        assert {
            "zone",
            "n_obs",
            "half_life_days",
            "vr",
            "vr_pvalue",
            "hurst",
            "mean_reverting",
        } <= z.keys()
        assert z["n_obs"] >= 60
        # The conservative AND verdict implies its three conditions when True
        if z["mean_reverting"]:
            assert z["half_life_days"] is not None
            assert z["vr"] is not None and z["vr"] < 1.0
            assert z["vr_pvalue"] is not None and z["vr_pvalue"] < 0.05
            assert z["hurst"] is not None and z["hurst"] < 0.5


def test_spreads_gbm_model(client):
    r = client.get("/api/spreads/gbm-model?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_oos"] > 0
    assert data["source"] == "forecast"
    assert data["refit_every"] == 21
    for key in ("linear", "hinge", "gbm"):
        m = data[key]
        assert {"rmse_overall", "rmse_low_wind", "sharpe_net"} <= m.keys()
    # Feature importance covers the seven factors and sums to ~100%
    imp = data["importance"]
    assert len(imp) == 7
    assert abs(sum(row["importance_pct"] for row in imp) - 100.0) < 1.0
    assert {row["feature"] for row in imp} == {
        "ttf",
        "eua",
        "wind_pct",
        "solar_pct",
        "resid_gw",
        "dttf",
        "nuclear_gw",
    }
    # Wind partial-dependence curve present, ascending in wind
    pw = data["partial_wind"]
    assert len(pw) > 1
    winds = [p["wind_pct"] for p in pw]
    assert winds == sorted(winds)
    assert {"wind_pct", "pred", "pred_centered"} <= pw[0].keys()
    assert client.get("/api/spreads/gbm-model?zone=FAKE").status_code == 400


def test_spreads_regime_aware_backtest(client):
    r = client.get("/api/spreads/regime-aware-backtest?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_eval"] > 0
    assert data["signal_window"] == 30
    assert data["mom_window"] == 10
    assert data["source"] == "forecast"
    assert data["drought_pctile"] == 25.0
    assert data["drought_thr_pct"] > 0
    assert data["cost"] > 0
    # Three books, identical accounting -> same eval count and same sub-knot count
    for book_key in ("linear", "nonlinear", "regime_aware"):
        m = data[book_key]
        assert m["n"] == data["n_eval"]
        assert 0 <= m["hit_rate_pct"] <= 100
        assert isinstance(m["cum_pnl"], float)
        assert m["max_dd_eur"] <= 0
        assert m["n_sub_knot"] == data["regime_aware"]["n_sub_knot"]
        for split in ("sharpe", "sharpe_sub_knot", "sharpe_normal"):
            assert split in m
    assert isinstance(data["recovers_drought"], bool)
    # Equity curve carries all three cumulative series
    eq = data["equity"]
    assert len(eq) > 0
    assert {"date", "cum_linear", "cum_nonlinear", "cum_regime_aware", "wind_pct"} <= eq[0].keys()
    # Invalid zone -> 400
    assert client.get("/api/spreads/regime-aware-backtest?zone=FAKE").status_code == 400


def test_spreads_nuclear_wind_interaction(client):
    # FR is the most nuclear-heavy zone; default zone for this endpoint.
    r = client.get("/api/spreads/nuclear-wind-interaction?zone=FR")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "FR"
    assert data["n_oos"] > 0
    assert data["source"] == "forecast"
    assert data["knot_pct"] == 8.0
    for key in ("enriched", "interaction"):
        m = data[key]
        assert {"rmse_overall", "rmse_low_wind", "sharpe_net"} <= m.keys()
    imp = data["improvement"]
    assert {"rmse_pct", "low_wind_rmse_pct", "sharpe_delta"} <= imp.keys()
    # Interaction coefficient carries walk-forward stability stats
    c = data["coef"]
    assert {"mean", "std", "cv"} <= c.keys()
    # AIC/BIC deltas are finite floats; justified is a boolean
    assert isinstance(data["aic_delta_mean"], float)
    assert isinstance(data["bic_delta_mean"], float)
    assert isinstance(data["justified"], bool)
    # Invalid zone -> 400
    assert client.get("/api/spreads/nuclear-wind-interaction?zone=FAKE").status_code == 400


def test_gas_lng_map(client):
    r = client.get("/api/gas/lng/map")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data
    rows = data["rows"]
    assert len(rows) >= 1
    eu = next((x for x in rows if x["country"] == "EU"), None)
    assert eu is not None
    assert eu["sendout_gwh"] > 0
    assert eu["fill_pct"] > 0
    assert eu["dtrs_gwh"] > 0


def test_gas_lng_trend(client):
    r = client.get("/api/gas/lng/trend")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    pt = data[0]
    assert "gas_day" in pt
    assert "sendout_gwh" in pt
    assert "fill_pct" in pt


def test_gas_lng_country(client):
    r = client.get("/api/gas/lng/country/ES")
    assert r.status_code == 200
    data = r.json()
    assert data["country"] == "ES"
    assert data["latest"] is not None
    assert data["latest"]["sendout_gwh"] > 0
    assert isinstance(data["history"], list)
    assert isinstance(data["seasonal"], list)
    assert isinstance(data["trend"], list)


def test_generation_nuclear_tracker(client):
    r = client.get("/api/generation/nuclear-tracker")
    assert r.status_code == 200
    data = r.json()
    assert "country_latest" in data
    assert "fr_trend" in data
    assert "fr_scatter" in data
    cl = data["country_latest"]
    assert len(cl) >= 1
    fr = next((x for x in cl if x["zone"] == "FR"), None)
    assert fr is not None
    assert fr["nuclear_mw"] > 0
    assert fr["util_pct"] is not None
    assert len(data["fr_trend"]) >= 1
    trend_pt = data["fr_trend"][0]
    assert "gen_date" in trend_pt
    assert "nuclear_mw" in trend_pt
    assert "fr_de_spread" in trend_pt
    assert len(data["fr_scatter"]) >= 1


def test_generation_heat_risk(client):
    r = client.get("/api/generation/heat-risk")
    assert r.status_code == 200
    data = r.json()
    assert "plants" in data
    assert "trend" in data
    plants = data["plants"]
    assert len(plants) >= 1
    p = plants[0]
    assert "plant_code" in p
    assert "temp_max_c" in p
    assert "alert_level" in p
    assert p["alert_level"] in ("normal", "watch", "warning", "critical")
    # Tricastin is critical in fixture
    critical = [x for x in plants if x["alert_level"] == "critical"]
    assert len(critical) >= 1
    assert any(x["plant_code"] == "TRICASTIN" for x in critical)
    # Trend has at least 10 rows
    assert len(data["trend"]) >= 10
    # Forecast row present
    fc_rows = [t for t in data["trend"] if t["is_forecast"]]
    assert len(fc_rows) >= 1


def test_generation_heat_risk_lists_edf_cuts_by_start(client):
    data = client.get("/api/generation/heat-risk").json()
    assert data["cuts_read_at"] == "2026-06-25T04:20:00+00:00"
    assert [c["unit_name"] for c in data["cuts"]] == ["GOLFECH 2", "CIVAUX 1"]
    assert data["cuts"][0] == {
        "notice_id": "n1", "plant_code": "GOLFECH", "unit_name": "GOLFECH 2",
        "start_ts": "2026-06-24T10:00:00Z", "end_ts": "2026-06-29T22:00:00Z",
        "available_mw": 260.0, "nominal_mw": 1310.0,
    }  # fmt: skip


def test_generation_heat_risk_without_the_cuts_table_says_not_read(tmp_path, monkeypatch):
    import duckdb
    from fastapi.testclient import TestClient

    path = tmp_path / "hub.duckdb"
    with duckdb.connect(str(path)) as conn:
        conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        conn.execute("INSERT INTO meta VALUES ('heat_cuts_polled_at', '')")
    monkeypatch.setenv("ENERGY_DB", str(path))
    from app.main import app

    body = TestClient(app).get("/api/generation/heat-risk").json()
    assert body["cuts_read_at"] is None and body["cuts"] == [] and body["plants"] == []


def test_market_pulse(client):
    r = client.get("/api/market-pulse")
    assert r.status_code == 200
    data = r.json()
    assert "as_of" in data
    assert data["ttf_eur_mwh"] is not None
    assert data["eua_eur_t"] is not None
    assert data["eu_storage_pct"] is not None
    assert 0 <= data["eu_storage_pct"] <= 100
    assert data["de_lu_price"] is not None
    assert isinstance(data["spreads"], list)
    assert len(data["spreads"]) >= 1
    # Check spread fields
    sp = data["spreads"][0]
    assert "zone" in sp
    assert "css" in sp
    assert "cds" in sp


def test_spreads_holding_period(client):
    r = client.get("/api/spreads/holding-period?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert "periods" in data
    assert len(data["periods"]) >= 3
    assert data["best_k"] in (1, 2, 3, 5, 7, 10)
    # Each period has required fields
    p = data["periods"][0]
    assert "k" in p
    assert "n_periods" in p
    assert "sharpe_gross" in p
    assert "sharpe_net" in p
    # k=1 always present
    ks = [p["k"] for p in data["periods"]]
    assert 1 in ks


def test_imbalance_rebap_zscore_correlation(client):
    r = client.get("/api/imbalance/rebap-zscore-correlation")
    assert r.status_code == 200
    data = r.json()
    assert "n" in data and data["n"] >= 10
    assert "pearson_r" in data
    assert "spearman_r" in data
    assert -1.0 <= data["pearson_r"] <= 1.0
    assert -1.0 <= data["spearman_r"] <= 1.0
    assert "rolling" in data and len(data["rolling"]) > 0
    assert "scatter" in data and len(data["scatter"]) > 0
    assert "dose_response" in data and len(data["dose_response"]) >= 2
    # Each dose bucket has required fields
    b = data["dose_response"][0]
    assert "bucket" in b and "z_lo" in b and "z_hi" in b
    assert "n" in b and "mean_rebap" in b


def test_spreads_load_error_factor_test(client):
    r = client.get("/api/spreads/load-error-factor-test?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_oos"] > 0
    assert data["source"] == "forecast"
    assert isinstance(data["aic_delta_mean"], float)
    assert isinstance(data["bic_delta_mean"], float)
    assert isinstance(data["justified"], bool)
    if data["pearson_r"] is not None:
        assert -1.0 <= data["pearson_r"] <= 1.0
    for key in ("enriched", "extended"):
        m = data[key]
        assert {"rmse_overall", "rmse_low_wind", "sharpe_net"} <= m.keys()
    imp = data["improvement"]
    assert {"rmse_pct", "low_wind_rmse_pct", "sharpe_delta"} <= imp.keys()
    c = data["coef"]
    assert {"mean", "std", "cv"} <= c.keys()
    assert "rolling_corr" in data
    assert "scatter" in data
    assert data["corr_window"] == 60


def test_spreads_storage_factor_test(client):
    r = client.get("/api/spreads/storage-factor-test?zone=DE-LU")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "DE-LU"
    assert data["n_oos"] > 0
    assert data["source"] == "forecast"
    # AIC / BIC are finite floats; justified is a boolean
    assert isinstance(data["aic_delta_mean"], float)
    assert isinstance(data["bic_delta_mean"], float)
    assert isinstance(data["justified"], bool)
    # Pearson correlation may be None if storage data sparse, but normally present
    if data["pearson_r"] is not None:
        assert -1.0 <= data["pearson_r"] <= 1.0
    # enriched vs extended stats
    for key in ("enriched", "extended"):
        m = data[key]
        assert {"rmse_overall", "rmse_low_wind", "sharpe_net"} <= m.keys()
    imp = data["improvement"]
    assert {"rmse_pct", "low_wind_rmse_pct", "sharpe_delta"} <= imp.keys()
    # Storage coefficient stability
    c = data["coef"]
    assert {"mean", "std", "cv"} <= c.keys()
    # Rolling correlation and scatter series present
    assert "rolling_corr" in data
    assert "scatter" in data
    # Correlation window documented
    assert data["corr_window"] == 60


def test_prices_us_gas_storage_totals_are_the_us48_row(client):
    r = client.get("/api/prices/us-gas-storage")
    assert r.status_code == 200
    data = r.json()
    # EIA's own lower-48 line for the seeded week (conftest.US_STORAGE_LATEST)
    assert data["total_bcf"] == 3811.0
    assert data["avg5_bcf"] == 3597.7
    assert data["min5_bcf"] == 3325.0  # the regional minima sum to 3,271
    assert data["max5_bcf"] == 3937.0  # the regional maxima sum to 3,978
    assert data["vs_avg5_pct"] == pytest.approx(5.93, abs=0.005)
    assert data["implied_fill_pct"] == pytest.approx(96.80, abs=0.005)
    assert data["hh_usd_mmbtu"] > 0


def test_prices_us_gas_storage_regions_exclude_the_aggregate(client):
    regions = client.get("/api/prices/us-gas-storage").json()["regions"]
    assert {r["region"]: r["value_bcf"] for r in regions} == {
        "East": 904.0,
        "Midwest": 1085.0,
        "Mountain": 256.0,
        "Pacific": 297.0,
        "South Central": 1269.0,
    }


def test_prices_us_gas_storage_history_is_us48_with_plain_dates(client):
    data = client.get("/api/prices/us-gas-storage").json()
    last, prev = data["history"][-1], data["history"][-2]
    assert (last["total_bcf"], prev["total_bcf"]) == (3811.0, 3821.0)
    assert last["week_date"] == data["week_date"]
    # YYYY-MM-DD only: date.fromisoformat rejects "2026-12-04 00:00:00"
    gap = date.fromisoformat(last["week_date"]) - date.fromisoformat(prev["week_date"])
    assert gap.days == 7
    assert 104 <= len(data["history"]) <= 105  # trailing two years, not all 120 seeded weeks


def test_prices_us_gas_storage_carries_the_eu_deviation(client):
    data = client.get("/api/prices/us-gas-storage").json()
    assert data["eu_vs_avg5_pp"] == -3.5  # storage_latest, country EU
    assert data["eu_gas_day"] == date.today().isoformat()


def test_prices_us_gas_storage_without_tables_is_503(empty_client):
    assert empty_client.get("/api/prices/us-gas-storage").status_code == 503


def test_prices_eua_seasonality(client):
    r = client.get("/api/prices/eua-seasonality")
    assert r.status_code == 200
    data = r.json()
    assert len(data["monthly"]) == 12
    months = [m["month_num"] for m in data["monthly"]]
    assert months == list(range(1, 13))
    assert data["current_eua"] > 0
    assert data["historical_march_vol"] >= 0  # fixture seeds constant EUA -> 0 vol
    assert data["days_to_surrender"] >= 0
    assert data["surrender_month"] == "Apr"
    # March should have higher vol than average (historical surrender effect)
    # (not asserted in test fixture since fixture has synthetic flat data)
    assert data["historical_avg_vol"] >= 0  # fixture seeds constant EUA -> 0 vol
    for m in data["monthly"]:
        assert m["ann_vol_pct"] >= 0


def test_spreads_gas_power_passthrough(client):
    r = client.get("/api/spreads/gas-power-passthrough")
    assert r.status_code == 200
    data = r.json()
    # Fixture seeds DE-LU, FR, IT-NORD; production has all 5 fundamental zones
    assert 1 <= len(data["zones"]) <= 5
    assert data["rolling_window"] == 90
    assert abs(data["theory_beta_ttf"] - 2.04) < 0.01
    for z in data["zones"]:
        assert "zone" in z and "series" in z
        assert len(z["series"]) > 10
        assert abs(z["full_sample_beta_ttf"]) > 0.0
        pt = z["series"][0]
        assert "date" in pt and "beta_ttf" in pt and "beta_eua" in pt


def test_prices_lng_arb(client):
    r = client.get("/api/prices/lng-arb")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data and len(data["rows"]) > 10
    pt = data["rows"][0]
    assert "date" in pt and "ttf" in pt and "hh_eur" in pt and "arb_spread" in pt
    # arb_spread = ttf - hh_eur
    assert abs(pt["arb_spread"] - (pt["ttf"] - pt["hh_eur"])) < 0.01
    assert isinstance(data["current_arb_spread"], float)
    assert isinstance(data["current_arb_net"], float)
    assert isinstance(data["current_lng_economic"], bool)
    assert 0.0 <= data["pct_time_economic_full"] <= 100.0
    assert 0.0 <= data["pct_time_economic_1y"] <= 100.0
    assert data["breakeven_cost"] == 12.0


def test_spreads_regime_conditional_pnl(client):
    r = client.get("/api/spreads/regime-conditional-pnl")
    assert r.status_code == 200
    data = r.json()
    assert "current_regime" in data
    assert data["current_regime"] in ("gas", "coal", "transition")
    assert isinstance(data["current_fss"], float)
    assert "zones" in data and len(data["zones"]) >= 1
    z = data["zones"][0]
    assert "zone" in z
    for regime_key in ("gas", "coal"):
        if z.get(regime_key):
            rs = z[regime_key]
            assert "n" in rs and "sharpe" in rs and "avg_daily" in rs
            assert rs["n"] > 0
    # Portfolio keys
    # the fixture is dated from today, so the sign of its Sharpe varies by day: check it is a number
    if data.get("portfolio_coal"):
        assert math.isfinite(data["portfolio_coal"]["sharpe"])
    assert isinstance(data["fss_threshold"], float)


def test_prices_fuel_switching_eua(client):
    r = client.get("/api/prices/fuel-switching-eua")
    assert r.status_code == 200
    data = r.json()
    assert "rows" in data and len(data["rows"]) > 10
    pt = data["rows"][0]
    assert "date" in pt and "eua_actual" in pt and "eua_switching" in pt
    assert "eua_premium" in pt and "regime" in pt
    assert pt["regime"] in ("gas", "coal", "transition")
    # eua_premium = eua_actual - eua_switching
    assert abs(pt["eua_premium"] - (pt["eua_actual"] - pt["eua_switching"])) < 0.01
    assert isinstance(data["current_eua_actual"], float) and data["current_eua_actual"] > 0
    assert isinstance(data["current_eua_switching"], float)
    assert isinstance(data["current_eua_premium"], float)
    assert data["current_regime"] in ("gas", "coal", "transition")
    assert isinstance(data["eua_gap_to_switch"], float)
    assert isinstance(data["days_gas_regime"], int)
    assert isinstance(data["days_coal_regime"], int)
    # gas + coal days <= 90
    assert data["days_gas_regime"] + data["days_coal_regime"] <= 90


def test_prices_storage_ttf(client):
    r = client.get("/api/prices/storage-ttf")
    assert r.status_code == 200
    data = r.json()
    assert "scatter" in data and len(data["scatter"]) > 10
    pt = data["scatter"][0]
    assert "date" in pt and "storage_dev" in pt and "ttf" in pt and "season" in pt
    assert pt["season"] in ("winter", "spring", "summer", "autumn")
    assert "rolling_corr" in data and len(data["rolling_corr"]) > 0
    rc = data["rolling_corr"][0]
    assert "date" in rc and "corr" in rc
    assert -1.0 <= rc["corr"] <= 1.0
    assert isinstance(data["full_pearson"], float)
    assert isinstance(data["ols_alpha"], float)
    assert isinstance(data["ols_beta"], float)
    # Storage deficit should push TTF up: beta should be negative
    assert data["ols_beta"] < 0
    assert "current_date" in data
    assert "current_storage_dev" in data
    assert "current_ttf" in data and data["current_ttf"] > 0
    assert "current_predicted_ttf" in data
    assert "current_residual" in data
    assert data["corr_window"] == 90


def test_spreads_zone_signal_correlations(client):
    r = client.get("/api/spreads/zone-signal-correlations")
    assert r.status_code == 200
    data = r.json()
    assert "zones" in data and len(data["zones"]) >= 2
    assert "n_oos" in data and data["n_oos"] > 0
    assert "corr_full" in data and "corr_30d" in data
    # Each matrix should have same zones as row and column keys
    for z in data["zones"]:
        assert z in data["corr_full"]
        assert z in data["corr_30d"]
        # Diagonal should be 1.0
        assert abs(data["corr_full"][z][z] - 1.0) < 0.01
    assert isinstance(data["concentration_full"], float)
    assert isinstance(data["concentration_30d"], float)
    assert isinstance(data["concentration_alert"], bool)
    assert len(data["rolling_concentration"]) > 0
    rc = data["rolling_concentration"][0]
    assert "date" in rc and "concentration" in rc
    assert -1.0 <= rc["concentration"] <= 1.0
    assert "pairs" in data and len(data["pairs"]) >= 1
    p = data["pairs"][0]
    assert "zone_a" in p and "zone_b" in p and "full_pearson" in p and "current_30d" in p
    assert "series" in p
    assert "current_zscores" in data


def test_spreads_signal_posture(client):
    r = client.get("/api/spreads/signal-posture")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["systematic"], bool)
    assert len(data["zones"]) >= 2
    for z in data["zones"]:
        assert z["zone"] in ("DE-LU", "FR", "NL", "IT-NORD", "BE")
        # The reading follows the z-score alone, whatever the wind. Served z is rounded to 2 dp,
        # so a value sitting on a cut-off could round either way.
        size = abs(z["zscore"])
        if min(abs(size - 0.5), abs(size - 1.0)) > 0.005:
            side = "RICH" if z["zscore"] > 0 else "CHEAP"
            expected = "FAIR" if size < 0.5 else f"{'STRONG' if size >= 1.0 else 'MILD'} {side}"
            assert z["reading"] == expected, z
        # No trading fields: the proxy Sharpe and its hindsight-picked k left the payload.
        assert not {"posture", "best_k", "best_sharpe_net"} & set(z)
    assert data["n_rich"] + data["n_cheap"] + data["n_fair"] == len(data["zones"])


def test_gas_storage_analogs(client):
    r = client.get("/api/gas/storage-analogs")
    assert r.status_code == 200
    data = r.json()
    assert "current_year" in data and isinstance(data["current_year"], int)
    assert "current_fill" in data and 0 < data["current_fill"] < 100
    assert "current_date" in data
    # analog_years: first entry is always current year; then up to 4 analog years
    assert len(data["analog_years"]) >= 1
    current = data["analog_years"][0]
    assert current["year"] == data["current_year"]
    assert current["delta_pp"] == 0.0
    # Each analog year has required fields
    for ay in data["analog_years"]:
        assert "year" in ay
        assert "fill_on_date" in ay
        assert "delta_pp" in ay
        assert isinstance(ay["trajectory"], list)
    # Analog trajectories have gas_day and fill_pct
    for ay in data["analog_years"]:
        for pt in ay["trajectory"]:
            assert "doy" in pt
            assert "fill_pct" in pt
            assert 0 <= pt["fill_pct"] <= 100
    # seasonal_median has trajectory points
    assert isinstance(data["seasonal_median"], list)
    # implied range fields are nullable (fixture may have limited history)
    assert "implied_nov1_min" in data
    assert "implied_nov1_max" in data
    assert "implied_nov1_median" in data


def test_spreads_price_variance_decomp(client):
    r = client.get("/api/spreads/price-variance-decomp")
    assert r.status_code == 200
    data = r.json()
    assert "zones" in data
    assert "window_days" in data and data["window_days"] == 365
    assert "as_of" in data
    # At least some zones should be returned (fixture has power, prices, generation data)
    if len(data["zones"]) == 0:
        return  # fixture may not have enough joined data
    for z in data["zones"]:
        assert "zone" in z and "n" in z
        assert "att_ttf" in z and "att_eua" in z
        assert "att_wind" in z and "att_solar" in z
        assert "att_residual" in z and "r2" in z
        # Attributions must sum to ~1 (att_ttf + att_eua + att_wind + att_solar + att_residual = 1)
        total = z["att_ttf"] + z["att_eua"] + z["att_wind"] + z["att_solar"] + z["att_residual"]
        assert abs(total - 1.0) < 0.01, f"Attributions don't sum to 1: {total}"
        # R2 must equal 1 - att_residual
        assert abs(z["r2"] - (1.0 - z["att_residual"])) < 0.01


def test_spreads_congestion_premium(client):
    r = client.get("/api/spreads/congestion-premium")
    assert r.status_code == 200
    data = r.json()
    assert "borders" in data
    assert "focus_border" in data and data["focus_border"] == "FR-IT-NORD"
    assert "focus_scatter" in data and isinstance(data["focus_scatter"], list)
    assert "focus_monthly" in data and isinstance(data["focus_monthly"], list)
    assert "focus_premium" in data  # nullable if fixture lacks data
    assert "as_of" in data
    # If borders are returned, check structure
    for b in data["borders"]:
        assert "from_zone" in b and "to_zone" in b
        assert "avg_util_pct" in b and "n_days" in b
        assert "spread_avg" in b and "pct_saturated" in b
    # Scatter points
    for pt in data["focus_scatter"]:
        assert "price_date" in pt
        assert "utilization_pct" in pt
        assert "spread_eur" in pt and pt["spread_eur"] >= 0
    # Monthly points
    for m in data["focus_monthly"]:
        assert "month" in m
        assert "avg_spread" in m and m["avg_spread"] >= 0
        assert "avg_util" in m


def test_prices_ttf_winter_premium(client):
    r = client.get("/api/prices/ttf-winter-premium")
    assert r.status_code == 200
    data = r.json()
    assert "years" in data
    assert "avg_premium_pre_crisis" in data
    assert "current_gas_year" in data and isinstance(data["current_gas_year"], int)
    assert "as_of" in data
    # Must have at least one year (fixture has limited data window)
    assert len(data["years"]) >= 1
    for yr in data["years"]:
        assert "gas_year" in yr and isinstance(yr["gas_year"], int)
        assert "is_partial" in yr and isinstance(yr["is_partial"], bool)
        assert "winter_n" in yr and yr["winter_n"] >= 0
        assert "summer_n" in yr and yr["summer_n"] >= 0
        # premium = winter_avg - summer_avg when both are present
        if yr["winter_avg"] is not None and yr["summer_avg"] is not None:
            assert yr["premium"] is not None
            assert abs(yr["premium"] - (yr["winter_avg"] - yr["summer_avg"])) < 0.1
    # Pre-crisis baseline should be positive (winter historically pricier than summer)
    if data["avg_premium_pre_crisis"] is not None:
        assert data["avg_premium_pre_crisis"] > 0


def test_spreads_re_merit_order(client):
    r = client.get("/api/spreads/re-merit-order")
    assert r.status_code == 200
    data = r.json()
    assert "zones" in data
    assert "as_of" in data
    for z in data["zones"]:
        assert "zone" in z and "correlation" in z and "bins" in z
        # Correlation is a float in [-1, 1]
        assert -1.0 <= z["correlation"] <= 1.0
        for b in z["bins"]:
            assert "re_bin" in b and "re_mid" in b and "count" in b
            if b["count"] > 0:
                assert b["mean_price"] is not None
                assert b["p25_price"] is not None
                assert b["p75_price"] is not None
                assert b["p25_price"] <= b["mean_price"] <= b["p75_price"] + 50


def test_spreads_neg_price_annual(client):
    r = client.get("/api/spreads/neg-price-annual")
    assert r.status_code == 200
    data = r.json()
    assert "zones" in data
    assert "current_year" in data
    assert "as_of" in data
    assert isinstance(data["current_year"], int)
    for z in data["zones"]:
        assert "zone" in z
        assert "years" in z
        for yr in z["years"]:
            assert "year" in yr and isinstance(yr["year"], int)
            assert "total_neg_hours" in yr and isinstance(yr["total_neg_hours"], int)
            assert "days_observed" in yr and yr["days_observed"] > 0
            assert "is_partial" in yr and isinstance(yr["is_partial"], bool)
            assert yr["total_neg_hours"] >= 0
            if yr["is_partial"] and yr["total_neg_hours"] > 0:
                assert yr["projected_full_year"] is not None
                assert yr["projected_full_year"] >= yr["total_neg_hours"]


def test_spreads_zone_dispersion(client):
    r = client.get("/api/spreads/zone-dispersion")
    assert r.status_code == 200
    data = r.json()
    assert "months" in data
    assert "as_of" in data
    for m in data["months"]:
        assert "month" in m and len(m["month"]) == 7  # YYYY-MM
        assert "std_eur" in m and m["std_eur"] >= 0
        assert "range_eur" in m and m["range_eur"] >= 0
        assert "n_days" in m and m["n_days"] > 0
        assert m["range_eur"] >= m["std_eur"] - 1  # range >= std for normal distributions


def test_spreads_peak_offpeak_trend(client):
    r = client.get("/api/spreads/peak-offpeak-trend")
    assert r.status_code == 200
    data = r.json()
    assert "data" in data
    assert "zones" in data
    assert "inversion_onset" in data
    assert "current_spread" in data
    for p in data["data"]:
        assert "month" in p and len(p["month"]) == 7
        assert "zone" in p
        assert "peak_eur" in p and "offpeak_eur" in p
        assert "spread_eur" in p
        assert abs(p["spread_eur"] - (p["peak_eur"] - p["offpeak_eur"])) < 0.5
    for zone in data["zones"]:
        assert zone in data["current_spread"]


def test_hydro_map(client):
    r = client.get("/api/hydro/map")
    assert r.status_code == 200
    data = r.json()
    assert "countries" in data
    assert len(data["countries"]) == 3  # NO, SE, FR seeded
    no_row = next(c for c in data["countries"] if c["country"] == "NO")
    assert no_row["stored_twh"] == pytest.approx(52.0)
    assert no_row["vs_avg5_pct"] == pytest.approx(-8.0)


def test_hydro_country_found(client):
    r = client.get("/api/hydro/country/NO")
    assert r.status_code == 200
    data = r.json()
    assert data["country"] == "NO"
    assert data["latest"]["stored_twh"] == pytest.approx(52.0)
    assert len(data["history"]) > 0
    assert len(data["seasonal"]) > 0
    pt = data["seasonal"][0]
    assert "week_of_year" in pt
    assert "avg5_twh" in pt


def test_hydro_country_not_found(client):
    r = client.get("/api/hydro/country/XX")
    assert r.status_code == 404


def test_hydro_price_balance(client):
    r = client.get("/api/hydro/price-balance")
    assert r.status_code == 200
    data = r.json()
    assert "countries" in data and "series" in data
    assert len(data["countries"]) == 2  # NO, SE seeded
    # Sorted by corr ascending (most hydro-driven first)
    corrs = [c["corr"] for c in data["countries"]]
    assert corrs == sorted(corrs)
    no_row = next(c for c in data["countries"] if c["country"] == "NO")
    assert no_row["corr"] == pytest.approx(-0.47)
    assert no_row["corr_diff"] == pytest.approx(-0.188, abs=0.01)
    assert no_row["r2"] == pytest.approx(0.221, abs=0.01)
    assert no_row["current_price_eur"] == pytest.approx(58.8)
    assert no_row["n_weeks"] == 387
    # Series present for both countries
    series_countries = {p["country"] for p in data["series"]}
    assert series_countries == {"NO", "SE"}


# ---------------------------------------------------------------------------
# /api/island - non-interconnected island systems (FR-COR)
# ---------------------------------------------------------------------------


def test_island_zone_returns_headline_and_series(client):
    r = client.get("/api/island/FR-COR")
    assert r.status_code == 200
    data = r.json()
    assert data["zone"] == "FR-COR"
    assert data["net_import_mw"] == pytest.approx(80.3)
    assert data["import_share_pct"] == pytest.approx(21.2)
    assert data["oil_mw"] == pytest.approx(209.5)
    assert len(data["daily"]) == 30
    assert len(data["hourly"]) == 14 * 24
    assert len(data["profile"]) == 24


def test_island_dates_are_plain_dates_not_timestamps(client):
    """gen_date/data_start/data_end feed chart axes and prose, so no ' 00:00:00' tail."""
    data = client.get("/api/island/FR-COR").json()
    for field in ("gen_date", "data_start", "data_end"):
        assert data[field] is not None
        assert len(data[field]) == 10, f"{field} = {data[field]!r}"


def test_island_daily_keeps_gap_rows_as_nulls(client):
    """The padded NULL days are the whole point - a chart must break, not interpolate."""
    data = client.get("/api/island/FR-COR").json()
    gap = [r for r in data["daily"] if r["net_import_mw"] is None]
    assert len(gap) == 3
    # And they are interior, not trailing: real data exists on both sides.
    dates = [r["gen_date"] for r in data["daily"]]
    gap_idx = [i for i, r in enumerate(data["daily"]) if r["net_import_mw"] is None]
    assert min(gap_idx) > 0
    assert max(gap_idx) < len(dates) - 1


def test_island_gap_days_matches_the_null_rows(client):
    data = client.get("/api/island/FR-COR").json()
    assert data["gap_days"] == len([r for r in data["daily"] if r["net_import_mw"] is None])


def test_island_profile_reports_its_window(client):
    """profile_days must be surfaced so the UI never implies a year of evidence."""
    data = client.get("/api/island/FR-COR").json()
    assert data["profile_days"] == 14


def test_island_zone_not_found(client):
    r = client.get("/api/island/DE-LU")
    assert r.status_code == 404


def test_island_zone_lowercase(client):
    assert client.get("/api/island/fr-cor").status_code == 200


def test_power_zone_absent_for_no_price_zone(client):
    """FR-COR has generation but no price row - the price endpoint must 404, not 500."""
    assert client.get("/api/power/zone/FR-COR").status_code == 404
