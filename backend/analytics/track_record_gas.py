"""Live record of the forecast desk's US weekly gas storage forecast, for /track-record.

The desk (``~/quant/forecast-desk``, ``desk gas``) forecasts the change EIA prints in its Weekly
Natural Gas Storage Report, lower 48 and five regions, 24 hours before the report. This module
reads those ledger rows and the stored walk-forward through the market-data loaders. Two tables:

* ``track_record_gas_weeks``: one row per forecast, live and backtest told apart by ``source``.
* ``track_record_gas_scores``: scores per source, scope ('all' or a year, backtest only), region
  and model, with the paired comparison against the degree-day regression.

A forecast is one number a week with its quantiles, so nothing here is hourly: the German price
tables (``track_record.py``) are separate and a failure of one does not touch the other.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from loguru import logger

PROJECT = "forecast-desk"
TARGET = "us_gas_storage_change"
UNIT = "Bcf"
#: Display order. The baseline is the rule the model had to beat to go live.
MODELS = ("ridge", "dd_ols", "avg5", "last_year")
HEADLINE, BASELINE = "ridge", "dd_ols"
REGIONS = ("lower48", "east", "midwest", "south_central", "mountain", "pacific")
#: Paired weeks needed before a Diebold-Mariano test is shown, and its Newey-West lags (the
#: value locked in forecast-desk/docs/PREREG-gas-storage.md).
MIN_PAIRED_WEEKS = 20
DM_LAGS = 4

TABLE_SCHEMAS: dict[str, str] = {
    "track_record_gas_weeks": """
        source VARCHAR, model VARCHAR, region VARCHAR, week_ending DATE, issued_at VARCHAR,
        release_at VARCHAR, status VARCHAR, point DOUBLE, p01 DOUBLE, p10 DOUBLE, p90 DOUBLE,
        p99 DOUBLE, actual DOUBLE, crps DOUBLE, run_id VARCHAR""",
    "track_record_gas_scores": """
        source VARCHAR, scope VARCHAR, region VARCHAR, model VARCHAR, first_week DATE,
        last_week DATE, n_weeks INTEGER, crps DOUBLE, mae DOUBLE, bias DOUBLE, cov80 DOUBLE,
        cov98 DOUBLE, paired_n INTEGER, crps_diff DOUBLE, dm_p DOUBLE""",
}
_LEVELS = {"p01": 0.01, "p10": 0.1, "p90": 0.9, "p99": 0.99}


def _columns(name: str) -> list[str]:
    return [c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]


def empty_tables() -> dict[str, pd.DataFrame]:
    """Both tables with no rows."""
    return {name: pd.DataFrame(columns=_columns(name)) for name in TABLE_SCHEMAS}


def _iso(ts: Any) -> str:
    return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def weeks_table(rows: pd.DataFrame, source: str) -> pd.DataFrame:
    """One row per forecast. ``rows``: ledger or backtest frame, outcome absent when pending."""
    from quant_lib.forecast import crps_from_quantiles

    out = []
    for r in rows.itertuples(index=False):
        taus, values = r.prediction["taus"], r.prediction["values"][0]
        outcome = getattr(r, "outcome", None)
        row = {
            "source": source,
            "model": r.model,
            "region": r.subject,
            "week_ending": pd.Timestamp(r.series_id).date(),
            "issued_at": _iso(r.issued_at),
            "release_at": _iso(r.target_observable_after),
            "status": "pending",
            "point": r.prediction["point"][0],
            "run_id": getattr(r, "run_id", None),
            **{k: values[taus.index(t)] for k, t in _LEVELS.items()},
        }
        if isinstance(outcome, dict):
            row["status"] = outcome["status"]
            if outcome["status"] == "observed":
                y = float(outcome["actual"][0])
                row |= {
                    "status": "scored",
                    "actual": y,
                    "crps": float(crps_from_quantiles(np.array([y]), np.array([values]), taus)),
                }
        out.append(row)
    return pd.DataFrame(out, columns=_columns("track_record_gas_weeks"))


def _scores(part: pd.DataFrame) -> list[dict]:
    """Scores of each model of one source, scope and region, on its own scored weeks."""
    from quant_lib.validation.forecast import diebold_mariano

    crps = part.pivot(index="week_ending", columns="model", values="crps").sort_index()
    out = []
    for model in (m for m in MODELS if m in crps):
        own = part[part["model"] == model]
        error = own["point"] - own["actual"]
        row = {
            "model": model,
            "first_week": own["week_ending"].min(),
            "last_week": own["week_ending"].max(),
            "n_weeks": len(own),
            "crps": own["crps"].mean(),
            "mae": error.abs().mean(),
            "bias": error.mean(),
            "cov80": own["actual"].between(own["p10"], own["p90"]).mean(),
            "cov98": own["actual"].between(own["p01"], own["p99"]).mean(),
        }
        if model != BASELINE and BASELINE in crps:
            pair = crps[[model, BASELINE]].dropna()
            row["paired_n"] = len(pair)
            if len(pair):
                row["crps_diff"] = (pair[model] - pair[BASELINE]).mean()
            if len(pair) >= MIN_PAIRED_WEEKS:
                row["dm_p"] = diebold_mariano(pair[model], pair[BASELINE], lags=DM_LAGS).pvalue
        out.append(row)
    return out


def scores_table(weeks: pd.DataFrame) -> pd.DataFrame:
    """Scores over the scored weeks: every week of each source, and each year of the backtest."""
    scored = weeks[weeks["status"] == "scored"]
    rows = []
    for (source, region), part in scored.groupby(["source", "region"]):
        scopes = [("all", part)]
        if source == "backtest":
            year = part["week_ending"].map(lambda d: str(d.year))
            scopes += list(part.groupby(year))
        for scope, sub in scopes:
            rows += [
                {"source": source, "scope": scope, "region": region, **s} for s in _scores(sub)
            ]
    return pd.DataFrame(rows, columns=_columns("track_record_gas_scores"))


def build_tables(
    scored: pd.DataFrame, pending: pd.DataFrame, backtest: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """Both tables from the loaders' frames. Pure: no database."""
    parts = [
        weeks_table(f, source)
        for f, source in ((scored, "live"), (pending, "live"), (backtest, "backtest"))
        if not f.empty
    ]
    if not parts:
        return empty_tables()
    weeks = pd.concat(parts, ignore_index=True)
    weeks = weeks[weeks["model"].isin(MODELS) & weeks["region"].isin(REGIONS)]
    return {"track_record_gas_weeks": weeks, "track_record_gas_scores": scores_table(weeks)}


def build_gas_record_tables() -> dict[str, pd.DataFrame]:
    """Read the desk's ledger rows and its latest stored backtest, and build the tables."""
    from loaders.backtest import load_backtest
    from loaders.ledger import load_scored, pending

    tables = build_tables(
        load_scored(PROJECT, targets=[TARGET]),
        pending(PROJECT, targets=[TARGET]),
        load_backtest(PROJECT, TARGET),
    )
    logger.info("track_record_gas: " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()))
    return tables
