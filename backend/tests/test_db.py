"""db.query: what reads as "no data", and what must surface as an error."""

from __future__ import annotations

import time

import duckdb
import pandas as pd
import pytest
from app import db, main


@pytest.fixture()
def path(tmp_path):
    p = tmp_path / "snap.duckdb"
    with duckdb.connect(str(p)) as conn:
        conn.execute("CREATE TABLE t AS SELECT 1 AS a")
    yield p
    db._reset_local_conn()


def test_query_missing_table_is_empty(path):
    assert db.query("SELECT * FROM nope", db=path).empty


def test_query_missing_column_is_empty_and_logged(path, caplog):
    assert db.query("SELECT b FROM t", db=path).empty
    assert "does not fit the snapshot" in caplog.text


def test_query_other_errors_raise_quickly(path):
    start = time.monotonic()
    with pytest.raises(duckdb.ConversionException):
        db.query("SELECT CAST('abc' AS DATE) FROM t", db=path)
    assert time.monotonic() - start < 1


@pytest.mark.parametrize("url", ["/api/flows", "/api/generation/map"])
@pytest.mark.parametrize("bad", ["abc", "2026-13-45"])
def test_date_parameters_reject_what_is_not_a_date(client, url, bad):
    assert client.get(url, params={"date": bad}).status_code == 422


def test_flows_day_without_data_echoes_the_day(client):
    r = client.get("/api/flows?date=2000-01-01")
    assert r.json() == {"price_date": "2000-01-01", "rows": []}


def test_cached_result_is_recomputed_on_a_new_snapshot(monkeypatch):
    monkeypatch.setattr(main, "_API_CACHE", {})
    calls = []
    snapshot = ["a"]
    monkeypatch.setattr(db, "snapshot_id", lambda: snapshot[0])

    def compute():
        calls.append(snapshot[0])
        return pd.DataFrame()

    main._cached_compute("k", compute)
    main._cached_compute("k", compute)
    assert calls == ["a"]
    snapshot[0] = "b"
    main._cached_compute("k", compute)
    assert calls == ["a", "b"]
