"""Fixture ledger / backtest frames for the track-record tests.

Frames have the shapes of ``loaders.ledger.load_scored`` / ``pending`` and
``loaders.backtest.load_backtest``, so ``analytics.track_record.build_tables`` runs on them
exactly as on the real ledger. Forecasts are quantile fans around a known level, so expected
values can be derived by hand: a model whose median sits `offset` above the actual has
bias `offset`, MAE `abs(offset)`.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

TAUS = [0.01, *(round(0.05 * k, 2) for k in range(1, 20)), 0.99]
#: Actual hourly price on every fixture day: 50 + hour, EUR/MWh.
ACTUAL = [50.0 + h for h in range(24)]
#: median offset per model (median minus actual) and fan half-width per unit of tau distance
OFFSETS = {"naive_d1": 4.0, "snaive_d7": 8.0, "fund_causal": 2.0, "fund_d1fc": 1.0}
FIRST_DAY = date(2026, 12, 1)


def _ts(day: date) -> list[str]:
    base = datetime(day.year, day.month, day.day, tzinfo=UTC) - timedelta(hours=1)  # CET
    return [(base + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ") for h in range(24)]


def prediction(day: date, offset: float, width: float = 10.0) -> dict:
    values = [[a + offset + width * (t - 0.5) for t in TAUS] for a in ACTUAL]
    return {
        "ts_utc": _ts(day),
        "taus": TAUS,
        "values": values,
        "unit": "EUR/MWh",
        "asof": "2026-11-30T08:30:00Z",
        "sorted": False,
        "n_crossings": 0,
    }


#: Models whose fixture rows carry ``prediction["explain"]`` (live and backtest).
EXPLAINED = ("fund_causal",)
FAMILIES = ["lags", "wind", "adjust"]


def explain_block(pred: dict, level: float = 0.5) -> dict:
    """Explanation with hand-computable numbers: lags +2.0, wind 0.1 * (hour index - 12),
    adjust -0.5 in every hour; the base is whatever makes ``base + sum`` the issued median."""
    j = pred["taus"].index(level)
    contrib, base = [], []
    for i, row in enumerate(pred["values"]):
        c = [2.0, 0.1 * (i - 12), -0.5]
        contrib.append(c)
        base.append(row[j] - sum(c))
    return {
        "unit": "EUR/MWh",
        "level": level,
        "families": list(FAMILIES),
        "base": base,
        "contrib": contrib,
    }


def outcome(day: date, status: str = "observed") -> dict:
    if status != "observed":
        return {"status": status, "missing_ts": _ts(day)[:3]}
    return {"status": "observed", "ts_utc": _ts(day), "actual": ACTUAL}


def _row(i: int, model: str, day: date, **extra) -> dict:
    issued = datetime(day.year, day.month, day.day, 8, 35, tzinfo=UTC) - timedelta(days=1)
    pred = prediction(day, OFFSETS[model], 10.0 * (1 + 0.5 * (day.toordinal() % 3)))
    if model in EXPLAINED:
        pred["explain"] = explain_block(pred)
    return {
        "ledger_id": i,
        "issued_at": pd.Timestamp(issued),
        "project": "forecast-desk",
        "model": model,
        "model_version": "0.1.0",
        "target": "da_price",
        "subject": "DE-LU",
        "horizon": "D+1",
        "series_id": day.isoformat(),
        # the fan width varies by day so per-day CRPS differences are not constant (DM needs variance)
        "prediction": pred,
        "target_observable_after": pd.Timestamp(issued + timedelta(hours=5)),
        **extra,
    }


def ledger_frames(n_days: int = 25, d1fc_days: int = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``(scored, pending)``: n_days scored days for three models, fewer for fund_d1fc, one
    no_observation row, and a pending day after the last scored one for every model."""
    scored, pending, i = [], [], 0
    for d in range(n_days):
        day = FIRST_DAY + timedelta(days=d)
        for model in OFFSETS:
            if model == "fund_d1fc" and d >= d1fc_days:
                continue
            i += 1
            scored.append(
                _row(
                    i,
                    model,
                    day,
                    outcome=outcome(day),
                    scored_at=pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=12),
                    score=None,
                )
            )
    day = FIRST_DAY + timedelta(days=n_days)
    i += 1
    scored.append(  # a settled day whose prices never arrived: excluded from every metric
        _row(
            i,
            "naive_d1",
            day,
            outcome=outcome(day, "no_observation"),
            scored_at=pd.Timestamp(day, tz="UTC"),
            score=None,
        )
    )
    day += timedelta(days=1)
    for model in OFFSETS:
        i += 1
        pending.append(_row(i, model, day))
    return pd.DataFrame(scored), pd.DataFrame(pending)


def backtest_frame() -> pd.DataFrame:
    """Backtest rows for 2025 (10 days) and 2026 (10 days), all four models."""
    rows, i = [], 0
    for year in (2025, 2026):
        for d in range(10):
            day = date(year, 6, 1) + timedelta(days=d)
            for model in OFFSETS:
                i += 1
                rows.append(
                    {
                        **_row(i, model, day),
                        "run_id": "forecast-desk-0.1.0-abc123def456-2026-12-11",
                        "code_hash": "abc123def456",
                        "outcome": outcome(day),
                        "backfilled": True,
                        "assumptions": {
                            "forecast_publish_assumed": "09:00",
                            "issue_local": "09:30",
                        },
                        "created_at": pd.Timestamp("2026-12-11", tz="UTC"),
                    }
                )
    return pd.DataFrame(rows)


#: Gas SRMC known at issue on every fixture day: the scarcity threshold is 1.5 x 46 = 69 EUR/MWh,
#: which the actuals 50 + hour exceed in hours 20 to 23.
SRMC = 46.0


def srmc_series(bt: pd.DataFrame) -> pd.Series:
    return pd.Series(SRMC, index=sorted(set(bt["series_id"])) if len(bt) else [], dtype=float)


def seed_into(conn, tables: dict) -> None:
    """Write track-record tables into an open DuckDB connection the way refresh.py does."""
    from refresh import _write_track_record

    _write_track_record(conn, tables)
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
    conn.execute(
        "INSERT OR REPLACE INTO meta VALUES ('refreshed_at_track_record', '2026-12-11T12:00:00+00:00')"
    )
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('track_record_build_error', '')")


def seeded_tables() -> dict:
    from analytics.track_record import build_tables

    scored, pending = ledger_frames()
    bt = backtest_frame()
    return build_tables(scored, pending, bt, srmc_series(bt))


def empty_state_tables() -> dict:
    """The live state today: no desk row in the ledger, the stored backtest present."""
    from analytics.track_record import build_tables

    none, bt = pd.DataFrame(), backtest_frame()
    return build_tables(none, none, bt, srmc_series(bt))
