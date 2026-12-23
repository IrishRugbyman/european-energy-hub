"""The hub's own directional calls on the forecast ledger (Phase 91): the /spreads fair-value reading.

**What is called.** ``/spreads`` reads each fundamental zone as RICH (the day-ahead base price is
above the fair-value model), CHEAP (below it) or FAIR (|z| < 0.5). The proxy backtests behind the
page treat that as mean reversion: a RICH day is followed by a lower price, a CHEAP day by a
higher one. This module logs exactly that claim, one row per zone and refresh, and scores it:

    reading on day ``t`` (the zone's last day with every input)  ->  sign of
    ``base(T) - base(t)``, where ``T`` is the first delivery day whose day-ahead result is still
    unpublished when the call is issued.

RICH predicts ``down``, CHEAP predicts ``up``, FAIR logs ``none`` (kept, so the days the model had
no view are visible, and so they give the unconditional base rate the hit rate is compared with).

**Why ``T`` and not ``t + 1``.** The reading is one to three days old when the refresh issues it
(a zone's wind/solar forecast for day ``t`` and the fuel close arrive after the day), and the
auction for ``t + 1`` is published on day ``t`` at 13:00 Berlin. A call about ``t + 1`` would be
logged after its target was public. The ledger's no-look-ahead guard would not catch that (it only
compares ``issued_at`` with ``target_observable_after``, which this module sets), so the rule is
:func:`first_unobserved_day`, tested. The proxy backtests score a one-day change; the lag here is
two days at best and five over a weekend, so :func:`score_replay` measures this rule, not that one.

**Weekday targets only.** The model is fitted on trading days, and a weekend day clears far below a
weekday whatever the reading said (DE-LU averages 82 on Sundays, about 120 midweek), so a call
on a weekend would score the calendar. No call is issued for one. Five rows were logged for
Sunday 2026-12-20 before this rule existed; the ledger cannot drop them, so they stay listed with
``counted = False`` and enter no rate. The rule was set before their outcome was public.

**One call per (zone, T).** ``series_id`` is ``T``: the first refresh that has a reading for that
target logs it and :func:`issue_calls` skips it in a later refresh, with fresher inputs. The ledger's
natural key is not enough: it holds the horizon, which goes from D+2 to D+1 at Berlin midnight.
That keeps one call per target day and makes the issue time the earliest honest one.

**Not a position.** The day-ahead index cannot be held from one delivery day to the next, so there
is no P&L here (the proxy Sharpe of the backtest pages is a signal test, see CHANGELOG 2026-12-12).
Scores: hit rate with a Wilson interval beside the rate a coin weighted by the pool's own drift
would reach, and the mean signed move in the called direction (EUR/MWh).

**The reference that matters has no model in it.** Day-ahead prices revert to their own recent mean
with or without a fair-value model, so beating 50% proves little. Each call also logs what
:func:`naive_directions` says on the same day (price above its 30-weekday mean falls, below it
rises), and the two hit rates are shown on the same calls. In the replay the reference wins in four
of five zones.

MF-D7 as in :mod:`track_record`: the ledger stores the outcome only (``base`` of ``T``), every
score is derived here from ``(prediction, outcome)``.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from loguru import logger

PROJECT = "energy"
MODEL = "fair_value_reading"
TARGET = "da_base_direction"
TZ = "Europe/Berlin"
#: A reading older than this many days at issue is not a current call: it is skipped.
MAX_LAG_DAYS = 7
#: A call whose target day is still missing from the database this many days after ``T`` expires.
EXPIRE_AFTER_DAYS = 10
#: Directional calls scored before a hit rate is shown as more than a count.
MIN_SCORED = 30
#: Smallest ``T - t`` the backtest replays, in days: how late a zone's reading is available.
REPLAY_LAGS = (2, 3, 4)
#: Window of the model-free reference, in weekdays (the z-score's length).
NAIVE_WINDOW = 30
STRENGTHS = ("MILD", "STRONG")

TABLE_SCHEMAS: dict[str, str] = {
    "hub_calls_ledger": """
        ledger_id BIGINT, zone VARCHAR, issued_at VARCHAR, ref_date DATE, target_date DATE,
        lag_days INTEGER, reading VARCHAR, strength VARCHAR, direction VARCHAR,
        zscore DOUBLE, ref_price DOUBLE, status VARCHAR, target_price DOUBLE,
        change DOUBLE, hit BOOLEAN, edge DOUBLE, counted BOOLEAN,
        naive_direction VARCHAR, naive_hit BOOLEAN""",
    "hub_calls_summary": """
        zone VARCHAR, strength VARCHAR, n_calls INTEGER, n_scored INTEGER, n_pending INTEGER,
        n_expired INTEGER, hit_rate DOUBLE, hit_lo DOUBLE, hit_hi DOUBLE, expected_hit DOUBLE,
        naive_hit DOUBLE,
        mean_edge DOUBLE, median_edge DOUBLE, mean_lag DOUBLE, first_issue VARCHAR,
        last_issue VARCHAR""",
    "hub_calls_backtest": """
        zone VARCHAR, min_lag INTEGER, mean_lag DOUBLE, n_calls INTEGER, hit_rate DOUBLE,
        expected_hit DOUBLE, naive_hit DOUBLE,
        mean_edge DOUBLE, median_edge DOUBLE, first_day DATE, last_day DATE, run_id VARCHAR""",
}


def _empty(name: str) -> pd.DataFrame:
    return pd.DataFrame(
        columns=[c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]
    )


def empty_tables() -> dict[str, pd.DataFrame]:
    """The three tables with their columns and no rows."""
    return {name: _empty(name) for name in TABLE_SCHEMAS}


# ---------------------------------------------------------------------------------- issuing


def first_unobserved_day(issued_at: datetime) -> date:
    """The first delivery day whose day-ahead result is not yet public at ``issued_at``.

    The result for delivery day ``X`` is public from 13:00 Berlin on ``X - 1``
    (``quant_lib.forecast.ledger.delivery_observable_after``, which is also what the ledger row
    carries as ``target_observable_after``). Berlin wall-clock, so the 23- and 25-hour days do
    not shift it.
    """
    from quant_lib.forecast.ledger import delivery_observable_after

    if issued_at.tzinfo is None:
        raise ValueError("issued_at must be tz-aware")
    day = pd.Timestamp(issued_at).tz_convert(TZ).tz_localize(None).normalize().date()
    candidate = day
    while delivery_observable_after(candidate, TZ) <= issued_at:
        candidate += timedelta(days=1)
    return candidate


def is_counted(target: date) -> bool:
    """Whether a target day is one the rule calls: Monday to Friday."""
    return target.weekday() < 5


def direction_of(reading: str) -> str:
    """``down`` for a RICH reading, ``up`` for CHEAP, ``none`` for FAIR."""
    if "RICH" in reading:
        return "down"
    if "CHEAP" in reading:
        return "up"
    return "none"


def naive_directions(prices: pd.Series) -> pd.Series:
    """The model-free reference on each weekday: ``down`` when the base price is above its own mean
    over the last ``NAIVE_WINDOW`` weekdays (that day included), ``up`` when below.

    ``prices``: base price by date, any days; weekends are dropped so they do not pull the mean
    down. A day with fewer than 10 weekdays behind it, or exactly on the mean, has no entry.
    """
    px = prices.dropna().sort_index()
    px = px[px.index.dayofweek < 5].astype(float)
    gap = px - px.rolling(NAIVE_WINDOW, min_periods=10).mean()
    gap = gap[gap.notna() & (gap != 0)]
    return pd.Series(np.where(gap > 0, "down", "up"), index=gap.index, dtype=object)


def zone_prices(power_daily: pd.DataFrame, zone: str) -> pd.Series:
    """Base price of one zone by date, from a ``power_daily`` frame."""
    d = power_daily[power_daily["zone"] == zone]
    return pd.Series(d["base_eur"].to_numpy(dtype=float), index=pd.to_datetime(d["price_date"]))


def build_call_rows(
    zones: list[dict], issued_at: datetime, model_version: str, power_daily: pd.DataFrame
) -> list[dict]:
    """Ledger rows for one refresh, from the posture zone rows (``frozen_signal_posture``).

    A zone with no reading date, price or z-score, or whose reading is more than
    ``MAX_LAG_DAYS`` older than its target, gets no row (logged, never guessed). A weekend
    target gets none for any zone.
    """
    from quant_lib.forecast.ledger import delivery_observable_after, horizon_label

    target = first_unobserved_day(issued_at)
    if not is_counted(target):
        logger.info(f"hub_calls: {target} is a weekend day, no call")
        return []
    rows = []
    for z in zones:
        if not z.get("as_of") or z.get("price") is None or z.get("zscore") is None:
            logger.warning(f"hub_calls: no reading date, price or z-score for {z.get('zone')}")
            continue
        ref = pd.Timestamp(z["as_of"]).date()
        lag = (target - ref).days
        if not 1 <= lag <= MAX_LAG_DAYS:
            logger.warning(f"hub_calls: {z['zone']} reading of {ref} is {lag} d before {target}")
            continue
        reading = z["reading"]
        naive = naive_directions(zone_prices(power_daily, z["zone"])).get(pd.Timestamp(ref))
        rows.append(
            {
                "issued_at": issued_at,
                "project": PROJECT,
                "model": MODEL,
                "model_version": model_version,
                "target": TARGET,
                "subject": z["zone"],
                "horizon": horizon_label(issued_at, target, TZ),
                "series_id": target.isoformat(),
                "prediction": {
                    "direction": direction_of(reading),
                    "reading": reading,
                    "strength": reading.split()[0] if reading != "FAIR" else "NONE",
                    "zscore": float(z["zscore"]),
                    "ref_date": ref.isoformat(),
                    "ref_price": float(z["price"]),
                    "target_date": target.isoformat(),
                    "lag_days": lag,
                    "naive_direction": naive,
                },
                "target_observable_after": delivery_observable_after(target, TZ),
            }
        )
    return rows


def issue_calls(
    zones: list[dict],
    model_version: str,
    power_daily: pd.DataFrame,
    now: datetime | None = None,
) -> int:
    """Log this refresh's calls, except for a (zone, target day) that already has one.

    Pending calls are enough to look at: a day that can still be called has no result yet, so its
    call cannot be settled.
    """
    from loaders.ledger import log_forecasts, pending

    rows = build_call_rows(zones, now or datetime.now(UTC), model_version, power_daily)
    logged = pending(PROJECT, targets=[TARGET])
    called = set(zip(logged["subject"], logged["series_id"], strict=True))
    new = [r for r in rows if (r["subject"], r["series_id"]) not in called]
    n = log_forecasts(new) if new else 0
    logger.info(f"hub_calls: {n} new of {len(rows)} calls logged")
    return n


# ---------------------------------------------------------------------------------- settling


def settle_updates(pending: pd.DataFrame, power_daily: pd.DataFrame, today: date) -> list[dict]:
    """Outcome updates for pending calls, for ``loaders.ledger.record_outcomes``.

    ``power_daily``: ``zone``, ``price_date``, ``base_eur``, the series the reading was built
    from, so the outcome is measured in the same unit as the reference price. A call settles
    ``observed`` with the base price of its target day, or ``no_observation`` once the day is
    ``EXPIRE_AFTER_DAYS`` past and still missing. A call whose day is simply not there yet stays
    pending.
    """
    if pending.empty:
        return []
    pd_ = power_daily.assign(price_date=pd.to_datetime(power_daily["price_date"]).dt.date)
    price = {
        (r.zone, r.price_date): float(r.base_eur) for r in pd_.itertuples() if pd.notna(r.base_eur)
    }
    out = []
    for r in pending.itertuples():
        target = pd.Timestamp(r.prediction["target_date"]).date()
        value = price.get((r.subject, target))
        if value is not None:
            out.append(
                {
                    "ledger_id": int(r.ledger_id),
                    "outcome": {
                        "status": "observed",
                        "target_date": target.isoformat(),
                        "target_price": value,
                    },
                }
            )
        elif (today - target).days >= EXPIRE_AFTER_DAYS:
            out.append(
                {
                    "ledger_id": int(r.ledger_id),
                    "outcome": {"status": "no_observation", "target_date": target.isoformat()},
                }
            )
    return out


def settle_calls(power_daily: pd.DataFrame, today: date | None = None) -> int:
    """Settle every pending call whose target day is in ``power_daily``."""
    from loaders.ledger import pending, record_outcomes

    pend = pending(PROJECT, MODEL, targets=[TARGET])
    updates = settle_updates(pend, power_daily, today or datetime.now(UTC).date())
    n = record_outcomes(updates) if updates else 0
    logger.info(f"hub_calls: {n} settled of {len(pend)} pending")
    return n


# ---------------------------------------------------------------------------------- scoring


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval of a proportion (stable at small n and at 0 or 1)."""
    if n == 0:
        return math.nan, math.nan
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def derive(ledger: pd.DataFrame) -> pd.DataFrame:
    """One row per ledger row with its outcome and the scores derived from it.

    ``ledger`` is ``loaders.ledger.load_scored`` and ``pending`` concatenated (any order).
    ``change = target_price - ref_price``; ``hit`` is True when it moved the called way (a flat
    day is a miss, in the hit rate and in its base rate alike); ``edge`` is the move in the
    called direction, EUR/MWh (positive when the reversion happened). Both are None for FAIR
    and for an unsettled call. ``counted`` is False for a weekend target (see the module docstring).
    """
    cols = [
        "ledger_id", "zone", "issued_at", "ref_date", "target_date", "lag_days", "reading",
        "strength", "direction", "zscore", "ref_price", "status", "target_price", "change",
        "hit", "edge", "counted", "naive_direction", "naive_hit",
    ]  # fmt: skip
    if ledger.empty:
        return pd.DataFrame(columns=cols)
    if "outcome" not in ledger.columns:  # ``pending`` rows carry no outcome column at all
        ledger = ledger.assign(outcome=None)
    rows = []
    for r in ledger.itertuples():
        p, o = r.prediction, (r.outcome if isinstance(r.outcome, dict) else None)
        observed = o is not None and o.get("status") == "observed"
        status = "pending" if o is None else o["status"]
        target_price = float(o["target_price"]) if observed else None
        change = target_price - p["ref_price"] if observed else None
        hit = edge = naive_hit = None
        naive = p.get("naive_direction")  # absent from the five rows of 2026-12-19 00:23 UTC
        if observed and p["direction"] != "none":
            sign = -1.0 if p["direction"] == "down" else 1.0
            hit = bool(change * sign > 0)
            edge = float(change * sign)
            if naive:
                naive_hit = bool(change < 0 if naive == "down" else change > 0)
        rows.append(
            {
                "ledger_id": int(r.ledger_id),
                "zone": r.subject,
                "issued_at": pd.Timestamp(r.issued_at)
                .tz_convert("UTC")
                .strftime("%Y-%m-%dT%H:%M:%SZ"),
                "ref_date": pd.Timestamp(p["ref_date"]).date(),
                "target_date": pd.Timestamp(p["target_date"]).date(),
                "lag_days": int(p["lag_days"]),
                "reading": p["reading"],
                "strength": p["strength"],
                "direction": p["direction"],
                "zscore": float(p["zscore"]),
                "ref_price": float(p["ref_price"]),
                "status": status,
                "target_price": target_price,
                "change": change,
                "hit": hit,
                "edge": edge,
                "counted": is_counted(pd.Timestamp(p["target_date"]).date()),
                "naive_direction": naive,
                "naive_hit": naive_hit,
            }
        )
    return pd.DataFrame(rows, columns=cols).sort_values(["target_date", "zone"], ignore_index=True)


