"""The /imbalance next-day direction as a call on the forecast ledger (Phase 91, call 2 of 4).

**What is called.** For the local delivery day ``D``: is the mean reBAP of ``D`` above or below the
mean of the five days before it? That is the ``rebap_excess`` the page's signal forecasts (target TC
of the imbalance registry, on the Berlin day). The evening refresh on ``D - 1`` logs it, before ``D``
starts, with a probability.

**Why this is not the page's own number.** ``imbalance.build_rebap_signal`` reads the reBAP and the
NRV-Saldo of ``D - 1``. On ``D - 1`` neither exists: a day's reBAP is published 11 to 20 days later
and the NRV of a day is complete only once the day is over. That signal can be computed for a past
day, not for tomorrow. Same model here (``imbalance.models.tc_ols``: three features, OLS on the last
252 days, at least 60), with each input as old as it really is at the evening refresh:

* wind forecast of ``D`` as % of load: complete at 18:30 Berlin on ``D - 1``. At the 13:45 UTC
  refresh it is not there yet, so that run logs nothing;
* NRV deviation of ``D - NRV_LAG`` (the last complete day);
* reBAP deviation of ``D - REBAP_LAG``, and only labels up to that day are fitted on. 21 days covers
  the longest publication pause measured (``REBAP_MAX_LAG_DAYS`` notes in market-data's
  ``fetchers/netztransparenz.py``).

An input that is missing or covers only part of its day means no call, never a guess. That depends on
what was published, not on the outcome.

**The reference is the calendar.** reBAP has a weekly shape, so each call logs next to the model's
probability the share of days above trend on the same weekday in the same fit window. Hit rate and
Brier score are shown for both on the same days: the model is worth its distance to that, not to 50%.

MF-D7 as in :mod:`hub_calls`: the ledger stores the outcome only, every score is derived here.
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from imbalance.models import tc_ols
from loguru import logger

from analytics.hub_calls import PROJECT, TZ, wilson, write_tables

MODEL = "tc_ols_asof"
MODEL_VERSION = "1"
TARGET = "rebap_excess_sign"
SUBJECT = "DE"
#: First day read from the database; calls can be scored from about six months later.
HISTORY_START = "2022-01-01"
#: Age in days, seen from ``D``, of the newest reBAP the call may use, as a feature or as a label.
REBAP_LAG = 21
#: Age in days of the NRV-Saldo: ``D - 1`` is still running at the evening refresh.
NRV_LAG = 2
TREND_DAYS = 5
MIN_TREND_DAYS = 3
#: The quickest publication seen is 10.3 days after the day ends.
OBSERVABLE_AFTER_DAYS = 10
#: A call whose day is still unpublished this long after it expires (the slowest seen is 39 days).
EXPIRE_AFTER_DAYS = 60
MIN_SCORED = 30
P_EPS = 1e-6

TABLE_SCHEMAS: dict[str, str] = {
    "imbalance_calls_ledger": """
        ledger_id BIGINT, issued_at VARCHAR, target_date DATE, direction VARCHAR, p_above DOUBLE,
        pred_excess DOUBLE, weekday_direction VARCHAR, p_weekday DOUBLE, status VARCHAR,
        excess DOUBLE, hit BOOLEAN, weekday_hit BOOLEAN, brier DOUBLE, brier_weekday DOUBLE""",
    "imbalance_calls_summary": """
        n_calls INTEGER, n_scored INTEGER, n_pending INTEGER, n_expired INTEGER, hit_rate DOUBLE,
        hit_lo DOUBLE, hit_hi DOUBLE, weekday_hit DOUBLE, brier DOUBLE, brier_weekday DOUBLE""",
    "imbalance_calls_backtest": """
        period VARCHAR, n_calls INTEGER, hit_rate DOUBLE, weekday_hit DOUBLE, diff_lo DOUBLE,
        diff_hi DOUBLE, brier DOUBLE, brier_weekday DOUBLE, first_day DATE, last_day DATE,
        run_id VARCHAR""",
}
BACKTEST_CSV = Path(__file__).resolve().parents[1] / "results" / "imbalance_calls_backtest.csv"


def _columns(name: str) -> list[str]:
    return [c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]


def empty_tables() -> dict[str, pd.DataFrame]:
    """The three tables with their columns and no rows."""
    return {name: pd.DataFrame(columns=_columns(name)) for name in TABLE_SCHEMAS}


# ---------------------------------------------------------------------------------- inputs


def daily_means(quarters: pd.DataFrame) -> pd.DataFrame:
    """Mean of each column per Berlin day, NaN unless every quarter-hour of the day is there.

    ``quarters`` is indexed by UTC-naive quarter-hour start. A day has 92, 96 or 100 of them. The
    result is on a gap-free calendar, so a row shift counts calendar days.
    """
    from quant_lib.power import time as pt

    if quarters.empty:
        return pd.DataFrame(columns=quarters.columns, index=pd.DatetimeIndex([]), dtype=float)
    g = quarters.astype(float).groupby(pt.local_day(quarters.index, TZ).to_numpy())
    means, counts = g.mean(), g.count()
    cal = pd.date_range(means.index.min(), means.index.max(), freq="D")
    need = 4 * np.array([pt.hours_in_local_day(d, TZ) for d in means.index])
    return means.where(counts.eq(need, axis=0)).reindex(cal)


def load_daily(start: str = HISTORY_START) -> pd.DataFrame:
    """``rebap`` (EUR/MWh), ``nrv`` (MW) and ``wind_pct`` per Berlin day, from ``market_data``.

    Wind is the day-ahead forecast, on- and offshore, as % of the load forecast (the model's
    ``wind_pct``), and needs all three series complete.
    """
    from loaders._base import _query, get_read_conn

    conn = get_read_conn()
    try:
        imb = _query(
            conn,
            "SELECT ts, long_eur_mwh AS rebap, nrv_mw AS nrv FROM imbalance_prices_de "
            "WHERE ts >= %s ORDER BY ts",
            [start],
        )
        wind = _query(
            conn,
            "SELECT ts, tech, mw FROM power_generation_forecast WHERE zone = 'DE-LU' "
            "AND forecast_type = 'DA' AND tech IN ('wind_onshore', 'wind_offshore') AND ts >= %s",
            [start],
        )
        load = _query(
            conn,
            "SELECT ts, mw AS load FROM power_load WHERE zone = 'DE-LU' AND kind = 'forecast' "
            "AND ts >= %s",
            [start],
        )
    finally:
        conn.close()
    parts = [
        imb.set_index("ts"),
        wind.pivot(index="ts", columns="tech", values="mw").reindex(
            columns=["wind_onshore", "wind_offshore"]
        ),
        load.set_index("ts"),
    ]
    quarters = pd.concat(parts, axis=1).sort_index()
    quarters.index = pd.DatetimeIndex(quarters.index)
    d = daily_means(quarters)
    d["wind_pct"] = 100 * (d["wind_onshore"] + d["wind_offshore"]) / d["load"].where(d["load"] > 0)
    return d[["rebap", "nrv", "wind_pct"]]


# ---------------------------------------------------------------------------------- the model


def _deviation(s: pd.Series) -> pd.Series:
    """Each day minus the mean of the ``TREND_DAYS`` days before it (at least three known)."""
    return s - s.shift(1).rolling(TREND_DAYS, min_periods=MIN_TREND_DAYS).mean()


def predictions(
    daily: pd.DataFrame, rebap_lag: int = REBAP_LAG, nrv_lag: int = NRV_LAG
) -> pd.DataFrame:
    """Walk-forward call for every day with its three inputs, on what was public the evening before.

    ``daily`` is :func:`load_daily`'s frame. Day ``t`` is fitted on the last ``tc_ols.TRAIN`` days
    that have features and a label and are at least ``rebap_lag`` days older than ``t``. Columns, by
    day: ``pred_excess``, ``p_above`` (normal, with the RMS of the model's own past errors whose
    outcome was public, at least ``tc_ols.MIN_OBS``; a day without them is dropped),
    ``p_weekday``, ``excess`` (NaN while unknown), ``n_train``, ``fit_end``.
    """
    from scipy.stats import norm

    cols = ["pred_excess", "p_above", "p_weekday", "excess", "n_train", "fit_end"]
    excess = _deviation(daily["rebap"])
    f = pd.DataFrame(
        {
            "wind_fc_d": daily["wind_pct"],
            "rebap_dev_lag1": excess.shift(rebap_lag),
            "nrv_dev_lag1": _deviation(daily["nrv"]).shift(nrv_lag),
            "excess": excess,
        }
    ).dropna(subset=tc_ols.FEATURES)
    X = np.column_stack([np.ones(len(f)), f[tc_ols.FEATURES].to_numpy(float)])
    y, days = f["excess"].to_numpy(float), f.index
    dow = days.dayofweek.to_numpy()
    labelled = np.flatnonzero(np.isfinite(y))
    pred = np.full(len(f), np.nan)
    rows = []
    for t in range(len(f)):
        last = days[t] - pd.Timedelta(days=rebap_lag)
        known = labelled[: np.searchsorted(days[labelled], last, side="right")]
        if len(known) < tc_ols.MIN_OBS:
            continue
        err = (y - pred)[known]
        err = err[np.isfinite(err)][-tc_ols.TRAIN :]
        fit = known[-tc_ols.TRAIN :]
        coef, *_ = np.linalg.lstsq(X[fit], y[fit], rcond=None)
        pred[t] = X[t] @ coef
        if len(err) < tc_ols.MIN_OBS:
            continue
        p = float(norm.cdf(pred[t] / math.sqrt(float(np.mean(err**2)))))
        same = fit[dow[fit] == dow[t]]
        rows.append(
            (
                days[t],
                float(pred[t]),
                min(max(p, P_EPS), 1 - P_EPS),
                float((y[same if len(same) else fit] > 0).mean()),
                float(y[t]),
                len(fit),
                days[fit[-1]],
            )
        )
    return pd.DataFrame(rows, columns=["day", *cols]).set_index("day")


def direction(p: float) -> str:
    """``above`` the five-day trend at one half or more, else ``below``."""
    return "above" if p >= 0.5 else "below"


# ---------------------------------------------------------------------------------- the ledger


def target_day(issued_at: datetime) -> date:
    """The next Berlin day: the first one that has not started."""
    if issued_at.tzinfo is None:
        raise ValueError("issued_at must be tz-aware")
    return pd.Timestamp(issued_at).tz_convert(TZ).date() + timedelta(days=1)


def observable_after(day: date) -> datetime:
    """End of Berlin day ``day`` plus the quickest publication seen."""
    end = pd.Timestamp(day) + pd.Timedelta(days=1 + OBSERVABLE_AFTER_DAYS)
    return end.tz_localize(TZ).tz_convert("UTC").to_pydatetime()


def build_call_rows(daily: pd.DataFrame, issued_at: datetime) -> list[dict]:
    """The ledger row for tomorrow, or none when an input is not published yet (logged)."""
    from quant_lib.forecast.ledger import horizon_label

    day = target_day(issued_at)
    t = pd.Timestamp(day)
    inputs = {
        "wind_pct": ("wind_pct", day),
        "nrv": ("nrv", day - timedelta(days=NRV_LAG)),
        "rebap": ("rebap", day - timedelta(days=REBAP_LAG)),
    }
    missing = [
        f"{c} of {d}" for c, d in inputs.values() if pd.isna(daily[c].get(pd.Timestamp(d), np.nan))
    ]
    if missing:
        logger.info(f"imbalance_calls: no call for {day}, not published: {', '.join(missing)}")
        return []
    pred = predictions(daily)
    if t not in pred.index:
        logger.warning(f"imbalance_calls: no prediction for {day} (too little history)")
        return []
    r = pred.loc[t]
    return [
        {
            "issued_at": issued_at,
            "project": PROJECT,
            "model": MODEL,
            "model_version": MODEL_VERSION,
            "target": TARGET,
            "subject": SUBJECT,
            "horizon": horizon_label(issued_at, day, TZ),
            "series_id": day.isoformat(),
            "prediction": {
                "target_date": day.isoformat(),
                "direction": direction(r["p_above"]),
                "p_above": float(r["p_above"]),
                "pred_excess": float(r["pred_excess"]),
                "weekday_direction": direction(r["p_weekday"]),
                "p_weekday": float(r["p_weekday"]),
                "n_train": int(r["n_train"]),
                "fit_end": r["fit_end"].date().isoformat(),
                "input_days": {k: d.isoformat() for k, (_, d) in inputs.items()},
            },
            "target_observable_after": observable_after(day),
        }
    ]


def settle_updates(pending: pd.DataFrame, daily: pd.DataFrame, now: datetime) -> list[dict]:
    """Outcome updates for pending calls (``loaders.ledger.record_outcomes``).

    A call settles once its day and the five before it are all published (so a late day cannot
    change the trend afterwards), and expires unobserved ``EXPIRE_AFTER_DAYS`` after its day.
    """
    # ``sum`` is NaN as soon as one of the six days is (``count`` would not be).
    complete = daily["rebap"].rolling(TREND_DAYS + 1).sum().notna()
    excess = _deviation(daily["rebap"]).where(complete)
    out = []
    for r in pending.itertuples():
        day = pd.Timestamp(r.prediction["target_date"])
        value = excess.get(day, np.nan)
        if now < r.target_observable_after:
            continue
        if pd.notna(value):
            outcome = {
                "status": "observed",
                "excess": float(value),
                "rebap_mean": float(daily["rebap"][day]),
            }
        elif (now.date() - day.date()).days >= EXPIRE_AFTER_DAYS:
            outcome = {"status": "no_observation"}
        else:
            continue
        out.append({"ledger_id": int(r.ledger_id), "outcome": outcome})
    return out


# ---------------------------------------------------------------------------------- scores


def _scores(p: pd.Series, excess: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Hit (a day exactly on trend is a miss) and Brier score of probabilities ``p``."""
    hit = ((p >= 0.5) & (excess > 0)) | ((p < 0.5) & (excess < 0))
    return hit, (p - (excess > 0)) ** 2


