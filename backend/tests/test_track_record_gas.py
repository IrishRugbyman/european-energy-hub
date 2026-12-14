"""Gas storage record: tables (analytics/track_record_gas.py) and /api/track-record/gas-storage.

Fixture: one forecast a week, actual = -50 - week number. A model's forecast sits ``OFFSETS`` above
the actual with quantiles 100 wide, so error, bias and coverage are known by hand.
"""

from __future__ import annotations

import os

import duckdb
import numpy as np
import pandas as pd
import pytest
from analytics.track_record_gas import (
    BASELINE,
    MIN_PAIRED_WEEKS,
    MODELS,
    TABLE_SCHEMAS,
    build_tables,
)
from fastapi.testclient import TestClient

TAUS = [0.01, *(round(0.05 * k, 2) for k in range(1, 20)), 0.99]
OFFSETS = {"ridge": 5.0, "dd_ols": 20.0, "avg5": 45.0}
NONE = pd.DataFrame()


def actual(i: int) -> float:
    return -50.0 - i


def frame(n: int, *, start: str, status: str | None = "observed", region: str = "lower48", **extra):
    """``n`` weeks of every model in OFFSETS; ``status`` None for rows not settled."""
    rows = []
    for i, week in enumerate(pd.date_range(start, periods=n, freq="W-FRI")):
        release = week.tz_localize("UTC") + pd.Timedelta(days=6, hours=15.5)
        ts = [week.strftime("%Y-%m-%dT00:00:00Z")]
        for model, off in OFFSETS.items():
            point = actual(i) + off * (1 + 0.1 * (i % 3))  # so weekly differences vary
            row = {
                "ledger_id": len(rows),
                "model": model,
                "subject": region,
                "series_id": week.date().isoformat(),
                "issued_at": release - pd.Timedelta(hours=23),
                "target_observable_after": release,
                "prediction": {
                    "ts_utc": ts,
                    "taus": TAUS,
                    "values": [[point + 100 * (t - 0.5) for t in TAUS]],
                    "point": [point],
                },
                **extra,
            }
            if status == "observed":
                row["outcome"] = {"status": status, "ts_utc": ts, "actual": [actual(i)]}
            elif status:
                row["outcome"] = {"status": status}
            rows.append(row)
    return pd.DataFrame(rows)


def score_of(tables, **key):
    s = tables["track_record_gas_scores"]
    for k, v in key.items():
        s = s[s[k] == v]
    assert len(s) == 1
    return s.iloc[0]


def test_scores_by_hand_live_and_backtest_apart():
    t = build_tables(
        frame(3, start="2026-12-11"), NONE, frame(6, start="2025-12-12", run_id="run-1")
    )
    live = score_of(t, source="live", region="lower48", model="ridge")
    assert live["n_weeks"] == 3
    assert live["mae"] == pytest.approx(5.5)  # 5.0, 5.5, 6.0
    assert live["bias"] == pytest.approx(5.5)  # forecast above the actual
    assert live["cov80"] == 1.0  # 5 to 6 off, the range reaches 40 each side
    assert score_of(t, source="live", region="lower48", model="avg5")["cov80"] == 0.0
    years = t["track_record_gas_scores"].query("source == 'backtest' and model == 'ridge'")
    assert dict(zip(years["scope"], years["n_weeks"], strict=True)) == {
        "all": 6,
        "2025": 3,
        "2026": 3,
    }


def test_crps_equals_the_mean_pinball_form():
    from quant_lib.forecast import crps_from_quantiles

    f = frame(1, start="2026-12-11")
    t = build_tables(f, NONE, NONE)
    row = t["track_record_gas_weeks"].query("model == 'ridge'").iloc[0]
    q = np.array(f.loc[f["model"] == "ridge", "prediction"].iloc[0]["values"])
    assert row["crps"] == pytest.approx(float(crps_from_quantiles(np.array([actual(0)]), q, TAUS)))
    assert 0 < row["crps"] < abs(row["point"] - row["actual"]) + 25


