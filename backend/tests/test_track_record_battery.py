"""Paper battery record: tables (analytics/track_record_battery.py) and /api/track-record/battery."""

from __future__ import annotations

import os

import duckdb
import pandas as pd
import pytest
from analytics import track_record_battery as tb
from fastapi.testclient import TestClient

NONE = pd.DataFrame()
#: Daily profit of each strategy on day i: BASE + i (the gap to the opponent is the same every day).
BASE = {"quantile": 100.0, "median": 97.0, "mean7_full": 90.0, "mean7": 85.0, "yesterday": 80.0}


def frame(days, *, status: str | None = "observed", **extra) -> pd.DataFrame:
    """Rows of every strategy; one pair bought 02:00-03:00 UTC and sold 17:00 UTC."""
    rows = []
    for i, day in enumerate(pd.to_datetime(list(days))):
        for s, base in BASE.items():
            d = f"{day.date()}"
            row = {
                "model": s,
                "series_id": d,
                "issued_at": day.tz_localize("UTC") - pd.Timedelta(hours=14),
                "prediction": {
                    "pairs": [{"buy_utc": f"{d}T02:00:00Z", "sell_utc": f"{d}T17:00:00Z"}]
                },
                **extra,
            }
            if status == "observed":
                row["outcome"] = {
                    "status": status,
                    "eur": base + i,
                    "perfect_eur": 200.0,
                    "n_filled": 1,
                    "pairs": [
                        {"buy_eur": 10.0, "sell_eur": 150.0, "margin_eur": 93.5, "filled": True}
                    ],
                }
            elif status:
                row["outcome"] = {"status": status}
            rows.append(row)
    return pd.DataFrame(rows)


def score(t, source, strategy):
    s = t["track_record_battery_scores"]
    return s[(s["source"] == source) & (s["strategy"] == strategy)].iloc[0]


def test_scores_by_hand():
    s = score(tb.build_tables(frame(["2026-12-25", "2026-12-26"]), NONE, NONE), "live", "quantile")
    assert (s["n_days"], s["eur_day"], s["gap_day"]) == (2, 100.5, 10.0)
    assert s["perfect_share"] == pytest.approx(201 / 400)


@pytest.mark.parametrize(
    ("n", "shown"), [(tb.MIN_PAIRED_DAYS - 1, False), (tb.MIN_PAIRED_DAYS, True)]
)
def test_interval_only_from_the_minimum_number_of_days(n, shown):
    t = tb.build_tables(frame(pd.date_range("2027-01-01", periods=n)), NONE, NONE)
    assert pd.notna(score(t, "live", "quantile")["gap_lo"]) == shown
    assert pd.isna(score(t, "live", tb.OPPONENT)["gap_day"])


def test_backtest_never_enters_the_live_scores():
    t = tb.build_tables(
        frame(["2026-12-25"]), NONE, frame(pd.date_range("2026-01-01", periods=5), run_id="r")
    )
    assert score(t, "live", "quantile")["n_days"] == 1
    assert score(t, "backtest", "quantile")["n_days"] == 5


def test_a_day_without_prices_is_listed_and_not_scored():
    t = tb.build_tables(frame(["2026-12-25"], status="no_observation"), NONE, NONE)
    assert set(t["track_record_battery_days"]["status"]) == {"no_observation"}
    assert t["track_record_battery_scores"].empty


def test_pair_hours_are_german_time_in_winter_and_summer():
    p = tb.build_tables(NONE, frame(["2026-12-25", "2027-07-01"], status=None), NONE)
    p = p["track_record_battery_pairs"].query("strategy == 'quantile'")
    assert list(zip(p["buy_hour"], p["sell_hour"], strict=True)) == [
        ("03:00", "18:00"),
        ("04:00", "19:00"),
    ]


def serve(tmp_path, monkeypatch, tables, error: str = "", built: str | None = None):
    """Client on a fresh database written the way refresh.py writes it; ``tables`` None: not there."""
    from tests import track_record_fixture  # noqa: F401, I001  (puts scripts/ on the path)
    from refresh import _write_track_record

    path = str(tmp_path / "energy_hub.duckdb")
    with duckdb.connect(path) as conn:
        conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        conn.execute("INSERT INTO meta VALUES ('track_record_battery_build_error', ?)", [error])
        if built:
            conn.execute("INSERT INTO meta VALUES ('refreshed_at_track_record', ?)", [built])
        if tables is not None:
            _write_track_record(conn, tables, tb.TABLE_SCHEMAS)
    monkeypatch.setitem(os.environ, "ENERGY_DB", path)
    from app.main import app

    return TestClient(app)


def test_endpoint_latest_bids_missed_day_and_curve(tmp_path, monkeypatch):
    t = tb.build_tables(
        frame(["2026-12-25", "2026-12-27"]),  # the 26th was missed
        frame(["2026-12-28"], status=None),
        frame(["2026-12-01", "2026-12-02"], run_id="run-1"),
    )
    with serve(tmp_path, monkeypatch, t) as c:
        r = c.get("/api/track-record/battery").json()
    assert (r["n_settled"], r["n_pending"], r["n_missed"]) == (2, 1, 1)
    assert (r["first_day"], r["latest_day"], r["backtest_run_id"]) == (
        "2026-12-25",
        "2026-12-28",
        "run-1",
    )
    assert {p["strategy"] for p in r["latest_pairs"]} == set(BASE)
    assert all(p["filled"] is None and p["buy_eur"] is None for p in r["latest_pairs"])
    assert [(p["source"], p["day"], p["eur"], p["opponent"]) for p in r["curve"]] == [
        ("backtest", "2026-12-01", 100, 90),
        ("backtest", "2026-12-02", 101, 91),
        ("live", "2026-12-25", 100, 90),
        ("live", "2026-12-27", 101, 91),
    ]
    assert [s["strategy"] for s in r["scores"] if s["source"] == "live"] == list(tb.STRATEGIES)


@pytest.mark.parametrize("missing", [True, False])
def test_endpoint_before_the_first_bid(tmp_path, monkeypatch, missing):
    t = None if missing else tb.build_tables(NONE, NONE, frame(["2026-12-01"], run_id="run-1"))
    with serve(tmp_path, monkeypatch, t, error="boom") as c:
        res = c.get("/api/track-record/battery")
    r = res.json()
    assert res.status_code == 200 and r["build_error"] == "boom"
    assert (r["n_settled"], r["latest_day"], r["latest_pairs"], r["recent"]) == (0, None, [], [])
    assert len(r["curve"]) == (0 if missing else 1)


@pytest.mark.parametrize(
    ("built", "missed"),
    [
        ("2026-12-25T13:45:00+00:00", 0),  # tomorrow's bids are already the last day
        ("2026-12-26T22:30:00+00:00", 0),
        ("2026-12-28T23:30:00+00:00", 3),  # already the 29th in Germany: 27, 28 and 29 missed
    ],
)
def test_endpoint_counts_the_days_since_the_job_stopped(tmp_path, monkeypatch, built, missed):
    t = tb.build_tables(frame(["2026-12-25", "2026-12-26"]), NONE, NONE)
    with serve(tmp_path, monkeypatch, t, built=built) as c:
        assert c.get("/api/track-record/battery").json()["n_missed"] == missed
