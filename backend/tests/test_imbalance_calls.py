"""The imbalance direction call: day cutting, what a call may know, issuing, settling, scores.

Expected values are worked by hand, or come from ``imbalance.models.tc_ols`` (the registry's own
implementation of the model), never from the code under test.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from analytics import hub_calls as hc
from analytics import imbalance_calls as ic
from imbalance.models import tc_ols

EVENING = datetime(2026, 12, 19, 20, 35, tzinfo=UTC)  # 21:35 Berlin: the call is for the 20th


def daily_frame(end="2026-12-20", n=260, seed=1) -> pd.DataFrame:
    """Every input known on every day; random, with a weekly shape and a wind effect."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(end=end, periods=n, freq="D")
    wind = rng.uniform(5, 60, n)
    rebap = 120 - 0.8 * wind + 10 * (idx.dayofweek < 5) + rng.normal(0, 20, n)
    return pd.DataFrame({"rebap": rebap, "nrv": rng.normal(0, 200, n), "wind_pct": wind}, index=idx)


def as_published(daily: pd.DataFrame, day: str) -> pd.DataFrame:
    """The frame as stored the evening before ``day``: no reBAP after D-21, no NRV after D-2."""
    d, t = daily.copy(), pd.Timestamp(day)
    d.loc[d.index > t - pd.Timedelta(days=21), "rebap"] = np.nan
    d.loc[d.index > t - pd.Timedelta(days=2), "nrv"] = np.nan
    return d


# ---------------------------------------------------------------- inputs


@pytest.mark.parametrize(
    ("day", "start", "quarters"),
    [
        ("2026-03-29", "2026-03-28 23:00", 92),  # spring forward: 23 hours
        ("2026-10-25", "2026-10-24 22:00", 100),  # fall back: 25 hours
        ("2026-12-01", "2026-11-30 23:00", 96),
    ],
)
def test_daily_means_needs_every_quarter_hour_of_the_berlin_day(day, start, quarters):
    idx = pd.date_range(start, periods=quarters, freq="15min")
    q = pd.DataFrame({"x": np.arange(quarters, dtype=float)}, index=idx)

    full = ic.daily_means(q)
    assert list(full.index) == [pd.Timestamp(day)]
    assert full["x"].iloc[0] == pytest.approx((quarters - 1) / 2)  # mean of 0..n-1
    assert np.isnan(ic.daily_means(q.iloc[:-1])["x"].iloc[0])


def test_daily_means_keeps_a_row_for_a_day_with_no_data():
    idx = pd.date_range("2026-11-30 23:00", periods=96, freq="15min")
    q = pd.DataFrame({"x": 1.0}, index=idx.append(idx + pd.Timedelta(days=2)))
    got = ic.daily_means(q)["x"]
    assert list(got.index) == list(pd.date_range("2026-12-01", "2026-12-03"))
    assert got.isna().tolist() == [False, True, False]


# ---------------------------------------------------------------- the model


def test_predictions_at_lag_one_equal_the_registry_model():
    d = daily_frame()
    ref = tc_ols.rebap_signal_predictions(
        pd.DataFrame({"price_date": d.index, "mean_eur": d["rebap"], "nrv_mean_mw": d["nrv"]}),
        pd.DataFrame({"gen_date": d.index, "wind_pct": d["wind_pct"]}),
    ).set_index("date")
    got = ic.predictions(d, rebap_lag=1, nrv_lag=1)
    assert len(got) > 100
    expected = ref.loc[got.index]
    np.testing.assert_allclose(got["pred_excess"], expected["pred_excess"], atol=1e-8)
    np.testing.assert_allclose(got["excess"], expected["actual_excess"], atol=1e-8)


def test_predictions_for_a_day_use_nothing_unpublished_the_evening_before():
    d = daily_frame()
    day = "2026-12-20"
    call = ["pred_excess", "p_above", "p_weekday", "n_train"]
    full = ic.predictions(d).loc[day, call]
    masked = ic.predictions(as_published(d, day)).loc[day, call]
    pd.testing.assert_series_equal(full, masked)