@pytest.mark.parametrize(("n", "tested"), [(MIN_PAIRED_WEEKS - 1, False), (MIN_PAIRED_WEEKS, True)])
def test_comparison_is_tested_only_from_the_minimum_number_of_weeks(n, tested):
    t = build_tables(frame(n, start="2026-12-11"), NONE, NONE)
    s = score_of(t, source="live", model="ridge")
    assert s["paired_n"] == n and s["crps_diff"] < 0
    assert pd.notna(s["dm_p"]) == tested
    base = score_of(t, source="live", model=BASELINE)
    assert pd.isna(base["paired_n"]) and pd.isna(base["dm_p"])


@pytest.mark.parametrize("status", ["no_observation", "issued_late"])
def test_unscored_outcomes_stay_listed_and_out_of_the_scores(status):
    t = build_tables(frame(2, start="2026-12-11", status=status), NONE, NONE)
    assert set(t["track_record_gas_weeks"]["status"]) == {status}
    assert t["track_record_gas_scores"].empty


def test_no_rows_at_all_gives_both_tables_empty():
    t = build_tables(NONE, NONE, NONE)
    assert set(t) == set(TABLE_SCHEMAS) and all(v.empty for v in t.values())


# ------------------------------------------------------------------ endpoint


def serve(tmp_path, monkeypatch, tables=None, error: str = ""):
    """Client on a fresh database written the way refresh.py writes it."""
    path = str(tmp_path / "energy_hub.duckdb")
    with duckdb.connect(path) as conn:
        conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        conn.execute("INSERT INTO meta VALUES ('track_record_gas_build_error', ?)", [error])
        if tables is not None:
            from refresh import _write_track_record

            from tests import track_record_fixture  # noqa: F401  (puts scripts/ on the path)

            _write_track_record(conn, tables, TABLE_SCHEMAS)
    monkeypatch.setitem(os.environ, "ENERGY_DB", path)
    from app.main import app

    return TestClient(app)


def test_endpoint_latest_week_history_and_scores(tmp_path, monkeypatch):
    tables = build_tables(
        frame(1, start="2026-12-11"),
        frame(1, start="2026-12-18", status=None),
        frame(5, start="2026-11-13", run_id="run-1"),  # its last week is also the first live one
    )
    with serve(tmp_path, monkeypatch, tables) as c:
        r = c.get("/api/track-record/gas-storage").json()
    assert (r["n_issued"], r["n_scored"], r["backtest_run_id"]) == (2, 1, "run-1")
    assert {w["week_ending"] for w in r["latest"]} == {"2026-12-18"}
    assert {w["model"] for w in r["latest"]} == set(OFFSETS)
    assert all(w["actual"] is None and w["status"] == "pending" for w in r["latest"])
    assert [(w["week_ending"], w["source"]) for w in r["history"]] == [
        ("2026-11-13", "backtest"),
        ("2026-11-20", "backtest"),
        ("2026-11-27", "backtest"),
        ("2026-12-04", "backtest"),
        ("2026-12-11", "live"),
        ("2026-12-18", "live"),
    ]
    order = [s["model"] for s in r["scores"] if s["source"] == "live"]
    assert order == [m for m in MODELS if m in OFFSETS]


def test_endpoint_before_the_first_live_forecast_still_serves_the_backtest(tmp_path, monkeypatch):
    tables = build_tables(NONE, NONE, frame(5, start="2026-11-06", run_id="run-1"))
    with serve(tmp_path, monkeypatch, tables) as c:
        r = c.get("/api/track-record/gas-storage").json()
    assert (r["n_issued"], r["latest"], r["first_issue"]) == (0, [], None)
    assert len(r["history"]) == 5 and r["scores"]


def test_endpoint_without_tables_is_empty_and_reports_the_build_error(tmp_path, monkeypatch):
    with serve(tmp_path, monkeypatch, error="boom") as c:
        res = c.get("/api/track-record/gas-storage")
    assert res.status_code == 200
    assert res.json()["build_error"] == "boom" and res.json()["scores"] == []
