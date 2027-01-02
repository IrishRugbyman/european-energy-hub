"""An hour a source has not published yet is unknown, not 0 MW.

The database holds no zeros (the fetcher drops them), so an absent row is either a real zero
(solar at night, a plant that is off) or an hour that is not published. The cases below are the
shapes seen in market_data in December 2026.
"""

import pandas as pd
import pytest
from analytics import generation
from analytics.generation import (
    Gap,
    _build_generation_latest_from_daily,
    _build_nuclear_lag,
    _judge_rows,
    _long_gap_starts,
    _pivot_and_merge_wind,
    _wind_solar_forecast,
)

START = pd.Timestamp("2026-12-10 00:00")
HOURS = 24 * 10


def _long(series: dict[str, list[float | None]], zone="DE-LU", start=START, freq="h"):
    """Long rows as stored: a None is a row that does not exist."""
    rows = [
        (zone, ts, tech, mw)
        for tech, values in series.items()
        for ts, mw in zip(pd.date_range(start, periods=len(values), freq=freq), values, strict=True)
        if mw is not None
    ]
    return pd.DataFrame(rows, columns=["zone", "ts", "tech", "mw"])


def _day_only(hours: int, mw: float) -> list[float | None]:
    """Solar as most zones store it: no row at night."""
    return [mw if 8 <= h % 24 < 16 else None for h in range(hours)]


def test_pivot_wind_stops_before_the_other_fuels_is_unknown_not_zero():
    wind = [37000.0] * (HOURS - 5) + [None] * 5
    wide = _pivot_and_merge_wind(_long({"gas": [9000.0] * HOURS, "wind_onshore": wind}), "ts")
    assert wide["wind"].iloc[-6] == 37000.0
    assert wide["wind"].iloc[-5:].isna().all()
    assert wide["total_mw"].iloc[-5:].isna().all()
    assert wide["renewable_pct"].iloc[-5:].isna().all()
    assert wide["gas"].iloc[-1] == 9000.0


def test_pivot_offshore_missing_alone_makes_wind_unknown():
    wide = _pivot_and_merge_wind(
        _long(
            {
                "gas": [9000.0] * HOURS,
                "wind_onshore": [30000.0] * HOURS,
                "wind_offshore": [7000.0] * (HOURS - 2) + [None] * 2,
            }
        ),
        "ts",
    )
    assert wide["wind"].iloc[-3] == 37000.0
    assert wide["wind"].iloc[-2:].isna().all()


def test_pivot_solar_night_without_rows_stays_zero():
    wide = _pivot_and_merge_wind(
        _long({"gas": [9000.0] * HOURS, "solar": _day_only(HOURS, 3000.0)}), "ts"
    )
    assert wide["solar"].notna().all()
    assert wide["solar"].iloc[0] == 0.0
    assert wide["total_mw"].iloc[0] == 9000.0


def test_pivot_solar_reported_at_night_then_absent_a_whole_day_is_unknown():
    """DE-LU stores tiny night values, so its last value before the gap says nothing."""
    solar = [2000.0 if 8 <= h % 24 < 16 else 0.001 for h in range(HOURS - 24)] + [None] * 24
    wide = _pivot_and_merge_wind(_long({"gas": [9000.0] * HOURS, "solar": solar}), "ts")
    assert wide["solar"].iloc[-24:].isna().all()
    assert wide["solar"].iloc[-25] == pytest.approx(0.0, abs=0.1)


def test_pivot_plant_off_for_more_than_three_days_is_zero():
    coal = [400.0] * (HOURS - 80) + [None] * 80
    wide = _pivot_and_merge_wind(_long({"gas": [9000.0] * HOURS, "coal": coal}), "ts")
    assert (wide["coal"].iloc[-80:] == 0.0).all()
    assert wide["total_mw"].iloc[-1] == 9000.0


@pytest.mark.parametrize("tech", ["wind_onshore", "solar"])
def test_pivot_wind_or_solar_missing_for_twelve_days_stays_unknown_until_it_returns(tech):
    """DE-LU from 27 Dec 2026: past three days, then past the week looked back on, it read 0 MW."""
    out = 24 * 12
    values = [5000.0] * HOURS + [None] * out + [4000.0] * 24
    wide = _pivot_and_merge_wind(_long({"gas": [9000.0] * len(values), tech: values}), "ts")
    fuel = tech.split("_")[0]
    assert wide[fuel].iloc[HOURS : HOURS + out].isna().all()
    assert wide["total_mw"].iloc[HOURS : HOURS + out].isna().all()
    assert (wide[fuel].iloc[-24:] == 4000.0).all()
    assert wide[fuel].iloc[:HOURS].notna().all()