@pytest.mark.parametrize(("column", "age"), [("rebap", 21), ("nrv", 2), ("wind_pct", 0)])
def test_predictions_do_use_the_newest_published_day_of_each_input(column, age):
    d = daily_frame()
    day = pd.Timestamp("2026-12-20")
    moved = d.copy()
    moved.loc[day - pd.Timedelta(days=age), column] += 50
    assert (
        ic.predictions(d).loc[day, "pred_excess"] != ic.predictions(moved).loc[day, "pred_excess"]
    )


def test_weekday_reference_is_the_share_of_that_weekday_above_trend():
    # reBAP is 100 except 170 on Sundays. A Sunday follows five days at 100: above trend, always.
    d = daily_frame()
    d["rebap"] = np.where(d.index.dayofweek == 6, 170.0, 100.0)
    p = ic.predictions(d)["p_weekday"]
    assert p[p.index.dayofweek == 6].eq(1.0).all()
    # Monday to Friday: the Sunday is among the five days before, so the day sits below trend.
    assert p[p.index.dayofweek < 5].eq(0.0).all()


# ---------------------------------------------------------------- issuing


@pytest.mark.parametrize(
    ("issued", "expected"),
    [
        (EVENING, date(2026, 12, 20)),
        (
            datetime(2026, 12, 19, 23, 30, tzinfo=UTC),
            date(2026, 12, 21),
        ),  # 00:30 Berlin on the 20th
        (datetime(2026, 7, 1, 21, 59, tzinfo=UTC), date(2026, 7, 2)),  # 23:59 summer time
        (datetime(2026, 7, 1, 22, 0, tzinfo=UTC), date(2026, 7, 3)),
        (datetime(2026, 10, 24, 20, 15, tzinfo=UTC), date(2026, 10, 25)),  # the 25-hour day
    ],
)
def test_target_day_is_the_next_berlin_day(issued, expected):
    assert ic.target_day(issued) == expected


def test_observable_after_is_ten_days_past_the_end_of_the_berlin_day():
    assert ic.observable_after(date(2026, 12, 20)) == datetime(2026, 12, 30, 23, tzinfo=UTC)
    # Day in summer time, ten days later in winter time: midnight is 23:00 UTC by then.
    assert ic.observable_after(date(2026, 10, 20)) == datetime(2026, 10, 30, 23, tzinfo=UTC)


def test_build_call_rows_one_row_for_tomorrow_that_the_ledger_accepts():
    from loaders.ledger import _validate

    (row,) = ic.build_call_rows(as_published(daily_frame(), "2026-12-20"), EVENING)
    _validate(row)
    p = row["prediction"]
    assert (row["series_id"], row["horizon"], row["subject"]) == ("2026-12-20", "D+1", "DE")
    assert p["input_days"] == {"wind_pct": "2026-12-20", "nrv": "2026-12-18", "rebap": "2026-11-29"}
    assert p["fit_end"] == "2026-11-29"
    assert p["direction"] == ("above" if p["pred_excess"] > 0 else "below")


@pytest.mark.parametrize(
    ("column", "day"),
    [("wind_pct", "2026-12-20"), ("nrv", "2026-12-18"), ("rebap", "2026-11-29")],
)
def test_build_call_rows_a_missing_input_means_no_call(column, day):
    d = as_published(daily_frame(), "2026-12-20")
    d.loc[day, column] = np.nan
    assert ic.build_call_rows(d, EVENING) == []


def test_build_call_rows_no_row_yet_for_tomorrow_means_no_call():
    assert ic.build_call_rows(daily_frame(end="2026-12-19"), EVENING) == []


# ---------------------------------------------------------------- settling and scores


def led(i, day="2026-11-10", p=0.7, p_weekday=0.4, outcome=None) -> dict:
    return {
        "ledger_id": i,
        "issued_at": pd.Timestamp("2026-11-09T20:30Z"),
        "target_observable_after": ic.observable_after(date.fromisoformat(day)),
        "prediction": {
            "target_date": day,
            "direction": "above" if p >= 0.5 else "below",
            "p_above": p,
            "pred_excess": 5.0,
            "weekday_direction": "above" if p_weekday >= 0.5 else "below",
            "p_weekday": p_weekday,
        },
        "outcome": outcome,
    }