def _expected_hit(calls: pd.DataFrame, pool: pd.DataFrame) -> float | None:
    """Hit rate a call with no skill would have: per zone, the pool's own share of days the price
    fell (for a ``down`` call) or rose (``up``), averaged over the calls. ``pool`` is every
    settled row of the zone, FAIR included, so the drift of the period is in the baseline."""
    if calls.empty:
        return None
    base = {}
    for zone, g in pool.groupby("zone"):
        base[zone] = {
            "down": float((g["change"] < 0).mean()),
            "up": float((g["change"] > 0).mean()),
        }
    vals = [base[z][d] for z, d in zip(calls["zone"], calls["direction"], strict=True) if z in base]
    return float(np.mean(vals)) if vals else None


def _summary_row(
    zone: str, strength: str, d: pd.DataFrame, settled: pd.DataFrame
) -> dict[str, Any]:
    calls = d[d["direction"] != "none"]
    if strength != "all":
        calls = calls[calls["strength"] == strength]
    if zone != "ALL":
        calls = calls[calls["zone"] == zone]
    scored = calls[calls["status"] == "observed"]
    pool = settled if zone == "ALL" else settled[settled["zone"] == zone]
    naive = scored["naive_hit"].dropna()
    k, n = int(scored["hit"].sum()), len(scored)
    lo, hi = wilson(k, n)
    return {
        "zone": zone,
        "strength": strength,
        "n_calls": len(calls),
        "n_scored": n,
        "n_pending": int((calls["status"] == "pending").sum()),
        "n_expired": int((calls["status"] == "no_observation").sum()),
        "hit_rate": k / n if n else None,
        "hit_lo": lo if n else None,
        "hit_hi": hi if n else None,
        "expected_hit": _expected_hit(scored, pool),
        "naive_hit": float(naive.astype(float).mean()) if len(naive) else None,
        "mean_edge": float(scored["edge"].mean()) if n else None,
        "median_edge": float(scored["edge"].median()) if n else None,
        "mean_lag": float(calls["lag_days"].mean()) if len(calls) else None,
        "first_issue": calls["issued_at"].min() if len(calls) else None,
        "last_issue": calls["issued_at"].max() if len(calls) else None,
    }


