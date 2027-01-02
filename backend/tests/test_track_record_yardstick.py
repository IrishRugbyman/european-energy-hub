"""The desk against the EnergyBench models: table (analytics/track_record_yardstick.py) and endpoint."""

from __future__ import annotations

import os

import duckdb
import numpy as np
import pandas as pd
import pytest
from analytics import track_record_yardstick as yst
from fastapi.testclient import TestClient

HEADLINE = "blend_wx_hb"


def hours(day: str) -> pd.DatetimeIndex:
    """UTC starts of the hours of a German delivery day (23, 24 or 25)."""
    d = pd.Timestamp(day, tz="Europe/Berlin")
    end = d + pd.DateOffset(days=1)
    return pd.date_range(d, end, freq="h", inclusive="left").tz_convert("UTC")


def ledger(day: str, error: float, model: str = HEADLINE, status: str = "observed") -> dict:
    """The price is 50 all day; the desk's median misses it by ``error``, its other level by 99."""
    ts = [t.isoformat() for t in hours(day)]
    return {
        "model": model,
        "series_id": day,
        "prediction": {
            "ts_utc": ts,
            "taus": [0.1, 0.5],
            "values": [[149.0, 50.0 + error]] * len(ts),
        },
        "outcome": {"status": status, "ts_utc": ts, "actual": [50.0] * len(ts)},
    }


def quarters(day: str, error: float) -> pd.Series:
    h = hours(day)
    ts = pd.date_range(h[0], periods=4 * len(h), freq="15min")
    return pd.Series(50.0 + error, index=ts)


def table(scored: list[dict], theirs: dict[str, list[pd.Series]]) -> pd.DataFrame:
    wide = pd.DataFrame({m: pd.concat(s) for m, s in theirs.items()})
    return yst.build_tables(pd.DataFrame(scored), wide)["track_record_yardstick"]


def test_each_pair_is_scored_on_the_days_both_forecast():
    t = table(
        [ledger("2026-12-14", 10), ledger("2026-12-15", 2), ledger("2026-12-16", 30)],
        {"m": [quarters("2026-12-14", -6), quarters("2026-12-15", 4)]},
    )
    (r,) = t.to_dict("records")
    assert (r["desk_model"], r["model"], r["n_days"]) == (HEADLINE, "m", 2)
    assert (r["desk_mae"], r["mae"], r["days_closer"]) == (pytest.approx(6), pytest.approx(5), 1)
    assert (str(r["first_day"]), str(r["last_day"])) == ("2026-12-14", "2026-12-15")


@pytest.mark.parametrize("day,n", [("2026-03-29", 23), ("2026-10-25", 25)])
def test_clock_change_days_are_compared_hour_by_hour(day, n):
    scored = ledger(day, 0)
    assert len(scored["outcome"]["ts_utc"]) == n
    theirs = quarters(day, 0)
    theirs.iloc[-4:] += n  # the last hour alone is off: an index shifted by one hour would lose it
    assert table([scored], {"m": [theirs]})["mae"].tolist() == [pytest.approx(1.0)]


def test_quarter_hours_are_averaged_before_scoring():
    theirs = quarters("2026-12-14", 0) + np.tile([8.0, -8.0, 4.0, -4.0], 24)
    assert table([ledger("2026-12-14", 1)], {"m": [theirs]})["mae"].tolist() == [pytest.approx(0)]


def test_a_day_with_a_missing_quarter_hour_is_not_scored():
    hole = quarters("2026-12-14", 1)
    hole.iloc[5] = np.nan
    t = table(
        [ledger("2026-12-14", 1), ledger("2026-12-15", 1)],
        {"m": [hole, quarters("2026-12-15", 1)]},
    )
    assert t["n_days"].tolist() == [1]


def test_a_newcomer_waits_until_it_covers_half_the_days():
    days = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17"]
    theirs = {
        "old": [quarters(d, 9) for d in days],
        "half": [quarters(d, 1) for d in days[2:]],
        "new": [quarters(days[3], 0)],
    }
    assert set(table([ledger(d, 3) for d in days], theirs)["model"]) == {"old", "half"}


def test_a_day_without_price_and_a_component_model_are_left_out():
    scored = [
        ledger("2026-12-14", 1, status="no_observation"),
        ledger("2026-12-15", 1),
        ledger("2026-12-15", 1, model="gbm_wx"),
    ]
    t = table(scored, {"m": [quarters("2026-12-14", 1), quarters("2026-12-15", 1)]})
    assert t[["desk_model", "n_days"]].values.tolist() == [[HEADLINE, 1]]


@pytest.mark.parametrize("n,tested", [(19, False), (20, True)])
def test_the_test_needs_twenty_days_and_allows_for_the_number_of_models(n, tested):
    days = [str(d.date()) for d in pd.date_range("2026-12-01", periods=n)]
    rng = np.random.default_rng(3)
    noise = rng.normal(0, 4, n)
    scored = [ledger(d, 10) for d in days]
    rival = [quarters(d, 7.5 + e) for d, e in zip(days, noise, strict=True)]
    alone = table(scored, {"m": rival})["p_holm"]
    assert alone.notna().all() == tested
    if tested:
        many = table(scored, {"m": rival, **{f"x{i}": rival for i in range(4)}})["p_holm"]
        assert many.min() == pytest.approx(5 * alone.iloc[0])


def test_nothing_scored_or_nothing_published_gives_an_empty_table():
    none = pd.DataFrame()
    assert yst.build_tables(none, none)["track_record_yardstick"].empty
    assert yst.build_tables(pd.DataFrame([ledger("2026-12-14", 1)]), none)[
        "track_record_yardstick"
    ].empty


def serve(tmp_path, monkeypatch, tables, error=""):
    from tests import track_record_fixture  # noqa: F401, I001  (puts scripts/ on the path)
    from refresh import _write_track_record

    path = str(tmp_path / "energy_hub.duckdb")
    with duckdb.connect(path) as conn:
        conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        conn.execute("INSERT INTO meta VALUES ('track_record_yardstick_build_error', ?)", [error])
        if tables is not None:
            _write_track_record(conn, tables, yst.TABLE_SCHEMAS)
    monkeypatch.setitem(os.environ, "ENERGY_DB", path)
    from app.main import app

    return TestClient(app)


def test_endpoint_lists_the_strongest_outside_model_first(tmp_path, monkeypatch):
    day = "2026-12-14"
    t = table(
        [ledger(day, 5), ledger(day, 20, model="naive_d1")],
        {"weak": [quarters(day, 9)], "strong": [quarters(day, 2)]},
    )
    with serve(tmp_path, monkeypatch, {"track_record_yardstick": t}) as c:
        r = c.get("/api/track-record/yardstick").json()
    assert r["desk_models"] == [HEADLINE, "naive_d1"] and r["build_error"] is None
    rows = [x for x in r["rows"] if x["desk_model"] == HEADLINE]
    assert [(x["model"], x["mae"], x["days_closer"]) for x in rows] == [
        ("strong", 2, 0),
        ("weak", 9, 1),
    ]
    assert rows[0]["p_holm"] is None and rows[0]["first_day"] == day


def test_endpoint_without_the_table_is_empty_and_reports_the_build_error(tmp_path, monkeypatch):
    with serve(tmp_path, monkeypatch, None, error="boom") as c:
        res = c.get("/api/track-record/yardstick")
    assert res.status_code == 200
    assert res.json()["build_error"] == "boom" and res.json()["rows"] == []