def test_pivot_wind_gone_for_days_after_a_few_missing_rows_is_unknown():
    """XK, 19 Oct 2021: rows in 94.6% of the hours of the week before, then none for a month."""
    wind = [60.0 if h % 15 else None for h in range(HOURS)] + [None] * 24 * 12
    wide = _pivot_and_merge_wind(_long({"gas": [900.0] * len(wind), "wind_onshore": wind}), "ts")
    assert wide["wind"].iloc[HOURS:].isna().all()


@pytest.mark.parametrize(("zone", "unknown"), [("XK", False), ("RS", True)])
def test_pivot_zone_that_stopped_reporting_wind_for_good_is_zero(zone, unknown):
    wind = [60.0] * HOURS + [None] * 24 * 12
    start = pd.Timestamp("2023-03-28 12:00") - pd.Timedelta(hours=HOURS)
    long = _long({"coal": [700.0] * len(wind), "wind_onshore": wind}, zone=zone, start=start)
    wide = _pivot_and_merge_wind(long, "ts")
    assert pd.isna(wide["wind"].iloc[-1]) == unknown
    assert pd.isna(wide["total_mw"].iloc[-1]) == unknown


def test_pivot_output_that_ramped_down_first_is_zero():
    """NL coal, 26 Dec 2026: 175 MW from a usual 2400, then no rows for half a day."""
    coal = [2400.0] * (HOURS - 14) + [900.0, 175.0] + [None] * 12
    wide = _pivot_and_merge_wind(_long({"gas": [3000.0] * HOURS, "coal": coal}), "ts")
    assert (wide["coal"].iloc[-12:] == 0.0).all()
    assert wide["total_mw"].iloc[-1] == 3000.0


def test_pivot_daylight_only_solar_missing_at_midday_is_unknown():
    solar = _day_only(HOURS, 3000.0)
    solar[-24:] = [None] * 24
    wide = _pivot_and_merge_wind(_long({"gas": [9000.0] * HOURS, "solar": solar}), "ts")
    assert wide["solar"].iloc[-10:].isna().all()
    assert (wide["solar"].iloc[-48:-40] == 0.0).all()


def test_pivot_short_hole_inside_the_series_is_unknown():
    wind = [2000.0] * HOURS
    wind[200] = None
    wide = _pivot_and_merge_wind(_long({"gas": [900.0] * HOURS, "wind_onshore": wind}), "ts")
    assert pd.isna(wide["wind"].iloc[200])
    assert wide["wind"].iloc[[199, 201]].tolist() == [2000.0, 2000.0]


def test_pivot_tiny_fuel_missing_does_not_hide_the_total():
    oil = [3.0] * (HOURS - 4) + [None] * 4
    wide = _pivot_and_merge_wind(_long({"gas": [9000.0] * HOURS, "oil": oil}), "ts")
    assert wide["oil"].iloc[-1] == 0.0
    assert wide["total_mw"].iloc[-1] == 9000.0


def test_pivot_fuel_never_reported_is_zero():
    wide = _pivot_and_merge_wind(_long({"gas": [9000.0] * 48}), "ts")
    assert (wide["nuclear"] == 0.0).all()
    assert (wide["wind"] == 0.0).all()


def test_pivot_one_zone_gap_leaves_the_other_zone_alone():
    a = _long({"gas": [900.0] * HOURS, "wind_onshore": [500.0] * (HOURS - 3) + [None] * 3})
    b = _long({"gas": [900.0] * HOURS, "wind_onshore": [500.0] * HOURS}, zone="FR")
    wide = _pivot_and_merge_wind(pd.concat([a, b], ignore_index=True), "ts").set_index("zone")
    assert wide.loc["DE-LU", "wind"].isna().sum() == 3
    assert wide.loc["FR", "wind"].isna().sum() == 0


def _daily_long(share_last: float, days=20):
    dates = pd.date_range("2026-12-01", periods=days, freq="D").date
    rows = [("DE-LU", d, "gas", 9000.0, 96, 8000.0) for d in dates]
    rows += [("DE-LU", d, "solar", 1400.0, 96, 0.01) for d in dates[:-1]]
    if share_last > 0:
        rows.append(("DE-LU", dates[-1], "solar", 1400.0, int(96 * share_last), 0.01))
    return pd.DataFrame(rows, columns=["zone", "gen_date", "tech", "mw", "n", "low"])


def _all_unknown(gaps):
    return dict.fromkeys(gaps, True)


