"""The nuclear heat-risk level as a call on the forecast ledger (Phase 91, last call).

**What is called.** For each plant of ``/generation``'s heat panel and the next French day ``D``: the
panel's level (``heat_risk``: forecast maximum air temperature plus the month's river offset, against
24, 27 and 29 C). Any level above ``normal`` is an alert, and an alert claims that the plant runs
below its capacity for environmental reasons at some point of ``D``. ``normal`` claims it does not.
May to September only: outside those months the level is ``normal`` by construction, so nothing
is logged.

**The outcome is EDF's own word.** EDF publishes every unit reduction on ENTSO-E (document A80), and a
cut made to protect the river says so in its reason ("Environmental issues", "Causes externes liees a
l'environnement"). The outage recorder in market-data keeps the notices as they appear. A day is
settled from the last revision seen of each notice, cancelled ones dropped; a day the recorder did
not poll after noon is never observed, because a hole must not read as "no cut".

**The reference has no weather in it.** Heat cuts come in runs, so each call logs next to the level
whether the plant was already cut on the last complete day before the issue. The level is worth its
distance to that.

**Cuts are rare**, so a hit rate would reward never alerting. Scores: precision (alerts followed by
a cut), recall (cuts that had an alert) and the critical success index, hits / (hits + false alarms
+ misses), for the level and for the reference on the same plant-days.

MF-D7 as in :mod:`hub_calls`: the ledger stores the outcome only, every score is derived here.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from loguru import logger

from analytics.heat_risk import _MONTHLY_RIVER_OFFSET, NUCLEAR_PLANTS, SUMMER_MONTHS, _alert
from analytics.hub_calls import PROJECT, write_tables

MODEL = "heat_alert_level"
MODEL_VERSION = "1"
TARGET = "nuclear_heat_cut"
TZ = "Europe/Paris"
PLANTS = [p["code"] for p in NUCLEAR_PLANTS]
#: A day counts as observed only if the outage recorder answered at or after this local hour.
POLL_FROM_HOUR = 12
#: Plant-days with a cut or an alert before a live score is shown as more than counts.
MIN_EVENTS = 30
#: Block length of the bootstrap, in days: a heat wave is one event, not ten.
BLOCK_DAYS = 10
N_BOOT = 2000
CANCELLED = "A09"
#: EDF writes the plant's name differently from the panel for this one only.
_UNIT_PLANT = {"ST ALBAN": "SAINT_ALBAN"}
_ENVIRONMENT = re.compile(r"environ", re.IGNORECASE)

_SCORES = ("precision", "recall", "csi", "ref_precision", "ref_recall", "ref_csi")
_SCORE_COLS = ", ".join(f"{c} DOUBLE" for c in _SCORES)
TABLE_SCHEMAS: dict[str, str] = {
    "heat_calls_ledger": """
        ledger_id BIGINT, issued_at VARCHAR, target_date DATE, plant_code VARCHAR, level VARCHAR,
        alert BOOLEAN, reference BOOLEAN, temp_max_c DOUBLE, river_c DOUBLE, status VARCHAR,
        cut BOOLEAN""",
    "heat_calls_summary": f"""
        n_calls INTEGER, n_scored INTEGER, n_pending INTEGER, n_expired INTEGER, n_cut INTEGER,
        n_alert INTEGER, n_ref INTEGER, n_hit INTEGER, n_ref_hit INTEGER, {_SCORE_COLS}""",
    "heat_calls_backtest": f"""
        scope VARCHAR, key VARCHAR, n_scored INTEGER, n_cut INTEGER, n_alert INTEGER,
        n_ref INTEGER, n_hit INTEGER, n_ref_hit INTEGER, {_SCORE_COLS}, diff_lo DOUBLE,
        diff_hi DOUBLE, first_day DATE, last_day DATE, run_id VARCHAR""",
}
BACKTEST_CSV = Path(__file__).resolve().parents[1] / "results" / "heat_calls_backtest.csv"


def _columns(name: str) -> list[str]:
    return [c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]


def empty_tables() -> dict[str, pd.DataFrame]:
    """The three tables with their columns and no rows."""
    return {name: pd.DataFrame(columns=_columns(name)) for name in TABLE_SCHEMAS}


# ---------------------------------------------------------------------------------- the level


def river_and_level(temp_max_c: float, day: date) -> tuple[float, str]:
    """Estimated river temperature and level of ``day``: the panel's own rule on a forecast day."""
    river = round(temp_max_c + _MONTHLY_RIVER_OFFSET[day.month], 1)
    return river, _alert(river, day.month)


