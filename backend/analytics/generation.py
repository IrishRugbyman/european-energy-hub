"""Generation mix analytics from power_generation_actual (ENTSO-E A75 full fuel mix).

Tables produced for energy_hub.duckdb:
  generation_daily         - daily avg MW per fuel per zone, 2021-present
  generation_hourly_recent - last 10 days of hourly mix per zone
  generation_latest        - most recent generation_daily row per zone
  capacity_factors_daily   - daily wind/solar capacity factor per zone (CF = avg_mw / installed_mw)
  forecast_accuracy        - trailing 90-day wind/solar DA forecast MAE per zone

Wind is stored as wind_onshore + wind_offshore in the source table; we merge
them here into a single 'wind' column. Nuclear and fossil fuels (coal, gas, oil)
are included. renewable_pct = (solar + wind + hydro + biomass) / total_mw.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import pandas as pd
from loaders._base import _query, get_read_conn
from loaders.power import load_installed_capacity
from loguru import logger

from analytics.gb import daily_from_long, load_generation_long

# Fuel types stored in power_generation_actual after fetch_generation_full
_SOURCE_TECHS = (
    "biomass",
    "coal",
    "gas",
    "geothermal",
    "hydro",
    "nuclear",
    "oil",
    "other",
    "solar",
    "wind_onshore",
    "wind_offshore",
)

# Output fuel columns (wind_onshore + wind_offshore merged into wind)
FUEL_COLS = (
    "biomass",
    "coal",
    "gas",
    "geothermal",
    "hydro",
    "nuclear",
    "oil",
    "other",
    "solar",
    "wind",
)

RENEWABLE_COLS = ("solar", "wind", "hydro")


def build_generation_tables() -> dict[str, pd.DataFrame]:
    """Return all generation DataFrames ready for energy_hub.duckdb."""
    daily = _build_generation_daily()
    hourly_recent = _build_generation_hourly_recent(daily)
    latest = _build_generation_latest_from_daily(daily)
    capacity_factors = _build_capacity_factors(daily)
    forecast_daily = _build_generation_forecast_daily(daily)
    return {
        "generation_daily": daily,
        "generation_hourly_recent": hourly_recent,
        "generation_latest": latest,
        "capacity_factors_daily": capacity_factors,
        "generation_forecast_daily": forecast_daily,
    }


# Columns of the no-look-ahead daily renewable-penetration table. Penetration is
# defined over forecast (resp. actual) load so the forecast and actual variants share
# a denominator and differ only by forecast-vs-realised - the clean basis for isolating
# the look-ahead premium in the fundamental signal arc.
FORECAST_DAILY_COLS = (
    "zone",
    "gen_date",
    "wind_pct",
    "solar_pct",  # DA forecast wind/solar as % of forecast load
    "wind_pct_actual",
    "solar_pct_actual",  # realised wind/solar as % of realised load
    "load_fc_mw",
    "load_actual_mw",
    "nuclear_lag1_gw",  # previous day's realised nuclear output in GW (gate-closure proxy)
)


def _empty_forecast_daily() -> pd.DataFrame:
    return pd.DataFrame(columns=list(FORECAST_DAILY_COLS))


# How long the last nuclear reading stands in for the days not published yet.
_NUCLEAR_CARRY_DAYS = 14


def _build_nuclear_lag(conn) -> pd.DataFrame | None:
    """Daily nuclear generation (GW), lagged 1 day within each zone.

    Uses power_generation_actual tech=nuclear. The shift makes day D's value equal to
    D-1's realised output -- genuinely available at gate closure for the day-ahead market.
    Zones without nuclear (IT-NORD) produce 0.0.
    """
    try:
        nuc = _query(
            conn,
            """
            SELECT zone,
                   (ts AT TIME ZONE 'UTC' AT TIME ZONE 'Europe/Berlin')::DATE AS gen_date,
                   AVG(mw) / 1000.0 AS nuclear_gw
            FROM power_generation_actual
            WHERE tech = 'nuclear'
            GROUP BY zone, gen_date
        """,
        )
    except Exception:
        logger.exception("nuclear lag query failed")
        return None

    if nuc is None or nuc.empty:
        return None

    nuc = nuc.copy()
    nuc["gen_date"] = pd.to_datetime(nuc["gen_date"])
    nuc = nuc.sort_values(["zone", "gen_date"]).reset_index(drop=True)
    nuc["nuclear_lag1_gw"] = nuc.groupby("zone")["nuclear_gw"].shift(1)
    # The forecast runs past the last reading, by one to three days for France: those days carry it.
    # Left to the merge they would read 0 GW. Past _NUCLEAR_CARRY_DAYS the value is unknown (NaN),
    # and a zone that stopped reporting long ago (DE-LU, closed in April 2023) gets no such rows.
    last = nuc.groupby("zone").tail(1)
    last = last[last["gen_date"] >= nuc["gen_date"].max() - pd.Timedelta(days=90)]
    ahead = []
    for r in last.itertuples():
        for n in range(1, 91):
            known = n <= _NUCLEAR_CARRY_DAYS
            ahead.append(
                {
                    "zone": r.zone,
                    "gen_date": r.gen_date + pd.Timedelta(days=n),
                    "nuclear_lag1_gw": r.nuclear_gw if known else np.nan,
                }
            )
    nuc = pd.concat([nuc, pd.DataFrame(ahead)], ignore_index=True)
    return nuc[["zone", "gen_date", "nuclear_lag1_gw"]]


# A technology forecast within this many days still counts as one the zone publishes.
_TECH_EXPECTED_DAYS = 30


def _wind_solar_forecast(df: pd.DataFrame) -> pd.DataFrame:
    """Long (zone, gen_date, tech, mw) -> wide wind (on+off) + solar MW, whole days only.

    A day that lacks a technology the zone forecast above zero in the last 30 days is not published
    yet, so it is left out: on 2027-01-01 ENTSO-E had Germany's offshore wind alone, which read as
    0 MW onshore and 0 MW solar.
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["zone", "gen_date", "wind_mw", "solar_mw"])
    w = df.pivot_table(index=["zone", "gen_date"], columns="tech", values="mw", aggfunc="sum")
    w.columns.name = None
    w = w.reset_index().sort_values(["zone", "gen_date"], ignore_index=True)
    days = pd.to_datetime(w["gen_date"])
    whole = pd.Series(True, index=w.index)
    for c in ("wind_onshore", "wind_offshore", "solar"):
        if c not in w.columns:
            w[c] = np.nan
        last_seen = days.where(w[c] > 0).groupby(w["zone"]).ffill()
        expected = (days - last_seen).dt.days <= _TECH_EXPECTED_DAYS
        whole &= ~(w[c].isna() & expected)
    w["wind_mw"] = w["wind_onshore"].fillna(0.0) + w["wind_offshore"].fillna(0.0)
    w["solar_mw"] = w["solar"].fillna(0.0)
    return w.loc[whole, ["zone", "gen_date", "wind_mw", "solar_mw"]].reset_index(drop=True)