@pytest.mark.parametrize(("share", "known"), [(0.0, False), (0.5, False), (0.8, True)])
def test_pivot_daily_needs_three_quarters_of_the_usual_slots(share, known):
    long = _daily_long(share).replace({"tech": {"solar": "wind_onshore"}})
    wide = _pivot_and_merge_wind(long, "gen_date", probe=_all_unknown)
    assert wide["wind"].notna().iloc[-1] == known
    assert wide["total_mw"].notna().iloc[-1] == known


def test_pivot_daily_solar_missing_a_fifth_of_the_day_in_the_sun_is_unknown():
    wide = _pivot_and_merge_wind(_daily_long(0.8), "gen_date", probe=_all_unknown)
    assert pd.isna(wide["solar"].iloc[-1]) and pd.isna(wide["total_mw"].iloc[-1])


def test_pivot_daily_gap_judged_a_real_zero_is_zero():
    wide = _pivot_and_merge_wind(
        _daily_long(0.0), "gen_date", probe=lambda gaps: dict.fromkeys(gaps, False)
    )
    assert wide["solar"].iloc[-1] == 0.0
    assert wide["total_mw"].iloc[-1] == 9000.0


def test_pivot_daily_solar_without_night_rows_counts_the_night():
    """FR, 22 Dec 2026: 3482 MW over the 44 quarter hours stored, 1596 over the day."""
    long = _daily_long(1.0)
    long.loc[long["tech"] == "solar", ["mw", "n"]] = [3482.0, 44]
    wide = _pivot_and_merge_wind(long, "gen_date", probe=_all_unknown)
    assert wide["solar"].tolist() == [pytest.approx(3482 * 44 / 96, abs=0.05)] * len(wide)
    assert wide["total_mw"].iloc[-1] == pytest.approx(9000 + 3482 * 44 / 96, abs=0.05)


def test_pivot_daily_solar_same_output_same_average_with_or_without_night_rows():
    with_night = _daily_long(1.0)
    without = with_night.copy()
    solar = without["tech"] == "solar"
    without.loc[solar, ["mw", "n"]] = [1400.0 * 96 / 40, 40]
    a = _pivot_and_merge_wind(with_night, "gen_date", probe=_all_unknown)
    b = _pivot_and_merge_wind(without, "gen_date", probe=_all_unknown)
    assert a["renewable_pct"].tolist() == b["renewable_pct"].tolist()


@pytest.mark.parametrize(
    ("low", "expected"),
    [
        (7000.0, 9000.0),  # ran all day: the missing quarter was not published
        (20.0, 7125.0),  # had stopped: the missing slots (20 of 96) are zero
    ],
)
def test_pivot_daily_steady_fuel_with_a_hole(low, expected):
    long = _daily_long(1.0)
    long = pd.concat([long, long[long["tech"] == "gas"].assign(tech="coal")], ignore_index=True)
    last = (long["tech"] == "gas") & (long["gen_date"] == long["gen_date"].max())
    long.loc[last, ["n", "low"]] = [int(96 * 0.8), low]
    wide = _pivot_and_merge_wind(long, "gen_date", probe=_all_unknown)
    assert wide["gas"].iloc[-1] == pytest.approx(expected, rel=0.01)
    assert wide["gas"].iloc[-2] == 9000.0


def test_pivot_daily_solar_published_until_the_evening_counts_the_dark_hours():
    """DE-LU, 27 Dec 2026: published until 18:45, 2766 MW over those 76 quarter hours, 2190 over the day."""
    long = _daily_long(1.0)
    last = (long["tech"] == "solar") & (long["gen_date"] == long["gen_date"].max())
    long.loc[last, ["mw", "n"]] = [2766.2, 76]
    wide = _pivot_and_merge_wind(long, "gen_date", probe=lambda gaps: dict.fromkeys(gaps, False))
    assert wide["solar"].iloc[-1] == pytest.approx(2766.2 * 76 / 96, abs=0.05)
    assert wide["solar"].iloc[-2] == 1400.0


def test_pivot_daily_solar_day_ending_in_the_dark_is_known_before_an_empty_day():
    long = _daily_long(0.0)
    solar = long[long["tech"] == "solar"]
    long.loc[solar.index[-1], ["mw", "n"]] = [2766.2, 76]
    partial, empty = sorted(long["gen_date"].unique())[-2:]
    asked = []

    def probe(gaps):
        asked.extend((g.first, g.last) for g in gaps)
        return {g: g.first == pd.Timestamp(empty) for g in gaps}

    wide = _pivot_and_merge_wind(long, "gen_date", probe=probe)
    assert asked == [(pd.Timestamp(d), pd.Timestamp(d)) for d in (partial, empty)]
    assert wide["solar"].iloc[-2] == pytest.approx(2766.2 * 76 / 96, abs=0.05)
    assert pd.isna(wide["solar"].iloc[-1]) and pd.isna(wide["total_mw"].iloc[-1])


