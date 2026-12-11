"""Track-record tables (analytics/track_record.py) and /api/track-record/* endpoints.

Fixture (tests/track_record_fixture.py): every day's actual is 50 + hour; a model's median sits
`OFFSETS[model]` above it, so bias and MAE are known by hand (naive 4, snaive 8, fund_causal 2).
Live: 25 scored days for three models, 5 for fund_d1fc, one no_observation row, one pending
day per model. Backtest: 10 days in each of 2025 and 2026.
"""

from __future__ import annotations

import pandas as pd
import pytest
from analytics.track_record import BASELINE, MIN_PAIRED_DAYS, MODELS, build_tables, empty_tables

from tests.track_record_fixture import (
    OFFSETS,
    backtest_frame,
    ledger_frames,
    seeded_tables,
)

# ------------------------------------------------------------------ build_tables


@pytest.fixture(scope="module")
def tables():
    return seeded_tables()


def test_ledger_table_has_one_row_per_ledger_row_with_status(tables):
    led = tables["track_record_ledger"]
    scored, pending = ledger_frames()
    assert len(led) == len(scored) + len(pending)
    counts = led["status"].value_counts().to_dict()
    assert counts == {"scored": 25 * 3 + 5, "no_observation": 1, "pending": 4}


def test_ledger_scores_are_derived_from_prediction_and_outcome(tables):
    led = tables["track_record_ledger"]
    row = led[(led.model == "fund_causal") & (led.status == "scored")].iloc[0]
    assert row["bias"] == pytest.approx(OFFSETS["fund_causal"])
    assert row["mae"] == pytest.approx(OFFSETS["fund_causal"])
    pend = led[led.status == "pending"]
    assert pend["crps"].isna().all() and pend["outcome"].isna().all()


def test_live_bias_and_mae_by_hand_and_no_observation_excluded(tables):
    live = tables["track_record_live"].set_index("model")
    for m, off in OFFSETS.items():
        assert live.loc[m, "bias"] == pytest.approx(off)
        assert live.loc[m, "mae"] == pytest.approx(off)
    assert live.loc["naive_d1", "n_scored"] == 25  # the no_observation day is not counted
    assert live.loc["naive_d1", "n_other"] == 1
    assert all(live["n_pending"] == 1)


def test_live_pairing_runs_dm_only_from_min_paired_days(tables):
    live = tables["track_record_live"].set_index("model")
    assert live.loc[BASELINE, "paired_status"] == "baseline"
    assert live.loc["fund_d1fc", "paired_n"] == 5 < MIN_PAIRED_DAYS
    assert live.loc["fund_d1fc", "paired_status"] == "n_too_small"
    assert pd.isna(live.loc["fund_d1fc", "dm_stat"])
    for m in ("snaive_d7", "fund_causal"):
        assert live.loc[m, "paired_n"] == 25 >= MIN_PAIRED_DAYS
        assert live.loc[m, "paired_status"] == "ok"
    # nearer the actual than the baseline: negative difference, negative DM statistic
    assert live.loc["fund_causal", "crps_diff"] < 0 < live.loc["snaive_d7", "crps_diff"]
    assert live.loc["fund_causal", "dm_stat"] < 0 < live.loc["snaive_d7", "dm_stat"]


def test_daily_table_pairs_each_day_with_the_baseline(tables):
    d = tables["track_record_daily"]
    assert set(d["model"]) == {"snaive_d7", "fund_causal", "fund_d1fc"}
    assert len(d[d.model == "fund_d1fc"]) == 5
    assert (d["crps_diff"] == d["crps"] - d["crps_baseline"]).all()
    assert (d[d.model == "fund_causal"]["crps_diff"] < 0).all()


def test_backtest_table_overall_and_per_year_with_provenance(tables):
    bt = tables["track_record_backtest"]
    assert set(bt["scope"]) == {"all", "2025", "2026"}
    assert set(bt["run_id"]) == {"forecast-desk-0.1.0-abc123def456-2026-12-11"}
    assert set(bt["code_hash"]) == {"abc123def456"}
    allr = bt[bt.scope == "all"].set_index("model")
    assert allr.loc["naive_d1", "n_days"] == 20 and allr.loc["naive_d1", "n_hours"] == 480
    assert allr.loc["naive_d1", "bias"] == pytest.approx(4.0)
    assert allr.loc["fund_causal", "paired_n"] == 20
    assert allr.loc["fund_causal", "dm_stat"] < 0
    y = bt[(bt.scope == "2026") & (bt.model == "naive_d1")].iloc[0]
    assert y["n_days"] == 10 and y["first_day"].year == 2026
    # 10 days < MIN_PAIRED_DAYS: no DM per year, the paired count is still reported
    y2 = bt[(bt.scope == "2026") & (bt.model == "fund_causal")].iloc[0]
    assert y2["paired_n"] == 10 and pd.isna(y2["dm_stat"])


