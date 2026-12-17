"""Data age per source: what is old must be said, whatever the refresh stamp reads."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd
import pytest
from analytics.freshness import DATASETS, FRESHNESS_COLUMNS, assess, build_freshness

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

TODAY = date(2026, 12, 17)


def _rows(*rows, limit=7, zone_limit=None):
    zone_limit = limit if zone_limit is None else zone_limit
    return pd.DataFrame(
        [("d", "s", "Source", dim, latest, limit, zone_limit) for dim, latest in rows],
        columns=FRESHNESS_COLUMNS,
    )


def _one(*rows, limit=7, zone_limit=None, today=TODAY):
    (result,) = assess(_rows(*rows, limit=limit, zone_limit=zone_limit), today)
    return result


def test_assess_at_the_limit_is_fresh_and_one_day_past_is_stale():
    latest = TODAY - timedelta(days=7)
    assert _one((None, latest))["stale"] is False
    past = _one((None, latest), today=TODAY + timedelta(days=1))
    assert (past["stale"], past["age_days"], past["latest"]) == (True, 8, "2026-12-10")


def test_assess_one_zone_behind_is_named_without_marking_the_source_stale():
    got = _one(
        ("FR", date(2026, 12, 16)), ("DK-1", date(2026, 11, 4)), ("DE-LU", date(2026, 12, 16))
    )
    assert got["stale"] is False
    assert got["latest"] == "2026-12-16"
    assert got["behind"] == [{"name": "DK-1", "latest": "2026-11-04", "age_days": 43}]


def test_assess_one_live_zone_does_not_hide_the_dead_ones():
    old = date(2026, 12, 1)
    got = _one(("FR", TODAY), ("DE-LU", old), ("NL", old))
    assert (got["stale"], got["latest"], got["behind"]) == (True, "2026-12-01", [])


def test_assess_most_zones_four_days_old_is_stale_though_a_late_zone_may_be():
    # generation on 2026-12-17: half the zones stopped on the 13th, unseen at a limit of 7
    late = date(2026, 12, 13)
    got = _one(("FR", late), ("DE-LU", late), ("NL", TODAY), limit=3, zone_limit=7)
    assert (got["stale"], got["age_days"]) == (True, 4)
    got = _one(("IE-SEM", late), ("DE-LU", TODAY), ("NL", TODAY), limit=3, zone_limit=7)
    assert (got["stale"], got["behind"]) == (False, [])


def test_assess_zone_that_left_the_source_years_ago_is_not_reported():
    got = _one(("DE", date(2026, 12, 16)), ("GB", date(2020, 12, 30)))
    assert got["behind"] == []
    assert got["stale"] is False


def test_assess_every_zone_dead_for_years_is_stale_not_retired():
    got = _one(("DE", date(2020, 1, 2)), ("GB", date(2020, 1, 2)))
    assert (got["stale"], got["latest"]) == (True, "2020-01-02")


@pytest.mark.parametrize("empty", [None, pd.NaT])
def test_assess_source_without_any_date_is_stale(empty):
    got = _one((None, empty))
    assert (got["stale"], got["latest"], got["age_days"]) == (True, None, None)


def test_assess_day_ahead_data_dated_tomorrow_is_fresh():
    assert _one((None, TODAY + timedelta(days=1)), limit=2)["stale"] is False


def test_assess_accepts_timestamps_as_duckdb_returns_them():
    assert _one((None, pd.Timestamp("2026-12-16")))["age_days"] == 1


def test_build_freshness_reads_forward_filled_series_from_the_market_not_the_snapshot():
    asked = {"hub": [], "market": []}

    def query(name, day):
        def run(sql):
            asked[name].append(sql)
            return pd.DataFrame({"dim": [None], "latest": [pd.Timestamp(day)]})

        return run

    rows = build_freshness(query("hub", "2026-12-17"), query("market", "2026-12-11"))
    latest = {(r.dataset, r.source): r.latest for r in rows.itertuples()}
    assert latest[("prices", "ttf_curve")] == date(2026, 12, 11)
    assert latest[("gas", "gas_storage")] == date(2026, 12, 17)
    assert not any("prices_daily" in sql for sql in asked["hub"])
    assert {d for d, _ in latest} == set(DATASETS)


def test_build_freshness_empty_table_is_recorded_without_a_date():
    nothing = pd.DataFrame({"dim": [], "latest": []})
    rows = build_freshness(lambda sql: nothing, lambda sql: nothing)
    assert all(r["stale"] for r in assess(rows, TODAY))


def test_write_freshness_failure_keeps_the_snapshot_and_records_why(tmp_path, monkeypatch):
    import loaders._base
    from refresh import _write_freshness

    def refuse():
        raise RuntimeError("no database")

    monkeypatch.setattr(loaders._base, "get_read_conn", refuse)
    conn = duckdb.connect(str(tmp_path / "new.duckdb"))
    conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
    conn.execute("CREATE TABLE kept AS SELECT 1 AS x")
    _write_freshness(conn)
    assert conn.execute("SELECT COUNT(*) FROM data_freshness").fetchone()[0] == 0
    (error,) = conn.execute("SELECT value FROM meta WHERE key = 'freshness_build_error'").fetchone()
    assert "no database" in error
    assert conn.execute("SELECT x FROM kept").fetchone() == (1,)


def test_meta_reports_stale_sources_and_zones_behind(client):
    body = client.get("/api/meta").json()
    by_source = {(f["dataset"], f["source"]): f for f in body["freshness"]}
    assert by_source[("prices", "ttf")]["stale"] is False
    assert by_source[("prices", "ttf_curve")]["stale"] is True
    generation = by_source[("generation", "generation")]
    assert generation["stale"] is False
    assert [b["name"] for b in generation["behind"]] == ["DK-1"]
    assert body["freshness_error"] is None


def test_curve_carries_its_own_settlement_day(client):
    body = client.get("/api/prices/curve").json()
    assert body["price_date"] == (date.today() - timedelta(days=6)).isoformat()


def test_meta_snapshot_without_data_dates_says_so(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main.db, "query", lambda *a, **k: pd.DataFrame())
    body = client.get("/api/meta").json()
    assert body["freshness"] == []
    assert body["freshness_error"]
