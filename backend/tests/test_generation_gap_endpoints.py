"""The Europe-wide sums end where a large zone is not fully published, instead of dropping."""

from datetime import date, timedelta

import duckdb
import pytest

FUELS = "biomass, coal, gas, geothermal, hydro, nuclear, oil, other, solar, wind"
DAYS = 3


@pytest.fixture()
def eu_client(client, monkeypatch):
    """Thirty zones over three days: DE-LU makes 60 GW, the others 2 GW each (1.7%).

    On the last day DE-LU has no solar (its total is unknown). On the day before the small zone
    Z01 has the same problem, which must not hide the day.
    """
    con = duckdb.connect()
    cols = ", ".join(f"{f.strip()} REAL" for f in FUELS.split(","))
    con.execute(f"CREATE TABLE generation_hourly_recent (zone VARCHAR, ts TIMESTAMPTZ, {cols})")
    con.execute(
        f"CREATE TABLE generation_daily (zone VARCHAR, gen_date DATE, {cols}, renewable_pct REAL, total_mw REAL)"
    )
    con.execute("CREATE TABLE power_daily (zone VARCHAR, price_date DATE, base_eur REAL)")
    first = date.today() - timedelta(days=DAYS)
    for d in range(DAYS):
        day = first + timedelta(days=d)
        for i in range(30):
            zone = "DE-LU" if i == 0 else f"Z{i:02d}"
            k = 30 if i == 0 else 1
            unknown = (zone == "DE-LU" and d == 2) or (zone == "Z01" and d == 1)
            solar = None if unknown else 500.0 * k
            fuels = [0.0, 0.0, 1000.0 * k, 0.0, 0.0, 0.0, 0.0, 0.0, solar, 500.0 * k]
            total = None if unknown else 2000.0 * k
            pct = None if unknown else 50.0
            con.execute(
                f"INSERT INTO generation_daily VALUES (?, ?, {', '.join('?' * 10)}, ?, ?)",
                [zone, day, *fuels, pct, total],
            )
            con.execute("INSERT INTO power_daily VALUES (?, ?, 80.0)", [zone, day])
            for h in (0, 12):
                con.execute(
                    f"INSERT INTO generation_hourly_recent VALUES (?, ?, {', '.join('?' * 10)})",
                    [zone, f"{day} {h:02d}:00:00+00", *fuels],
                )

    def query(sql, params=None):
        return con.cursor().execute(sql, params or []).df()

    monkeypatch.setattr("app.main.db.query", query)
    return client, [str(first + timedelta(days=d)) for d in range(DAYS)]


def test_eu_hourly_large_zone_unknown_ends_the_chart_there(eu_client):
    client, days = eu_client
    rows = client.get("/api/generation/eu/hourly").json()["rows"]
    assert [r["ts"][:10] for r in rows] == [days[0], days[0], days[1], days[1]]
    assert rows[0]["solar"] == 59 * 500
    assert rows[-1]["solar"] == 58 * 500  # the small zone's share is missing, the hour is kept


@pytest.mark.parametrize(
    ("url", "key", "pct"),
    [
        ("/api/generation/eu/carbon-intensity", "gen_date", "re_pct"),
        ("/api/generation/eu/price-re", "price_date", "re_pct"),
    ],
)
def test_eu_daily_large_zone_unknown_leaves_the_day_out(eu_client, url, key, pct):
    client, days = eu_client
    r = client.get(url)
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert [x[key] for x in rows] == days[:2]
    assert [x[pct] for x in rows] == [50.0, 50.0]


def test_nuclear_latest_takes_the_last_known_day(eu_client):
    client, days = eu_client
    from app.main import db

    db.query("UPDATE generation_daily SET nuclear = 900 WHERE zone = 'DE-LU'")
    db.query(f"UPDATE generation_daily SET nuclear = NULL WHERE gen_date = '{days[2]}'")
    row = client.get("/api/generation/nuclear-tracker").json()["country_latest"][0]
    assert (row["gen_date"], row["nuclear_mw"]) == (days[1], 900.0)


def test_eu_hourly_large_zone_unknown_all_along_shows_nothing_rather_than_europe_without_it(
    eu_client,
):
    client, _ = eu_client
    from app.main import db

    db.query("UPDATE generation_hourly_recent SET wind = NULL WHERE zone = 'DE-LU'")
    assert client.get("/api/generation/eu/hourly").json()["rows"] == []


def test_eu_capacity_factor_leaves_out_the_capacity_of_an_unknown_fuel(client, monkeypatch):
    """A small zone without solar that day: its solar capacity does not dilute the others'."""
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE capacity_factors_daily (zone VARCHAR, gen_date DATE, wind_cf REAL, "
        "solar_cf REAL, wind_mw REAL, solar_mw REAL, wind_installed_mw REAL, solar_installed_mw REAL)"
    )
    day = date.today() - timedelta(days=1)
    for d in (day - timedelta(days=1), day):
        con.execute(
            "INSERT INTO capacity_factors_daily VALUES ('FR', ?, .3, .1, 300, 100, 1000, 1000)", [d]
        )
        solar = (0.1, 10.0) if d < day else (None, None)
        con.execute(
            "INSERT INTO capacity_factors_daily VALUES ('EE', ?, .3, ?, 30, ?, 100, 100)",
            [d, *solar],
        )
    monkeypatch.setattr(
        "app.main.db.query", lambda sql, params=None: con.cursor().execute(sql, params or []).df()
    )
    body = client.get("/api/generation/eu/cf-latest").json()
    assert body["gen_date"] == str(day)
    assert body["wind_cf"] == 30.0
    assert body["solar_cf"] == 10.0
