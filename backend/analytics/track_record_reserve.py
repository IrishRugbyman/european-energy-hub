"""Live record of the paper battery on the German reserve auctions, for /track-record.

The desk (``desk reserve``) logs before 08:00 what each four-hour block is offered as, then the day-ahead pairs of the
blocks left; the money is on the plan's row. ``day_ahead`` is the battery of ``track_record_battery.py``, shown on the
same days. Three tables, live and backtest told apart by ``source``:

* ``track_record_reserve_days``: money and offers per strategy and delivery day.
* ``track_record_reserve_scores``: means on the days settled for all four, and the gap to ``OPPONENT``.
* ``track_record_reserve_energy``: what ``forecast_stack`` earns on top when its aFRR is called, per delivery day.

Rules and verdicts: ``forecast-desk/docs/PREREG-battery-reserve-live.md``,
``PREREG-reserve-forecast-live.md`` and ``PREREG-reserve-energy-live.md``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger

PROJECT = "forecast-desk"
TARGET, DAY_AHEAD_TARGET = "battery_reserve", "battery_da"
ENERGY_TARGET, ENERGY_VERDICT_DAYS = "battery_reserve_energy", 180
ENERGY_PARTS = ("eur", "income", "refill", "wear", "fees", "charges", "sold")
STRATEGIES = ("forecast_stack", "stack", "fcr_all", "day_ahead")
#: The strategies of the locked verdict at ``VERDICT_DAYS``; ``forecast_stack`` has its own document.
BASE = STRATEGIES[1:]
OPPONENT = "day_ahead"
#: The desk's name of the day-ahead battery on its own target.
DAY_AHEAD_MODEL = "quantile"
VERDICT_DAYS, MIN_PAIRED_DAYS, BLOCK_DAYS = 250, 30, 7
PARTS = ("fcr", "afrr", "pairs", "shift")

TABLE_SCHEMAS: dict[str, str] = {
    "track_record_reserve_days": """
        source VARCHAR, strategy VARCHAR, day DATE, issued_at VARCHAR, status VARCHAR, eur DOUBLE,
        fcr DOUBLE, afrr DOUBLE, pairs DOUBLE, shift DOUBLE, n_fcr INTEGER, n_afrr INTEGER,
        sold VARCHAR, pairs_logged BOOLEAN, run_id VARCHAR""",
    "track_record_reserve_scores": """
        source VARCHAR, strategy VARCHAR, first_day DATE, last_day DATE, n_days INTEGER,
        eur_day DOUBLE, fcr_day DOUBLE, afrr_day DOUBLE, pairs_day DOUBLE, gap_day DOUBLE,
        gap_lo DOUBLE, gap_hi DOUBLE""",
    "track_record_reserve_energy": """
        source VARCHAR, day DATE, issued_at VARCHAR, status VARCHAR, margin DOUBLE, eur DOUBLE,
        income DOUBLE, refill DOUBLE, wear DOUBLE, fees DOUBLE, charges DOUBLE, sold DOUBLE""",
}


def _columns(name: str) -> list[str]:
    return [c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]


def _stamp(at) -> str:
    return pd.Timestamp(at).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def days_table(rows: pd.DataFrame, source: str) -> pd.DataFrame:
    """One row per strategy and delivery day. The day-ahead battery's money is all pairs."""
    out = []
    for r in rows.itertuples(index=False):
        o = getattr(r, "outcome", None)
        o = o if isinstance(o, dict) else {"status": "pending"}
        day_ahead = r.model in (DAY_AHEAD_MODEL, OPPONENT)
        done = o["status"] == "observed"
        parts = {k: o.get(k) for k in ("eur", *PARTS, "n_fcr", "n_afrr", "pairs_logged")}
        if day_ahead and done:  # its own row lists the pairs under this key
            parts |= dict.fromkeys(("fcr", "afrr", "shift"), 0.0) | {"pairs": o["eur"]}
            parts |= {"n_fcr": 0, "n_afrr": 0}
        elif day_ahead:
            parts["pairs"] = None
        out.append(
            {
                "source": source,
                "strategy": OPPONENT if day_ahead else r.model,
                "day": pd.Timestamp(r.series_id).date(),
                "issued_at": _stamp(r.issued_at),
                "status": _status(o),
                "sold": ",".join(x or "-" for x in r.prediction.get("sold", [])) or None,
                "run_id": getattr(r, "run_id", None),
                **parts,
            }
        )
    return pd.DataFrame(out, columns=_columns("track_record_reserve_days"))