def _build_generation_forecast_daily(daily: pd.DataFrame) -> pd.DataFrame:
    """Daily wind/solar penetration from the ENTSO-E day-ahead forecast (A69) and load.

    The fundamental fair-value signal (Phases 42-46) originally drove off *actual*
    generation, which is not in the information set at day-ahead gate closure - a
    look-ahead. This table provides the gate-closure analog: the published DA wind+solar
    forecast as a share of the DA load forecast, per zone per day. It also carries the
    realised (actual/actual-load) penetration on the same denominator so the two can be
    compared like-for-like to quantify the look-ahead premium. The realised output is the one of
    ``daily`` (the generation_daily table); the other series are read from market_data via the
    loaders connection. Days are local delivery days
    (Europe/Berlin, FP-D6), the same day as power_daily, not UTC days.
    """
    try:
        conn = get_read_conn()
        gen_fc = _query(
            conn,
            """
            SELECT zone, (ts AT TIME ZONE 'UTC' AT TIME ZONE 'Europe/Berlin')::DATE AS gen_date, tech, AVG(mw) AS mw
            FROM power_generation_forecast
            WHERE forecast_type = 'DA'
              AND tech IN ('wind_onshore', 'wind_offshore', 'solar')
            GROUP BY zone, gen_date, tech
        """,
        )
        load = _query(
            conn,
            """
            SELECT zone, (ts AT TIME ZONE 'UTC' AT TIME ZONE 'Europe/Berlin')::DATE AS gen_date, kind, AVG(mw) AS mw
            FROM power_load
            WHERE kind IN ('forecast', 'actual')
            GROUP BY zone, gen_date, kind
        """,
        )
        nuclear_lag = _build_nuclear_lag(conn)
        conn.close()
    except Exception:
        logger.exception("_build_generation_forecast_daily failed")
        return _empty_forecast_daily()

    if gen_fc is None or gen_fc.empty or load is None or load.empty:
        logger.warning("generation_forecast_daily: missing forecast or load data")
        return _empty_forecast_daily()

    fc = _wind_solar_forecast(gen_fc).rename(columns={"wind_mw": "wind_fc", "solar_mw": "solar_fc"})
    act = daily[["zone", "gen_date", "wind", "solar"]].rename(
        columns={"wind": "wind_act", "solar": "solar_act"}
    )
    act["gen_date"] = pd.to_datetime(act["gen_date"]).dt.date
    load_w = load.pivot_table(
        index=["zone", "gen_date"], columns="kind", values="mw", aggfunc="mean"
    )
    load_w.columns.name = None
    load_w = load_w.reset_index().rename(
        columns={"forecast": "load_fc_mw", "actual": "load_actual_mw"}
    )

    df = fc.merge(load_w, on=["zone", "gen_date"], how="inner")
    df = df.merge(act, on=["zone", "gen_date"], how="left")

    fc_ok = df["load_fc_mw"].notna() & (df["load_fc_mw"] > 0)
    df["wind_pct"] = np.where(fc_ok, df["wind_fc"] / df["load_fc_mw"] * 100, np.nan)
    df["solar_pct"] = np.where(fc_ok, df["solar_fc"] / df["load_fc_mw"] * 100, np.nan)
    act_ok = df["load_actual_mw"].notna() & (df["load_actual_mw"] > 0)
    df["wind_pct_actual"] = np.where(act_ok, df["wind_act"] / df["load_actual_mw"] * 100, np.nan)
    df["solar_pct_actual"] = np.where(act_ok, df["solar_act"] / df["load_actual_mw"] * 100, np.nan)

    df = df[df["wind_pct"].notna()].copy()
    for c in (
        "wind_pct",
        "solar_pct",
        "wind_pct_actual",
        "solar_pct_actual",
        "load_fc_mw",
        "load_actual_mw",
    ):
        df[c] = df[c].round(3)

    # Nuclear D-1 lag: merge by zone + gen_date (both as datetime for the merge, then stringify)
    df["gen_date"] = pd.to_datetime(df["gen_date"])
    if nuclear_lag is not None and not nuclear_lag.empty:
        known_from = nuclear_lag.dropna().groupby("zone")["gen_date"].min()
        df = df.merge(nuclear_lag, on=["zone", "gen_date"], how="left", indicator="nuclear_row")
        # A zone with reactors and no usable reading: the day is unknown, not without nuclear
        unknown = (
            (df["nuclear_row"] == "both")
            & df["nuclear_lag1_gw"].isna()
            & (df["gen_date"] > df["zone"].map(known_from))
        )
        df = df[~unknown].drop(columns="nuclear_row")
        df["nuclear_lag1_gw"] = df["nuclear_lag1_gw"].fillna(0.0).round(4)
    else:
        df["nuclear_lag1_gw"] = 0.0

    df["gen_date"] = df["gen_date"].dt.strftime("%Y-%m-%d")
    df = df.sort_values(["zone", "gen_date"]).reset_index(drop=True)
    logger.info(f"generation_forecast_daily: {len(df)} rows, {df['zone'].nunique()} zones")
    return df[list(FORECAST_DAILY_COLS)].copy()


