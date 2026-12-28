"""Reserve battery record: tables (analytics/track_record_reserve.py) and /api/track-record/battery-reserve."""

from __future__ import annotations

import os

import duckdb
import pandas as pd
import pytest
from analytics import track_record_reserve as tr
from fastapi.testclient import TestClient

NONE = pd.DataFrame()
EUR = {"forecast_stack": 400.0, "stack": 300.0, "fcr_all": 250.0}


def row(model, day, prediction, outcome=None, **extra):
    d = pd.Timestamp(day)
    r = {
        "model": model,
        "series_id": str(d.date()),
        "issued_at": d.tz_localize("UTC") - pd.Timedelta(hours=18),
        "prediction": prediction,
        **extra,
    }
    return r if outcome is None else {**r, "outcome": outcome}


def plans(days, settled=True, **extra):
    """The reserve strategies; day i earns EUR + i."""
    out = []
    for i, day in enumerate(days):
        for s, eur in EUR.items():
            o = {"status": "observed", "eur": eur + i, "fcr": 200.0, "afrr": 60.0 + i, "pairs": 40.0,
                 "shift": 0.0, "n_fcr": 4, "n_afrr": 1, "pairs_logged": True}  # fmt: skip
            sold = ["FCR", "aFRR", "", "FCR", "FCR", "FCR"]
            out.append(row(s, day, {"sold": sold}, o if settled else None, **extra))
    return pd.DataFrame(out)


def day_ahead(days, settled=True):
    """Rows of the day-ahead battery as its own target stores them: ``pairs`` is a list there."""
    o = {"status": "observed", "eur": 100.0, "pairs": [{"margin_eur": 100.0}], "n_filled": 1}
    return pd.DataFrame([row("quantile", d, {"pairs": []}, o if settled else None) for d in days])


def backtest(days):
    o = {"status": "observed", "eur": 90.0, "fcr": 0.0, "afrr": 0.0, "pairs": 90.0, "shift": 0.0,
         "n_fcr": 0, "n_afrr": 0}  # fmt: skip
    da = pd.DataFrame([row("day_ahead", d, {}, o, run_id="run-1") for d in days])
    return pd.concat([plans(days, run_id="run-1"), da])


def score(t, source, strategy):
    s = t["track_record_reserve_scores"]
    return s[(s["source"] == source) & (s["strategy"] == strategy)].iloc[0]


def test_scores_use_only_days_settled_for_every_strategy():
    t = tr.build_tables([plans(["2026-12-25", "2026-12-26"]), day_ahead(["2026-12-25"])], NONE)
    s = score(t, "live", "stack")
    assert (s["n_days"], s["eur_day"], s["gap_day"], s["fcr_day"]) == (1, 300.0, 200.0, 200.0)
    da = score(t, "live", "day_ahead")
    assert (da["pairs_day"], da["fcr_day"]) == (100.0, 0.0) and pd.isna(da["gap_day"])


def test_day_ahead_rows_before_the_first_plan_are_left_out():
    t = tr.build_tables([plans(["2026-12-27"]), day_ahead(["2026-12-25", "2026-12-27"])], NONE)
    assert {str(d) for d in t["track_record_reserve_days"]["day"]} == {"2026-12-27"}
    only = tr.build_tables([day_ahead(["2026-12-25"])], backtest(["2026-12-01"]))
    assert set(only["track_record_reserve_days"]["source"]) == {"backtest"}


@pytest.mark.parametrize(
    ("n", "shown"), [(tr.MIN_PAIRED_DAYS - 1, False), (tr.MIN_PAIRED_DAYS, True)]
)
def test_interval_only_from_the_minimum_number_of_days(n, shown):
    days = pd.date_range("2027-01-01", periods=n)
    t = tr.build_tables([plans(days), day_ahead(days)], NONE)
    assert pd.notna(score(t, "live", "fcr_all")["gap_lo"]) == shown


