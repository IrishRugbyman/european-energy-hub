"""Wave 3: frozen model tables. Refresh second pass, failure marker, endpoints that replay."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import duckdb
import pandas as pd
import pytest
from analytics.frozen import ALL_FROZEN_TABLES, build_all, freeze_snapshot, make_query_fn
from analytics.imbalance import build_rebap_signal
from da_fair_value.build import FROZEN_COLUMNS
from fastapi.testclient import TestClient
from imbalance.models import tc_ols

REFRESH = Path(__file__).resolve().parents[1] / "scripts" / "refresh.py"


def _market_db(path: Path) -> None:
    con = duckdb.connect(str(path))
    con.execute("CREATE TABLE power_daily (zone VARCHAR, price_date DATE, base_eur DOUBLE)")
    con.execute("INSERT INTO power_daily VALUES ('DE-LU', DATE '2026-01-01', 80.0)")
    con.close()


def _frozen_counts(path: Path) -> dict[str, int]:
    con = duckdb.connect(str(path), read_only=True)
    try:
        return {
            t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ALL_FROZEN_TABLES
        }
    finally:
        con.close()


def _meta(path: Path) -> dict[str, str]:
    con = duckdb.connect(str(path), read_only=True)
    try:
        return dict(con.execute("SELECT key, value FROM meta").fetchall())
    finally:
        con.close()


def _good_frames() -> dict[str, pd.DataFrame]:
    row = {
        "key": "DE-LU",
        "payload": '{"k": 1}',
        "as_of": "2026-01-01",
        "built_at": "2026-01-02T00:00:00Z",
        "model_version": "t",
        "data_end": "2026-01-01",
    }
    return {"frozen_fundamental_model": pd.DataFrame([row], columns=FROZEN_COLUMNS)}


def test_freeze_snapshot_success_writes_rows_and_ok_marker(tmp_path):
    db_path = tmp_path / "new.duckdb"
    _market_db(db_path)
    assert freeze_snapshot(db_path, builder=lambda q: _good_frames()) is None
    counts = _frozen_counts(db_path)
    assert counts["frozen_fundamental_model"] == 1
    assert sum(v for k, v in counts.items() if k != "frozen_fundamental_model") == 0
    meta = _meta(db_path)
    assert meta["frozen_build_status"] == "ok" and meta["frozen_build_error"] == ""


def test_freeze_snapshot_model_failure_keeps_market_tables_and_marks_empty(tmp_path):
    db_path = tmp_path / "new.duckdb"
    _market_db(db_path)

    def boom(_query):
        raise RuntimeError("lightgbm exploded")

    error = freeze_snapshot(db_path, builder=boom)
    assert error is not None and "lightgbm exploded" in error
    assert set(_frozen_counts(db_path).values()) == {0}  # every frozen table exists, empty
    meta = _meta(db_path)
    assert meta["frozen_build_status"] == "failed"
    assert "lightgbm exploded" in meta["frozen_build_error"]
    con = duckdb.connect(str(db_path), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM power_daily").fetchone()[0] == 1  # rebuild kept
    con.close()


def test_freeze_snapshot_bad_frame_rolls_back_the_partial_write(tmp_path):
    db_path = tmp_path / "new.duckdb"
    _market_db(db_path)
    frames = _good_frames()
    frames["frozen_gbm_model"] = pd.DataFrame({"nope": [1]})  # missing contract columns
    error = freeze_snapshot(db_path, builder=lambda q: frames)
    assert error is not None
    # the good table written before the bad one must not survive the rollback
    assert set(_frozen_counts(db_path).values()) == {0}
    assert _meta(db_path)["frozen_build_status"] == "failed"


def test_make_query_fn_missing_table_is_empty_but_other_errors_raise(tmp_path):
    con = duckdb.connect(str(tmp_path / "x.duckdb"))
    q = make_query_fn(con)
    assert q("SELECT * FROM no_such_table").empty
    with pytest.raises(duckdb.Error):
        q("SELEKT 1")


def test_refresh_runs_the_frozen_pass_before_the_atomic_swap():
    src = REFRESH.read_text()
    assert src.index("freeze_snapshot(ENERGY_DB_TMP)") < src.index("os.replace(ENERGY_DB_TMP")
    assert "ENERGY_DB_TMP.unlink(missing_ok=True)\n        raise" in src


# --- endpoints reading the frozen tables -------------------------------------------------


@pytest.fixture()
def degraded_client(seeded_db, tmp_path):
    """Client factory over a copy of the seeded DB that `mutate(con)` has altered."""
    made = []

    def make(mutate) -> TestClient:
        path = tmp_path / f"degraded{len(made)}.duckdb"
        shutil.copy(seeded_db, path)
        con = duckdb.connect(str(path))
        mutate(con)
        con.close()
        os.environ["ENERGY_DB"] = str(path)
        from app.main import app

        c = TestClient(app)
        made.append(c)
        return c

    yield make
    os.environ.pop("ENERGY_DB", None)


def test_endpoint_replays_frozen_row_with_provenance(client, seeded_db):
    r = client.get("/api/spreads/fundamental-model?zone=DE-LU")
    assert r.status_code == 200
    body = r.json()
    con = duckdb.connect(seeded_db, read_only=True)
    built_at, as_of = con.execute(
        "SELECT built_at, as_of FROM frozen_fundamental_model WHERE key = 'DE-LU'"
    ).fetchone()
    con.close()
    assert body["built_at"] == built_at and body["as_of"] == as_of
    assert body["as_of"] == body["series"][-1]["price_date"]


def test_endpoint_serves_the_same_bytes_on_every_call(client):
    a = client.get("/api/spreads/portfolio-backtest").json()
    b = client.get("/api/spreads/portfolio-backtest").json()
    assert a == b and a["built_at"]


def test_endpoint_missing_frozen_table_is_503_not_500(degraded_client):
    c = degraded_client(lambda con: con.execute("DROP TABLE frozen_gbm_model"))
    r = c.get("/api/spreads/gbm-model?zone=DE-LU")
    assert r.status_code == 503 and "not built yet" in r.json()["detail"]


def test_endpoint_unbuilt_key_is_503_while_other_keys_still_serve(degraded_client):
    c = degraded_client(lambda con: con.execute("DELETE FROM frozen_gbm_model WHERE key = 'FR'"))
    assert c.get("/api/spreads/gbm-model?zone=FR").status_code == 503
    assert c.get("/api/spreads/gbm-model?zone=DE-LU").status_code == 200


def test_endpoint_reports_the_build_error_after_a_failed_freeze(degraded_client):
    def fail(con):
        con.execute("DELETE FROM frozen_signal_snapshot")
        con.execute("INSERT OR REPLACE INTO meta VALUES ('frozen_build_status', 'failed')")
        con.execute("INSERT OR REPLACE INTO meta VALUES ('frozen_build_error', 'ValueError: boom')")

    r = degraded_client(fail).get("/api/spreads/signal-snapshot")
    assert r.status_code == 503 and "ValueError: boom" in r.json()["detail"]


def test_market_pulse_survives_an_empty_signal_strip(degraded_client):
    c = degraded_client(lambda con: con.execute("DELETE FROM frozen_market_pulse_signal"))
    r = c.get("/api/market-pulse")
    assert r.status_code == 200
    assert r.json()["signal"] == [] and r.json()["signal_built_at"] is None


def test_unknown_zone_for_factor_tests_is_503_and_zone_case_is_ignored(client):
    assert client.get("/api/spreads/storage-factor-test?zone=XX").status_code == 503
    assert client.get("/api/spreads/storage-factor-test?zone=de-lu").status_code == 200


def test_every_frozen_table_is_built_by_the_fixture(seeded_db):
    counts = _frozen_counts(Path(seeded_db))
    assert set(counts) == set(ALL_FROZEN_TABLES)
    assert (
        counts["frozen_rebap_signal"] == 1 and counts["frozen_fundamental_model"] == 2
    )  # fixture seeds DE-LU and FR


def test_rebap_payload_matches_tc_ols_predictions(seeded_db):
    con = duckdb.connect(seeded_db, read_only=True)
    q = make_query_fn(con)
    payload = build_rebap_signal(q)
    reb = q("SELECT price_date::VARCHAR AS price_date, mean_eur, nrv_mean_mw FROM imbalance_daily")
    gen = q(
        "SELECT gen_date::VARCHAR AS gen_date, wind_pct FROM generation_forecast_daily "
        "WHERE zone='DE-LU'"
    )
    con.close()
    pred = tc_ols.rebap_signal_predictions(reb, gen, oos_tail=tc_ols.LIVE_OOS_TAIL)
    assert payload["n_oos"] == len(pred)
    # today's signal is the fit predicting the last row, which is tc_ols's last prediction
    assert payload["signal_today"]["pred_excess"] == pytest.approx(
        pred["pred_excess"].iloc[-1], abs=0.006
    )


def test_build_rebap_signal_empty_tables_gives_empty_payload():
    assert build_rebap_signal(lambda sql, params=None: pd.DataFrame()) == {}


def test_build_all_stamps_one_built_at_everywhere(seeded_db):
    con = duckdb.connect(seeded_db, read_only=True)
    frames = build_all(make_query_fn(con))
    con.close()
    stamps = {v for df in frames.values() for v in df["built_at"]}
    assert len(stamps) == 1
