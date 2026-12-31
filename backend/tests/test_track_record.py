"""Track-record tables (analytics/track_record.py) and /api/track-record/* endpoints.

Fixture (tests/track_record_fixture.py): every day's actual is 50 + hour; a model's median sits
`OFFSETS[model]` above it, so bias and MAE are known by hand (naive 4, snaive 8, fund_causal 2).
Live: 25 scored days for three models, 5 for fund_d1fc, one no_observation row, one pending
day per model. Backtest: 10 days in each of 2025 and 2026.
"""

from __future__ import annotations

import copy
import json
from datetime import date, timedelta

import pandas as pd
import pytest
from analytics.track_record import (
    BASELINE,
    EXPLAIN_TOL,
    MIN_PAIRED_DAYS,
    MODELS,
    _explain_of,
    build_tables,
    empty_tables,
    issue_srmc,
)
from loguru import logger

from tests.track_record_fixture import (
    FAMILIES,
    OFFSETS,
    backtest_frame,
    ledger_frames,
    prediction,
    seeded_tables,
    srmc_series,
)


def _build(scored, pending, backtest):
    return build_tables(scored, pending, backtest, srmc_series(backtest))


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
    t = _build(none, none, backtest_frame())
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
    t = _build(scored, pending, pd.concat([bt, cal], ignore_index=True))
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
    t = _build(scored.iloc[0:0], pending, pd.DataFrame())
    live = t["track_record_live"].set_index("model")
    assert (live["n_scored"] == 0).all() and (live["n_pending"] == 1).all()
    assert live["crps"].isna().all()
    assert t["track_record_backtest"].empty


# ------------------------------------------------------------------ tails and evidence


def _point_row(i: int, model: str, day: str, forecast: float, actual: float) -> dict:
    """A 24-hour day forecast with certainty: its CRPS is the absolute error."""
    pred = prediction(date.fromisoformat(day), 0.0)
    pred["values"] = [[forecast] * len(pred["taus"]) for _ in pred["ts_utc"]]
    return {
        "ledger_id": i,
        "issued_at": pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=14),
        "model": model,
        "model_version": "1",
        "target": "da_price",
        "subject": "DE-LU",
        "horizon": "D+1",
        "series_id": day,
        "prediction": pred,
        "outcome": {"status": "observed", "ts_utc": pred["ts_utc"], "actual": [actual] * 24},
        "scored_at": pd.Timestamp(day, tz="UTC"),
        "run_id": "r",
        "code_hash": "h",
        "assumptions": {},
    }


def test_tail_scores_by_hand():
    """Cut 90: a forecast of 80 for a price of 100 misses 10 of the part above it; a forecast of
    80 for a price of -5 misses 5 below zero. Each averaged over both days."""
    bt = pd.DataFrame(
        [
            _point_row(1, "naive_d1", "2026-06-01", 80.0, 100.0),
            _point_row(2, "naive_d1", "2026-06-02", 80.0, -5.0),
        ]
    )
    srmc = pd.Series({"2026-06-01": 60.0, "2026-06-02": 60.0})
    t = build_tables(pd.DataFrame(), pd.DataFrame(), bt, srmc)["track_record_backtest"]
    row = t[t.scope == "all"].iloc[0]
    assert row["crps"] == pytest.approx((20 + 85) / 2)
    assert row["scarcity"] == pytest.approx(10 / 2)
    assert row["below_zero"] == pytest.approx(5 / 2)


def test_a_day_without_gas_cost_empties_scarcity_but_not_below_zero():
    bt = backtest_frame()
    srmc = srmc_series(bt)
    srmc["2025-06-03"] = float("nan")
    t = build_tables(pd.DataFrame(), pd.DataFrame(), bt, srmc)
    b = t["track_record_backtest"].set_index(["scope", "model"])
    assert pd.isna(b.loc[("all", "naive_d1"), "scarcity"])
    assert pd.isna(b.loc[("2025", "naive_d1"), "scarcity"])
    assert b.loc[("2026", "naive_d1"), "scarcity"] > 0
    assert b["below_zero"].notna().all()
    assert "scarcity" not in set(t["track_record_importance"]["subset"])