def observed(excess) -> dict:
    return {"status": "observed", "excess": excess, "rebap_mean": 100.0}


def rebap_days(values) -> pd.DataFrame:
    idx = pd.date_range(end="2026-11-10", periods=len(values), freq="D")
    return pd.DataFrame({"rebap": np.array(values, dtype=float)}, index=idx)


def test_settle_updates_excess_over_the_five_days_before():
    pend = pd.DataFrame([led(7)]).drop(columns="outcome")
    now = datetime(2026, 11, 25, tzinfo=UTC)
    (u,) = ic.settle_updates(pend, rebap_days([10, 20, 30, 40, 50, 100]), now)
    assert u == {
        "ledger_id": 7,
        "outcome": {"status": "observed", "excess": 70.0, "rebap_mean": 100.0},  # 100 - mean 30
    }


def test_settle_updates_waits_for_every_day_then_expires():
    pend = pd.DataFrame([led(7)]).drop(columns="outcome")
    hole = rebap_days([10, 20, np.nan, 40, 50, 100])
    assert ic.settle_updates(pend, hole, datetime(2026, 11, 25, tzinfo=UTC)) == []
    assert ic.settle_updates(pend, hole, datetime(2027, 1, 8, tzinfo=UTC)) == []  # day 59
    (u,) = ic.settle_updates(pend, hole, datetime(2027, 1, 9, tzinfo=UTC))  # day 60
    assert u["outcome"] == {"status": "no_observation"}


def test_settle_updates_not_before_the_outcome_is_observable():
    pend = pd.DataFrame([led(7)]).drop(columns="outcome")
    full = rebap_days([10, 20, 30, 40, 50, 100])
    assert ic.settle_updates(pend, full, datetime(2026, 11, 20, 22, 59, tzinfo=UTC)) == []


def test_derive_and_summary_by_hand():
    ledger = pd.DataFrame(
        [
            led(1, "2026-11-10", 0.7, 0.4, observed(12.0)),  # model right, weekday wrong
            led(2, "2026-11-11", 0.2, 0.4, observed(-3.0)),  # both right
            led(3, "2026-11-12", 0.6, 0.9, observed(0.0)),  # on trend: both miss, label 0
            led(4, "2026-11-13", 0.6, 0.9),  # pending
            led(5, "2026-09-01", 0.6, 0.9, {"status": "no_observation"}),
        ]
    )
    d = ic.derive(ledger).set_index("ledger_id")
    assert d.loc[[1, 2, 3], "hit"].tolist() == [True, True, False]
    assert d.loc[[1, 2, 3], "weekday_hit"].tolist() == [False, True, False]
    assert d.loc[[4, 5], "hit"].isna().all() and d.loc[[4, 5], "brier"].isna().all()

    s = ic.summary_table(ic.derive(ledger)).iloc[0]
    assert (s["n_calls"], s["n_scored"], s["n_pending"], s["n_expired"]) == (5, 3, 1, 1)
    assert s["hit_rate"] == pytest.approx(2 / 3) and s["weekday_hit"] == pytest.approx(1 / 3)
    assert s["brier"] == pytest.approx((0.09 + 0.04 + 0.36) / 3)
    assert s["brier_weekday"] == pytest.approx((0.36 + 0.16 + 0.81) / 3)


def test_derive_accepts_pending_frames_without_an_outcome_column():
    d = ic.derive(pd.DataFrame([led(4)]).drop(columns="outcome"))
    assert d["status"].tolist() == ["pending"]


def test_score_replay_all_and_per_year_ignores_unknown_days():
    idx = pd.to_datetime(["2025-12-30", "2025-12-31", "2026-01-01", "2026-01-02"])
    pred = pd.DataFrame(
        {
            "p_above": [0.8, 0.8, 0.3, 0.3],
            "p_weekday": [0.4, 0.6, 0.6, 0.6],
            "excess": [5.0, -5.0, -5.0, np.nan],
        },
        index=idx,
    )
    got = {r["period"]: r for r in ic.score_replay(pred)}
    assert {k: r["n_calls"] for k, r in got.items()} == {"all": 3, "2025": 2, "2026": 1}
    assert got["all"]["hit_rate"] == pytest.approx(2 / 3) and got["all"]["weekday_hit"] == 0
    assert got["2025"]["brier"] == pytest.approx((0.04 + 0.64) / 2)