def test_pivot_daily_solar_missing_one_hour_keeps_the_average_of_the_others():
    long = _daily_long(1.0)
    last = (long["tech"] == "solar") & (long["gen_date"] == long["gen_date"].max())
    long.loc[last, "n"] = 92
    wide = _pivot_and_merge_wind(long, "gen_date", probe=_all_unknown)
    assert wide["solar"].iloc[-1] == 1400.0


def _solar_rows(until: str) -> pd.DataFrame:
    """Solar with night rows, sun from 07:00 to 17:00 UTC, stored from 26 Dec up to ``until``."""
    ts = pd.date_range("2026-12-26 00:00", until, freq="h", inclusive="left")
    return pd.DataFrame({"ts": ts, "mw": [5000.0 if 7 <= t.hour < 17 else 0.01 for t in ts]})


@pytest.mark.parametrize(
    ("until", "unknown"),
    [
        ("2026-12-27 18:00", False),  # only dark hours are missing
        ("2026-12-27 15:00", True),  # two hours of sun are missing, though midday is there
        ("2026-12-27 09:00", True),
    ],
)
def test_judge_daily_solar_hole_with_sun_the_day_before_is_unknown(until, unknown):
    day = pd.Timestamp("2026-12-27")
    gap = Gap("DE-LU", "solar", day, day, 1400.0, always_reports=True)
    assert _judge_rows(gap, _solar_rows(until)) is unknown


def test_judge_daily_solar_dim_afternoon_is_zero_in_a_zone_without_night_rows():
    """LT, 12 Oct 2023: no row after 16:00, as on any dark day; it had 4% of its output then the day before."""
    day = pd.Timestamp("2026-12-27")
    rows = _solar_rows("2026-12-27 15:00")
    assert _judge_rows(Gap("LT", "solar", day, day, 50.0), rows[rows["mw"] > 1]) is False


def _rows(start: str, values: list[float]):
    return pd.DataFrame({"ts": pd.date_range(start, periods=len(values), freq="h"), "mw": values})


@pytest.mark.parametrize(("last_mw", "unknown"), [(30000.0, True), (150.0, False)])
def test_judge_daily_gap_looks_at_the_output_just_before_it(last_mw, unknown):
    day = pd.Timestamp("2026-12-27")
    rows = _rows("2026-12-25 23:00", [20000.0] * 29 + [last_mw])  # stops at 05:00 CET
    assert _judge_rows(Gap("DE-LU", "wind_onshore", day, day, 19000.0), rows) is unknown


@pytest.mark.parametrize(("days", "unknown"), [(2, False), (5, True)])
def test_judge_daily_wind_hole_of_days_is_unknown_even_after_a_calm_hour(days, unknown):
    first = pd.Timestamp("2026-12-27")
    last = first + pd.Timedelta(days=days - 1)
    rows = _rows("2026-12-25 23:00", [20000.0] * 23 + [150.0])  # a calm last hour before the day
    assert _judge_rows(Gap("DE-LU", "wind_onshore", first, last, 19000.0), rows) is unknown


@pytest.mark.parametrize("day", ["2026-03-29", "2026-10-25", "2026-12-27"])
def test_judge_daily_solar_gap_over_midday_is_unknown_also_when_clocks_change(day):
    first = pd.Timestamp(day)
    night = _rows(str(first - pd.Timedelta(hours=8)), [0.01] * 7)
    assert _judge_rows(Gap("DE-LU", "solar", first, first, 1400.0), night) is True


def test_judge_daily_solar_gap_after_dark_is_zero():
    first = pd.Timestamp("2026-12-27")
    rows = _rows("2026-12-26 23:00", [100.0] * 15)  # until 14:00 CET, then nothing
    assert _judge_rows(Gap("DE-LU", "solar", first, first, 1400.0), rows) is False


def test_long_gap_starts_reads_back_to_a_week_before_the_last_known_day():
    """The hourly table opens inside DE-LU's gap; FR's ended before, NL's began after."""
    days = pd.date_range("2026-12-20", "2027-01-20").strftime("%Y-%m-%d")
    wind = {
        "DE-LU": [None if d >= "2026-12-28" else 1.0 for d in days],
        "FR": [None if "2026-12-28" <= d <= "2027-01-05" else 1.0 for d in days],
        "NL": [None if d >= "2027-01-12" else 1.0 for d in days],
    }
    daily = pd.concat(
        [
            pd.DataFrame({"zone": z, "gen_date": days, "wind": w, "solar": 1.0})
            for z, w in wind.items()
        ]
    ).reset_index(drop=True)
    starts = _long_gap_starts(daily, pd.Timestamp("2027-01-10 14:00"))
    assert starts == {"DE-LU": pd.Timestamp("2026-12-20")}


