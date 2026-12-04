"""Integration tests for /api/hedge and /api/hedge/purchases against the seeded fixture DB.

The fixture curve (conftest.hedge_fixture_curve): month m of 2023 settles 100 + m on every
business day before its expiry and 80 on expiry; CAL-23 is 90. Expected values below are
worked out by hand from that, not from the code under test.
"""

from __future__ import annotations

import calendar

import pytest

DAYS = [calendar.monthrange(2023, m)[1] for m in range(1, 13)]


def test_hedge_returns_every_policy_and_twelve_months(client):
    r = client.get("/api/hedge")
    assert r.status_code == 200
    body = r.json()
    keys = [p["policy"] for p in body["policies"]]
    assert keys[0] == "spot" and len(keys) == len(set(keys)) == 19
    assert [m["delivery_month"] for m in body["months"]] == [
        f"2023-{m:02d}-01" for m in range(1, 13)
    ]


def test_hedge_monthly_costs_by_hand(client):
    months = {m["delivery_month"]: m for m in client.get("/api/hedge").json()["months"]}
    mar = months["2023-03-01"]
    assert mar["spot"] == pytest.approx(80.0)
    assert mar["budget"] == pytest.approx(90.0)
    assert mar["costs"]["spot"] == pytest.approx(80.0)
    assert mar["costs"]["ladder_24_100"] == pytest.approx(103.0)
    assert mar["costs"]["ladder_12_50"] == pytest.approx((103.0 + 80.0) / 2)
    assert mar["costs"]["budget_75"] == pytest.approx(0.75 * 90 + 0.25 * 80)


def test_hedge_year_is_volume_weighted_by_days(client):
    years = client.get("/api/hedge").json()["years"]
    assert [y["year"] for y in years] == [2023]
    expected = sum(d * (100 + m) for m, d in enumerate(DAYS, start=1)) / sum(DAYS)
    assert years[0]["costs"]["ladder_6_100"] == pytest.approx(expected, abs=1e-3)
    assert years[0]["budget"] == pytest.approx(90.0)


def test_hedge_summary_vs_spot_and_budget_distance(client):
    pol = {p["policy"]: p for p in client.get("/api/hedge").json()["policies"]}
    expected = sum(d * (100 + m) for m, d in enumerate(DAYS, start=1)) / sum(DAYS)
    assert pol["ladder_3_100"]["vs_spot"] == pytest.approx(expected - 80.0, abs=1e-3)
    assert pol["budget_100"]["max_year_vs_budget"] == pytest.approx(0.0, abs=1e-6)
    assert pol["spot"]["max_year_vs_budget"] == pytest.approx(10.0, abs=1e-4)
    assert pol["spot"]["std_cost"] == pytest.approx(0.0, abs=1e-6)


def test_hedge_purchases_ladder_twelve_tranches(client):
    r = client.get(
        "/api/hedge/purchases", params={"policy": "ladder_12_100", "delivery_month": "2023-03-01"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["spot"] == pytest.approx(80.0)
    assert len(body["purchases"]) == 12
    assert sum(p["share"] for p in body["purchases"]) == pytest.approx(1.0)
    dates = [p["trade_date"] for p in body["purchases"]]
    assert dates == sorted(dates) and dates[0].startswith("2022-03")
    assert all(p["price"] == pytest.approx(103.0) for p in body["purchases"])


def test_hedge_purchases_spot_policy_has_none(client):
    r = client.get(
        "/api/hedge/purchases", params={"policy": "spot", "delivery_month": "2023-03-01"}
    )
    assert r.status_code == 200
    assert r.json()["purchases"] == []


def test_hedge_purchases_unknown_policy_404(client):
    r = client.get(
        "/api/hedge/purchases", params={"policy": "ladder_99_100", "delivery_month": "2023-03-01"}
    )
    assert r.status_code == 404


def test_hedge_purchases_month_outside_backtest_404(client):
    r = client.get(
        "/api/hedge/purchases", params={"policy": "spot", "delivery_month": "2030-01-01"}
    )
    assert r.status_code == 404


def test_hedge_purchases_rejects_malformed_month(client):
    r = client.get(
        "/api/hedge/purchases", params={"policy": "spot", "delivery_month": "2023-03-15"}
    )
    assert r.status_code == 422


def test_hedge_empty_db_returns_empty_body(client, monkeypatch):
    import pandas as pd
    from app import db

    monkeypatch.setattr(db, "query", lambda *a, **k: pd.DataFrame())
    r = client.get("/api/hedge")
    assert r.status_code == 200
    assert r.json()["policies"] == [] and r.json()["months"] == []