def _evidence(rows):
    none = pd.DataFrame()
    t = build_tables(pd.DataFrame(rows), none, none, pd.Series(dtype=float))
    return t["track_record_evidence"]


STAKES = [k / 20 for k in range(1, 20)]


def test_evidence_by_hand_over_a_win_and_a_loss():
    """Both forecasts certain, 10 apart: right on a day wins the whole stake, wrong loses it.
    One win is worth the mean of 1 + stake = 1.5; a loss after it the mean of 1 - stake^2."""
    win = [
        _point_row(1, "blend_wx_hb", "2026-12-14", 50.0, 50.0),
        _point_row(2, "naive_d1", "2026-12-14", 60.0, 50.0),
    ]
    one = _evidence(win).iloc[0]
    assert (one["model"], one["reference"], one["n_days"]) == ("blend_wx_hb", "naive_d1", 1)
    assert one["evalue"] == pytest.approx(1.5) and one["crps_diff"] == pytest.approx(-10.0)

    loss = [
        _point_row(3, "blend_wx_hb", "2026-12-15", 50.0, 60.0),
        _point_row(4, "naive_d1", "2026-12-15", 60.0, 60.0),
    ]
    two = _evidence([*loss, *win]).iloc[0]  # ledger order must not matter, delivery order does
    assert two["evalue"] == pytest.approx(sum(1 - s * s for s in STAKES) / len(STAKES))
    assert two["evalue_max"] == pytest.approx(1.5)
    assert two["crps_diff"] == pytest.approx(0.0)
    assert str(two["first_day"]) == "2026-12-14" and str(two["last_day"]) == "2026-12-15"


def test_evidence_pairs_only_common_observed_days_and_omits_a_pair_without_any():
    rows = [
        _point_row(1, "blend_wx_hb", "2026-12-14", 50.0, 50.0),
        _point_row(2, "blend_wx_hb", "2026-12-15", 50.0, 50.0),
        _point_row(3, "blend_wx_hb", "2026-12-16", 50.0, 50.0),
        _point_row(4, "naive_d1", "2026-12-14", 60.0, 50.0),
        _point_row(5, "naive_d1", "2026-12-16", 60.0, 50.0),
        _point_row(6, "blend_wx2_hb", "2026-12-17", 50.0, 50.0),
    ]
    for i in (2, 4):  # the prices of 16 December never arrived
        rows[i]["outcome"] = {"status": "no_observation", "missing_ts": ["x"]}
    e = _evidence(rows)
    assert list(e["model"]) == ["blend_wx_hb"] and list(e["n_days"]) == [1]


def test_evidence_compares_every_challenger_blend_with_the_headline():
    blends = ["blend_wx2_hb", "blend_nbt_hb", "blend_pfc_hb", "blend_pfs_hb", "blend_pfd_hb"]
    rows = [
        _point_row(i, m, "2026-12-30", 50.0, 50.0) for i, m in enumerate(["blend_wx_hb", *blends])
    ]
    e = _evidence(rows)
    assert list(e["model"]) == blends and set(e["reference"]) == {"blend_wx_hb"}


def test_issue_srmc_reads_the_close_two_days_before_delivery():
    """Delivery Monday 2026-10-26, the day after the clock change: Saturday has no close, so the
    Friday one counts and Sunday's and Monday's must not."""
    day = pd.Timestamp
    ttf = pd.Series({day("2026-10-23"): 30.0, day("2026-10-25"): 99.0, day("2026-10-26"): 99.0})
    eua = pd.Series({day("2026-10-23"): 70.0})
    got = issue_srmc(["2026-10-26"], ttf, eua)
    assert got["2026-10-26"] == pytest.approx((30.0 + 0.18176 * 70.0) / 0.49, rel=1e-4)


def test_issue_srmc_is_missing_when_one_fuel_is_stale():
    day = pd.Timestamp
    ttf = pd.Series({day("2026-12-01"): 30.0, day("2026-12-08"): 30.0})
    eua = pd.Series({day("2026-12-01"): 70.0})  # 5 days before the 6th, 6 before the 7th
    got = issue_srmc(["2026-12-08", "2026-12-09"], ttf, eua)
    assert got.notna().tolist() == [True, False]


