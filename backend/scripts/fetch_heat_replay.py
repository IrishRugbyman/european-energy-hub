"""Download what ``replay_heat_calls.py`` needs, May to September of each past summer.

One-shot, read-only on both sources, nothing is written to ``market_data``: the outage recorder's
table holds what was seen live, and a later download must not be mixed into it. Runs in market-data's
environment, which has the ENTSO-E client and the notice parser:

    cd ~/quant/market-data && heavy .venv/bin/python ~/quant/energy/backend/scripts/fetch_heat_replay.py

Files go to ``backend/data/heat_replay/`` (not committed); a summer, or a plant of it, already there is
skipped.

* ``notices_<year>.jsonl``: the last revision of every French nuclear outage notice (ENTSO-E A80).
  About five minutes per summer.
* ``weather_<year>.json``: ``{plant code: answer}`` of Open-Meteo's previous-runs API, hourly temperature
  at the plant as forecast about 24 hours earlier. Some plants have none before 2024.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path.home() / "quant" / "market-data"))

from analytics.heat_risk import NUCLEAR_PLANTS  # noqa: E402
from fetchers.entsoe_outages import (  # noqa: E402
    _raw_client,
    _redact,
    fetch_documents,
    parse_document,
)

OUT = BACKEND / "data" / "heat_replay"
FIRST_YEAR = 2021
#: A few days before May: the first calls need the day before their issue.
EDGES = ("04-28", "06-01", "07-01", "08-01", "09-01", "10-01")
WEATHER_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"


def _retry(fn, what: str, hide: str = "", attempts: int = 4):
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as exc:
            print(f"{what}: {type(exc).__name__} {_redact(str(exc), hide)[:150]}", flush=True)
            time.sleep(20 * 2**attempt)
    raise SystemExit(1)  # not the exception itself: its text could show the API key


def _save(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.rename(path)


def fetch_notices(raw, year: int) -> None:
    """The summer's nuclear notices, one JSON object per line."""
    notices = {}
    for a, b in zip(EDGES, EDGES[1:], strict=False):
        start, end = (pd.Timestamp(f"{year}-{x}", tz="Europe/Paris") for x in (a, b))
        docs = _retry(
            lambda s=start, e=end: fetch_documents(raw, "FR", "A80", s, e),
            f"notices {start.date()}",
            raw.api_key,
        )
        for doc in docs:
            row = parse_document(doc, "FR", "A80")
            if row["psr_type"] == "B14":
                notices[row["mrid"]] = row  # an event over two windows comes twice, same revision
    _save(
        OUT / f"notices_{year}.jsonl",
        "".join(json.dumps(r, default=str) + "\n" for r in notices.values()),
    )
    print(year, len(notices), "notices", flush=True)


def fetch_weather(year: int) -> None:
    """Hourly temperature forecast the day before, for the panel's plants not in the file yet.

    One plant per request, saved as it comes: several at once time out on some summers.
    """
    path = OUT / f"weather_{year}.json"
    have = json.loads(path.read_text()) if path.exists() else {}
    for plant in NUCLEAR_PLANTS:
        code = plant["code"]
        if code in have:
            continue

        def get(p=plant) -> dict:
            r = requests.get(
                WEATHER_URL,
                params={
                    "latitude": p["lat"],
                    "longitude": p["lon"],
                    "hourly": "temperature_2m,temperature_2m_previous_day1",
                    "timezone": "Europe/Paris",
                    "start_date": f"{year}-{EDGES[0]}",
                    "end_date": f"{year}-09-30",
                },
                timeout=120,
            )
            r.raise_for_status()
            return r.json()

        have[code] = _retry(get, f"weather {year} {code}")
        _save(path, json.dumps(have))
        print(year, "weather", code, flush=True)


def main() -> None:
    """Fetch every finished summer that is not there yet."""
    OUT.mkdir(parents=True, exist_ok=True)
    today = date.today()
    raw = None
    for year in range(FIRST_YEAR, today.year + (today.month >= 10)):
        fetch_weather(year)
        if not (OUT / f"notices_{year}.jsonl").exists():
            raw = raw or _raw_client()
            fetch_notices(raw, year)


if __name__ == "__main__":
    main()
