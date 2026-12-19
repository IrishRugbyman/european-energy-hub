"""Replay the nuclear heat alert on past summers: the number the live calls are held to.

Run by hand after a change to the level, never by the refresh. It applies the live functions
(``analytics.heat_calls``) to the day-ahead temperature forecasts and the outage notices downloaded by
``scripts/fetch_heat_replay.py`` and writes ``results/heat_calls_backtest.csv``, committed, which the
refresh loads.

    cd ~/quant/energy/backend && PYTHONPATH=. heavy .venv/bin/python scripts/replay_heat_calls.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analytics import heat_calls as hc  # noqa: E402
from analytics.heat_risk import SUMMER_MONTHS  # noqa: E402

SOURCE = ROOT / "data" / "heat_replay"


def load_notices() -> list[dict]:
    """Every notice of every summer, the latest revision of each event."""
    last: dict[str, dict] = {}
    for path in sorted(SOURCE.glob("notices_*.jsonl")):
        for line in path.read_text().splitlines():
            n = json.loads(line)
            if n["mrid"] not in last or n["revision"] > last[n["mrid"]]["revision"]:
                last[n["mrid"]] = n
    return list(last.values())


def load_temperatures() -> pd.DataFrame:
    """Daily maximum per plant as forecast the day before: ``plant_code``, ``day``, ``temp_max_c``."""
    parts = []
    for path in sorted(SOURCE.glob("weather_*.json")):
        for plant, block in zip(hc.PLANTS, json.loads(path.read_text()), strict=True):
            h = block["hourly"]
            t = pd.Series(
                h["temperature_2m_previous_day1"], index=pd.to_datetime(h["time"]), dtype=float
            )
            by_day = t.groupby(t.index.date)
            daily = by_day.max().where(by_day.count() == 24).dropna()
            parts.append(
                pd.DataFrame({"plant_code": plant, "day": daily.index, "temp_max_c": daily.values})
            )
    return pd.concat(parts, ignore_index=True)


def build_days(temps: pd.DataFrame, cuts: set) -> pd.DataFrame:
    """One row per plant and summer day, with the live rule's alert, the reference and the outcome."""
    t = temps[[d.month in SUMMER_MONTHS for d in temps["day"]]]
    rows = [
        {
            "target_date": r.day,
            "plant_code": r.plant_code,
            "level": hc.river_and_level(r.temp_max_c, r.day)[1],
            "reference": (r.plant_code, hc.reference_day(r.day)) in cuts,
            "cut": (r.plant_code, r.day) in cuts,
        }
        for r in t.itertuples()
    ]
    out = pd.DataFrame(rows)
    out["alert"] = out["level"] != "normal"
    return out


def main() -> None:
    """Score every past summer day and write the CSV."""
    days = build_days(load_temperatures(), hc.cut_days(load_notices()))
    run_id = f"replay-{hc.MODEL}-{hc.MODEL_VERSION}-{days['target_date'].max()}"
    out = pd.DataFrame(hc.score_replay(days)).assign(run_id=run_id)
    out.to_csv(hc.BACKTEST_CSV, index=False)
    print(out.drop(columns=["first_day", "last_day", "run_id"]).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