# Telling "not published yet" from "0 MW". The fetcher stores no zeros, so an absent row means
# either. What tells them apart is how the fuel was running: output that really stops has ramped
# down to almost nothing first, and solar is never zero at midday. Everything else is a real zero.
_LOOKBACK = pd.Timedelta(days=7)
_STEADY_SHARE = 0.95  # share of the time slots before the gap that had a row (not for solar)
_RUNNING = 0.25  # last value before the gap, as a share of the week before
_MAX_GAP = pd.Timedelta(days=3)  # longer than any publication delay: the plant is off
# A whole zone's wind and sun never stop for days, so their holes have no such limit and last until
# the next row: ENTSO-E had no German wind or solar from 27 December 2026 on, for five days at least.
_WIND = ("wind_onshore", "wind_offshore")
_WEATHER = (*_WIND, "solar")
# Zones that stopped reporting a fuel for good, from the day given: named here rather than guessed
# from a delay, which would turn a long outage back into zeros. Kosovo reports coal alone.
_STOPPED_REPORTING = {("XK", "wind_onshore"): pd.Timestamp("2023-03-28")}
_MIN_DAY_SHARE = 0.75  # of its usual slots, what a day needs for a daily average, as for prices
_DAYLIGHT = 0.02  # a solar hole that held more of the day before than this is not a night
_MIN_WEIGHT = 0.01  # a fuel below 1% of the zone's output is not worth hiding the total for