# ------------------------------------------------------------------ endpoints


def test_summary_serves_the_evidence_and_the_tail_scores(tmp_path, monkeypatch):
    import duckdb
    from fastapi.testclient import TestClient

    from tests.track_record_fixture import seed_into

    rows = pd.DataFrame(
        [
            _point_row(1, "blend_wx2_hb", "2026-12-15", 50.0, 50.0),
            _point_row(2, "blend_wx_hb", "2026-12-15", 60.0, 50.0),
        ]
    )
    path = tmp_path / "energy_hub.duckdb"
    conn = duckdb.connect(str(path))
    seed_into(conn, _build(rows, pd.DataFrame(), backtest_frame()))
    conn.close()
    monkeypatch.setenv("ENERGY_DB", str(path))
    from app.main import app

    with TestClient(app) as c:
        body = c.get("/api/track-record/summary").json()
    (e,) = body["evidence"]
    assert (e["model"], e["reference"], e["n_days"]) == ("blend_wx2_hb", "blend_wx_hb", 1)
    assert e["evalue"] == pytest.approx(1.5) and e["last_day"] == "2026-12-15"
    assert body["scarcity_multiple"] == 1.5
    assert all(b["scarcity"] > 0 and b["below_zero"] == 0 for b in body["backtest"])


def test_summary_live_and_backtest_are_kept_apart(client):
    body = client.get("/api/track-record/summary").json()
    assert body["baseline"] == "naive_d1" and body["models"][0] == "naive_d1"
    assert (body["n_scored"], body["n_pending"], body["n_logged"]) == (80, 4, 85)
    assert body["n_days_scored"] == 25  # days, not the 80 model-day rows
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
    assert body["live"] == [] and body["paired_crps"] == [] and body["evidence"] == []
    assert (body["n_logged"], body["n_scored"], body["first_issue"]) == (0, 0, None)
    assert body["n_days_scored"] == 0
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


def test_latest_names_the_load_source_only_where_the_desk_marked_it(tmp_path, monkeypatch):
    import duckdb
    from fastapi.testclient import TestClient

    from tests.track_record_fixture import seed_into

    scored, pending = ledger_frames()
    pending = pending.copy()
    pending["prediction"] = [
        {**p, "load_source": "backup"} if m == "fund_causal" else p
        for m, p in zip(pending["model"], pending["prediction"], strict=True)
    ]
    path = tmp_path / "energy_hub.duckdb"
    conn = duckdb.connect(str(path))
    seed_into(conn, _build(scored, pending, pd.DataFrame()))
    conn.close()
    monkeypatch.setenv("ENERGY_DB", str(path))
    from app.main import app

    with TestClient(app) as c:
        got = {
            m["model"]: m["load_source"] for m in c.get("/api/track-record/latest").json()["models"]
        }
    assert got.pop("fund_causal") == "backup"
    assert got and set(got.values()) == {None}


def test_latest_carries_the_actual_once_the_day_is_scored(tmp_path, monkeypatch):
    import duckdb
    from fastapi.testclient import TestClient

    from tests.track_record_fixture import seed_into

    scored, pending = ledger_frames()
    path = tmp_path / "energy_hub.duckdb"
    conn = duckdb.connect(str(path))
    seed_into(conn, _build(scored, pending.iloc[0:0], pd.DataFrame()))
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


# ------------------------------------------------------------------ explanations
# Fixture explanation of fund_causal (tests/track_record_fixture.explain_block): per hour lags
# +2.0, wind 0.1 * (h - 12), adjust -0.5, base = median - sum. By hand over 24 hours:
# mean |wind| = (0.1 * (1 + ... + 12) + 0.1 * (0 + ... + 11)) / 24 = (7.8 + 6.6) / 24 = 0.6,
# mean wind = 0.1 * (-12) / 24 = -0.05.


def _imp(tables, subset, family, model="fund_causal"):
    t = tables["track_record_importance"]
    row = t[(t.model == model) & (t.subset == subset) & (t.family == family)]
    return None if row.empty else row.iloc[0]