def test_coverage_of_a_fan_that_never_covers_is_zero_to_one(tables):
    live = tables["track_record_live"].set_index("model")
    # width 10*(tau-0.5): the 50 % interval spans +-2.5 around the median, offset 8 is outside it
    assert live.loc["snaive_d7", "cov50"] == 0.0
    for c in ("cov50", "cov80", "cov90", "cov98"):
        assert 0.0 <= live.loc["fund_causal", c] <= 1.0


def test_empty_ledger_gives_empty_live_tables_but_keeps_the_backtest():
    none = pd.DataFrame()
    t = build_tables(none, none, backtest_frame())
    for name in ("track_record_ledger", "track_record_live", "track_record_daily"):
        assert t[name].empty
    assert not t["track_record_backtest"].empty
    assert set(empty_tables()) == set(t)
    assert all(v.empty for v in empty_tables().values())


def test_calibrated_models_appear_in_the_backtest_only_never_as_live_rows():
    """forecast-desk v1.1: `*_cal` rows are stored in forecast_backtest, not yet in the ledger."""
    bt = backtest_frame()
    cal = bt[bt.model == "fund_causal"].copy()
    cal["model"] = "fund_causal_cal"
    cal["ledger_id"] = cal["ledger_id"] + 100_000
    scored, pending = ledger_frames()
    t = build_tables(scored, pending, pd.concat([bt, cal], ignore_index=True))
    allr = t["track_record_backtest"].query("scope == 'all'").set_index("model")
    assert "fund_causal_cal" in allr.index
    assert allr.loc["fund_causal_cal", "n_days"] == 20
    assert (
        allr.loc["fund_causal_cal", "paired_n"] == 20
    )  # paired against naive_d1 like the raw model
    assert allr.loc["fund_causal_cal", "bias"] == pytest.approx(allr.loc["fund_causal", "bias"])
    assert "fund_causal_cal" not in set(t["track_record_live"]["model"])
    assert "fund_d1fc_cal" not in set(t["track_record_backtest"]["model"])  # absent stays absent
    order = list(MODELS)
    assert order.index("fund_causal_cal") > order.index("fund_d1fc")


def test_pending_only_ledger_has_rows_but_no_scores():
    scored, pending = ledger_frames()
    t = build_tables(scored.iloc[0:0], pending, pd.DataFrame())
    live = t["track_record_live"].set_index("model")
    assert (live["n_scored"] == 0).all() and (live["n_pending"] == 1).all()
    assert live["crps"].isna().all()
    assert t["track_record_backtest"].empty


# ------------------------------------------------------------------ endpoints


def test_summary_live_and_backtest_are_kept_apart(client):
    body = client.get("/api/track-record/summary").json()
    assert body["baseline"] == "naive_d1" and body["models"][0] == "naive_d1"
    assert (body["n_scored"], body["n_pending"], body["n_logged"]) == (80, 4, 85)
    assert body["first_issue"] == "2026-11-30T08:35:00Z"
    live = {m["model"]: m for m in body["live"]}
    assert live["fund_causal"]["bias"] == pytest.approx(2.0)
    assert live["fund_d1fc"]["paired_status"] == "n_too_small"
    assert live["fund_d1fc"]["dm_stat"] is None
    assert live["snaive_d7"]["paired_status"] == "ok"
    assert body["backtest_run_id"].endswith("2026-12-11")
    assert body["backtest_code_hash"] == "abc123def456"
    assert {b["scope"] for b in body["backtest"]} == {"all"}
    assert {b["scope"] for b in body["backtest_years"]} == {"2025", "2026"}
    assert body["backtest_assumptions"]["forecast_publish_assumed"] == "09:00"
    assert body["build_error"] is None and body["built_at"].startswith("2026-12-11")
    assert len(body["paired_crps"]) == 25 * 2 + 5