class Gap(NamedTuple):
    """Consecutive slots of one zone without a row for one fuel."""

    zone: str
    tech: str
    first: pd.Timestamp
    last: pd.Timestamp
    usual_mw: float  # mean of the week before
    always_reports: bool = False  # had a row in (almost) every slot of the week before


def _find_gaps(zone: str, mw: pd.DataFrame, share: pd.DataFrame) -> list[Gap]:
    """The holes of one zone that may be unpublished: short, in a fuel that matters.

    Args:
        zone: Zone id, carried into the result.
        mw: MW per tech (columns) over the zone's own time slots (sorted DatetimeIndex).
        share: Same shape, the share of each slot that has data (0 or 1 for hourly rows).
    """
    if len(mw) < 2:
        return []
    before_share = share.rolling(_LOOKBACK, closed="left").mean()
    before_mw = mw.rolling(_LOOKBACK, closed="left").mean()
    weight = before_mw.fillna(0.0).div(before_mw.sum(axis=1).replace(0, np.nan), axis=0)
    slot = mw.index.to_series().diff().median()

    gaps = []
    for tech in mw.columns:
        short = share[tech] < _MIN_DAY_SHARE * before_share[tech]
        if tech == "solar":  # which hours are missing decides, so a zone with night rows is asked
            short |= (share[tech] < _STEADY_SHARE) & (before_share[tech] >= _STEADY_SHARE)
        if (
            tech in _WEATHER
        ):  # after a week the lookback is empty too: the hole goes on all the same
            asked = short | (share[tech] > 0)
            short = short.astype(float).where(asked).ffill().fillna(0.0).astype(bool)
        run = (short != short.shift()).cumsum()
        for _, hole in short[short].groupby(run[short]):
            first, last = hole.index[0], hole.index[-1]
            always = bool(before_share.at[first, tech] >= _STEADY_SHARE)
            long = last - first + slot > _MAX_GAP
            # Wind gone for days is unknown also where a few rows were missing before it
            mostly = tech in _WIND and long and before_share.at[first, tech] >= 0.5
            if (
                (always or mostly or tech == "solar")
                and weight.at[first, tech] >= _MIN_WEIGHT
                and (tech in _WEATHER or not long)
                and first < _STOPPED_REPORTING.get((zone, tech), pd.Timestamp.max)
            ):
                usual = before_mw.at[first, tech]
                if tech == "solar" and slot >= pd.Timedelta(days=1):
                    # Day by day: one published until dark is known, the empty one after it is not.
                    gaps += [Gap(zone, tech, d, d, usual, always) for d in hole.index]
                else:
                    gaps.append(Gap(zone, tech, first, last, usual, always))
    return gaps


def _whole_day_mean(mw: pd.DataFrame, share: pd.DataFrame, low: pd.DataFrame) -> pd.DataFrame:
    """Turn averages over the stored rows of one zone into averages over the day.

    The slots without a row are zeros, solar at night above all, so they count. Where they are an
    hour not published instead, the average of the others stands: a fuel that always reports and
    did not come near zero that day. For solar it stands only when next to nothing is missing: the
    average of the hours up to the evening is not the average of the day.

    Args:
        mw: Mean of the stored rows, per day (sorted DatetimeIndex) and tech.
        share: Same shape, the share of the day's slots that has a row.
        low: Same shape, the lowest stored value.
    """
    spread = mw * share
    steady = share.rolling(_LOOKBACK, closed="left").mean() >= _STEADY_SHARE
    running = low >= _RUNNING * spread.rolling(_LOOKBACK, closed="left").mean()
    if "solar" in running:
        running["solar"] = share["solar"] >= _STEADY_SHARE
    return spread.mask(steady & running, mw)


def _is_unpublished(
    gap: Gap, start: pd.Timestamp, end: pd.Timestamp, before_mw: float | None
) -> bool:
    """Whether a hole from ``start`` to ``end`` (UTC, both without data) is unknown, not zero."""
    if gap.tech == "solar":
        noon = start.normalize() + pd.Timedelta(hours=11)
        return start <= noon <= end or start <= noon + pd.Timedelta(days=1) <= end
    if gap.tech in _WIND and end - start > _MAX_GAP:
        return True
    return before_mw is None or before_mw >= _RUNNING * gap.usual_mw