# ---------------------------------------------------------------------------------- the outcome


def _day_start(day: date) -> pd.Timestamp:
    return pd.Timestamp(day).tz_localize(TZ)


def plant_of(unit_name: str | None) -> str | None:
    """Panel code of an ENTSO-E unit name (``BUGEY 3`` -> ``BUGEY``), None if not on the panel."""
    name = re.sub(r"\s*\d+$", "", (unit_name or "").strip().upper())
    code = _UNIT_PLANT.get(name, name)
    return code if code in PLANTS else None


def is_environmental_cut(notice: dict) -> bool:
    """A notice still in force that gives the environment as its reason."""
    return notice["doc_status"] != CANCELLED and bool(
        _ENVIRONMENT.search(str(notice["reason"] or ""))
    )


def cut_days(notices: Iterable[dict]) -> set[tuple[str, date]]:
    """``(plant, local day)`` pairs with at least one unit held below capacity for the environment.

    ``notices`` holds one revision per event (the last), with ``available`` as the recorder stores it:
    ``[[start, end, MW], ...]``.
    """
    out: set[tuple[str, date]] = set()
    for n in notices:
        plant = plant_of(n["unit_name"])
        if plant is None or not is_environmental_cut(n):
            continue
        for a, b, mw in n["available"]:
            start, end = (pd.Timestamp(x).tz_convert(TZ) for x in (a, b))
            if end <= start or (n["nominal_mw"] is not None and mw >= n["nominal_mw"]):
                continue
            day, last = start.date(), (end - pd.Timedelta(microseconds=1)).date()
            while day <= last:
                out.add((plant, day))
                day += timedelta(days=1)
    return out


def polled_days(polls: Iterable) -> set[date]:
    """Local days on which a successful poll ran at or after ``POLL_FROM_HOUR``."""
    local = [pd.Timestamp(p).tz_convert(TZ) for p in polls]
    return {t.date() for t in local if t.hour >= POLL_FROM_HOUR}


def load_outcomes(first: date) -> tuple[set[tuple[str, date]], set[date]]:
    """Cut plant-days and observed days since ``first``, from the outage recorder's tables."""
    from loaders._base import _query, get_read_conn

    since = _day_start(first).to_pydatetime()
    conn = get_read_conn()
    try:
        polls = _query(
            conn,
            "SELECT poll_at FROM recorder_polls WHERE recorder = 'outages' AND item = 'FR/A80' "
            "AND error IS NULL AND poll_at >= %s",
            [since],
        )
        # The last revision first, then the dates: a revision may have moved the event away.
        notices = _query(
            conn,
            "SELECT * FROM (SELECT DISTINCT ON (mrid) unit_name, doc_status, reason, nominal_mw, "
            "available, end_ts FROM entsoe_outage_revision WHERE zone = 'FR' AND doc_type = 'A80' "
            "AND psr_type = 'B14' ORDER BY mrid, revision DESC, last_seen_at DESC) n "
            "WHERE end_ts > %s",
            [since],
        )
    finally:
        conn.close()
    notices = notices.astype(object).where(notices.notna(), None)
    return cut_days(notices.to_dict("records")), polled_days(polls["poll_at"])


# ---------------------------------------------------------------------------------- the ledger


def target_day(issued_at: datetime) -> date:
    """The next French day: the first one that has not started."""
    if issued_at.tzinfo is None:
        raise ValueError("issued_at must be tz-aware")
    return pd.Timestamp(issued_at).tz_convert(TZ).date() + timedelta(days=1)


def reference_day(day: date) -> date:
    """The last day that is complete when the call for ``day`` is issued, the day before."""
    return day - timedelta(days=2)


