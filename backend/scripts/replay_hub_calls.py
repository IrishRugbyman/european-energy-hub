"""Replay the /spreads fair-value reading on history: the number the live calls are held to.

Run by hand after a change to the reading rule, never by the refresh (it refits the model on every
past day, minutes of work). For each fundamental zone and each day ``t`` since ``--start`` it
refits ``da_fair_value`` on the rows up to ``t`` only (the same function the refresh calls) and
takes that day's reading, then scores the live rule (one call per weekday target, from the last
reading available, ``analytics.hub_calls.score_replay``). Output: ``results/hub_calls_backtest.csv``, committed,
which ``refresh.py`` loads into ``hub_calls_backtest``. The run id carries the model hash and the
data end, so a number can always be traced to the code that gave it.

    cd ~/quant/energy/backend && PYTHONPATH=. heavy .venv/bin/python scripts/replay_hub_calls.py

It reads the served snapshot (``data/energy_hub.duckdb``), the same tables the posture is built
from, so the replay and the live reading share their inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
from da_fair_value import fundamental
from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analytics import hub_calls as hc  # noqa: E402

OUT = ROOT / "results" / "hub_calls_backtest.csv"


def _recording_query(conn):
    """A ``query_fn`` over the snapshot that also keeps the last frame it returned."""
    seen: dict[str, pd.DataFrame] = {}

    def query_fn(sql, params=None):
        df = conn.execute(sql, params or []).df()
        seen["last"] = df
        return df

    return query_fn, seen


def main() -> None:
    """Replay every fundamental zone and write ``results/hub_calls_backtest.csv``."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2024-06-01", help="first reading day replayed")
    ap.add_argument("--db", default=str(ROOT / "data" / "energy_hub.duckdb"))
    args = ap.parse_args()
    start = date.fromisoformat(args.start)

    conn = duckdb.connect(args.db, read_only=True)
    rows = []
    data_end = None
    for zone in fundamental.FUNDAMENTAL_ZONES:
        qf, seen = _recording_query(conn)
        if not fundamental.compute_fundamental_model(qf, zone):
            logger.warning(f"{zone}: no model, skipped")
            continue
        feats = seen["last"].copy()
        feats["price_date"] = pd.to_datetime(feats["price_date"])
        feats = feats.dropna(
            subset=["base_eur", "ttf_eur_mwh", "eua_eur_t", "wind_pct", "solar_pct"]
        )
        feats = feats.reset_index(drop=True)
        data_end = max(data_end or feats["price_date"].max(), feats["price_date"].max())

        def query_for(frame):
            return lambda *_a, _f=frame: _f.copy()

        logger.info(f"{zone}: replaying {len(feats)} feature rows from {start}")
        readings = hc.replay_readings(
            zone, feats, fundamental.compute_fundamental_model, query_for, start
        )
        px = conn.execute(
            "SELECT price_date, base_eur FROM power_daily WHERE zone = ?", [zone]
        ).df()
        prices = pd.Series(px["base_eur"].to_numpy(), index=pd.to_datetime(px["price_date"]))
        rows += hc.score_replay(readings, prices, zone)
        logger.info(f"{zone}: {len(readings)} readings")
    conn.close()

    code = hashlib.sha256(Path(fundamental.__file__).read_bytes()).hexdigest()[:10]
    run_id = f"replay-{code}-{pd.Timestamp(data_end).date()}"
    out = pd.DataFrame(rows).assign(run_id=run_id)
    OUT.parent.mkdir(exist_ok=True)
    out.to_csv(OUT, index=False)
    logger.info(f"{len(out)} rows -> {OUT} ({run_id})")
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