def _probe_daily(gaps: list[Gap]) -> dict[Gap, bool]:
    """Judge gaps found on daily averages, on the stored rows around each of them."""
    if not gaps:
        return {}
    day = pd.Timedelta(days=1)
    ask = pd.DataFrame(gaps)
    conn = get_read_conn()
    rows = _query(
        conn,
        """
        SELECT g.i, a.ts, a.mw
        FROM UNNEST(%s::int[], %s::text[], %s::text[], %s::timestamp[], %s::timestamp[])
             AS g(i, zone, tech, t0, t1)
        JOIN power_generation_actual a
          ON a.zone = g.zone AND a.tech = g.tech AND a.ts >= g.t0 AND a.ts < g.t1
        ORDER BY g.i, a.ts
        """,
        [
            list(range(len(gaps))),
            ask["zone"].tolist(),
            ask["tech"].tolist(),
            [t.to_pydatetime() for t in ask["first"] - day],
            [t.to_pydatetime() for t in ask["last"] + 2 * day],
        ],
    )
    conn.close()
    by_gap = {int(i): r for i, r in rows.groupby("i")}
    return {g: _judge_rows(g, by_gap.get(i)) for i, g in enumerate(gaps)}


def _judge_rows(gap: Gap, rows: pd.DataFrame | None) -> bool:
    """Judge one daily gap on the longest hole between its rows (``ts`` in UTC, ``mw``)."""
    tz = "Europe/Berlin"
    lo = gap.first.tz_localize(tz).tz_convert("UTC").tz_localize(None)
    hi = (gap.last + pd.Timedelta(days=1)).tz_localize(tz).tz_convert("UTC").tz_localize(None)
    if rows is None or rows.empty:
        return _is_unpublished(gap, lo, hi, None)
    ts = pd.DatetimeIndex(rows["ts"])
    inside = [max(lo, ts[ts < lo].max()) if (ts < lo).any() else lo]
    inside += [t for t in ts if lo <= t < hi] + [hi]
    holes = pd.Series(inside).diff()
    end = int(holes.argmax())
    start = inside[end - 1]
    earlier = rows.loc[ts <= start, "mw"]
    if gap.tech == "solar" and gap.always_reports:
        day = pd.Timedelta(days=1)
        day_before = rows.loc[(ts > start - day) & (ts <= start), "mw"].sum()
        same_hours = rows.loc[(ts > start - day) & (ts < inside[end] - day), "mw"].sum()
        if same_hours > _DAYLIGHT * day_before:
            return True
    return _is_unpublished(
        gap,
        start + pd.Timedelta(minutes=1),
        inside[end],
        float(earlier.iloc[-1]) if len(earlier) else None,
    )


def _pivot_and_merge_wind(df: pd.DataFrame, ts_col: str, probe=_probe_daily) -> pd.DataFrame:
    """Pivot long (zone, ts_col, tech, mw) -> wide per-fuel columns, merge wind.

    Daily rows are means over the stored rows and also carry ``n``, their number, and ``low``, the
    lowest of them. They become means over the day, and their gaps are judged by ``probe`` on the
    rows behind them. A value that is
    not published is NaN, and so are the total and the renewable share it belongs to.
    """
    if df.empty:
        return df

    keys = ["zone", ts_col]
    wide = df.pivot_table(index=keys, columns="tech", values="mw", aggfunc="sum")
    daily = "n" in df.columns
    if daily:
        n = df.pivot_table(index=keys, columns="tech", values="n", aggfunc="max").fillna(0.0)
        share = n.div(n.max(axis=1), axis=0)
        low = df.pivot_table(index=keys, columns="tech", values="low", aggfunc="min")
    else:
        share = wide.notna().astype(float)

    by_zone = {}
    gaps: list[Gap] = []
    for zone, mw in wide.groupby(level="zone"):
        when = pd.DatetimeIndex(mw.index.get_level_values(ts_col))
        slots = share.loc[mw.index].set_axis(when)
        by_zone[zone] = mw.set_axis(when)
        if daily:
            by_zone[zone] = _whole_day_mean(by_zone[zone], slots, low.loc[mw.index].set_axis(when))
        gaps += _find_gaps(zone, by_zone[zone], slots)
    if daily:
        unknown = probe(gaps)
    else:
        unknown = {}
        for g in gaps:
            before = by_zone[g.zone].loc[: g.first, g.tech].iloc[-2]
            unknown[g] = _is_unpublished(g, g.first, g.last, before)

    filled = {zone: mw.fillna(0.0) for zone, mw in by_zone.items()}
    for g, is_unknown in unknown.items():
        if is_unknown:
            filled[g.zone].loc[g.first : g.last, g.tech] = np.nan
    wide = pd.concat(filled, names=keys)
    wide.columns.name = None
    wide = wide.reset_index()

    # Merge wind variants: unknown when either is
    wind_cols = [c for c in ("wind_onshore", "wind_offshore") if c in wide.columns]
    wide["wind"] = wide[wind_cols].sum(axis=1, skipna=False) if wind_cols else 0.0
    wide = wide.drop(columns=wind_cols, errors="ignore")

    # A fuel no zone reports has no column yet
    for col in FUEL_COLS:
        if col not in wide.columns:
            wide[col] = 0.0
        wide[col] = wide[col].round(1)

    wide["total_mw"] = wide[list(FUEL_COLS)].sum(axis=1, skipna=False)
    renewable_sum = wide[list(RENEWABLE_COLS)].sum(axis=1, skipna=False)
    wide["renewable_pct"] = (renewable_sum / wide["total_mw"].replace(0, float("nan")) * 100).round(
        1
    )
    return wide