def build_call_rows(
    trend: pd.DataFrame, cuts: set[tuple[str, date]], observed: set[date], issued_at: datetime
) -> list[dict]:
    """One ledger row per plant for tomorrow; none out of season or without the reference day.

    ``trend`` is the panel's ``nuclear_heat_risk_trend`` (``plant_code``, ``obs_date``,
    ``temp_max_c``), so the call is on the same forecast the page shows.
    """
    from quant_lib.forecast.ledger import horizon_label

    day = target_day(issued_at)
    if day.month not in SUMMER_MONTHS:
        return []
    ref_day = reference_day(day)
    if ref_day not in observed:
        logger.warning(f"heat_calls: no call for {day}, outage recorder has no poll on {ref_day}")
        return []
    temps = (
        {}
        if trend.empty
        else trend[trend["obs_date"].astype(str) == day.isoformat()]
        .set_index("plant_code")["temp_max_c"]
        .to_dict()
    )
    rows = []
    for plant in PLANTS:
        t = temps.get(plant)
        if t is None or pd.isna(t):
            logger.warning(f"heat_calls: no call for {plant} on {day}, no temperature forecast")
            continue
        river, level = river_and_level(float(t), day)
        rows.append(
            {
                "issued_at": issued_at,
                "project": PROJECT,
                "model": MODEL,
                "model_version": MODEL_VERSION,
                "target": TARGET,
                "subject": plant,
                "horizon": horizon_label(issued_at, day, TZ),
                "series_id": day.isoformat(),
                "prediction": {
                    "target_date": day.isoformat(),
                    "level": level,
                    "alert": level != "normal",
                    "temp_max_c": float(t),
                    "river_c": river,
                    "reference": (plant, ref_day) in cuts,
                    "reference_day": ref_day.isoformat(),
                },
                "target_observable_after": _day_start(day + timedelta(days=1))
                .tz_convert("UTC")
                .to_pydatetime(),
            }
        )
    return rows


def settle_updates(
    pending: pd.DataFrame, cuts: set[tuple[str, date]], observed: set[date], now: datetime
) -> list[dict]:
    """Outcome updates for the calls whose day is over (``loaders.ledger.record_outcomes``).

    A day the recorder missed cannot be polled afterwards, so it expires at once.
    """
    out = []
    for r in pending.itertuples():
        if now < r.target_observable_after:
            continue
        day = date.fromisoformat(r.prediction["target_date"])
        outcome = (
            {"status": "observed", "cut": (r.subject, day) in cuts}
            if day in observed
            else {"status": "no_observation"}
        )
        out.append({"ledger_id": int(r.ledger_id), "outcome": outcome})
    return out


# ---------------------------------------------------------------------------------- scores


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def _csi(hit: float, called: float, cut: float) -> float | None:
    """Critical success index: hits / (hits + false alarms + misses)."""
    return _ratio(hit, called + cut - hit)


def score(days: pd.DataFrame) -> dict:
    """Counts and scores of settled plant-days (boolean ``alert``, ``reference``, ``cut``)."""
    a, r, c = (days[k].to_numpy(bool) for k in ("alert", "reference", "cut"))
    n = {
        "n_scored": len(days),
        "n_cut": int(c.sum()),
        "n_alert": int(a.sum()),
        "n_ref": int(r.sum()),
        "n_hit": int((a & c).sum()),
        "n_ref_hit": int((r & c).sum()),
    }
    return {
        **n,
        "precision": _ratio(n["n_hit"], n["n_alert"]),
        "recall": _ratio(n["n_hit"], n["n_cut"]),
        "csi": _csi(n["n_hit"], n["n_alert"], n["n_cut"]),
        "ref_precision": _ratio(n["n_ref_hit"], n["n_ref"]),
        "ref_recall": _ratio(n["n_ref_hit"], n["n_cut"]),
        "ref_csi": _csi(n["n_ref_hit"], n["n_ref"], n["n_cut"]),
    }


def csi_difference_interval(days: pd.DataFrame) -> tuple[float | None, float | None]:
    """95% interval of the level's CSI minus the reference's, over blocks of whole days.

    All plants of a day are drawn together. Draws in which either score is undefined are left out.
    """
    from quant_lib.validation.bootstrap import circular_block_bootstrap

    f = pd.DataFrame(
        {
            "alert": days["alert"],
            "ref": days["reference"],
            "cut": days["cut"],
            "hit": days["alert"] & days["cut"],
            "ref_hit": days["reference"] & days["cut"],
        }
    ).astype(float)
    m = f.groupby(days["target_date"]).sum().sort_index().to_numpy()

    def diff(pos: np.ndarray) -> float:
        alert, ref, cut, hit, ref_hit = m[pos.astype(int)].sum(axis=0)
        a, b = _csi(hit, alert, cut), _csi(ref_hit, ref, cut)
        return math.nan if a is None or b is None else a - b

    draws = circular_block_bootstrap(
        np.arange(len(m)), diff, n_boot=N_BOOT, block_size=min(BLOCK_DAYS, len(m))
    )
    draws = draws[np.isfinite(draws)]
    if len(draws) < N_BOOT / 2:
        return None, None
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return float(lo), float(hi)