def derive(ledger: pd.DataFrame) -> pd.DataFrame:
    """One row per ledger row, scores derived from ``(prediction, outcome)``, oldest day first."""
    rows = []
    for r in ledger.itertuples():
        p = r.prediction
        o = getattr(r, "outcome", None)  # ``pending`` frames have no outcome column
        o = o if isinstance(o, dict) else None
        rows.append(
            {
                "ledger_id": int(r.ledger_id),
                "issued_at": pd.Timestamp(r.issued_at)
                .tz_convert("UTC")
                .strftime("%Y-%m-%dT%H:%M:%SZ"),
                "target_date": pd.Timestamp(p["target_date"]).date(),
                **{
                    k: p[k]
                    for k in (
                        "direction",
                        "p_above",
                        "pred_excess",
                        "weekday_direction",
                        "p_weekday",
                    )
                },
                "status": "pending" if o is None else o["status"],
                "excess": o.get("excess") if o else None,
            }
        )
    d = pd.DataFrame(rows, columns=_columns("imbalance_calls_ledger"))
    seen = d["status"] == "observed"
    for p_col, hit_col, brier_col in (
        ("p_above", "hit", "brier"),
        ("p_weekday", "weekday_hit", "brier_weekday"),
    ):
        hit, brier = _scores(d[p_col].astype(float), d["excess"].astype(float))
        d[hit_col] = hit.astype(object).where(seen, None)
        d[brier_col] = brier.where(seen)
    return d.sort_values("target_date", ignore_index=True)