def _empty_daily() -> pd.DataFrame:
    return pd.DataFrame(
        columns=["zone", "gen_date"] + list(FUEL_COLS) + ["renewable_pct", "total_mw"]
    )


def _empty_hourly() -> pd.DataFrame:
    return pd.DataFrame(columns=["zone", "ts"] + list(FUEL_COLS))


def _build_generation_daily() -> pd.DataFrame:
    try:
        conn = get_read_conn()
        df = _query(
            conn,
            """
            SELECT
                zone,
                (ts AT TIME ZONE 'UTC' AT TIME ZONE 'Europe/Berlin')::DATE AS gen_date,
                tech,
                AVG(mw) AS mw,
                COUNT(*) AS n,
                MIN(mw) AS low
            FROM power_generation_actual
            GROUP BY zone, gen_date, tech
            ORDER BY zone, gen_date, tech
            """,
        )
        conn.close()
    except Exception:
        logger.exception("_build_generation_daily failed")
        return _empty_daily()

    if df.empty:
        return _empty_daily()

    # GB (NESO) rows, clipped to the ENTSO-E window: NESO reaches back to 2009, and GB
    # alone in the pre-2021 years would turn the all-zone annual aggregates into GB.
    first = pd.Timestamp(df["gen_date"].min())
    gb = daily_from_long(load_generation_long(since=first))
    if not gb.empty:
        gb["gen_date"] = gb["gen_date"].dt.date
        df = pd.concat([df, gb[gb["gen_date"] >= first.date()]], ignore_index=True)

    wide = _pivot_and_merge_wind(df, "gen_date")
    wide["gen_date"] = wide["gen_date"].dt.strftime("%Y-%m-%d")
    cols = ["zone", "gen_date"] + list(FUEL_COLS) + ["renewable_pct", "total_mw"]
    return wide[[c for c in cols if c in wide.columns]].copy()


def _long_gap_starts(daily: pd.DataFrame, window_from: pd.Timestamp) -> dict[str, pd.Timestamp]:
    """Zones whose wind or solar is unknown when the hourly window opens, and where to read from.

    Inside the window alone such a fuel looks like one the zone never reported, hence 0 MW. Reading
    from a week before its last known day shows the gap for what it is.
    """
    if daily.empty:
        return {}
    days = pd.to_datetime(daily["gen_date"])
    known = daily["wind"].notna() & daily["solar"].notna()
    before = days <= window_from
    newest = days[before].groupby(daily["zone"]).max()
    last_known = days[before & known].groupby(daily["zone"]).max().reindex(newest.index)
    gap = last_known[last_known < newest]
    return {zone: day - _LOOKBACK for zone, day in gap.items()}


