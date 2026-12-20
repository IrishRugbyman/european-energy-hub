"""The nuclear heat alert as a call: level, outcome from EDF's notices, issuing, settling, scores.

Expected values are worked by hand from the panel's documented thresholds (24 / 27 / 29 C of river,
July offset -6.8 C), never from the code under test.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import pytest
from analytics import heat_calls as hc
from analytics import hub_calls

NOON = datetime(2027, 7, 14, 13, 50, tzinfo=UTC)  # 15:50 in Paris: the call is for the 15th
D, REF = date(2027, 7, 15), date(2027, 7, 13)


def notice(**kw) -> dict:
    """A 900 MW unit held at 200 MW for the environment, 13 July 10:00 to 20:00 Paris."""
    return {
        "unit_name": "BUGEY 3",
        "doc_status": None,
        "reason": "A95 Causes externes liées à l'environnement ------------ Environmental issues.",
        "nominal_mw": 900.0,
        "available": [["2027-07-13T08:00:00+00:00", "2027-07-13T18:00:00+00:00", 200.0]],
    } | kw


def segments(a: str, b: str, mw: float = 200.0) -> list:
    return [[a, b, mw]]


# ---------------------------------------------------------------- the level


@pytest.mark.parametrize(
    ("temp", "day", "river", "level"),
    [
        (30.7, D, 23.9, "normal"),
        (30.8, D, 24.0, "watch"),  # 30.8 - 6.8
        (33.8, D, 27.0, "warning"),
        (35.8, D, 29.0, "critical"),
        (26.9, date(2027, 9, 10), 24.0, "watch"),  # September offset is -2.9
        (40.0, date(2027, 10, 1), 37.9, "normal"),  # out of season whatever the heat
    ],
)
def test_river_and_level_at_the_thresholds(temp, day, river, level):
    assert hc.river_and_level(temp, day) == (pytest.approx(river), level)


# ---------------------------------------------------------------- the outcome


@pytest.mark.parametrize(
    ("unit", "plant"),
    [
        ("BUGEY 3", "BUGEY"),
        ("ST ALBAN 2", "SAINT_ALBAN"),
        ("Golfech 1 ", "GOLFECH"),
        ("BLAYAIS 1", "BLAYAIS"),
        ("CRUAS 2", None),  # never cut, off the panel since version 2
        (None, None),
    ],
)
def test_plant_of(unit, plant):
    assert hc.plant_of(unit) == plant


def test_plant_of_reaches_every_plant_of_the_panel():
    units = ["TRICASTIN 1", "BLAYAIS 2", "ST ALBAN 1", "BUGEY 2", "GOLFECH 1", "NOGENT 2",
             "CHOOZ 1", "CATTENOM 3", "GRAVELINES 6"]  # fmt: skip
    assert {hc.plant_of(u) for u in units} == set(hc.PLANTS)


@pytest.mark.parametrize(
    "reason",
    [
        "A95 Environmental issues",
        "A95 The planning ... for environnemental issues could be reassessed",
        "A95 Causes externes liées à l'environnement",
    ],
)
def test_cut_days_reads_every_wording_of_the_reason(reason):
    assert hc.cut_days([notice(reason=reason)]) == {("BUGEY", REF)}


@pytest.mark.parametrize(
    "change",
    [
        {"reason": "B19"},
        {"reason": None},
        {"doc_status": "A09"},  # cancelled
        {"unit_name": "CRUAS 1"},
        {"available": segments("2027-07-13T08:00:00+00:00", "2027-07-13T18:00:00+00:00", 900.0)},
    ],
)
def test_cut_days_ignores_what_is_not_a_heat_cut(change):
    assert hc.cut_days([notice(**change)]) == set()


def test_cut_days_spans_local_days_and_midnight_is_not_the_next_day():
    # 23:00 on the 12th to 00:00 on the 15th, Paris time: the 12th, 13th and 14th.
    n = notice(available=segments("2027-07-12T21:00:00+00:00", "2027-07-14T22:00:00+00:00"))
    assert {d for _, d in hc.cut_days([n])} == {date(2027, 7, d) for d in (12, 13, 14)}


def test_cut_days_only_the_reduced_part_of_a_notice_counts():
    n = notice(
        available=[
            ["2027-07-11T22:00:00+00:00", "2027-07-12T22:00:00+00:00", 900.0],  # 12th: full power
            ["2027-07-12T22:00:00+00:00", "2027-07-13T22:00:00+00:00", 0.0],
        ]
    )
    assert hc.cut_days([n]) == {("BUGEY", REF)}


def test_polled_days_needs_a_poll_after_noon_local():
    polls = ["2027-07-13T09:59:00+00:00", "2027-07-14T10:00:00+00:00", "2027-07-15T22:30:00+00:00"]
    # 11:59 does not count, 12:00 does, and 22:30 UTC is already 00:30 on the 16th.
    assert hc.polled_days(polls) == {date(2027, 7, 14)}


# ---------------------------------------------------------------- issuing


def trend(day="2027-07-15", temp=31.0) -> pd.DataFrame:
    return pd.DataFrame([{"plant_code": p, "obs_date": day, "temp_max_c": temp} for p in hc.PLANTS])


@pytest.mark.parametrize(
    ("issued", "expected"),
    [
        (NOON, D),
        (datetime(2027, 7, 14, 22, 0, tzinfo=UTC), date(2027, 7, 16)),  # 00:00 on the 15th
        (datetime(2027, 3, 27, 22, 59, tzinfo=UTC), date(2027, 3, 28)),  # the 23-hour day
    ],
)
def test_target_day_is_the_next_paris_day(issued, expected):
    assert hc.target_day(issued) == expected


def test_build_call_rows_one_row_per_plant_that_the_ledger_accepts():
    from loaders.ledger import _validate

    rows = hc.build_call_rows(trend(), {("BUGEY", REF)}, {REF}, NOON)
    assert [r["subject"] for r in rows] == hc.PLANTS
    for r in rows:
        _validate(r)
    r = {x["subject"]: x for x in rows}["BUGEY"]
    assert (r["series_id"], r["horizon"]) == ("2027-07-15", "D+1")
    assert r["target_observable_after"] == datetime(2027, 7, 15, 22, tzinfo=UTC)
    assert r["prediction"] == {
        "target_date": "2027-07-15", "level": "watch", "alert": True, "temp_max_c": 31.0,
        "river_c": 24.2, "reference": True, "reference_day": "2027-07-13",
    }  # fmt: skip
    others = [x["prediction"]["reference"] for x in rows if x["subject"] != "BUGEY"]
    assert others == [False] * 8


def test_build_call_rows_a_normal_level_is_logged_as_no_alert():
    rows = hc.build_call_rows(trend(temp=25.0), set(), {REF}, NOON)
    assert len(rows) == 9 and not any(r["prediction"]["alert"] for r in rows)


def test_build_call_rows_a_plant_without_a_forecast_has_no_call():
    t = trend()
    t.loc[0, "temp_max_c"] = None
    assert len(hc.build_call_rows(t, set(), {REF}, NOON)) == 8


@pytest.mark.parametrize(
    ("frame", "observed", "issued"),
    [
        (trend(), set(), NOON),  # the recorder missed the reference day
        (trend("2027-07-16"), {REF}, NOON),  # no forecast for tomorrow
        (pd.DataFrame(), {REF}, NOON),  # Open-Meteo down
        (trend("2026-12-20"), {date(2026, 12, 18)}, datetime(2026, 12, 19, 13, 50, tzinfo=UTC)),
    ],
)
def test_build_call_rows_issues_nothing(frame, observed, issued):
    assert hc.build_call_rows(frame, set(), observed, issued) == []


@pytest.mark.parametrize(("issued_day", "n"), [(29, 0), (30, 9)])
def test_build_call_rows_the_season_starts_with_the_call_for_the_first_of_may(issued_day, n):
    issued = datetime(2027, 4, issued_day, 13, 50, tzinfo=UTC)
    day = hc.target_day(issued)
    rows = hc.build_call_rows(trend(day.isoformat()), set(), {hc.reference_day(day)}, issued)
    assert len(rows) == n


# ---------------------------------------------------------------- settling and scores


def led(i, day="2027-07-15", plant="BUGEY", alert=True, reference=False, outcome=None) -> dict:
    return {
        "ledger_id": i,
        "subject": plant,
        "issued_at": pd.Timestamp("2027-07-14T13:50Z"),
        "target_observable_after": datetime(2027, 7, 15, 22, tzinfo=UTC),
        "prediction": {
            "target_date": day, "level": "watch" if alert else "normal", "alert": alert,
            "temp_max_c": 31.0, "river_c": 24.2, "reference": reference,
            "reference_day": "2027-07-13",
        },
        "outcome": outcome,
    }  # fmt: skip


def observed(cut: bool) -> dict:
    return {"status": "observed", "cut": cut}


def test_settle_updates_cut_no_cut_and_a_missed_day():
    pend = pd.DataFrame([led(1), led(2, plant="CHOOZ"), led(3, day="2027-07-14")])
    got = hc.settle_updates(pend, {("BUGEY", D)}, {D}, datetime(2027, 7, 16, 13, 50, tzinfo=UTC))
    assert {u["ledger_id"]: u["outcome"] for u in got} == {
        1: observed(True), 2: observed(False), 3: {"status": "no_observation"},
    }  # fmt: skip


def test_settle_updates_waits_for_the_day_to_end():
    early = datetime(2027, 7, 15, 21, 59, tzinfo=UTC)
    assert hc.settle_updates(pd.DataFrame([led(1)]), {("BUGEY", D)}, {D}, early) == []


def flags(rows) -> pd.DataFrame:
    """Rows of (day of July, alert, reference, cut)."""
    f = pd.DataFrame(rows, columns=["target_date", "alert", "reference", "cut"])
    f["target_date"] = [date(2027, 7, d) for d in f["target_date"]]
    return f.assign(plant_code="BUGEY")


def test_score_by_hand():
    s = hc.score(
        flags(
            [
                (1, True, True, True),
                (2, True, False, True),
                (3, True, False, False),
                (4, True, True, False),
                (5, False, False, True),
                (6, False, False, False),
            ]
        )
    )
    assert (s["n_scored"], s["n_cut"], s["n_alert"], s["n_ref"]) == (6, 3, 4, 2)
    assert (s["n_hit"], s["n_ref_hit"]) == (2, 1)
    assert s["precision"] == 2 / 4 and s["recall"] == pytest.approx(2 / 3)
    assert s["csi"] == 2 / 5  # 2 hits, 2 false alarms, 1 miss
    assert s["ref_precision"] == 1 / 2 and s["ref_recall"] == pytest.approx(1 / 3)
    assert s["ref_csi"] == 1 / 4  # 1 hit, 1 false alarm, 2 misses


def test_score_is_undefined_without_alerts_or_cuts():
    s = hc.score(flags([(1, False, False, False)]))
    assert s["precision"] is None and s["recall"] is None and s["csi"] is None


def test_csi_difference_interval_sign_and_degenerate_case():
    n = 28
    better = flags([(d, d % 2 == 0, False, d % 2 == 0) for d in range(1, n + 1)])
    assert hc.csi_difference_interval(better) == (1.0, 1.0)  # always right against never right
    worse = better.rename(columns={"alert": "reference", "reference": "alert"})
    assert hc.csi_difference_interval(worse) == (-1.0, -1.0)
    quiet = flags([(d, False, False, False) for d in range(1, n + 1)])
    assert hc.csi_difference_interval(quiet) == (None, None)


def test_derive_and_summary_by_hand():
    ledger = pd.DataFrame(
        [
            led(1, outcome=observed(True)),
            led(2, plant="CHOOZ", outcome=observed(False)),
            led(3, plant="GOLFECH", alert=False, reference=True, outcome=observed(True)),
            led(4, day="2027-07-16"),
            led(5, day="2027-07-14", outcome={"status": "no_observation"}),
        ]
    )
    d = hc.derive(ledger)
    assert d["ledger_id"].tolist() == [5, 1, 2, 3, 4]  # by day, then plant
    s = hc.summary_table(d).iloc[0]
    assert (s["n_calls"], s["n_scored"], s["n_pending"], s["n_expired"]) == (5, 3, 1, 1)
    assert s["csi"] == pytest.approx(1 / 3) and s["ref_csi"] == 1 / 2


def test_derive_accepts_pending_frames_without_an_outcome_column():
    d = hc.derive(pd.DataFrame([led(4)]).drop(columns="outcome"))
    assert d["status"].tolist() == ["pending"] and d["cut"].isna().all()


def test_score_replay_scopes():
    a = flags([(d, True, False, True) for d in range(1, 6)])
    b = a.assign(target_date=[date(2026, 7, d) for d in range(1, 6)], plant_code="CHOOZ", cut=False)
    got = {(r["scope"], r["key"]): r for r in hc.score_replay(pd.concat([a, b]))}
    assert set(got) == {
        ("all", "all"), ("year", "2026"), ("year", "2027"), ("plant", "BUGEY"), ("plant", "CHOOZ"),
    }  # fmt: skip
    assert got["all", "all"]["precision"] == 1 / 2
    assert got["plant", "CHOOZ"]["csi"] == 0 and got["plant", "CHOOZ"]["diff_lo"] is None


# ---------------------------------------------------------------- refresh pass and endpoint


def read(path, sql):
    import duckdb

    with duckdb.connect(str(path), read_only=True) as conn:
        return conn.execute(sql).fetchall()


def tables() -> dict[str, pd.DataFrame]:
    ledger = pd.DataFrame(
        [
            led(1, outcome=observed(True)),
            led(2, plant="CHOOZ", alert=False, outcome=observed(False)),
            led(3, day="2027-07-16"),
        ]
    )
    replay = flags([(d, d % 2 == 0, False, d % 3 == 0) for d in range(1, 29)])
    return hc.build_tables(ledger, pd.DataFrame(hc.score_replay(replay)).assign(run_id="r1"))


def test_finish_snapshot_writes_the_tables(tmp_path):
    path = tmp_path / "hub.duckdb"
    assert hc.finish_snapshot(path, trend(), NOON, run=lambda _t, _n: tables()) == ""
    assert read(path, "SELECT count(*), count(cut) FROM heat_calls_ledger") == [(3, 2)]
    assert read(path, "SELECT n_scored, n_hit, precision FROM heat_calls_summary") == [(2, 1, 1.0)]
    assert dict(read(path, "SELECT key, value FROM meta"))["heat_calls_build_error"] == ""


def boom(_trend, _now):
    raise ConnectionError("pg down")


def test_finish_snapshot_a_failure_leaves_empty_tables_and_the_error(tmp_path):
    path = tmp_path / "hub.duckdb"
    assert "pg down" in hc.finish_snapshot(path, trend(), NOON, run=boom)
    for table in hc.TABLE_SCHEMAS:
        assert read(path, f"SELECT count(*) FROM {table}") == [(0,)]
    assert "pg down" in dict(read(path, "SELECT key, value FROM meta"))["heat_calls_build_error"]


def serve(tmp_path, monkeypatch, run=None):
    import os

    import duckdb
    from fastapi.testclient import TestClient

    path = tmp_path / "energy_hub.duckdb"
    if run is None:
        with duckdb.connect(str(path)) as conn:
            conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
            hub_calls.write_tables(conn, {}, hub_calls.TABLE_SCHEMAS)
    else:
        hc.finish_snapshot(path, trend(), NOON, run=run)
    monkeypatch.setitem(os.environ, "ENERGY_DB", str(path))
    from app.main import app

    return TestClient(app)


def test_endpoint_summary_backtest_and_recent(tmp_path, monkeypatch):
    client = serve(tmp_path, monkeypatch, lambda _t, _n: tables())
    body = client.get("/api/track-record/heat-calls").json()
    assert body["summary"]["n_scored"] == 2 and body["summary"]["recall"] == 1.0
    assert [(b["scope"], b["key"]) for b in body["backtest"]] == [
        ("all", "all"), ("year", "2027"), ("plant", "BUGEY"),
    ]  # fmt: skip
    assert body["backtest_run_id"] == "r1" and body["backtest"][2]["diff_lo"] is None
    # The quiet plant-day (no alert, no cut) is counted above but not listed.
    assert [(r["target_date"], r["plant_code"], r["cut"]) for r in body["recent"]] == [
        ("2027-07-16", "BUGEY", None), ("2027-07-15", "BUGEY", True),
    ]  # fmt: skip


def test_endpoint_out_of_season_shows_the_replay_and_no_summary(tmp_path, monkeypatch):
    def winter(_t, _n):
        return hc.build_tables(pd.DataFrame(), tables()["heat_calls_backtest"])

    body = serve(tmp_path, monkeypatch, winter).get("/api/track-record/heat-calls").json()
    assert body["summary"] is None and body["recent"] == [] and len(body["backtest"]) == 3


def test_endpoint_is_empty_but_valid_without_the_tables(tmp_path, monkeypatch):
    r = serve(tmp_path, monkeypatch).get("/api/track-record/heat-calls")
    assert r.status_code == 200
    assert r.json()["summary"] is None and r.json()["backtest"] == []


def test_endpoint_reports_a_failed_build(tmp_path, monkeypatch):
    body = serve(tmp_path, monkeypatch, boom).get("/api/track-record/heat-calls").json()
    assert "pg down" in body["build_error"]