def summary_table(derived: pd.DataFrame) -> pd.DataFrame:
    """One row: counts, hit rate with its Wilson interval, Brier, and the weekday rule's."""
    if derived.empty:
        return empty_tables()["imbalance_calls_summary"]
    s = derived[derived["status"] == "observed"]
    k, n = int(s["hit"].sum()), len(s)
    lo, hi = wilson(k, n)
    row = {
        "n_calls": len(derived),
        "n_scored": n,
        "n_pending": int((derived["status"] == "pending").sum()),
        "n_expired": int((derived["status"] == "no_observation").sum()),
        "hit_rate": k / n if n else None,
        "hit_lo": lo if n else None,
        "hit_hi": hi if n else None,
        "weekday_hit": int(s["weekday_hit"].sum()) / n if n else None,
        "brier": float(s["brier"].mean()) if n else None,
        "brier_weekday": float(s["brier_weekday"].mean()) if n else None,
    }
    return pd.DataFrame([row])


def score_replay(pred: pd.DataFrame) -> list[dict]:
    """Scores of past :func:`predictions`, for all days and per year.

    ``diff_lo`` / ``diff_hi``: 95% interval of hit rate minus the weekday rule's, from a paired
    bootstrap over 20-day blocks.
    """
    from quant_lib.validation.bootstrap import paired_difference_bootstrap

    s = pred.dropna(subset=["excess"])
    out = []
    years = s.index.year.astype(str)
    for period in ["all", *sorted(years.unique())]:
        g = s if period == "all" else s[years == period]
        hit, brier = _scores(g["p_above"], g["excess"])
        w_hit, w_brier = _scores(g["p_weekday"], g["excess"])
        ci = paired_difference_bootstrap(
            hit.to_numpy(float), w_hit.to_numpy(float), np.mean, block_size=20
        )
        out.append(
            {
                "period": period,
                "n_calls": len(g),
                "hit_rate": float(hit.mean()),
                "weekday_hit": float(w_hit.mean()),
                "diff_lo": float(ci["ci_low"]),
                "diff_hi": float(ci["ci_high"]),
                "brier": float(brier.mean()),
                "brier_weekday": float(w_brier.mean()),
                "first_day": g.index.min().date(),
                "last_day": g.index.max().date(),
            }
        )
    return out