def derive(ledger: pd.DataFrame) -> pd.DataFrame:
    """One row per ledger row with its outcome, oldest day first."""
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
                "target_date": date.fromisoformat(p["target_date"]),
                "plant_code": r.subject,
                **{k: p[k] for k in ("level", "alert", "reference", "temp_max_c", "river_c")},
                "status": "pending" if o is None else o["status"],
                "cut": o.get("cut") if o else None,
            }
        )
    d = pd.DataFrame(rows, columns=_columns("heat_calls_ledger"))
    return d.sort_values(["target_date", "plant_code"], ignore_index=True)


def summary_table(derived: pd.DataFrame) -> pd.DataFrame:
    """One row: counts and scores of the live calls; empty before the first one."""
    if derived.empty:
        return empty_tables()["heat_calls_summary"]
    row = {
        "n_calls": len(derived),
        "n_pending": int((derived["status"] == "pending").sum()),
        "n_expired": int((derived["status"] == "no_observation").sum()),
        **score(derived[derived["status"] == "observed"]),
    }
    return pd.DataFrame([row])


def score_replay(days: pd.DataFrame) -> list[dict]:
    """Scores of past plant-days (``target_date``, ``plant_code`` and the three flags).

    One row for everything, one per summer, one per plant. The interval is given for the first two.
    """
    years = pd.to_datetime(days["target_date"]).dt.year.astype(str)
    groups = [("all", "all", days)]
    groups += [("year", y, days[years == y]) for y in sorted(years.unique())]
    groups += [("plant", p, days[days["plant_code"] == p]) for p in PLANTS]
    out = []
    for scope, key, g in groups:
        if g.empty:
            continue
        lo, hi = (None, None) if scope == "plant" else csi_difference_interval(g)
        out.append(
            {
                "scope": scope,
                "key": key,
                **score(g),
                "diff_lo": lo,
                "diff_hi": hi,
                "first_day": g["target_date"].min(),
                "last_day": g["target_date"].max(),
            }
        )
    return out


# ---------------------------------------------------------------------------------- refresh pass


def load_backtest(path: Path = BACKTEST_CSV) -> pd.DataFrame:
    """The committed replay (``scripts/replay_heat_calls.py``); empty if it has not been run."""
    if not path.exists():
        return empty_tables()["heat_calls_backtest"]
    df = pd.read_csv(path, parse_dates=["first_day", "last_day"], dtype={"key": str})
    df["first_day"], df["last_day"] = df["first_day"].dt.date, df["last_day"].dt.date
    return df


def build_tables(ledger: pd.DataFrame, backtest: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The three tables from the ledger rows (settled and pending) and the stored replay."""
    derived = derive(ledger)
    return {
        "heat_calls_ledger": derived,
        "heat_calls_summary": summary_table(derived),
        "heat_calls_backtest": backtest,
    }


def run_calls(trend: pd.DataFrame, now: datetime) -> dict[str, pd.DataFrame]:
    """Issue tomorrow's calls in season, settle the days that are over, build the tables."""
    from loaders import ledger as lg

    kw = {"targets": [TARGET]}
    waiting = lg.pending(PROJECT, MODEL, **kw)
    days = [date.fromisoformat(p["target_date"]) for p in waiting.get("prediction", [])]
    cuts, observed = load_outcomes(min([reference_day(target_day(now)), *days]))
    rows = build_call_rows(trend, cuts, observed, now)
    n = lg.log_forecasts(rows) if rows else 0
    updates = settle_updates(waiting, cuts, observed, now)
    settled = lg.record_outcomes(updates) if updates else 0
    frames = [lg.load_scored(PROJECT, MODEL, **kw), lg.pending(PROJECT, MODEL, **kw)]
    logger.info(f"heat_calls: {n} new, {settled} settled, {len(frames[1])} pending")
    frames = [f for f in frames if not f.empty]
    ledger = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return build_tables(ledger, load_backtest())


def finish_snapshot(
    path, trend: pd.DataFrame, now: datetime | None = None, *, run=run_calls
) -> str:
    """Part of the refresh's third pass, after :func:`analytics.hub_calls.finish_snapshot`.

    Same failure policy: a ledger or scoring error leaves the tables empty with the error in
    ``meta.heat_calls_build_error`` and never takes the refresh, or the other calls, down.
    Returns the error text, ``""`` on success.
    """
    now = now or datetime.now(UTC)
    error, tables = "", empty_tables()
    try:
        tables = run(trend, now)
    except Exception as exc:
        error = repr(exc)
        logger.warning(f"heat_calls failed, tables left empty: {error}")
    meta = {"heat_calls_build_error": error, "refreshed_at_heat_calls": now.isoformat()}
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
