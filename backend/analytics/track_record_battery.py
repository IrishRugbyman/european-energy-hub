"""Live record of the forecast desk's paper battery, for /track-record.

The desk (``~/quant/forecast-desk``, ``desk battery``) logs each morning the buy/sell pairs a 1 MW / 2 MWh
battery would bid on the German day-ahead auction, one ledger row per strategy, and settles them on the auction
prices. This module reads those rows and the stored backtest. Three tables:

* ``track_record_battery_days``: profit per strategy and delivery day, live and backtest told apart by ``source``.
* ``track_record_battery_pairs``: the pairs of the live days, with their prices once settled.
* ``track_record_battery_scores``: mean profit and the paired gap to ``OPPONENT``, per source and strategy.

Rules and verdict: ``forecast-desk/docs/PREREG-battery-live.md``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from loguru import logger

PROJECT = "forecast-desk"
TARGET = "battery_da"
TZ = "Europe/Berlin"
#: Display order. HEADLINE against OPPONENT is the locked claim, read once at VERDICT_DAYS settled days.
STRATEGIES = ("quantile", "median", "mean7_full", "mean7", "yesterday")
HEADLINE, OPPONENT = "quantile", "mean7_full"
VERDICT_DAYS = 250
#: Paired days before an interval is shown, and the locked bootstrap block.
MIN_PAIRED_DAYS = 30
BLOCK_DAYS = 7

TABLE_SCHEMAS: dict[str, str] = {
    "track_record_battery_days": """
        source VARCHAR, strategy VARCHAR, day DATE, issued_at VARCHAR, status VARCHAR,
        eur DOUBLE, perfect_eur DOUBLE, n_bid INTEGER, n_filled INTEGER, run_id VARCHAR""",
    "track_record_battery_pairs": """
        strategy VARCHAR, day DATE, buy_hour VARCHAR, sell_hour VARCHAR, buy_eur DOUBLE,
        sell_eur DOUBLE, margin_eur DOUBLE, filled BOOLEAN""",
    "track_record_battery_scores": """
        source VARCHAR, strategy VARCHAR, first_day DATE, last_day DATE, n_days INTEGER,
        eur_day DOUBLE, perfect_share DOUBLE, gap_day DOUBLE, gap_lo DOUBLE, gap_hi DOUBLE""",
}


def _columns(name: str) -> list[str]:
    return [c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]


def _hour(ts: str) -> str:
    return pd.Timestamp(ts).tz_convert(TZ).strftime("%H:%M")


def _outcome(r: Any) -> dict:
    o = getattr(r, "outcome", None)  # ``pending`` frames have no outcome column
    return o if isinstance(o, dict) else {"status": "pending"}


def days_table(rows: pd.DataFrame, source: str) -> pd.DataFrame:
    """One row per strategy and delivery day. ``rows``: ledger or backtest frame."""
    out = []
    for r in rows.itertuples(index=False):
        o = _outcome(r)
        out.append(
            {
                "source": source,
                "strategy": r.model,
                "day": pd.Timestamp(r.series_id).date(),
                "issued_at": pd.Timestamp(r.issued_at)
                .tz_convert("UTC")
                .strftime("%Y-%m-%dT%H:%M:%SZ"),
                "status": "settled" if o["status"] == "observed" else o["status"],
                "eur": o.get("eur"),
                "perfect_eur": o.get("perfect_eur"),
                "n_bid": len(r.prediction["pairs"]),
                "n_filled": o.get("n_filled"),
                "run_id": getattr(r, "run_id", None),
            }
        )
    return pd.DataFrame(out, columns=_columns("track_record_battery_days"))


def pairs_table(rows: pd.DataFrame) -> pd.DataFrame:
    """The pairs of each live row, hours in German time."""
    out = []
    for r in rows.itertuples(index=False):
        pairs = r.prediction["pairs"]
        done = _outcome(r).get("pairs") or [{}] * len(pairs)
        for p, d in zip(pairs, done, strict=True):
            out.append(
                {
                    "strategy": r.model,
                    "day": pd.Timestamp(r.series_id).date(),
                    "buy_hour": _hour(p["buy_utc"]),
                    "sell_hour": _hour(p["sell_utc"]),
                    **{k: d.get(k) for k in ("buy_eur", "sell_eur", "margin_eur", "filled")},
                }
            )
    return pd.DataFrame(out, columns=_columns("track_record_battery_pairs"))


def scores_table(days: pd.DataFrame) -> pd.DataFrame:
    """Mean daily profit per source and strategy, and its gap to ``OPPONENT`` on the same days."""
    from quant_lib.validation.bootstrap import paired_difference_bootstrap

    rows = []
    settled = days[days["status"] == "settled"]
    for source, part in settled.groupby("source"):
        eur = part.pivot(index="day", columns="strategy", values="eur").sort_index().astype(float)
        best = part.groupby("day")["perfect_eur"].first().astype(float)
        for s in (s for s in STRATEGIES if s in eur):
            own = eur[s].dropna()
            row = {
                "source": source,
                "strategy": s,
                "first_day": own.index.min(),
                "last_day": own.index.max(),
                "n_days": len(own),
                "eur_day": own.mean(),
                "perfect_share": own.sum() / best[own.index].sum()
                if best[own.index].sum() > 0
                else None,
            }
            if s != OPPONENT and OPPONENT in eur:
                pair = eur[[s, OPPONENT]].dropna()
                if len(pair):
                    row["gap_day"] = (pair[s] - pair[OPPONENT]).mean()
                if len(pair) >= MIN_PAIRED_DAYS:
                    ci = paired_difference_bootstrap(
                        pair[s], pair[OPPONENT], np.mean, block_size=BLOCK_DAYS
                    )
                    row |= {"gap_lo": ci["ci_low"], "gap_hi": ci["ci_high"]}
            rows.append(row)
    return pd.DataFrame(rows, columns=_columns("track_record_battery_scores"))


def build_tables(
    settled: pd.DataFrame, pending: pd.DataFrame, backtest: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """The three tables from the loaders' frames. Pure: no database."""
    live = [
        f[f["model"].isin(STRATEGIES)] for f in (settled, pending) if not f.empty
    ]  # a strategy added later gets its own claim before it is shown
    days = [days_table(f, "live") for f in live]
    if not backtest.empty:
        days.append(days_table(backtest, "backtest"))
    empty = {n: pd.DataFrame(columns=_columns(n)) for n in TABLE_SCHEMAS}
    if not days:
        return empty
    all_days = pd.concat(days, ignore_index=True)
    pairs = [t for t in map(pairs_table, live) if not t.empty]
    return empty | {
        "track_record_battery_days": all_days,
        "track_record_battery_scores": scores_table(all_days),
        **({"track_record_battery_pairs": pd.concat(pairs, ignore_index=True)} if pairs else {}),
    }


def build_battery_record_tables() -> dict[str, pd.DataFrame]:
    """Read the ledger rows and the latest stored backtest, and build the tables."""
    from loaders.backtest import load_backtest
    from loaders.ledger import load_scored, pending

    tables = build_tables(
        load_scored(PROJECT, targets=[TARGET]),
        pending(PROJECT, targets=[TARGET]),
        load_backtest(PROJECT, TARGET),
    )
    logger.info("track_record_battery: " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()))
    return tables