def _build_generation_hourly_recent(daily: pd.DataFrame) -> pd.DataFrame:
    # A week more than is kept: a gap is judged on the seven days before it.
    keep_from = pd.Timestamp.now(tz="UTC").tz_localize(None) - pd.Timedelta(days=10)
    read_from = keep_from - _LOOKBACK
    gaps = _long_gap_starts(daily, keep_from)
    try:
        conn = get_read_conn()
        df = _query(
            conn,
            """
            SELECT zone, ts, tech, mw
            FROM power_generation_actual
            WHERE ts >= %s
            UNION ALL
            SELECT a.zone, a.ts, a.tech, a.mw
            FROM UNNEST(%s::text[], %s::timestamp[]) AS g(zone, since)
            JOIN power_generation_actual a
              ON a.zone = g.zone AND a.ts >= g.since AND a.ts < %s
            ORDER BY zone, ts, tech
            """,
            [
                read_from.to_pydatetime(),
                list(gaps),
                [min(t, read_from).to_pydatetime() for t in gaps.values()],
                read_from.to_pydatetime(),
            ],
        )
        conn.close()
    except Exception:
        logger.exception("_build_generation_hourly_recent failed")
        return _empty_hourly()

    gb = load_generation_long(since=read_from)
    if not gb.empty:
        df = pd.concat([df, gb], ignore_index=True) if not df.empty else gb

    if df.empty:
        return _empty_hourly()

    wide = _pivot_and_merge_wind(df, "ts")
    wide = wide[pd.to_datetime(wide["ts"]) >= keep_from]
    fuel_present = [c for c in FUEL_COLS if c in wide.columns]
    return wide[["zone", "ts"] + fuel_present].copy()


def _build_generation_latest_from_daily(daily: pd.DataFrame) -> pd.DataFrame:
    """Last complete day per zone; the last day of any kind for a zone that never has one."""
    if daily.empty:
        return _empty_daily()
    order = daily.assign(_known=daily["total_mw"].notna()).sort_values(["_known", "gen_date"])
    return (
        order.drop(columns="_known")
        .groupby("zone")
        .tail(1)
        .sort_values("zone")
        .reset_index(drop=True)
    )


def _build_capacity_factors(daily: pd.DataFrame) -> pd.DataFrame:
    """Compute daily wind/solar capacity factors per zone.

    CF = daily_avg_mw / installed_mw (forward-filled from annual ENTSO-E snapshots).
    Installed capacity is matched by year: the year-N snapshot applies to all days
    in year N until a newer snapshot supersedes it.

    Returns DataFrame: zone, gen_date, wind_cf, solar_cf,
    wind_mw, solar_mw, wind_installed_mw, solar_installed_mw.
    """
    _empty = pd.DataFrame(
        columns=[
            "zone",
            "gen_date",
            "wind_cf",
            "solar_cf",
            "wind_mw",
            "solar_mw",
            "wind_installed_mw",
            "solar_installed_mw",
        ]
    )
    if daily.empty:
        return _empty

    try:
        cap = load_installed_capacity()
    except Exception:
        logger.exception("_build_capacity_factors: load_installed_capacity failed")
        return _empty

    if cap.empty:
        return _empty

    # Compute total wind installed (onshore + offshore)
    cap = cap.copy()
    cap["wind_installed_mw"] = cap["wind_onshore_mw"].fillna(0) + cap["wind_offshore_mw"].fillna(0)
    cap = cap.rename(columns={"solar_mw": "solar_installed_mw"})
    cap = cap[["zone", "year", "wind_installed_mw", "solar_installed_mw"]]

    # Add year column to daily generation data
    gen = daily[["zone", "gen_date", "wind", "solar"]].copy()
    gen["gen_date"] = pd.to_datetime(gen["gen_date"])
    gen["year"] = gen["gen_date"].dt.year.astype("int64")

    # Ensure capacity year is same dtype before merge_asof
    cap["year"] = cap["year"].astype("int64")

    # Merge: for each zone, use the capacity snapshot for that year (or last prior year).
    # merge_asof requires left sorted by 'on' key globally.
    cap_sorted = cap.sort_values("year")
    merged = pd.merge_asof(
        gen.sort_values("year"),
        cap_sorted,
        by="zone",
        on="year",
        direction="backward",
    )

    # Capacity factors (clamped to [0, 1])
    merged["wind_installed_mw"] = merged["wind_installed_mw"].replace(0, float("nan"))
    merged["solar_installed_mw"] = merged["solar_installed_mw"].replace(0, float("nan"))
    merged["wind_cf"] = (merged["wind"] / merged["wind_installed_mw"]).clip(0, 1).round(4)
    merged["solar_cf"] = (merged["solar"] / merged["solar_installed_mw"]).clip(0, 1).round(4)

    merged["gen_date"] = merged["gen_date"].dt.strftime("%Y-%m-%d")
    result = merged[
        [
            "zone",
            "gen_date",
            "wind_cf",
            "solar_cf",
            "wind",
            "solar",
            "wind_installed_mw",
            "solar_installed_mw",
        ]
    ].rename(columns={"wind": "wind_mw", "solar": "solar_mw"})

    return result.dropna(subset=["wind_cf", "solar_cf"], how="all").reset_index(drop=True)


