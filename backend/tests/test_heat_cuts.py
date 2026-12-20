"""EDF's announced cuts: which notices count, what is still open, and what a hole in the recording says."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest
from analytics import heat_cuts as hc

NOW = datetime(2027, 7, 14, 14, 0, tzinfo=UTC)


def notice(**kw) -> dict:
    """Golfech 2 stopped from the evening of the 13th to the 16th, as EDF words it."""
    return {
        "mrid": "a",
        "unit_name": "GOLFECH 2",
        "doc_status": None,
        "reason": "A95 Causes externes liées à l'environnement ------------ Environmental issues.",
        "nominal_mw": 1310.0,
        "available": [["2027-07-13T20:00:00+00:00", "2027-07-16T04:00:00+00:00", 0.0]],
    } | kw


@pytest.mark.parametrize(
    ("unit", "code"),
    [
        ("ST ALBAN 2", "SAINT_ALBAN"),
        ("ST LAURENT 1", "SAINT_LAURENT"),
        ("Cruas 4 ", "CRUAS"),  # every plant, not only the panel's
        ("", None),
        (None, None),
    ],
)
def test_plant_code(unit, code):
    assert hc.plant_code(unit) == code


def test_open_cuts_row():
    (r,) = hc.open_cuts([notice()], NOW).to_dict("records")
    assert (r["plant_code"], r["unit_name"], r["available_mw"]) == ("GOLFECH", "GOLFECH 2", 0.0)
    assert r["start_ts"] == pd.Timestamp("2027-07-13T20:00Z")
    assert r["end_ts"] == pd.Timestamp("2027-07-16T04:00Z")


@pytest.mark.parametrize(
    "change",
    [
        {"reason": "B19"},
        {"reason": None},
        {"doc_status": "A09"},  # cancelled
        {"unit_name": None},
        {"available": [["2027-07-13T20:00:00+00:00", "2027-07-16T04:00:00+00:00", 1310.0]]},
        {"available": [["2027-07-13T20:00:00+00:00", "2027-07-14T14:00:00+00:00", 0.0]]},  # over
    ],
)
def test_open_cuts_leaves_out(change):
    assert hc.open_cuts([notice(**change)], NOW).empty


def test_open_cuts_keeps_only_the_reduced_parts_and_sorts_by_start():
    stepped = notice(
        mrid="b",
        unit_name="BUGEY 3",
        nominal_mw=910.0,
        available=[
            ["2027-07-12T08:00:00+00:00", "2027-07-12T12:00:00+00:00", 180.0],  # over
            ["2027-07-15T08:00:00+00:00", "2027-07-15T12:00:00+00:00", 180.0],
            ["2027-07-15T12:00:00+00:00", "2027-07-15T16:00:00+00:00", 910.0],  # full power
            ["2027-07-15T16:00:00+00:00", "2027-07-15T20:00:00+00:00", 400.0],
        ],
    )
    got = hc.open_cuts([stepped, notice()], NOW)
    assert got[["unit_name", "available_mw"]].values.tolist() == [
        ["GOLFECH 2", 0.0], ["BUGEY 3", 180.0], ["BUGEY 3", 400.0],
    ]  # fmt: skip


# ---------------------------------------------------------------- the recorder


def fake_recorder(monkeypatch, polled_at, revisions=()):
    from loaders import _base

    def query(_conn, sql, _params):
        if "recorder_polls" in sql:
            return pd.DataFrame({"at": [polled_at]})
        cols = ["mrid", "revision", "doc_status", "unit_name", "reason", "nominal_mw", "available",
                "first_seen_at", "last_seen_at"]  # fmt: skip
        return pd.DataFrame(list(revisions), columns=cols)

    class Conn:
        def close(self):
            pass

    monkeypatch.setattr(_base, "get_read_conn", lambda: Conn())
    monkeypatch.setattr(_base, "_query", query)


def test_build_heat_cuts_takes_the_last_revision(monkeypatch):
    poll = NOW - timedelta(hours=1)
    seen = {"first_seen_at": poll, "last_seen_at": poll}
    revised = [["2027-07-13T20:00:00+00:00", "2027-07-20T04:00:00+00:00", 0.0]]
    fake_recorder(
        monkeypatch,
        poll,
        [
            notice(revision=1, **seen),
            notice(revision=2, available=revised, **seen),
            notice(mrid="c", revision=1, unit_name="BUGEY 2", **seen),
            notice(mrid="c", revision=2, unit_name="BUGEY 2", **seen) | {"doc_status": "A09"},
        ],
    )
    cuts, read_at = hc.build_heat_cuts(NOW)
    assert read_at == poll
    assert cuts["unit_name"].tolist() == ["GOLFECH 2"]
    assert cuts["end_ts"].iloc[0] == pd.Timestamp("2027-07-20T04:00Z")


def test_build_heat_cuts_no_notice_is_no_cut_when_the_poll_is_recent(monkeypatch):
    fake_recorder(monkeypatch, NOW - timedelta(hours=9))
    cuts, read_at = hc.build_heat_cuts(NOW)
    assert cuts.empty and read_at == NOW - timedelta(hours=9)


@pytest.mark.parametrize("polled_at", [NOW - timedelta(hours=13), None])
def test_build_heat_cuts_an_old_or_missing_poll_is_not_no_cut(monkeypatch, polled_at):
    fake_recorder(monkeypatch, polled_at)
    cuts, read_at = hc.build_heat_cuts(NOW)
    assert cuts.empty and read_at is None


def test_build_heat_cuts_survives_a_dead_database(monkeypatch):
    from loaders import _base

    def down():
        raise ConnectionError("pg down")

    monkeypatch.setattr(_base, "get_read_conn", down)
    cuts, read_at = hc.build_heat_cuts(NOW)
    assert cuts.empty and read_at is None