# ---------------------------------------------------------------------------------- refresh pass


def load_backtest(path: Path = BACKTEST_CSV) -> pd.DataFrame:
    """The committed replay (``scripts/replay_imbalance_calls.py``); empty if it has not been run."""
    if not path.exists():
        return empty_tables()["imbalance_calls_backtest"]
    df = pd.read_csv(path, parse_dates=["first_day", "last_day"], dtype={"period": str})
    df["first_day"], df["last_day"] = df["first_day"].dt.date, df["last_day"].dt.date
    return df


def build_tables(ledger: pd.DataFrame, backtest: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The three tables from the ledger rows (settled and pending) and the stored replay."""
    derived = derive(ledger)
    return {
        "imbalance_calls_ledger": derived,
        "imbalance_calls_summary": summary_table(derived),
        "imbalance_calls_backtest": backtest,
    }


def run_calls(now: datetime) -> dict[str, pd.DataFrame]:
    """Issue tomorrow's call, settle what is published, and build the tables from the ledger."""
    from loaders import ledger as lg

    daily = load_daily()
    rows = build_call_rows(daily, now)
    n = lg.log_forecasts(rows) if rows else 0
    kw = {"targets": [TARGET]}
    updates = settle_updates(lg.pending(PROJECT, MODEL, **kw), daily, now)
    settled = lg.record_outcomes(updates) if updates else 0
    frames = [lg.load_scored(PROJECT, MODEL, **kw), lg.pending(PROJECT, MODEL, **kw)]
    logger.info(f"imbalance_calls: {n} new, {settled} settled, {len(frames[1])} pending")
    frames = [f for f in frames if not f.empty]
    ledger = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return build_tables(ledger, load_backtest())


def finish_snapshot(path, now: datetime | None = None, *, run=run_calls) -> str:
    """Part of the refresh's third pass, after :func:`analytics.hub_calls.finish_snapshot`.

    Same failure policy: a ledger or scoring error leaves the tables empty with the error in
    ``meta.imbalance_calls_build_error`` and never takes the refresh, or the other calls, down.
    Returns the error text, ``""`` on success.
    """
    now = now or datetime.now(UTC)
    error, tables = "", empty_tables()
    try:
        tables = run(now)
    except Exception as exc:
        error = repr(exc)
        logger.warning(f"imbalance_calls failed, tables left empty: {error}")
    meta = {"imbalance_calls_build_error": error, "refreshed_at_imbalance_calls": now.isoformat()}
    conn = duckdb.connect(str(path))
    try:
        conn.execute("BEGIN TRANSACTION")
        write_tables(conn, tables, TABLE_SCHEMAS)
        conn.execute("CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        for item in meta.items():
            conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", list(item))
        conn.execute("COMMIT")
    finally:
        conn.close()
    return error