def serve(tmp_path, monkeypatch, tables, error="", built=None):
    """Client on a fresh database written the way refresh.py writes it; ``tables`` None: not there."""
    from tests import track_record_fixture  # noqa: F401, I001  (puts scripts/ on the path)
    from refresh import _write_track_record

    path = str(tmp_path / "energy_hub.duckdb")
    with duckdb.connect(path) as conn:
        conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        conn.execute("INSERT INTO meta VALUES ('track_record_reserve_build_error', ?)", [error])
        if built:
            conn.execute("INSERT INTO meta VALUES ('refreshed_at_track_record', ?)", [built])
        if tables is not None:
            _write_track_record(conn, tables, tr.TABLE_SCHEMAS)
    monkeypatch.setitem(os.environ, "ENERGY_DB", path)
    from app.main import app

    return TestClient(app)


def test_endpoint_with_settled_and_pending_days(tmp_path, monkeypatch):
    t = tr.build_tables(
        [
            plans(["2026-12-25"]),
            plans(["2026-12-26"], settled=False),
            day_ahead(["2026-12-25"]),
            day_ahead(["2026-12-26"], settled=False),
        ],
        backtest(["2026-12-01", "2026-12-02"]),
    )
    with serve(tmp_path, monkeypatch, t, built="2026-12-27T20:15:00+00:00") as c:
        r = c.get("/api/track-record/battery-reserve").json()
    assert (r["first_day"], r["latest_day"], r["n_compared"], r["n_missed"]) == (
        "2026-12-25",
        "2026-12-26",
        1,
        1,
    )
    assert r["backtest_run_id"] == "run-1"
    assert [(p["source"], p["stack"], p["day_ahead"]) for p in r["curve"]] == [
        ("backtest", 300, 90),
        ("backtest", 301, 90),
        ("live", 300, 100),
    ]
    new = next(d for d in r["recent"] if d["day"] == "2026-12-26" and d["strategy"] == "stack")
    assert new["status"] == "pending" and new["eur"] is None
    assert new["sold"] == ["FCR", "aFRR", "-", "FCR", "FCR", "FCR"]
    assert next(d for d in r["recent"] if d["strategy"] == "day_ahead")["sold"] == []


@pytest.mark.parametrize("missing", [True, False])
def test_endpoint_before_the_first_plan(tmp_path, monkeypatch, missing):
    t = (
        None
        if missing
        else tr.build_tables([NONE, day_ahead(["2026-12-25"])], backtest(["2026-12-01"]))
    )
    with serve(tmp_path, monkeypatch, t, error="boom") as c:
        res = c.get("/api/track-record/battery-reserve")
    r = res.json()
    assert res.status_code == 200 and r["build_error"] == "boom"
    assert (r["first_day"], r["n_compared"], r["recent"]) == (None, 0, [])
    assert len(r["curve"]) == (0 if missing else 1)


def energy(day, margin, eur=None):
    o = {"status": "observed", "eur": eur, "income": 50.0, "refill": -5.0, "wear": -20.0, "fees": -1.0,
         "charges": 0.0, "sold": 0.7}  # fmt: skip
    return row("forecast_stack", day, {"margin": margin}, None if eur is None else o)


def test_endpoint_energy_side_oldest_first_with_costs_added_up(tmp_path, monkeypatch):
    t = tr.build_tables([plans(["2026-12-25"])], NONE)
    live = [
        pd.DataFrame([energy("2026-12-25", 40.0, 24.0)]),
        pd.DataFrame([energy("2026-12-26", None)]),
    ]
    t["track_record_reserve_energy"] = tr.energy_table(
        live, pd.DataFrame([energy("2026-12-01", 10.0, 3.0)])
    )
    with serve(tmp_path, monkeypatch, t) as c:
        e = c.get("/api/track-record/battery-reserve").json()["energy"]
    assert [(d["source"], d["day"], d["status"], d["margin"], d["eur"]) for d in e] == [
        ("backtest", "2026-12-01", "settled", 10.0, 3.0),
        ("live", "2026-12-25", "settled", 40.0, 24.0),
        ("live", "2026-12-26", "pending", None, None),
    ]
    assert e[1]["costs"] == -21.0 and e[2]["costs"] is None


def test_energy_table_without_rows_is_empty():
    assert tr.energy_table([NONE, NONE], NONE).empty
