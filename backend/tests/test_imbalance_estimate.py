"""Estimated imbalance price: the gap table, the days still unsettled, the recorder's file."""

from datetime import date

import pandas as pd
import pytest
from analytics.imbalance_estimate import gap_table, read_latest, unsettled_days


def _quarters(start, values):
    return pd.Series(
        [float(v) for v in values], index=pd.date_range(start, periods=len(values), freq="15min")
    )


def test_gap_table_measures_absolute_gaps_where_both_prices_exist():
    est = _quarters("2026-06-01", [10, 20, -30, 99])
    settled = _quarters("2026-06-01", [11, 17, -35])  # the fourth quarter-hour is not settled
    got = gap_table(est, settled).set_index("scope").loc["all"]
    assert (got["n"], got["median_gap"], got["mean_gap"], got["max_gap"]) == (3, 3, 3, 5)
    assert got["mean_settled"] == pytest.approx(-2.33)


def test_gap_table_dear_rows_are_the_dearest_by_settled_price():
    settled = _quarters("2026-06-01", range(200))
    est = settled.copy()
    est.iloc[-1] += 40  # the dearest quarter-hour
    est.iloc[0] += 900  # the cheapest: must not enter
    got = gap_table(est, settled).set_index("scope").loc["dear"]
    assert (got["n"], got["max_gap"]) == (2, 40)


def test_gap_table_puts_new_year_night_in_the_local_year():
    est = _quarters("2025-12-31 22:45", [1, 1])  # 23:45 and 00:00 in Berlin
    got = gap_table(est, est)
    assert got[got["scope"] == "all"]["year"].tolist() == [2025, 2026]


def test_gap_table_without_common_quarters_is_empty():
    assert gap_table(_quarters("2026-06-01", [1]), _quarters("2026-07-01", [1])).empty


def test_unsettled_days_start_after_the_last_settled_local_day():
    # 22:45 UTC on 30 November is 23:45 in Berlin; the next quarter-hour is 1 December
    est = _quarters("2026-11-30 22:45", [500, 10, 20])
    got = unsettled_days(est, date(2026, 11, 30))
    assert got.to_dict("records") == [{"price_date": date(2026, 12, 1), "mean_eur": 15.0, "n": 2}]


@pytest.mark.parametrize("start,n", [("2026-03-28 23:00", 92), ("2026-10-24 22:00", 100)])
def test_unsettled_days_hold_a_whole_clock_change_day(start, n):
    got = unsettled_days(_quarters(start, [1] * (n + 1)), date(2026, 1, 1))
    assert got["n"].tolist() == [n, 1]


def test_read_latest_reads_the_recorders_file(tmp_path):
    f = tmp_path / "x.json"
    f.write_text(
        '{"polled_at": "2027-01-02T12:04:15Z", "rows": [["2027-01-02T11:15:00Z", 204.73, 0]]}'
    )
    assert read_latest(f) == {
        "polled_at": "2027-01-02T12:04:15Z",
        "rows": [("2027-01-02T11:15:00Z", 204.73, 0)],
    }


@pytest.mark.parametrize("content", [None, "", "{}", '{"polled_at": "x", "rows": [[1]]}'])
def test_read_latest_without_a_usable_file_is_none(tmp_path, content):
    f = tmp_path / "x.json"
    if content is not None:
        f.write_text(content)
    assert read_latest(f) is None
