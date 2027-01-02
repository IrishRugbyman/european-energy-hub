"""The TSOs' own estimate of the German imbalance price, next to the settled one, for /imbalance.

The settled reBAP is two to four weeks behind. The estimate is out half an hour after each quarter-hour (market-data
``fetchers/imbalance_estimate.py``, table ``imbalance_estimate_de``). Two tables here, rebuilt with the snapshot:

``imbalance_estimate_gap``   how far the estimate was from the settled price, per year, on every quarter-hour and on the
                             dearest 1% of the year by settled price.
``imbalance_estimate_daily`` daily means of the estimate for the days that have no settled price yet.

Today's quarter-hours do not come from the snapshot, which is rebuilt twice a day: the recorder rewrites a small file at
every poll and :func:`read_latest` reads it. The two prices are never joined into one series.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
from loguru import logger

from quant_lib.power import time as pt

DEAR_SHARE = 0.01
TABLE_SCHEMAS: dict[str, str] = {
    "imbalance_estimate_gap": """
        scope VARCHAR, year INTEGER, n INTEGER, median_gap DOUBLE, mean_gap DOUBLE,
        p95_gap DOUBLE, max_gap DOUBLE, mean_settled DOUBLE""",
    "imbalance_estimate_daily": "price_date DATE, mean_eur DOUBLE, n INTEGER",
}


def _columns(table: str) -> list[str]:
    return [c.split()[0] for c in TABLE_SCHEMAS[table].split(",")]


def gap_table(est: pd.Series, settled: pd.Series) -> pd.DataFrame:
    """Absolute gap per local year, on the quarter-hours that have both prices.

    ``est`` and ``settled`` are EUR/MWh indexed by UTC-naive quarter-hour.
    """
    both = pd.concat({"est": est, "settled": settled}, axis=1, join="inner").dropna()
    rows = []
    if not both.empty:
        both["gap"] = (both["est"] - both["settled"]).abs()
        for year, g in both.groupby(pt.local_day(pd.DatetimeIndex(both.index)).dt.year.to_numpy()):
            dear = g[g["settled"] >= g["settled"].quantile(1 - DEAR_SHARE)]
            for scope, x in (("all", g), ("dear", dear)):
                rows.append(
                    {
                        "scope": scope,
                        "year": int(year),
                        "n": len(x),
                        "median_gap": x["gap"].median(),
                        "mean_gap": x["gap"].mean(),
                        "p95_gap": x["gap"].quantile(0.95),
                        "max_gap": x["gap"].max(),
                        "mean_settled": x["settled"].mean(),
                    }
                )
    return pd.DataFrame(rows, columns=_columns("imbalance_estimate_gap")).round(2)


def unsettled_days(est: pd.Series, last_settled: date | None) -> pd.DataFrame:
    """Daily mean of the estimate after the last settled local day; ``n`` is its quarter-hours."""
    cols = _columns("imbalance_estimate_daily")
    est = est.dropna()
    if est.empty or last_settled is None:
        return pd.DataFrame(columns=cols)
    day = pt.local_day(pd.DatetimeIndex(est.index)).dt.date.to_numpy()
    later = day > last_settled
    out = est[later].groupby(day[later]).agg(["mean", "count"]).reset_index()
    return out.set_axis(cols, axis=1).round({"mean_eur": 2})


def build_imbalance_estimate_tables() -> dict[str, pd.DataFrame]:
    """Read both prices from market_data and build the two tables."""
    from loaders._base import _query, read_conn
    from loaders.balancing import load_imbalance_estimate

    est = load_imbalance_estimate().set_index("ts")["est_eur_mwh"]
    with read_conn() as conn:
        s = _query(
            conn,
            "SELECT ts, long_eur_mwh AS eur FROM imbalance_prices_de "
            "WHERE long_eur_mwh IS NOT NULL AND ts >= %s ORDER BY ts",
            [est.index.min()],
        )
    settled = pd.Series(pd.to_numeric(s["eur"]).to_numpy(), index=pd.to_datetime(s["ts"]))
    last = (
        None if settled.empty else pt.local_day(pd.DatetimeIndex(settled.index[-1:])).iloc[0].date()
    )
    tables = {
        "imbalance_estimate_gap": gap_table(est, settled),
        "imbalance_estimate_daily": unsettled_days(est, last),
    }
    logger.info(f"imbalance estimate: {len(tables['imbalance_estimate_daily'])} unsettled days")
    return tables


def read_latest(path: Path) -> dict | None:
    """The recorder's last poll, ``{polled_at, rows: [[ts, EUR/MWh, status], ...]}``; None without one."""
    try:
        got = json.loads(path.read_text())
        rows = [(str(ts), float(eur), int(status)) for ts, eur, status in got["rows"]]
        return {"polled_at": str(got["polled_at"]), "rows": rows}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning(f"imbalance estimate: {path} cannot be read: {exc!r}")
        return None
