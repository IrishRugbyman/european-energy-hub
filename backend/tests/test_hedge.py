"""Unit tests for analytics/hedge.py: calendar, index selection, policy costs, backtest."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest
from analytics.hedge import (
    add_months,
    business_days_before,
    ladder_cost,
    monthly_index,
    policy_grid,
    run_backtest,
    settlement_on_or_after,
    ttf_month_expiry,
)


def _s(values: dict[date, float]) -> pd.Series:
    return pd.Series(values, dtype=float).sort_index()


# ---------------------------------------------------------------- calendar


@pytest.mark.parametrize(
    ("delivery", "expiry"),
    [
        # last stored settlements of real contracts
        (date(2022, 12, 1), date(2022, 11, 29)),  # DEC-22, Thursday delivery start
        (date(2023, 1, 1), date(2022, 12, 29)),  # JAN-23, over the weekend
        (date(2026, 9, 1), date(2026, 8, 27)),  # SEP-26, 31 Aug bank holiday skipped
        (date(2026, 4, 1), date(2026, 3, 30)),  # APR-26
    ],
)
def test_ttf_month_expiry_matches_ice_last_trading_day(delivery, expiry):
    assert ttf_month_expiry(delivery) == expiry


def test_business_days_before_skips_christmas_and_boxing_day():
    # 2025-12-29 (Mon) -> previous business days: 24 Dec (Wed), 23 Dec (Tue)
    assert business_days_before(date(2025, 12, 29), 1) == date(2025, 12, 24)
    assert business_days_before(date(2025, 12, 29), 2) == date(2025, 12, 23)


@pytest.mark.parametrize(
    ("d", "n", "out"),
    [
        (date(2023, 1, 15), -1, date(2022, 12, 1)),
        (date(2023, 1, 1), -24, date(2021, 1, 1)),
        (date(2022, 12, 31), 1, date(2023, 1, 1)),
        (date(2023, 5, 9), 0, date(2023, 5, 1)),
    ],
)
def test_add_months_crosses_year_boundaries(d, n, out):
    assert add_months(d, n) == out


# ---------------------------------------------------------------- prices


def test_monthly_index_takes_the_curve_on_expiry():
    expiry = date(2022, 12, 29)
    contract = _s({date(2022, 12, 28): 90.0, expiry: 83.83, date(2023, 1, 5): 10.0})
    assert monthly_index(contract, expiry, _s({expiry: 1.0})) == 83.83


def test_monthly_index_falls_back_to_front_history_on_expiry():
    expiry = date(2026, 2, 26)
    stale_curve = _s({date(2026, 2, 2): 30.0})  # MAR-26 stops three weeks early
    front = _s({expiry: 31.5})
    assert monthly_index(stale_curve, expiry, front) == 31.5


def test_monthly_index_accepts_a_print_one_business_day_early():
    expiry = date(2026, 8, 27)
    contract = _s({date(2026, 8, 26): 65.626})
    assert monthly_index(contract, expiry, _s({})) == 65.626


def test_monthly_index_rejects_stale_and_post_expiry_prints():
    expiry = date(2026, 2, 26)
    contract = _s({date(2026, 2, 2): 30.0, date(2026, 3, 10): 40.0})
    assert monthly_index(contract, expiry, _s({})) is None


def test_settlement_on_or_after_finds_first_print_in_window():
    s = _s({date(2022, 10, 3): 179.125, date(2022, 10, 4): 170.0})
    assert settlement_on_or_after(s, date(2022, 10, 1), date(2023, 1, 1)) == (
        date(2022, 10, 3),
        179.125,
    )


def test_settlement_on_or_after_never_trades_on_or_after_the_limit():
    expiry = date(2022, 12, 29)
    s = _s({expiry: 83.83, expiry + timedelta(days=1): 80.0})
    # limit is expiry + 1: the expiry day itself is tradable, the day after is not
    assert settlement_on_or_after(s, expiry, expiry + timedelta(days=1)) == (expiry, 83.83)
    assert settlement_on_or_after(s, expiry + timedelta(days=1), expiry + timedelta(days=1)) is None


def test_settlement_on_or_after_returns_none_outside_search_window():
    s = _s({date(2022, 10, 20): 100.0})
    assert settlement_on_or_after(s, date(2022, 10, 1), date(2023, 1, 1)) is None


# ---------------------------------------------------------------- policy costs


def test_ladder_cost_blends_tranches_and_index():
    assert ladder_cost([179.125, 123.421, 139.258], 83.83, 1.0) == pytest.approx(147.268)
    assert ladder_cost([179.125, 123.421, 139.258], 83.83, 0.5) == pytest.approx(115.549)


def test_ladder_cost_zero_ratio_is_spot():
    assert ladder_cost([], 42.0, 0.0) == 42.0


def test_ladder_cost_hedged_month_without_tranches_raises():
    with pytest.raises(ValueError):
        ladder_cost([], 42.0, 0.5)


def test_policy_grid_keys_are_unique_and_ratios_bounded():
    grid = policy_grid()
    assert len({p.key for p in grid}) == len(grid)
    assert all(0.0 <= p.ratio <= 1.0 for p in grid)
    assert grid[0].key == "spot"


# ---------------------------------------------------------------- backtest


def _one_month_curve() -> tuple[pd.DataFrame, pd.Series, date]:
    """JAN-23 settles 100 on every business day of 2021-2022 and 80 on expiry; CAL-23 is 90."""
    expiry = ttf_month_expiry(date(2023, 1, 1))
    rows = []
    d = date(2021, 1, 1)
    while d <= expiry:
        if d.weekday() < 5:
            rows.append((d, "JAN-23", 80.0 if d == expiry else 100.0))
            rows.append((d, "CAL-23", 90.0))
        d += timedelta(days=1)
    curve = pd.DataFrame(rows, columns=["price_date", "contract", "settlement"])
    return curve, pd.Series(dtype=float), expiry


def test_run_backtest_one_month_costs_by_hand():
    curve, front, last = _one_month_curve()
    out = run_backtest(curve, front, last)
    m = out["hedge_monthly"].set_index("policy")
    assert list(out["hedge_monthly"]["delivery_month"].unique()) == [date(2023, 1, 1)]
    assert m.loc["spot", "cost"] == pytest.approx(80.0)
    for h in (3, 6, 12, 18, 24):
        assert m.loc[f"ladder_{h}_100", "cost"] == pytest.approx(100.0)
        assert m.loc[f"ladder_{h}_50", "cost"] == pytest.approx(90.0)
    assert m.loc["budget_100", "cost"] == pytest.approx(90.0)
    assert m.loc["budget_50", "cost"] == pytest.approx(85.0)
    s = out["hedge_summary"].set_index("policy")
    assert s.loc["ladder_24_100", "vs_spot"] == pytest.approx(20.0)
    assert s.loc["spot", "vs_spot"] == pytest.approx(0.0)


def test_run_backtest_tranche_shares_sum_to_the_hedge_ratio():
    curve, front, last = _one_month_curve()
    p = run_backtest(curve, front, last)["hedge_purchases"]
    shares = p.groupby(["policy", "delivery_month"])["share"].sum()
    for key, total in shares.items():
        ratio = int(key[0].rsplit("_", 1)[1]) / 100
        assert total == pytest.approx(ratio)
    # a 24-month ladder buys on 24 distinct dates, all before expiry
    l24 = p[p["policy"] == "ladder_24_100"]
    assert l24["trade_date"].nunique() == 24
    assert (l24["trade_date"] <= last).all()


def test_run_backtest_partial_year_is_not_a_budget_year():
    curve, front, last = _one_month_curve()
    out = run_backtest(curve, front, last)
    # one delivered month of 2023: no full year, so no distance-to-budget statistic
    assert out["hedge_summary"]["max_year_vs_budget"].isna().all()


def test_run_backtest_missing_tranche_raises_rather_than_shrinks_the_hedge():
    curve, front, last = _one_month_curve()
    gap = (curve["price_date"] >= date(2022, 6, 1)) & (curve["price_date"] < date(2022, 7, 1))
    with pytest.raises(ValueError, match="no JAN-23 settlement"):
        run_backtest(curve[~(gap & (curve["contract"] == "JAN-23"))], front, last)
