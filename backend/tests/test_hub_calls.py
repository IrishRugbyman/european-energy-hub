"""The hub's own calls on the ledger: issue rule, settling, derived scores, replay.

Expected values are worked by hand in the comments; none comes from running the code under test.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from analytics import hub_calls as hc


def utc(*a) -> datetime:
    return datetime(*a, tzinfo=UTC)


# ---------------------------------------------------------------- first unobserved day


@pytest.mark.parametrize(
    ("issued", "expected"),
    [
        # Winter (UTC+1). The result for X is public from 13:00 Berlin on X-1 = 12:00 UTC.
        (utc(2026, 12, 18, 11, 59), date(2026, 12, 19)),  # 12:59 Berlin: D+1 not yet public
        (utc(2026, 12, 18, 12, 0), date(2026, 12, 20)),  # 13:00 Berlin: D+1 public, D+2 is next
        (utc(2026, 12, 18, 13, 45), date(2026, 12, 20)),  # the refresh at 13:45 UTC
        (utc(2026, 12, 18, 20, 15), date(2026, 12, 20)),  # the refresh at 20:15 UTC
        # Berlin midnight has passed (23:30 UTC = 00:30 on the 19th): the next day moves on.
        (utc(2026, 12, 18, 23, 30), date(2026, 12, 20)),
        (utc(2026, 12, 19, 0, 30), date(2026, 12, 20)),
        # Summer (UTC+2): 13:00 Berlin is 11:00 UTC.
        (utc(2026, 7, 1, 10, 59), date(2026, 7, 2)),
        (utc(2026, 7, 1, 11, 0), date(2026, 7, 3)),
    ],
)
def test_first_unobserved_day_follows_the_berlin_publication_time(issued, expected):
    assert hc.first_unobserved_day(issued) == expected


def test_first_unobserved_day_across_the_october_fall_back_day():
    # 2026-10-25 has 25 hours, Berlin goes UTC+2 -> UTC+1 at 01:00 UTC. A call issued at 12:30 UTC on
    # the 24th is 14:30 (UTC+2) Berlin: D+1 (25th) was public from 13:00 on the 24th, so the next
    # unobserved day is the 26th. At 11:30 UTC (13:30 UTC+2) it is also the 26th. At 10:30 UTC it is
    # 12:30 Berlin, before publication, so the 25th.
    assert hc.first_unobserved_day(utc(2026, 10, 24, 10, 30)) == date(2026, 10, 25)
    assert hc.first_unobserved_day(utc(2026, 10, 24, 11, 30)) == date(2026, 10, 26)
    # The 25th itself, after the clock went back: 12:30 UTC = 13:30 UTC+1, publication was 12:00 UTC.
    assert hc.first_unobserved_day(utc(2026, 10, 25, 12, 30)) == date(2026, 10, 27)
    assert hc.first_unobserved_day(utc(2026, 10, 25, 11, 30)) == date(2026, 10, 26)


def test_first_unobserved_day_rejects_naive_datetimes():
    with pytest.raises(ValueError, match="tz-aware"):
        hc.first_unobserved_day(datetime(2026, 12, 18, 13, 45))


# ---------------------------------------------------------------- issuing


NO_PX = pd.DataFrame({"zone": [], "price_date": [], "base_eur": []})  # no history: no reference


def zone_row(zone="DE-LU", as_of="2026-12-20", price=90.0, z=0.8, reading="MILD RICH"):
    return {"zone": zone, "as_of": as_of, "price": price, "zscore": z, "reading": reading}


ISSUED = utc(2026, 12, 20, 13, 45)  # Sunday; target day: Tuesday 2026-12-22


def test_build_call_rows_rich_predicts_down_and_cheap_up_fair_none():
    rows = hc.build_call_rows(
        [
            zone_row("DE-LU", z=1.4, reading="STRONG RICH"),
            zone_row("NL", z=-0.7, reading="MILD CHEAP"),
            zone_row("FR", z=0.2, reading="FAIR"),
        ],
        ISSUED,
        "v1",
        NO_PX,
    )
    got = {r["subject"]: r["prediction"] for r in rows}
    assert {k: v["direction"] for k, v in got.items()} == {
        "DE-LU": "down",
        "NL": "up",
        "FR": "none",
    }
    assert got["DE-LU"]["strength"] == "STRONG"
    assert got["NL"]["strength"] == "MILD"
    assert got["FR"]["strength"] == "NONE"


def test_build_call_rows_target_is_never_observable_at_issue():
    (row,) = hc.build_call_rows([zone_row()], ISSUED, "v1", NO_PX)
    assert row["series_id"] == "2026-12-22"
    assert row["issued_at"] < row["target_observable_after"]
    # 13:00 Berlin on the 21st = 12:00 UTC
    assert row["target_observable_after"] == utc(2026, 12, 21, 12, 0)
    assert row["horizon"] == "D+2"
    assert row["prediction"]["lag_days"] == 2
    assert row["prediction"]["ref_date"] == "2026-12-20"


def test_build_call_rows_each_zone_keeps_its_own_reading_date_and_lag():
    rows = hc.build_call_rows(
        [zone_row("DE-LU", as_of="2026-12-20"), zone_row("NL", as_of="2026-12-19")],
        ISSUED,
        "v1",
        NO_PX,
    )
    assert {r["subject"]: r["prediction"]["lag_days"] for r in rows} == {"DE-LU": 2, "NL": 3}
    assert {r["series_id"] for r in rows} == {"2026-12-22"}


@pytest.mark.parametrize(
    "bad",
    [
        zone_row(as_of=None),
        zone_row(price=None),
        zone_row(z=None),
        zone_row(as_of="2026-12-12"),  # 10 days old: not a current call
        zone_row(as_of="2026-12-22"),  # a reading of the target day itself (lag 0)
    ],
)
def test_build_call_rows_skips_a_zone_it_cannot_call_honestly(bad):
    assert hc.build_call_rows([bad], ISSUED, "v1", NO_PX) == []


def test_build_call_rows_pass_the_ledger_validation():
    from loaders.ledger import _validate

    for r in hc.build_call_rows(
        [zone_row(), zone_row("FR", reading="FAIR", z=0.1)], ISSUED, "v1", NO_PX
    ):
        _validate(r)


# ---------------------------------------------------------------- settling


@pytest.mark.parametrize(
    ("logged", "expected"),
    [
        ([], ["DE-LU", "FR"]),
        ([("DE-LU", "2026-12-24")], ["FR"]),
        ([("DE-LU", "2026-12-24"), ("FR", "2026-12-24")], []),
        ([("DE-LU", "2026-12-23"), ("FR", "2026-12-23")], ["DE-LU", "FR"]),  # another day
    ],
)
def test_issue_calls_after_midnight_does_not_repeat_a_call(monkeypatch, logged, expected):
    # The calls for the 24th were logged on the 22nd as D+2. At 02:00 UTC on the 23rd the 24th is
    # still the next unobserved day but is now D+1, so the ledger's own key would let it through.
    from loaders import ledger

    written = []
    monkeypatch.setattr(
        ledger, "pending", lambda *a, **k: pd.DataFrame(logged, columns=["subject", "series_id"])
    )
    monkeypatch.setattr(ledger, "log_forecasts", lambda rows: written.extend(rows) or len(rows))
    zones = [zone_row(z, as_of="2026-12-22") for z in ("DE-LU", "FR")]
    power = pd.DataFrame(columns=["zone", "price_date", "base_eur"])
    n = hc.issue_calls(zones, "v", power, now=utc(2026, 12, 23, 2, 0))
    assert [(r["subject"], r["series_id"], r["horizon"]) for r in written] == [
        (z, "2026-12-24", "D+1") for z in expected
    ]
    assert n == len(expected)


def pend(ledger_id, zone, target, ref=90.0):
    return {
        "ledger_id": ledger_id,
        "subject": zone,
        "prediction": {"target_date": target, "ref_price": ref},
    }


def hub(rows):
    return pd.DataFrame(rows, columns=["zone", "price_date", "base_eur"])


def test_settle_updates_observed_pending_and_expired():
    pending = pd.DataFrame(
        [
            pend(1, "DE-LU", "2026-12-22"),  # price present -> observed
            pend(2, "NL", "2026-12-22"),  # not in the table yet, 0 days ago -> stays pending
            pend(3, "FR", "2026-12-01"),  # absent for 18 days -> no_observation
        ]
    )
    power = hub(
        [
            ("DE-LU", date(2026, 12, 22), 81.5),
            ("DE-LU", date(2026, 12, 19), 99.0),  # another day of the same zone is not the target
            ("NL", date(2026, 12, 19), 70.0),
        ]
    )
    ups = {
        u["ledger_id"]: u["outcome"] for u in hc.settle_updates(pending, power, date(2026, 12, 22))
    }
    assert ups[1] == {"status": "observed", "target_date": "2026-12-22", "target_price": 81.5}
    assert 2 not in ups
    assert ups[3] == {"status": "no_observation", "target_date": "2026-12-01"}


def test_settle_updates_a_nan_price_is_not_an_observation():
    power = hub([("DE-LU", date(2026, 12, 22), float("nan"))])
    assert (
        hc.settle_updates(pd.DataFrame([pend(1, "DE-LU", "2026-12-22")]), power, date(2026, 12, 21))
        == []
    )


def test_settle_updates_empty_pending():
    assert hc.settle_updates(pd.DataFrame(), hub([]), date(2026, 12, 22)) == []


# ---------------------------------------------------------------- derived scores


def led(i, zone, direction, ref, target=None, status=None, z=1.0, strength="MILD", lag=2):
    reading = {"down": "MILD RICH", "up": "MILD CHEAP", "none": "FAIR"}[direction]
    outcome = None
    if target is not None:
        outcome = {"status": "observed", "target_date": "2026-12-22", "target_price": target}
    elif status:
        outcome = {"status": status, "target_date": "2026-12-22"}
    return {
        "ledger_id": i,
        "subject": zone,
        "issued_at": pd.Timestamp("2026-12-20 13:45", tz="UTC"),
        "prediction": {
            "direction": direction,
            "reading": reading,
            "strength": strength if direction != "none" else "NONE",
            "zscore": z,
            "ref_date": "2026-12-20",
            "ref_price": ref,
            "target_date": "2026-12-22",
            "lag_days": lag,
        },
        "outcome": outcome,
    }


def test_derive_hit_and_edge_for_down_up_flat_and_none():
    d = hc.derive(
        pd.DataFrame(
            [
                led(1, "DE-LU", "down", 100.0, target=90.0),  # fell 10: hit, edge +10
                led(2, "DE-LU", "down", 100.0, target=104.0),  # rose 4: miss, edge -4
                led(3, "NL", "up", 80.0, target=85.0),  # rose 5: hit, edge +5
                led(4, "NL", "up", 80.0, target=80.0),  # flat: a miss, edge 0
                led(5, "FR", "none", 70.0, target=75.0),  # no call: no hit, no edge
                led(6, "BE", "down", 60.0),  # pending
            ]
        )
    ).set_index("ledger_id")
    assert d.loc[[1, 2, 3, 4], "hit"].tolist() == [True, False, True, False]
    assert d.loc[[1, 2, 3, 4], "edge"].tolist() == [10.0, -4.0, 5.0, 0.0]
    assert d.loc[[1, 2, 3, 4], "change"].tolist() == [-10.0, 4.0, 5.0, 0.0]
    assert d.loc[5, ["hit", "edge"]].isna().all()
    assert d.loc[6, "status"] == "pending"
    assert pd.isna(d.loc[6, "target_price"])


def test_derive_empty_has_the_columns():
    assert list(hc.derive(pd.DataFrame()).columns)[:3] == ["ledger_id", "zone", "issued_at"]


def test_wilson_matches_hand_values_and_handles_edges():
    lo, hi = hc.wilson(5, 10)
    # centre 0.5, half = 1.96*sqrt(0.025+0.0096)/(1.3842)=0.2634 -> [0.2366, 0.7634]
    assert (lo, hi) == pytest.approx((0.2366, 0.7634), abs=1e-3)
    lo0, hi0 = hc.wilson(0, 10)
    assert lo0 == 0.0 and 0.2 < hi0 < 0.35
    lo1, hi1 = hc.wilson(10, 10)
    assert hi1 == 1.0 and 0.65 < lo1 < 0.8
    assert all(np.isnan(hc.wilson(0, 0)))


def test_summary_counts_rate_and_baseline_by_hand():
    # DE-LU pool: 4 settled rows (2 calls + 2 FAIR). Changes: -10, +4, -3, +6.
    # Pool: share down = 2/4, share up = 2/4.
    ledger = pd.DataFrame(
        [
            led(1, "DE-LU", "down", 100.0, target=90.0),  # hit
            led(2, "DE-LU", "down", 100.0, target=104.0),  # miss
            led(3, "DE-LU", "none", 100.0, target=97.0),
            led(4, "DE-LU", "none", 100.0, target=106.0),
            led(5, "DE-LU", "up", 100.0),  # pending call
        ]
    )
    s = hc.summary_table(hc.derive(ledger))
    row = s[(s["zone"] == "DE-LU") & (s["strength"] == "all")].iloc[0]
    assert (row["n_calls"], row["n_scored"], row["n_pending"], row["n_expired"]) == (3, 2, 1, 0)
    assert row["hit_rate"] == pytest.approx(0.5)
    assert row["expected_hit"] == pytest.approx(0.5)  # two "down" calls, share down 2/4
    assert row["mean_edge"] == pytest.approx((10.0 - 4.0) / 2)
    assert row["mean_lag"] == pytest.approx(2.0)
    all_row = s[(s["zone"] == "ALL") & (s["strength"] == "all")].iloc[0]
    assert all_row["n_scored"] == 2


def test_summary_baseline_carries_the_drift_of_the_period():
    # Prices only fall: every "down" call hits, but a coin weighted by the drift hits too (1.0).
    ledger = pd.DataFrame(
        [led(i, "FR", "down", 100.0, target=90.0) for i in range(1, 4)]
        + [led(9, "FR", "none", 100.0, target=95.0)]
    )
    row = hc.summary_table(hc.derive(ledger)).query("zone == 'FR' and strength == 'all'").iloc[0]
    assert row["hit_rate"] == 1.0 and row["expected_hit"] == 1.0


def test_summary_splits_strengths_and_excludes_none_and_expired():
    ledger = pd.DataFrame(
        [
            led(1, "NL", "down", 100.0, target=90.0, strength="STRONG"),
            led(2, "NL", "down", 100.0, target=110.0, strength="MILD"),
            led(3, "NL", "none", 100.0, target=100.5),
            led(4, "NL", "down", 100.0, status="no_observation"),
        ]
    )
    s = hc.summary_table(hc.derive(ledger)).set_index(["zone", "strength"])
    assert s.loc[("NL", "STRONG"), "n_scored"] == 1 and s.loc[("NL", "STRONG"), "hit_rate"] == 1.0
    assert s.loc[("NL", "MILD"), "n_scored"] == 1 and s.loc[("NL", "MILD"), "hit_rate"] == 0.0
    assert s.loc[("NL", "all"), "n_calls"] == 3  # the FAIR row is not a call
    assert s.loc[("NL", "all"), "n_expired"] == 1


def test_build_tables_empty_state_is_valid():
    t = hc.build_tables(pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert set(t) == set(hc.TABLE_SCHEMAS)
    assert all(df.empty for df in t.values())


# ---------------------------------------------------------------- replay


def replay_frame(days, z, base):
    return pd.DataFrame({"t": pd.to_datetime(days), "zscore": z, "base": base})


def with_history(values, days):
    """Ten weekdays at 100, Friday 2026-01-16 at 130, then ``values`` on ``days``."""
    past = [*pd.bdate_range("2026-01-02", periods=10), pd.Timestamp("2026-01-16")]
    return pd.Series([100.0] * 10 + [130.0] + values, index=pd.DatetimeIndex([*past, *days]))


def test_naive_directions_weekday_mean_side_and_warm_up():
    px = with_history([0.0, 0.0, 90.0], pd.date_range("2026-01-17", periods=3))  # Sat, Sun, Mon
    n = hc.naive_directions(px)
    # Fri 130 is above its mean; Mon 90 is below (1000 + 130 + 90) / 12 = 101.7. With the two zero
    # weekend days in the mean it would be 87 and Monday would read "down".
    assert n[pd.Timestamp("2026-01-16")] == "down" and n[pd.Timestamp("2026-01-19")] == "up"
    assert pd.Timestamp("2026-01-17") not in n.index  # weekend
    assert pd.Timestamp("2026-01-05") not in n.index  # two weekdays of history


def test_the_reference_is_logged_with_the_call_and_scored_on_the_same_day():
    px = with_history([], []).rename("base_eur").rename_axis("price_date").reset_index()
    z = [zone_row(as_of="2026-01-16", price=130.0, z=-1.2, reading="STRONG CHEAP")]
    (row,) = hc.build_call_rows(z, utc(2026, 1, 17, 13, 45), "v1", px.assign(zone="DE-LU"))
    assert (row["prediction"]["direction"], row["prediction"]["naive_direction"]) == ("up", "down")
    fell = led(1, "DE-LU", "up", 130.0, target=100.0)
    fell["prediction"]["naive_direction"] = "down"
    old = led(2, "DE-LU", "up", 130.0, target=140.0)  # a row without the reference
    d = hc.derive(pd.DataFrame([fell, old])).set_index("ledger_id")
    assert (d.loc[1, "hit"], d.loc[1, "naive_hit"]) == (False, True)
    assert pd.isna(d.loc[2, "naive_hit"])
    s = hc.summary_table(d.reset_index()).query("zone == 'DE-LU' and strength == 'all'").iloc[0]
    assert (s["hit_rate"], s["naive_hit"]) == (0.5, 1.0)


def test_score_replay_one_call_per_weekday_from_the_last_reading_available():
    # Ten flat FAIR readings (the reference needs 10), then Fri 2026-01-16 at 130, RICH.
    days = list(pd.bdate_range("2026-01-02", periods=10)) + [pd.Timestamp("2026-01-16")]
    readings = replay_frame(days, [0.0] * 10 + [1.5], [100.0] * 10 + [130.0])
    prices = with_history(
        [60.0, 50.0, 110.0, 140.0, 120.0],  # Sat, Sun, Mon, Tue, Wed
        pd.date_range("2026-01-17", periods=5),
    )
    (out,) = hc.score_replay(readings, prices, "DE-LU", lags=(2,))
    # Sat and Sun are no targets. Mon 19, Tue 20, Wed 21 all read Friday's RICH (lags 3, 4, 5):
    # 110 and 120 are below 130 (hits, +20 and +10), 140 is above (miss, -10).
    assert out["n_calls"] == 3
    assert out["hit_rate"] == pytest.approx(2 / 3)
    assert out["mean_lag"] == pytest.approx(4.0)
    assert out["mean_edge"] == pytest.approx(20 / 3)
    assert out["median_edge"] == pytest.approx(10.0)
    # All three rows are "down" calls, so the pool's own share of falls is 2/3 as well, and the
    # reference (130 is above the recent mean) makes the same calls.
    assert out["expected_hit"] == pytest.approx(2 / 3)
    assert out["naive_hit"] == pytest.approx(2 / 3)


def test_score_replay_reference_can_disagree_with_the_model():
    # Price far above its mean but CHEAP against the model: the model says up, the reference down.
    days = list(pd.bdate_range("2026-01-02", periods=10)) + [pd.Timestamp("2026-01-16")]
    readings = replay_frame(days, [0.0] * 10 + [-1.5], [100.0] * 10 + [130.0])
    prices = with_history([150.0], pd.to_datetime(["2026-01-19"]))
    (out,) = hc.score_replay(readings, prices, "FR", lags=(2,))
    assert (out["hit_rate"], out["naive_hit"], out["mean_edge"]) == (1.0, 0.0, 20.0)


def test_score_replay_drops_a_reading_older_than_the_live_limit():
    days = list(pd.bdate_range("2026-01-02", periods=10)) + [pd.Timestamp("2026-01-16")]
    readings = replay_frame(days, [0.0] * 10 + [1.5], [100.0] * 10 + [130.0])
    prices = with_history([100.0], pd.to_datetime(["2026-01-26"]))  # 10 days later
    assert hc.score_replay(readings, prices, "FR", lags=(2,)) == []


# ---------------------------------------------------------------- weekend targets


def test_build_call_rows_issues_nothing_for_a_weekend_target():
    # Friday and Thursday refreshes: T is Sunday and Saturday. Saturday's refresh calls Monday.
    z = [zone_row(as_of="2026-12-17")]
    assert hc.build_call_rows(z, utc(2026, 12, 18, 13, 45), "v1", NO_PX) == []
    assert hc.build_call_rows(z, utc(2026, 12, 17, 13, 45), "v1", NO_PX) == []
    (row,) = hc.build_call_rows(z, utc(2026, 12, 19, 13, 45), "v1", NO_PX)
    assert row["series_id"] == "2026-12-21"


def test_a_weekend_row_already_logged_is_listed_but_enters_no_rate_or_baseline():
    sunday = led(1, "NL", "up", 100.0, target=60.0)
    sunday["prediction"]["target_date"] = "2026-12-20"
    d = hc.derive(pd.DataFrame([sunday, led(2, "NL", "up", 100.0, target=110.0)]))
    assert d.set_index("ledger_id")["counted"].to_dict() == {1: False, 2: True}
    row = hc.summary_table(d).query("zone == 'NL' and strength == 'all'").iloc[0]
    assert (row["n_calls"], row["n_scored"], row["hit_rate"], row["expected_hit"]) == (
        1,
        1,
        1.0,
        1.0,
    )
    assert hc.summary_table(hc.derive(pd.DataFrame([sunday]))).empty


# ---------------------------------------------------------------- refresh pass (ledger faked)


def snapshot(tmp_path, zones=None):
    """A snapshot file holding only the frozen posture row finish_snapshot reads."""
    import json

    import duckdb

    path = tmp_path / "snap.duckdb"
    conn = duckdb.connect(str(path))
    conn.execute(
        "CREATE TABLE frozen_signal_posture (key VARCHAR, payload VARCHAR, as_of VARCHAR, "
        "built_at VARCHAR, model_version VARCHAR, data_end VARCHAR)"
    )
    if zones is not None:
        conn.execute(
            "INSERT INTO frozen_signal_posture VALUES ('', ?, '2026-12-18', 'x', 'da-fair-value v9', '')",
            [json.dumps({"zones": zones})],
        )
    conn.close()
    return path


def read(path, sql):
    import duckdb

    conn = duckdb.connect(str(path), read_only=True)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_finish_snapshot_issues_settles_builds_and_writes(tmp_path):
    path = snapshot(tmp_path, [zone_row()])
    calls = {}
    ledger = pd.DataFrame(
        [led(1, "DE-LU", "down", 100.0, target=90.0), led(2, "DE-LU", "down", 100.0)]
    )

    err = hc.finish_snapshot(
        path,
        hub([]),
        ISSUED,
        issue=lambda zones, version, _px, now: calls.update(issued=(zones, version, now)),
        settle=lambda power: calls.update(settled=True),
        build=lambda bt: hc.build_tables(ledger.iloc[[0]], ledger.iloc[[1]], bt),
    )

    assert err == ""
    assert calls["issued"][1:] == ("da-fair-value v9", ISSUED)
    assert calls["issued"][0][0]["zone"] == "DE-LU" and calls["settled"]
    assert read(path, "SELECT count(*), count(hit) FROM hub_calls_ledger") == [(2, 1)]
    assert read(
        path,
        "SELECT n_scored, n_pending FROM hub_calls_summary WHERE zone='ALL' AND strength='all'",
    ) == [(1, 1)]
    meta = dict(read(path, "SELECT key, value FROM meta"))
    assert meta["hub_calls_build_error"] == "" and meta["refreshed_at_hub_calls"].startswith(
        "2026-12-20"
    )


def test_finish_snapshot_a_ledger_failure_leaves_empty_tables_and_the_error(tmp_path):
    path = snapshot(tmp_path, [zone_row()])

    def boom(*_a):
        raise ConnectionError("pg down")

    err = hc.finish_snapshot(path, hub([]), ISSUED, issue=lambda *_a: 0, settle=boom, build=boom)

    assert "pg down" in err
    for table in hc.TABLE_SCHEMAS:
        assert read(path, f"SELECT count(*) FROM {table}") == [(0,)]
    assert "pg down" in dict(read(path, "SELECT key, value FROM meta"))["hub_calls_build_error"]


def test_finish_snapshot_without_a_frozen_posture_issues_nothing(tmp_path):
    path = snapshot(tmp_path, None)
    issued = []
    err = hc.finish_snapshot(
        path,
        hub([]),
        ISSUED,
        issue=lambda *a: issued.append(a),
        settle=lambda _p: 0,
        build=lambda bt: hc.build_tables(pd.DataFrame(), pd.DataFrame(), bt),
    )
    assert (err, issued) == ("", [])


# ---------------------------------------------------------------- endpoint


def serve(tmp_path, monkeypatch, tables=None, error=""):
    """Client on a fresh database written the way finish_snapshot writes it."""
    import os

    import duckdb
    from fastapi.testclient import TestClient

    path = str(tmp_path / "energy_hub.duckdb")
    with duckdb.connect(path) as conn:
        conn.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        conn.execute("INSERT INTO meta VALUES ('hub_calls_build_error', ?)", [error])
        conn.execute(
            "INSERT INTO meta VALUES ('refreshed_at_hub_calls', '2026-12-20T13:50:00+00:00')"
        )
        hc.write_tables(conn, tables or hc.empty_tables())
    monkeypatch.setitem(os.environ, "ENERGY_DB", path)
    from app.main import app

    return TestClient(app)


def test_endpoint_summary_recent_and_backtest(tmp_path, monkeypatch):
    ledger = pd.DataFrame(
        [
            led(1, "DE-LU", "down", 100.0, target=90.0),
            led(2, "DE-LU", "down", 100.0),
            led(3, "NL", "none", 80.0, target=82.0),
        ]
    )
    bt = pd.DataFrame(
        [
            {
                "zone": "DE-LU",
                "min_lag": 2,
                "mean_lag": 3.1,
                "n_calls": 40,
                "hit_rate": 0.55,
                "expected_hit": 0.5,
                "naive_hit": 0.52,
                "mean_edge": 3.0,
                "median_edge": 1.0,
                "first_day": date(2024, 6, 1),
                "last_day": date(2026, 12, 1),
                "run_id": "run-x",
            }
        ]
    )
    tables = hc.build_tables(ledger.iloc[[0, 2]], ledger.iloc[[1]], bt)
    with serve(tmp_path, monkeypatch, tables) as c:
        r = c.get("/api/track-record/hub-calls").json()
    assert r["build_error"] is None and r["min_scored"] == hc.MIN_SCORED
    assert r["built_at"].startswith("2026-12-20") and r["first_issue"].startswith("2026-12-20")
    allrow = next(s for s in r["summary"] if (s["zone"], s["strength"]) == ("ALL", "all"))
    assert (allrow["n_calls"], allrow["n_scored"], allrow["n_pending"]) == (2, 1, 1)
    assert allrow["hit_rate"] == 1.0
    assert r["summary"][0]["zone"] == "ALL"
    assert (r["backtest_run_id"], r["backtest"][0]["naive_hit"]) == ("run-x", 0.52)
    assert r["backtest"][0]["last_day"] == "2026-12-01"
    assert len(r["recent"]) == 3
    fair = next(x for x in r["recent"] if x["direction"] == "none")
    assert fair["hit"] is None and fair["change"] == pytest.approx(2.0)
    pending_row = next(x for x in r["recent"] if x["status"] == "pending")
    assert pending_row["target_price"] is None and pending_row["hit"] is None


def test_endpoint_before_the_first_call_is_empty_but_valid(tmp_path, monkeypatch):
    with serve(tmp_path, monkeypatch) as c:
        r = c.get("/api/track-record/hub-calls")
    assert r.status_code == 200
    body = r.json()
    assert (body["summary"], body["backtest"], body["recent"]) == ([], [], [])
    assert body["first_issue"] is None and body["backtest_run_id"] is None


def test_endpoint_reports_a_failed_build(tmp_path, monkeypatch):
    with serve(tmp_path, monkeypatch, error="ConnectionError('pg down')") as c:
        body = c.get("/api/track-record/hub-calls").json()
    assert body["build_error"] == "ConnectionError('pg down')"


def test_derive_accepts_the_pending_frame_shape_which_has_no_outcome_column():
    """loaders.ledger.pending() returns no ``outcome`` column; the first dry run hit exactly this."""
    pending_only = pd.DataFrame([led(1, "DE-LU", "down", 100.0)]).drop(columns=["outcome"])
    d = hc.derive(pending_only)
    assert d["status"].tolist() == ["pending"] and d["hit"].isna().all()
    t = hc.build_tables(pd.DataFrame(), pending_only, pd.DataFrame())
    assert len(t["hub_calls_ledger"]) == 1