# ---------------------------------------------------------------- refresh pass and endpoint


def read(path, sql):
    import duckdb

    with duckdb.connect(str(path), read_only=True) as conn:
        return conn.execute(sql).fetchall()


def backtest_frame() -> pd.DataFrame:
    row = {
        "period": "all", "n_calls": 1602, "hit_rate": 0.596, "weekday_hit": 0.627, "diff_lo": -0.068,
        "diff_hi": 0.006, "brier": 0.237, "brier_weekday": 0.232, "first_day": date(2022, 7, 7),
        "last_day": date(2026, 11, 30), "run_id": "r1",
    }  # fmt: skip
    return pd.DataFrame([row])


def test_finish_snapshot_writes_the_tables(tmp_path):
    path = tmp_path / "hub.duckdb"
    ledger = pd.DataFrame([led(1, outcome=observed(12.0)), led(2, "2026-11-11")])
    err = ic.finish_snapshot(
        path, EVENING, run=lambda _now: ic.build_tables(ledger, backtest_frame())
    )
    assert err == ""
    assert read(path, "SELECT count(*), count(hit) FROM imbalance_calls_ledger") == [(2, 1)]
    assert read(path, "SELECT n_scored, n_pending FROM imbalance_calls_summary") == [(1, 1)]
    meta = dict(read(path, "SELECT key, value FROM meta"))
    assert meta["imbalance_calls_build_error"] == ""


def test_finish_snapshot_a_failure_leaves_empty_tables_and_the_error(tmp_path):
    path = tmp_path / "hub.duckdb"

    def boom(_now):
        raise ConnectionError("pg down")

    assert "pg down" in ic.finish_snapshot(path, EVENING, run=boom)
    for table in ic.TABLE_SCHEMAS:
        assert read(path, f"SELECT count(*) FROM {table}") == [(0,)]
    meta = dict(read(path, "SELECT key, value FROM meta"))
    assert "pg down" in meta["imbalance_calls_build_error"]


def serve(tmp_path, monkeypatch, run=None):
    import os

    import duckdb
    from fastapi.testclient import TestClient

    path = tmp_path / "energy_hub.duckdb"
    if run is None:
        with duckdb.connect(str(path)) as conn:
            conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
            hc.write_tables(conn, {}, hc.TABLE_SCHEMAS)
    else:
        ic.finish_snapshot(path, EVENING, run=run)
    monkeypatch.setitem(os.environ, "ENERGY_DB", str(path))
    from app.main import app

    return TestClient(app)


def test_endpoint_summary_backtest_and_recent(tmp_path, monkeypatch):
    ledger = pd.DataFrame([led(1, outcome=observed(12.0)), led(2, "2026-11-11")])
    client = serve(tmp_path, monkeypatch, lambda _n: ic.build_tables(ledger, backtest_frame()))
    body = client.get("/api/track-record/imbalance-calls").json()
    assert body["summary"]["n_scored"] == 1 and body["summary"]["hit_rate"] == 1.0
    assert body["backtest"][0]["weekday_hit"] == 0.627 and body["backtest_run_id"] == "r1"
    newest, oldest = body["recent"]
    assert (newest["target_date"], newest["status"], newest["hit"]) == (
        "2026-11-11",
        "pending",
        None,
    )
    assert (oldest["excess"], oldest["hit"], oldest["weekday_hit"]) == (12.0, True, False)


def test_endpoint_is_empty_but_valid_before_the_first_call_and_without_the_tables(
    tmp_path, monkeypatch
):
    client = serve(tmp_path, monkeypatch)
    r = client.get("/api/track-record/imbalance-calls")
    assert r.status_code == 200
    body = r.json()
    assert body["summary"] is None and body["recent"] == [] and body["backtest"] == []


def test_endpoint_reports_a_failed_build(tmp_path, monkeypatch):
    def boom(_now):
        raise ConnectionError("pg down")

    body = serve(tmp_path, monkeypatch, boom).get("/api/track-record/imbalance-calls").json()
    assert "pg down" in body["build_error"]