def compute_forecast_accuracy(window_days: int = 90) -> pd.DataFrame:
    """Trailing wind/solar DA forecast accuracy per zone.

    Joins power_generation_actual with power_generation_forecast on (ts, zone, tech)
    for wind_onshore, wind_offshore, solar over the trailing window_days.
    Aggregates into wind (onshore + offshore combined) and solar MAE per zone,
    then normalises by installed capacity.

    Returns a DataFrame with columns:
      zone, wind_mae_mw, wind_avg_mw, solar_mae_mw, solar_avg_mw,
      wind_installed_mw, solar_installed_mw, wind_mae_pct, solar_mae_pct, n_hours
    """
    conn = get_read_conn()
    sql = f"""
        SELECT
            a.zone,
            a.tech,
            ROUND(AVG(ABS(a.mw - f.mw))::numeric, 1)      AS mae_mw,
            ROUND(AVG(a.mw)::numeric, 1)                   AS avg_actual_mw,
            COUNT(*)                                        AS n_hours
        FROM power_generation_actual a
        JOIN power_generation_forecast f
            ON a.ts = f.ts AND a.zone = f.zone AND a.tech = f.tech
        WHERE a.tech IN ('wind_onshore', 'wind_offshore', 'solar')
          AND a.ts >= NOW() - INTERVAL '{window_days} days'
        GROUP BY a.zone, a.tech
        HAVING COUNT(*) >= 200
        ORDER BY a.zone, a.tech
    """
    df = _query(conn, sql)
    if df is None or df.empty:
        logger.warning("forecast_accuracy: no data")
        return pd.DataFrame(
            columns=[
                "zone",
                "wind_mae_mw",
                "wind_avg_mw",
                "solar_mae_mw",
                "solar_avg_mw",
                "wind_installed_mw",
                "solar_installed_mw",
                "wind_mae_pct",
                "solar_mae_pct",
                "n_hours",
            ]
        )

    # Cast Decimal columns returned by PostgreSQL ROUND(::numeric) to float
    for col in ("mae_mw", "avg_actual_mw"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Pivot: (zone, tech) -> columns
    wind = (
        df[df["tech"].isin(["wind_onshore", "wind_offshore"])]
        .groupby("zone", as_index=False)
        .agg(
            wind_mae_mw=("mae_mw", "sum"),
            wind_avg_mw=("avg_actual_mw", "sum"),
            n_hours=("n_hours", "max"),
        )
    )
    solar = df[df["tech"] == "solar"][["zone", "mae_mw", "avg_actual_mw"]].rename(
        columns={"mae_mw": "solar_mae_mw", "avg_actual_mw": "solar_avg_mw"}
    )

    combined = wind.merge(solar, on="zone", how="outer")

    # Join installed capacity for normalisation
    # load_installed_capacity returns columns: zone, year, solar_mw, wind_onshore_mw, wind_offshore_mw, ...
    cap_df = load_installed_capacity()
    if cap_df is not None and not cap_df.empty:
        latest_year = cap_df["year"].max()
        cap_latest = cap_df[cap_df["year"] == latest_year].copy()
        cap_latest["wind_installed_mw"] = cap_latest["wind_onshore_mw"].fillna(0) + cap_latest[
            "wind_offshore_mw"
        ].fillna(0)
        cap_latest["solar_installed_mw"] = cap_latest["solar_mw"].fillna(0)
        combined = combined.merge(
            cap_latest[["zone", "wind_installed_mw", "solar_installed_mw"]], on="zone", how="left"
        )
    else:
        combined["wind_installed_mw"] = float("nan")
        combined["solar_installed_mw"] = float("nan")

    # Compute % of installed capacity
    combined["wind_mae_pct"] = (
        combined["wind_mae_mw"] / combined["wind_installed_mw"] * 100
    ).round(1)
    combined["solar_mae_pct"] = (
        combined["solar_mae_mw"] / combined["solar_installed_mw"] * 100
    ).round(1)

    # Round MW columns
    for col in [
        "wind_mae_mw",
        "wind_avg_mw",
        "solar_mae_mw",
        "solar_avg_mw",
        "wind_installed_mw",
        "solar_installed_mw",
    ]:
        if col in combined.columns:
            combined[col] = combined[col].round(0)

    combined["n_hours"] = combined["n_hours"].fillna(0).astype(int)

    return combined.sort_values("wind_mae_pct", ascending=False, na_position="last").reset_index(
        drop=True
    )
