"""The desk's live price forecasts next to those of the EnergyBench models, for /track-record.

EnergyBench (https://energybench.live, data CC BY 4.0) has some 40 public models forecast the same prices every day, before
the same auction. One table, ``track_record_yardstick``: a row per desk model and EnergyBench model, on the delivery days
both forecast live. Backtests of either side never enter.

Both are scored on the outcome in the desk's ledger, in mean absolute error of the hourly price. EnergyBench's own scores are
not used: they are per quarter-hour, and its German "actual" is not the day-ahead auction price on 16 of 94 days.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger

from analytics.track_record import (
    BASELINE,
    MIN_PAIRED_DAYS,
    MODELS,
    PROJECT,
    SUBJECT,
    TARGET,
    _observed,
)

#: The desk's blends, headline first, and its naive baseline.
DESK_MODELS = (*(m for m in MODELS if m.startswith("blend_")), BASELINE)
#: An EnergyBench model is shown once it covers this share of the days the desk model was scored
#: on and EnergyBench published: a newcomer with two easy days would otherwise top the table.
MIN_SHARE = 0.5

TABLE_SCHEMAS: dict[str, str] = {
    "track_record_yardstick": """
        desk_model VARCHAR, model VARCHAR, n_days INTEGER, first_day DATE, last_day DATE,
        desk_mae DOUBLE, mae DOUBLE, days_closer INTEGER, p_holm DOUBLE""",
}
COLUMNS = [c.split()[0] for c in TABLE_SCHEMAS["track_record_yardstick"].split(",")]


def hourly(quarters: pd.DataFrame) -> pd.DataFrame:
    """Hourly means; an hour without its four quarter-hours is NaN."""
    by_hour = quarters.groupby(quarters.index.floor("h"))
    return by_hour.mean().where(by_hour.count() == 4)


def daily_errors(scored: pd.DataFrame, theirs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Mean absolute error per delivery day: the desk's models, then EnergyBench's.

    ``scored`` is ``loaders.ledger.load_scored``, ``theirs`` quarter-hourly prices per model. NaN
    where a model did not forecast every hour of the day.
    """
    theirs = hourly(theirs)
    desk, other = {}, {}
    for r in scored[scored["model"].isin(DESK_MODELS)].itertuples(index=False):
        if not _observed(r.outcome):
            continue
        day = pd.Timestamp(r.series_id).date()
        ts = pd.to_datetime(r.outcome["ts_utc"], utc=True)
        actual = pd.Series(r.outcome["actual"], index=ts, dtype=float)
        median = np.asarray(r.prediction["values"], dtype=float)[:, r.prediction["taus"].index(0.5)]
        mine = pd.Series(median, index=pd.to_datetime(r.prediction["ts_utc"], utc=True))
        desk[day, r.model] = (mine.reindex(ts) - actual).abs().mean(skipna=False)
        if day not in other:
            other[day] = theirs.reindex(ts).sub(actual, axis=0).abs().mean(skipna=False)
    if not desk:
        return pd.DataFrame(), pd.DataFrame()
    return (
        pd.Series(desk).unstack().sort_index(),
        pd.DataFrame(other).T.reindex(columns=theirs.columns).sort_index(),
    )


def build_tables(scored: pd.DataFrame, theirs: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Pure: no database."""
    from quant_lib.validation.forecast import diebold_mariano
    from quant_lib.validation.multiple_testing import holm

    rows: list[dict] = []
    if len(scored) and len(theirs):
        desk, other = daily_errors(scored, theirs)
        other = other.dropna(how="all")
        for m in [m for m in DESK_MODELS if m in desk]:
            mine = desk[m].dropna()
            mine = mine[mine.index.isin(other.index)]
            part = []
            for name in other.columns:
                both = pd.DataFrame({"desk": mine, "model": other[name]}).dropna()
                if both.empty or len(both) < MIN_SHARE * len(mine):
                    continue
                enough = len(both) >= MIN_PAIRED_DAYS
                part.append(
                    {
                        "desk_model": m,
                        "model": name,
                        "n_days": len(both),
                        "first_day": both.index.min(),
                        "last_day": both.index.max(),
                        "desk_mae": both["desk"].mean(),
                        "mae": both["model"].mean(),
                        "days_closer": int((both["desk"] < both["model"]).sum()),
                        "p": diebold_mariano(both["desk"], both["model"]).pvalue
                        if enough
                        else np.nan,
                    }
                )
            tested = [r for r in part if np.isfinite(r["p"])]
            for r, p in zip(tested, holm([r["p"] for r in tested]), strict=True):
                r["p_holm"] = float(p)
            rows += part
    return {"track_record_yardstick": pd.DataFrame(rows, columns=COLUMNS)}


def build_yardstick_tables() -> dict[str, pd.DataFrame]:
    """Read the ledger and the EnergyBench forecasts from market_data and build the table."""
    from loaders.energybench import load_energybench_prices
    from loaders.ledger import load_scored

    scored = load_scored(PROJECT, targets=[TARGET])
    scored = scored[scored["subject"] == SUBJECT]
    if scored.empty:
        return build_tables(scored, pd.DataFrame())
    # a delivery day starts on the UTC day before
    first = pd.Timestamp(scored["series_id"].min()).date() - pd.Timedelta(days=1)
    tables = build_tables(scored, load_energybench_prices(SUBJECT, first))
    logger.info(f"track_record_yardstick: {len(tables['track_record_yardstick'])} pairs")
    return tables