def summary_table(derived: pd.DataFrame) -> pd.DataFrame:
    """Per zone (and ``ALL``) x strength (and ``all``): counts, hit rate, interval, baseline.

    Only ``counted`` rows enter, in the rates and in the no-skill pool alike."""
    derived = derived[derived["counted"].astype(bool)] if not derived.empty else derived
    if derived.empty:
        return _empty("hub_calls_summary")
    settled = derived[derived["status"] == "observed"]
    zones = ["ALL", *sorted(derived["zone"].unique())]
    rows = [_summary_row(z, s, derived, settled) for z in zones for s in ("all", *STRENGTHS)]
    return pd.DataFrame(
        rows,
        columns=[
            c.split()[0] for c in TABLE_SCHEMAS["hub_calls_summary"].replace("\n", " ").split(",")
        ],
    )


def build_tables(scored: pd.DataFrame, pending: pd.DataFrame, backtest: pd.DataFrame) -> dict:
    """The three tables from ledger frames and the stored replay (pure: no database)."""
    parts = [f for f in (scored, pending) if not f.empty]
    derived = derive(pd.concat(parts, ignore_index=True)) if parts else derive(pd.DataFrame())
    return {
        "hub_calls_ledger": derived,
        "hub_calls_summary": summary_table(derived),
        "hub_calls_backtest": backtest if not backtest.empty else _empty("hub_calls_backtest"),
    }