def test_summary_empty_state_is_valid_and_still_carries_the_backtest(empty_client):
    r = empty_client.get("/api/track-record/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["live"] == [] and body["paired_crps"] == []
    assert (body["n_logged"], body["n_scored"], body["first_issue"]) == (0, 0, None)
    assert len(body["backtest"]) == 4 and body["backtest_run_id"]


def test_summary_without_any_table_is_empty_not_an_error(tmp_path, monkeypatch):
    import duckdb
    from fastapi.testclient import TestClient

    path = tmp_path / "energy_hub.duckdb"
    duckdb.connect(str(path)).close()
    monkeypatch.setenv("ENERGY_DB", str(path))
    from app.main import app

    with TestClient(app) as c:
        body = c.get("/api/track-record/summary").json()
        assert body["live"] == [] and body["backtest"] == [] and body["backtest_run_id"] is None
        assert c.get("/api/track-record/latest").json()["models"] == []
        assert c.get("/api/track-record/days").json()["days"] == []


def test_days_newest_first_filter_and_limit(client):
    body = client.get("/api/track-record/days", params={"model": "fund_causal", "limit": 3}).json()
    assert body["model"] == "fund_causal" and body["total"] == 26  # 25 scored + 1 pending
    days = body["days"]
    assert [d["status"] for d in days] == ["pending", "scored", "scored"]
    assert days[0]["delivery_day"] > days[1]["delivery_day"] > days[2]["delivery_day"]
    assert days[1]["bias"] == pytest.approx(2.0) and days[0]["crps"] is None
    assert len(client.get("/api/track-record/days").json()["days"]) == 60


def test_days_unknown_model_is_404_and_bad_limit_is_422(client):
    r = client.get("/api/track-record/days", params={"model": "nope"})
    assert r.status_code == 404 and "naive_d1" in r.json()["detail"]
    assert client.get("/api/track-record/days", params={"limit": 0}).status_code == 422


def test_days_empty_state(empty_client):
    body = empty_client.get("/api/track-record/days").json()
    assert body["days"] == [] and body["total"] == 0
    assert (
        empty_client.get("/api/track-record/days", params={"model": "naive_d1"}).status_code == 200
    )


def test_latest_is_the_most_recent_issue_per_model_with_a_fan(client):
    body = client.get("/api/track-record/latest").json()
    assert [m["model"] for m in body["models"]] == list(OFFSETS)
    for m in body["models"]:
        assert m["status"] == "pending"  # the newest issue of every model is the pending day
        assert len(m["hours"]) == 24 and all(h["actual"] is None for h in m["hours"])
        for h in m["hours"]:
            assert h["p10"] < h["p25"] < h["p50"] < h["p75"] < h["p90"]
    naive = body["models"][0]["hours"][0]
    assert naive["p50"] == pytest.approx(50.0 + OFFSETS["naive_d1"])  # level of tau 0.5
    assert naive["p90"] - naive["p10"] == pytest.approx(10 * 0.8 * (1 + 0.5 * (naive_day_mod())))


def naive_day_mod() -> int:
    from datetime import timedelta

    from tests.track_record_fixture import FIRST_DAY

    return (FIRST_DAY + timedelta(days=26)).toordinal() % 3


def test_latest_carries_the_actual_once_the_day_is_scored(tmp_path, monkeypatch):
    import duckdb
    from analytics.track_record import build_tables
    from fastapi.testclient import TestClient

    from tests.track_record_fixture import seed_into

    scored, pending = ledger_frames()
    path = tmp_path / "energy_hub.duckdb"
    conn = duckdb.connect(str(path))
    seed_into(conn, build_tables(scored, pending.iloc[0:0], pd.DataFrame()))
    conn.close()
    monkeypatch.setenv("ENERGY_DB", str(path))
    from app.main import app

    with TestClient(app) as c:
        m = {x["model"]: x for x in c.get("/api/track-record/latest").json()["models"]}
    # naive_d1's newest row is the no_observation day: no actual; fund_causal's is scored
    assert m["naive_d1"]["status"] == "no_observation"
    assert all(h["actual"] is None for h in m["naive_d1"]["hours"])
    assert m["fund_causal"]["status"] == "scored"
    assert [h["actual"] for h in m["fund_causal"]["hours"]] == [50.0 + h for h in range(24)]


def test_latest_empty_state(empty_client):
    assert empty_client.get("/api/track-record/latest").json()["models"] == []