def _status(outcome: dict) -> str:
    return "settled" if outcome["status"] == "observed" else outcome["status"]


def energy_table(live: list[pd.DataFrame], backtest: pd.DataFrame) -> pd.DataFrame:
    """Margin asked and money per delivery day. ``margin`` empty: it asked never to be called."""
    out = []
    for source, f in [*(("live", f) for f in live), ("backtest", backtest)]:
        for r in f.itertuples(index=False):
            o = getattr(r, "outcome", None)
            o = o if isinstance(o, dict) else {"status": "pending"}
            out.append(
                {
                    "source": source,
                    "day": pd.Timestamp(r.series_id).date(),
                    "issued_at": _stamp(r.issued_at),
                    "status": _status(o),
                    "margin": r.prediction["margin"],
                    **{k: o.get(k) for k in ENERGY_PARTS},
                }
            )
    return pd.DataFrame(out, columns=_columns("track_record_reserve_energy"))


def scores_table(days: pd.DataFrame) -> pd.DataFrame:
    """Means per source and strategy over the days settled for every strategy."""
    from quant_lib.validation.bootstrap import paired_difference_bootstrap

    rows = []
    settled = days[days["status"] == "settled"]
    for source, part in settled.groupby("source"):
        eur = part.pivot(index="day", columns="strategy", values="eur").astype(float)
        eur = eur.reindex(columns=list(STRATEGIES)).dropna().sort_index()
        if eur.empty:
            continue
        common = part[part["day"].isin(eur.index)]
        for s in STRATEGIES:
            own = common[common["strategy"] == s]
            row = {
                "source": source,
                "strategy": s,
                "first_day": eur.index.min(),
                "last_day": eur.index.max(),
                "n_days": len(eur),
                "eur_day": eur[s].mean(),
                **{f"{k}_day": own[k].astype(float).mean() for k in ("fcr", "afrr", "pairs")},
            }
            if s != OPPONENT:
                row["gap_day"] = (eur[s] - eur[OPPONENT]).mean()
                if len(eur) >= MIN_PAIRED_DAYS:
                    ci = paired_difference_bootstrap(
                        eur[s], eur[OPPONENT], np.mean, block_size=BLOCK_DAYS
                    )
                    row |= {"gap_lo": ci["ci_low"], "gap_hi": ci["ci_high"]}
            rows.append(row)
    return pd.DataFrame(rows, columns=_columns("track_record_reserve_scores"))


def build_tables(live: list[pd.DataFrame], backtest: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Money and scores of the strategies from the loaders' frames (``live``: settled and pending rows of both batteries)."""
    known = {*STRATEGIES, DAY_AHEAD_MODEL}
    parts = [days_table(f[f["model"].isin(known)], "live") for f in live if not f.empty]
    if not backtest.empty:
        parts.append(days_table(backtest, "backtest"))
    parts = [p for p in parts if not p.empty]
    if not parts:
        names = ("track_record_reserve_days", "track_record_reserve_scores")
        return {n: pd.DataFrame(columns=_columns(n)) for n in names}
    days = pd.concat(parts, ignore_index=True)
    first = days.loc[(days["source"] == "live") & (days["strategy"] != OPPONENT), "day"].min()
    keep = (days["source"] == "backtest") | (days["day"] >= first if pd.notna(first) else False)
    days = days[keep].reset_index(drop=True)  # the day-ahead battery from the first plan on
    return {"track_record_reserve_days": days, "track_record_reserve_scores": scores_table(days)}


def build_reserve_record_tables() -> dict[str, pd.DataFrame]:
    """Read the ledger rows and the stored backtest, and build the tables."""
    from loaders.backtest import load_backtest
    from loaders.ledger import load_scored, pending

    live = [
        *(f(PROJECT, targets=[TARGET]) for f in (load_scored, pending)),
        *(f(PROJECT, DAY_AHEAD_MODEL, targets=[DAY_AHEAD_TARGET]) for f in (load_scored, pending)),
    ]
    tables = build_tables(live, load_backtest(PROJECT, TARGET))
    energy = [f(PROJECT, targets=[ENERGY_TARGET]) for f in (load_scored, pending)]
    tables["track_record_reserve_energy"] = energy_table(
        energy, load_backtest(PROJECT, ENERGY_TARGET)
    )
    logger.info("track_record_reserve: " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()))
    return tables