def build_hub_calls_tables(backtest: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    """Read the energy calls from the ledger (``loaders.ledger``) and build the tables."""
    from loaders.ledger import load_scored, pending

    kw = {"targets": [TARGET]}
    scored = load_scored(PROJECT, MODEL, **kw)
    pend = pending(PROJECT, MODEL, **kw)
    tables = build_tables(
        scored, pend, backtest if backtest is not None else _empty("hub_calls_backtest")
    )
    logger.info(f"hub_calls: scored {len(scored)}, pending {len(pend)}")
    return tables


# ---------------------------------------------------------------------------------- replay


def replay_readings(
    zone: str, features: pd.DataFrame, compute, query_fn_for, start: date, step: int = 1
) -> pd.DataFrame:
    """The reading the page would have shown on each past day ``t``, with the realised prices.

    ``compute(query_fn, zone)`` is ``da_fair_value.fundamental.compute_fundamental_model`` and
    ``query_fn_for(frame)`` builds a ``query_fn`` that returns ``frame``: the model is refitted on
    the rows up to ``t`` only, exactly as the refresh does, so a replayed reading is the one the
    live rule gives (it is the same function). Returns ``t``, ``zscore``, ``base`` of ``t``.
    """
    out = []
    days = features["price_date"]
    for i in range(len(features)):
        t = days.iloc[i]
        if t.date() < start or (i % step):
            continue
        fm = compute(query_fn_for(features.iloc[: i + 1]), zone)
        if not fm:
            continue
        z = fm["current"].get("zscore")
        out.append({"t": t.normalize(), "zscore": z, "base": float(features["base_eur"].iloc[i])})
    return pd.DataFrame(out)


def score_replay(
    readings: pd.DataFrame, prices: pd.Series, zone: str, lags=REPLAY_LAGS
) -> list[dict]:
    """Score the live rule on history, for each availability lag ``k``.

    One call per weekday target ``T``, made from the last reading dated on or before ``T - k`` (so
    a Monday or Tuesday target uses Friday's, as live) and no older than ``MAX_LAG_DAYS``.
    ``readings``: ``t``, ``zscore``, ``base``; ``prices``: base price of every calendar day by
    date, which is where the live outcome comes from too. A target without a price is skipped.

    ``naive_hit`` is the hit rate of :func:`naive_directions` on the same calls: what the
    fair-value model adds is the distance to that, not to 50%.
    """
    from da_fair_value.fundamental import fair_value_reading

    r = readings.sort_values("t").reset_index(drop=True)
    r["direction"] = [direction_of(fair_value_reading(z)[0]) for z in r["zscore"]]
    r["naive"] = r["t"].map(naive_directions(prices))
    px = prices.dropna().sort_index()
    targets = pd.DataFrame({"T": px.index, "target_price": px.to_numpy(dtype=float)})
    targets = targets[[is_counted(d.date()) for d in targets["T"]]]
    out = []
    for k in lags:
        left = targets.assign(cutoff=targets["T"] - pd.Timedelta(days=k))
        m = pd.merge_asof(left, r, left_on="cutoff", right_on="t").dropna(subset=["t", "naive"])
        m["lag"] = (m["T"] - m["t"]).dt.days
        m = m[m["lag"] <= MAX_LAG_DAYS]
        m["change"] = m["target_price"] - m["base"]
        calls = m[m["direction"] != "none"]
        if calls.empty:
            continue
        sign = np.where(calls["direction"] == "down", -1.0, 1.0)
        edge = calls["change"].to_numpy() * sign
        p_down, p_up = float((m["change"] < 0).mean()), float((m["change"] > 0).mean())
        naive_sign = np.where(calls["naive"] == "down", -1.0, 1.0)
        out.append(
            {
                "zone": zone,
                "min_lag": int(k),
                "mean_lag": float(calls["lag"].mean()),
                "n_calls": len(calls),
                "hit_rate": float((edge > 0).mean()),
                "expected_hit": float(np.where(sign < 0, p_down, p_up).mean()),
                "naive_hit": float((calls["change"].to_numpy() * naive_sign > 0).mean()),
                "mean_edge": float(edge.mean()),
                "median_edge": float(np.median(edge)),
                "first_day": calls["T"].min().date(),
                "last_day": calls["T"].max().date(),
            }
        )
    return out


# ---------------------------------------------------------------------------------- refresh pass

BACKTEST_CSV = Path(__file__).resolve().parents[1] / "results" / "hub_calls_backtest.csv"


def load_backtest(path: Path = BACKTEST_CSV) -> pd.DataFrame:
    """The committed replay (``scripts/replay_hub_calls.py``); empty if it has not been run."""
    if not path.exists():
        return _empty("hub_calls_backtest")
    df = pd.read_csv(path, parse_dates=["first_day", "last_day"])
    df["first_day"], df["last_day"] = df["first_day"].dt.date, df["last_day"].dt.date
    return df


def write_tables(
    conn: duckdb.DuckDBPyConnection,
    tables: dict[str, pd.DataFrame],
    schemas: dict[str, str] = TABLE_SCHEMAS,
) -> None:
    """Create every table of ``schemas`` and fill those that have rows in ``tables``."""
    for name, cols in schemas.items():
        conn.execute(f"CREATE OR REPLACE TABLE {name} ({cols})")
        df = tables.get(name)
        if df is not None and not df.empty:
            names = [c.split()[0] for c in cols.replace("\n", " ").split(",")]
            conn.register("_t", df[names])
            conn.execute(f"INSERT INTO {name} SELECT * FROM _t")
            conn.unregister("_t")


def finish_snapshot(
    path,
    power_daily: pd.DataFrame,
    now: datetime | None = None,
    *,
    issue=issue_calls,
    settle=settle_calls,
    build=build_hub_calls_tables,
) -> str:
    """Third pass of the refresh, on the new snapshot, after the frozen tables and before the swap.

    Issues this refresh's calls from ``frozen_signal_posture``, settles the calls whose target day
    is in ``power_daily``, rebuilds the ``hub_calls_*`` tables from the ledger and writes them into
    the snapshot at ``path`` with ``meta.hub_calls_build_error``. Nothing here may take the refresh
    down: a ledger, PostgreSQL or scoring error leaves the tables empty and the error in ``meta``
    (the page shows it). Returns that error text, ``""`` on success.
    """
    conn = duckdb.connect(str(path))
    try:
        error, tables = "", empty_tables()
        try:
            row = conn.execute(
                "SELECT payload, model_version FROM frozen_signal_posture WHERE key = ''"
            ).fetchone()
            if row:
                issue(json.loads(row[0])["zones"], row[1], power_daily, now)
            else:
                logger.warning("hub_calls: no frozen posture in the snapshot, nothing issued")
            settle(power_daily)
            tables = build(load_backtest())
        except Exception as exc:
            error = repr(exc)
            logger.warning(f"hub_calls failed, tables left empty: {error}")
        conn.execute("BEGIN TRANSACTION")
        try:
            write_tables(conn, tables)
            conn.execute("CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
            stamp = (now or datetime.now(UTC)).isoformat()
            for key, value in (("hub_calls_build_error", error), ("refreshed_at_hub_calls", stamp)):
                conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", [key, value])
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return error
    finally:
        conn.close()