def test_explain_table_one_row_per_hour_and_family_with_base(tables):
    ex = tables["track_record_explain"]
    assert set(ex["model"]) == {"fund_causal"}
    assert len(ex) == 26 * 24 * 4  # 25 scored + 1 pending day, base + 3 families
    day = ex[ex.delivery_day == date(2026, 12, 1)]
    h0 = day[day.ts_utc == day.ts_utc.min()].sort_values("family_idx")
    assert list(h0["family"]) == ["base", *FAMILIES] and list(h0["family_idx"]) == [-1, 0, 1, 2]
    # hour 0: median 50 + 2 = 52; contrib 2.0, -1.2, -0.5 -> base = 52 - 0.3 = 51.7
    assert list(h0["eur"]) == pytest.approx([51.7, 2.0, -1.2, -0.5])
    assert h0["issued_at"].iloc[0] == "2026-11-30T08:35:00Z"


def test_ledger_table_does_not_carry_the_explain_blob(tables):
    led = tables["track_record_ledger"]
    assert not led["prediction"].str.contains("explain").any()
    assert "explain" not in json.loads(led["prediction"].iloc[0])


def test_models_without_explain_are_silent_and_absent(tables):
    assert "naive_d1" not in set(tables["track_record_explain"]["model"])
    assert _explain_of({"ts_utc": ["a"], "taus": [0.5], "values": [[1.0]]}) == (None, "")


def test_importance_all_by_hand(tables):
    assert _imp(tables, "all", "lags")["mean_abs_eur"] == pytest.approx(2.0)
    wind = _imp(tables, "all", "wind")
    assert wind["mean_abs_eur"] == pytest.approx(0.6) and wind["mean_eur"] == pytest.approx(-0.05)
    assert wind["n_hours"] == 20 * 24
    adj = _imp(tables, "all", "adjust")
    assert adj["mean_abs_eur"] == pytest.approx(0.5) and adj["mean_eur"] == pytest.approx(-0.5)
    assert set(tables["track_record_importance"]["model"]) == {"fund_causal"}


def test_importance_subset_hours_by_hand(tables):
    """June 2025: Sun 1 and 8, Sat 7, Whit Monday 9 (holiday), Mon-Fri 2-6 and Tue 10 working,
    Mon 2 (after the Ascension bridge run), Fri 6 and Tue 10 are next to a holiday run. June 2026: Mon 1 - Wed 10 with Sat 6, Sun 7."""
    n = lambda s: int(_imp(tables, s, "lags")["n_hours"])  # noqa: E731
    assert n("all") == 480
    assert n("working") == 14 * 24 and n("saturday") == 2 * 24 and n("sunday") == 3 * 24
    assert n("holiday") == 24 and n("next_to_holiday") == 3 * 24
    assert n("2025") == 240 and n("2026") == 240
    assert _imp(tables, "bridge", "lags") is None  # no bridge day: omitted, not zero
    assert _imp(tables, "negative", "lags") is None  # no negative price: omitted


def test_importance_scarcity_is_the_hours_above_the_cut_known_at_issue(tables):
    # cut 1.5 x 46 = 69, prices 50 + hour: hours 20 to 23 of each of the 20 days
    lags = _imp(tables, "scarcity", "lags")
    assert lags["n_hours"] == 4 * 20
    wind = _imp(tables, "scarcity", "wind")  # 0.1 x (8, 9, 10, 11)
    assert wind["mean_abs_eur"] == pytest.approx(0.95) and wind["mean_eur"] == pytest.approx(0.95)


def test_importance_scarcity_cut_follows_each_days_gas_cost():
    bt = backtest_frame()
    srmc = srmc_series(bt)
    srmc[srmc.index.str.startswith("2026")] = 100.0  # same prices, dear gas: no scarcity
    imp = build_tables(pd.DataFrame(), pd.DataFrame(), bt, srmc)["track_record_importance"]
    assert set(imp[imp.subset == "scarcity"]["n_hours"]) == {4 * 10}