def test_latest_is_the_last_complete_day():
    wide = _pivot_and_merge_wind(_daily_long(0.0), "gen_date", probe=_all_unknown)
    wide["gen_date"] = wide["gen_date"].astype(str)
    latest = _build_generation_latest_from_daily(wide)
    assert latest["gen_date"].tolist() == ["2026-12-19"]
    assert latest["total_mw"].tolist() == [10400.0]


def test_latest_zone_with_no_complete_day_is_still_listed():
    daily = pd.DataFrame(
        {"zone": ["XX", "XX"], "gen_date": ["2026-12-01", "2026-12-02"], "total_mw": [None, None]}
    )
    assert _build_generation_latest_from_daily(daily)["gen_date"].tolist() == ["2026-12-02"]


# ------------------------------------------------------------------ the day-ahead forecast table


def _forecast(days: dict[str, dict[str, float]], zone: str = "DE-LU") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"zone": zone, "gen_date": pd.Timestamp(d).date(), "tech": t, "mw": mw}
            for d, techs in days.items()
            for t, mw in techs.items()
        ]
    )


WHOLE = {"wind_onshore": 17000.0, "wind_offshore": 4000.0, "solar": 1500.0}


def test_forecast_day_with_offshore_wind_alone_is_left_out():
    # ENTSO-E on 2027-01-01: offshore was there, onshore and solar were not
    out = _wind_solar_forecast(
        _forecast({"2026-12-31": WHOLE, "2027-01-01": {"wind_offshore": 4000.0}})
    )
    assert [str(d) for d in out["gen_date"]] == ["2026-12-31"]
    assert out.iloc[0][["wind_mw", "solar_mw"]].tolist() == [21000.0, 1500.0]


def test_forecast_keeps_a_zone_that_never_had_offshore_wind():
    days = {"2026-12-31": {"wind_onshore": 50.0, "solar": 200.0}}
    out = _wind_solar_forecast(_forecast(days, "IT-NORD"))
    assert out[["wind_mw", "solar_mw"]].to_numpy().tolist() == [[50.0, 200.0]]


def test_forecast_gap_in_one_zone_does_not_touch_another():
    de = _forecast({"2026-12-31": WHOLE, "2027-01-01": {"wind_offshore": 4000.0}})
    be = _forecast({"2027-01-01": {"wind_onshore": 900.0, "solar": 50.0}}, "BE")
    out = _wind_solar_forecast(pd.concat([de, be]))
    assert sorted(out["zone"] + " " + out["gen_date"].astype(str)) == [
        "BE 2027-01-01",
        "DE-LU 2026-12-31",
    ]


def test_forecast_tech_absent_for_over_a_month_is_no_longer_expected():
    out = _wind_solar_forecast(
        _forecast({"2026-11-01": WHOLE, "2026-12-15": {"wind_onshore": 10.0, "solar": 5.0}})
    )
    assert len(out) == 2


def test_nuclear_lag_carries_the_last_reading_past_it(monkeypatch):
    # The forecast for 2027-01-02 needs French nuclear output, published up to 12-31: it read 0 GW
    nuc = pd.DataFrame(
        {
            "zone": ["DE-LU", "FR", "FR", "BE"],
            "gen_date": pd.to_datetime(["2023-04-15", "2026-12-30", "2026-12-31", "2026-12-31"]),
            "nuclear_gw": [2.0, 45.0, 46.0, 2.1],
        }
    )
    monkeypatch.setattr(generation, "_query", lambda conn, sql: nuc)
    lag = _build_nuclear_lag(None).set_index(["zone", "gen_date"])["nuclear_lag1_gw"]
    assert lag["FR", pd.Timestamp("2026-12-31")] == 45.0
    assert lag["FR", pd.Timestamp("2027-01-01")] == 46.0
    assert lag["FR", pd.Timestamp("2027-01-02")] == 46.0
    assert lag["BE", pd.Timestamp("2027-01-02")] == 2.1
    assert lag["FR", pd.Timestamp("2027-01-14")] == 46.0
    assert pd.isna(lag["FR", pd.Timestamp("2027-01-15")])  # unknown, so the day is left out
    assert ("DE-LU", pd.Timestamp("2023-04-16")) not in lag.index