def test_importance_negative_subset_and_year_order():
    scored, pending = ledger_frames()
    bt = backtest_frame()
    row = bt[(bt.model == "fund_causal") & (bt.series_id == "2025-06-02")].index[0]
    out = copy.deepcopy(bt.at[row, "outcome"])
    out["actual"] = [-5.0] + out["actual"][1:]  # one negative hour on a Monday
    bt.at[row, "outcome"] = out
    imp = _build(scored, pending, bt)["track_record_importance"]
    neg = imp[(imp.subset == "negative") & (imp.family == "wind")].iloc[0]
    assert neg["n_hours"] == 1
    assert neg["mean_eur"] == pytest.approx(-1.2) and neg["mean_abs_eur"] == pytest.approx(1.2)
    subs = list(dict.fromkeys(imp["subset"]))
    assert subs == [
        "all",
        "working",
        "saturday",
        "sunday",
        "holiday",
        "next_to_holiday",
        "scarcity",
        "negative",
        "2025",
        "2026",
    ]


def _day25(base: float = 50.0) -> dict:
    """The 25-hour fall-back day 2026-10-25 (a Sunday): 22:00Z the day before to 22:00Z."""
    ts = [
        (pd.Timestamp("2026-10-24T22:00:00Z") + pd.Timedelta(hours=h)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        for h in range(25)
    ]
    pred = prediction(date(2026, 10, 25), 0.0)
    pred["ts_utc"] = ts
    pred["values"] = [[base + 1.5 + 5 * (t - 0.5) for t in pred["taus"]] for _ in range(25)]
    pred["explain"] = {
        "unit": "EUR/MWh",
        "level": 0.5,
        "families": ["lags", "adjust"],
        "base": [base] * 25,
        "contrib": [[2.0, -0.5] for _ in range(25)],
    }
    return pred


def _single_row_frames(pred: dict, day: str, model: str = "fund_causal"):
    row = {
        "ledger_id": 1,
        "issued_at": pd.Timestamp("2026-10-24T08:35:00Z"),
        "model": model,
        "model_version": "0.1.0",
        "series_id": day,
        "project": "forecast-desk",
        "target": "da_price",
        "horizon": "D+1",
        "subject": "DE-LU",
        "prediction": pred,
        "outcome": {
            "status": "observed",
            "ts_utc": pred["ts_utc"],
            "actual": [50.0] * len(pred["ts_utc"]),
        },
        "scored_at": pd.Timestamp("2026-10-25T12:00:00Z"),
    }
    return pd.DataFrame([row]), pd.DataFrame()


def test_25_hour_day_explain_and_importance_by_hand():
    pred = _day25()
    scored, pending = _single_row_frames(pred, "2026-10-25")
    bt = scored.assign(run_id="r", code_hash="h", assumptions=[{}])
    t = _build(scored, pending, bt)
    ex = t["track_record_explain"]
    assert len(ex) == 25 * 3 and ex["ts_utc"].nunique() == 25
    assert ex[ex.family == "base"]["eur"].eq(50.0).all()
    # base 50 + 2.0 - 0.5 = 51.5 = issued median in each of the 25 hours
    imp = t["track_record_importance"].set_index(["subset", "family"])
    assert imp.loc[("all", "lags"), "n_hours"] == 25
    assert imp.loc[("sunday", "lags"), "n_hours"] == 25  # the whole local day, 25 hours
    assert imp.loc[("all", "adjust"), "mean_eur"] == pytest.approx(-0.5)
    assert ("working", "lags") not in imp.index


def _logged(fn):
    msgs = []
    sink = logger.add(lambda m: msgs.append(str(m)), level="WARNING")
    try:
        return fn(), msgs
    finally:
        logger.remove(sink)


@pytest.mark.parametrize(
    "mutate, why",
    [
        (
            lambda p: p["explain"]["base"].__setitem__(3, p["explain"]["base"][3] + 0.05),
            "invariant",
        ),
        (lambda p: p["explain"].update(base=p["explain"]["base"][:-1]), "misaligned"),
        (lambda p: p["explain"]["contrib"][2].pop(), "malformed"),
        (lambda p: p["explain"].update(level=0.5123), "level"),
        (lambda p: p["explain"].update(unit="EUR/kWh"), "unit"),
        (lambda p: p["explain"]["base"].__setitem__(0, float("nan")), "non-finite"),
        (lambda p: p["explain"].update(families=["lags", "lags", "adjust"]), "family"),
    ],
)
def test_broken_explanation_is_dropped_with_a_warning(mutate, why):
    pred = _day25()
    mutate(pred)
    scored, pending = _single_row_frames(pred, "2026-10-25")
    t, msgs = _logged(lambda: _build(scored, pending, pd.DataFrame()))
    assert t["track_record_explain"].empty
    assert any("dropped explanation" in m and why in m for m in msgs), msgs
    assert len(t["track_record_ledger"]) == 1  # the forecast itself still shows


def test_explanation_within_the_rounding_tolerance_is_kept():
    pred = _day25()
    pred["explain"]["base"][0] += 0.009
    assert EXPLAIN_TOL >= 0.01
    assert _explain_of(pred)[0] is not None


def test_importance_drops_a_misaligned_backtest_row_with_a_warning():
    pred = _day25()
    scored, pending = _single_row_frames(pred, "2026-10-25")
    bt = scored.assign(run_id="r", code_hash="h", assumptions=[{}])
    bt.at[0, "outcome"] = {**bt.at[0, "outcome"], "ts_utc": pred["ts_utc"][::-1]}
    t, msgs = _logged(lambda: _build(scored.iloc[0:0], pending, bt))
    assert t["track_record_importance"].empty
    assert any("dropped 1 backtest explanation" in m for m in msgs), msgs


# ------------------------------------------------------------------ endpoints


def test_explain_defaults_to_the_latest_explained_day(client):
    r = client.get("/api/track-record/explain")
    assert r.status_code == 200
    b = r.json()
    assert b["model"] == "fund_causal" and b["unit"] == "EUR/MWh"
    assert b["day"] == (date(2026, 12, 1) + timedelta(days=26)).isoformat()  # the pending day
    assert b["families"] == FAMILIES and len(b["hours"]) == 24
    assert b["issued_at"].endswith("T08:35:00Z")
    h0 = b["hours"][0]
    assert h0["contrib"] == pytest.approx([2.0, -1.2, -0.5])
    assert h0["forecast"] == pytest.approx(52.0) and h0["base"] == pytest.approx(51.7)
    assert [m["model"] for m in b["available"]] == ["fund_causal"]
    assert len(b["available"][0]["days"]) == 26
    assert b["available"][0]["days"][0] == b["day"]


def _client_with_blend(tmp_path, monkeypatch, mutate=lambda p: None):
    """A ledger whose pending day also has a ``blend_wx_hb`` row (fund_causal's, with weights)."""
    import copy

    import duckdb
    from fastapi.testclient import TestClient

    from tests.track_record_fixture import seed_into

    scored, pending = ledger_frames()
    row = pending[pending["model"] == "fund_causal"].iloc[0].copy()
    pred = copy.deepcopy(row["prediction"])
    w = [[0.2, 0.8] if h < 12 else [0.5, 0.5] for h in range(24)]
    pred["blend"] = {"components": ["gbm_wx_cal", "gbm_wx_q_cal_xs"], "median_weights": w}
    mutate(pred)
    row["model"], row["prediction"], row["ledger_id"] = "blend_wx_hb", pred, 9999
    pending = pd.concat([pending, row.to_frame().T], ignore_index=True)
    path = tmp_path / "energy_hub.duckdb"
    conn = duckdb.connect(str(path))
    seed_into(conn, _build(scored, pending, pd.DataFrame()))
    conn.close()
    monkeypatch.setenv("ENERGY_DB", str(path))
    from app.main import app

    return TestClient(app)


def test_explain_defaults_to_the_blend_and_serves_its_weights(tmp_path, monkeypatch):
    with _client_with_blend(tmp_path, monkeypatch) as c:
        b = c.get("/api/track-record/explain").json()
        single = c.get("/api/track-record/explain", params={"model": "fund_causal"}).json()
    assert b["model"] == "blend_wx_hb" and len(b["hours"]) == 24
    assert b["blend"]["components"] == ["gbm_wx_cal", "gbm_wx_q_cal_xs"]
    assert b["blend"]["weights"][11] == [0.2, 0.8] and b["blend"]["weights"][12] == [0.5, 0.5]
    assert single["blend"] is None


def test_explain_drops_weights_that_do_not_cover_every_hour(tmp_path, monkeypatch):
    def short(p):
        p["blend"]["median_weights"].pop()

    with _client_with_blend(tmp_path, monkeypatch, short) as c:
        b = c.get("/api/track-record/explain").json()
    assert b["model"] == "blend_wx_hb" and len(b["hours"]) == 24 and b["blend"] is None


def test_explain_explicit_day_and_hour_order(client):
    b = client.get(
        "/api/track-record/explain", params={"model": "fund_causal", "day": "2026-12-03"}
    ).json()
    assert b["day"] == "2026-12-03"
    assert [h["ts_utc"] for h in b["hours"]] == sorted(h["ts_utc"] for h in b["hours"])
    assert [round(h["forecast"], 6) for h in b["hours"]] == [52.0 + i for i in range(24)]


def test_explain_404s(client):
    assert client.get("/api/track-record/explain", params={"model": "nope"}).status_code == 404
    r = client.get("/api/track-record/explain", params={"day": "2020-01-01"})
    assert r.status_code == 404 and "2026-12-03" in r.json()["detail"]
    r = client.get("/api/track-record/explain", params={"model": "naive_d1", "day": "2026-12-03"})
    assert r.status_code == 404


def test_explain_known_model_without_explanation_is_an_empty_200(client):
    b = client.get("/api/track-record/explain", params={"model": "naive_d1"}).json()
    assert b["model"] == "naive_d1" and b["hours"] == [] and b["day"] is None
    assert [m["model"] for m in b["available"]] == ["fund_causal"]


def test_explain_empty_ledger_is_an_empty_200(empty_client):
    r = empty_client.get("/api/track-record/explain")
    assert r.status_code == 200
    b = r.json()
    assert b["model"] is None and b["day"] is None and b["hours"] == [] and b["available"] == []
    assert (
        empty_client.get("/api/track-record/explain", params={"day": "2026-12-03"}).status_code
        == 404
    )


def test_explain_and_importance_survive_a_database_without_the_tables(tmp_path, monkeypatch):
    import duckdb
    from fastapi.testclient import TestClient

    path = tmp_path / "energy_hub.duckdb"
    duckdb.connect(str(path)).close()
    monkeypatch.setenv("ENERGY_DB", str(path))
    from app.main import app

    with TestClient(app) as c:
        b = c.get("/api/track-record/explain").json()
        assert b["hours"] == [] and b["available"] == [] and b["model"] is None
        i = c.get("/api/track-record/importance").json()
        assert i["subsets"] == [] and i["available"] == [] and i["model"] is None


def test_importance_endpoint_by_hand(client):
    b = client.get("/api/track-record/importance").json()
    assert b["model"] == "fund_causal" and b["available"] == ["fund_causal"]
    assert b["families"] == FAMILIES
    subs = {s["subset"]: s for s in b["subsets"]}
    assert [s["subset"] for s in b["subsets"]][:2] == ["all", "working"]
    assert [s["subset"] for s in b["subsets"]][-2:] == ["2025", "2026"]
    assert "bridge" not in subs and "negative" not in subs
    assert subs["all"]["n_hours"] == 480 and subs["holiday"]["n_hours"] == 24
    rows = {r["family"]: r for r in subs["all"]["rows"]}
    assert [r["family"] for r in subs["all"]["rows"]] == FAMILIES
    assert rows["wind"]["mean_abs_eur"] == pytest.approx(0.6)
    assert rows["wind"]["mean_eur"] == pytest.approx(-0.05)


def test_importance_404_and_known_model_without_table_is_empty(client):
    assert client.get("/api/track-record/importance", params={"model": "nope"}).status_code == 404
    b = client.get("/api/track-record/importance", params={"model": "naive_d1"}).json()
    assert b["model"] == "naive_d1" and b["subsets"] == []


def test_importance_is_served_before_any_live_forecast(empty_client):
    # no live forecast yet, but the stored backtest is explained: importance is still served
    e = empty_client.get("/api/track-record/importance").json()
    assert e["model"] == "fund_causal" and e["subsets"][0]["n_hours"] == 480


def test_no_existing_endpoint_ships_the_explain_blob(client):
    for url in ("days", "latest", "summary"):
        r = client.get(f"/api/track-record/{url}")
        assert "explain" not in r.text and "contrib" not in r.text, url
