"""Track record of the forecast desk (``~/quant/forecast-desk``) for the /track-record page.

The desk issues probabilistic DE-LU day-ahead price forecasts for delivery day D+1 at 09:35
Berlin on D-1, before the 12:00 auction, and logs them insert-only to ``forecast_ledger``
(PostgreSQL ``market_data``). Once the auction result is public each row is settled once with
its outcome (the realised hourly prices). This module reads that ledger and the stored
reference backtest (``forecast_backtest``) through the market-data loaders and builds four
tables for ``refresh.py`` to persist (schemas in ``TABLE_SCHEMAS``):

* ``track_record_ledger``: one row per ledger row (every issue of every model), with its
  status (``pending`` / ``scored`` / ``no_observation`` / ``unscorable``), the prediction and
  outcome as JSON text and the scores derived from them (MF-D7: a score is never stored by
  the ledger, it is derived from ``(prediction, outcome)`` with ``quant_lib.forecast``).
* ``track_record_live``: per model, the live summary (days scored, mean pinball and CRPS, MAE,
  bias, coverage) and the paired comparison against ``naive_d1`` (Diebold-Mariano from
  ``quant_lib.validation``) once at least ``MIN_PAIRED_DAYS`` days are paired.
* ``track_record_daily``: per model and delivery day, the CRPS and the CRPS difference to the
  baseline on the same day (the cumulative difference is drawn from it).
* ``track_record_backtest``: the stored reference backtest (latest run only), overall
  (``scope = 'all'``) and per delivery year, with run id and code hash. The backtest is
  reconstructed history, never mixed into the live rows.

Both summaries pool hours (every hour of every scored day weighs the same, as in
``quant_lib.forecast.score_pairs``) over a model's OWN days; the DM test pairs on the days
both models logged and observed. Pure logic is in ``build_tables``; ``build_track_record_tables``
is the thin loader wrapper. Never touches energy_hub.duckdb.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
from loguru import logger

PROJECT = "forecast-desk"
TARGET = "da_price"
SUBJECT = "DE-LU"
#: Display order; the comparison baseline comes first. The ``*_cal`` models (forecast-desk v1.1,
#: PIT-calibrated quantiles) exist in ``forecast_backtest`` only, so they show in the backtest
#: table and in no live row, except ``gbm_wx_q_cal``: the desk issues it live from 2026-12-12
#: (phase 7), its map fitted on its own past forecasts.
MODELS: tuple[str, ...] = (
    "naive_d1",
    "snaive_d7",
    "snaive_dt",
    "fund_causal",
    "fund_causal_dt",
    "fund_wx",
    "fund_wx_dt",
    "gbm_wx",
    "gbm_wx_q",
    "stack_wx",
    "fund_wx_h",
    "gbm_wx_h",
    "fund_wx_noload",
    "fund_d1fc",
    "fund_causal_cal",
    "fund_wx_cal",
    "fund_wx_dt_cal",
    "gbm_wx_cal",
    "gbm_wx_q_cal",
    "fund_d1fc_cal",
)
BASELINE = "naive_d1"
#: Paired days needed before a DM test is shown (below it the page says "n too small").
MIN_PAIRED_DAYS = 20
COVERAGES = (0.5, 0.8, 0.9, 0.98)

TABLE_SCHEMAS: dict[str, str] = {
    "track_record_ledger": """
        ledger_id BIGINT, model VARCHAR, model_version VARCHAR, issued_at VARCHAR,
        delivery_day DATE, status VARCHAR, n_hours INTEGER, scored_at VARCHAR,
        pinball DOUBLE, crps DOUBLE, mae DOUBLE, bias DOUBLE,
        prediction VARCHAR, outcome VARCHAR, score VARCHAR""",
    "track_record_live": """
        model VARCHAR, n_scored INTEGER, n_pending INTEGER, n_other INTEGER,
        first_issue VARCHAR, last_issue VARCHAR, first_day DATE, last_day DATE,
        pinball DOUBLE, crps DOUBLE, mae DOUBLE, bias DOUBLE,
        cov50 DOUBLE, cov80 DOUBLE, cov90 DOUBLE, cov98 DOUBLE,
        paired_n INTEGER, paired_status VARCHAR, crps_diff DOUBLE, dm_stat DOUBLE, dm_p DOUBLE""",
    "track_record_daily": """
        model VARCHAR, delivery_day DATE, crps DOUBLE, crps_baseline DOUBLE, crps_diff DOUBLE""",
    "track_record_backtest": """
        scope VARCHAR, model VARCHAR, run_id VARCHAR, code_hash VARCHAR,
        first_day DATE, last_day DATE, n_days INTEGER, n_hours INTEGER,
        pinball DOUBLE, crps DOUBLE, mae DOUBLE, bias DOUBLE,
        cov50 DOUBLE, cov80 DOUBLE, cov90 DOUBLE, cov98 DOUBLE,
        paired_n INTEGER, crps_diff DOUBLE, dm_stat DOUBLE, dm_p DOUBLE, assumptions VARCHAR""",
}


def _empty(name: str) -> pd.DataFrame:
    cols = [c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]
    return pd.DataFrame(columns=cols)


def empty_tables() -> dict[str, pd.DataFrame]:
    """The four tables with no rows: the state before the first forecast is scored."""
    return {name: _empty(name) for name in TABLE_SCHEMAS}


def _iso(ts: Any) -> str | None:
    if ts is None or pd.isna(ts):
        return None
    return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _observed(outcome: Any) -> bool:
    return isinstance(outcome, dict) and outcome.get("status") == "observed"


def _pooled_score(rows: pd.DataFrame) -> dict:
    """``score_row`` over all hours of ``rows`` (prediction and outcome dicts) pooled."""
    from quant_lib.forecast import score_row

    ys, Qs, taus = [], [], None
    for r in rows.itertuples(index=False):
        t = np.asarray(r.prediction["taus"], dtype=float)
        if taus is not None and not np.allclose(taus, t):
            raise ValueError("a model uses different levels on different days")
        taus = t
        ys.append(np.asarray(r.outcome["actual"], dtype=float))
        Qs.append(np.asarray(r.prediction["values"], dtype=float))
    y, Q = np.concatenate(ys), np.vstack(Qs)
    idx = list(range(len(y)))
    return score_row(
        {"ts_utc": idx, "taus": taus.tolist(), "values": Q.tolist()},
        {"status": "observed", "ts_utc": idx, "actual": y.tolist()},
        coverages=COVERAGES,
    )


def _metrics(rows: pd.DataFrame) -> dict[str, Any]:
    """Pooled metrics of a model's observed days; all None when there are none."""
    keys = ("pinball", "crps", "mae", "bias", "cov50", "cov80", "cov90", "cov98")
    if rows.empty:
        return dict.fromkeys(keys)
    s = _pooled_score(rows)
    cov = s.get("coverage", {})
    return {
        "pinball": s["pinball_mean"],
        "crps": s.get("crps"),
        "mae": s.get("median_mae"),
        "bias": s.get("median_bias"),
        "cov50": cov.get("0.5"),
        "cov80": cov.get("0.8"),
        "cov90": cov.get("0.9"),
        "cov98": cov.get("0.98"),
    }


def _pair(scored: pd.DataFrame, model: str) -> dict[str, Any]:
    """Paired comparison of ``model`` against the baseline on the days both are observed.

    ``paired_status``: ``baseline`` (the baseline itself), ``ok`` (n >= MIN_PAIRED_DAYS and a
    DM statistic), ``n_too_small``, ``unavailable`` (enough days, no statistic).
    """
    out: dict[str, Any] = {
        "paired_n": None,
        "paired_status": "baseline",
        "crps_diff": None,
        "dm_stat": None,
        "dm_p": None,
    }
    if model == BASELINE:
        return out
    from quant_lib.forecast import score_pairs

    res = score_pairs(scored, model=model, baseline=BASELINE)
    out["paired_n"] = int(res["n_days"])
    if res["n_days"] < MIN_PAIRED_DAYS:
        out["paired_status"] = "n_too_small"
        return out
    dm = res["dm"]
    if dm is None:
        out["paired_status"] = "unavailable"
        return out
    out.update(
        paired_status="ok",
        crps_diff=float(dm["mean_diff"]),
        dm_stat=float(dm["statistic"]),
        dm_p=float(dm["pvalue"]),
    )
    return out


def _ledger_table(scored: pd.DataFrame, pending: pd.DataFrame) -> pd.DataFrame:
    from quant_lib.forecast import score_row

    rows = []
    for r in scored.itertuples(index=False):
        base = {
            "ledger_id": int(r.ledger_id),
            "model": r.model,
            "model_version": r.model_version,
            "issued_at": _iso(r.issued_at),
            "delivery_day": r.series_id,
            "n_hours": len(r.prediction["ts_utc"]),
            "scored_at": _iso(r.scored_at),
            "prediction": json.dumps(r.prediction),
            "outcome": json.dumps(r.outcome),
        }
        if not _observed(r.outcome):
            rows.append({**base, "status": "no_observation"})
            continue
        try:
            s = score_row(r.prediction, r.outcome, coverages=COVERAGES)
        except ValueError as exc:  # a malformed row must not take the page down
            logger.warning(f"track_record: ledger row {r.ledger_id} not scoreable: {exc}")
            rows.append({**base, "status": "unscorable"})
            continue
        rows.append(
            {
                **base,
                "status": "scored",
                "pinball": s["pinball_mean"],
                "crps": s.get("crps"),
                "mae": s.get("median_mae"),
                "bias": s.get("median_bias"),
                "score": json.dumps(s),
            }
        )
    for r in pending.itertuples(index=False):
        rows.append(
            {
                "ledger_id": int(r.ledger_id),
                "model": r.model,
                "model_version": r.model_version,
                "issued_at": _iso(r.issued_at),
                "delivery_day": r.series_id,
                "status": "pending",
                "n_hours": len(r.prediction["ts_utc"]),
                "prediction": json.dumps(r.prediction),
            }
        )
    cols = list(_empty("track_record_ledger").columns)
    df = pd.DataFrame(rows, columns=cols)
    if df.empty:
        return df
    df["delivery_day"] = pd.to_datetime(df["delivery_day"]).dt.date
    return df.sort_values(["issued_at", "ledger_id"]).reset_index(drop=True)


def _live_tables(scored: pd.DataFrame, pending: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    obs = scored[scored["outcome"].map(_observed)] if not scored.empty else scored
    models = [
        m for m in MODELS if m in set(scored.get("model", [])) | set(pending.get("model", []))
    ]
    live_rows, daily = [], []
    base_days = obs[obs["model"] == BASELINE].set_index("series_id") if not obs.empty else obs
    base_crps = {}
    if not base_days.empty:
        from quant_lib.forecast import score_row

        base_crps = {
            day: score_row(r.prediction, r.outcome)["crps"]
            for day, r in zip(base_days.index, base_days.itertuples(index=False), strict=True)
        }
    for m in models:
        own = obs[obs["model"] == m] if not obs.empty else obs
        n_pending = int((pending["model"] == m).sum()) if not pending.empty else 0
        n_scored_all = int((scored["model"] == m).sum()) if not scored.empty else 0
        issues = pd.concat(
            [
                scored.loc[scored["model"] == m, ["issued_at", "series_id"]]
                if not scored.empty
                else None,
                pending.loc[pending["model"] == m, ["issued_at", "series_id"]]
                if not pending.empty
                else None,
            ]
        )
        live_rows.append(
            {
                "model": m,
                "n_scored": int(len(own)),
                "n_pending": n_pending,
                "n_other": n_scored_all - int(len(own)),
                "first_issue": _iso(issues["issued_at"].min()),
                "last_issue": _iso(issues["issued_at"].max()),
                "first_day": issues["series_id"].min(),
                "last_day": issues["series_id"].max(),
                **_metrics(own),
                **(_pair(scored, m) if not own.empty else _pair_empty(m)),
            }
        )
        if m == BASELINE or own.empty:
            continue
        from quant_lib.forecast import score_row

        for r in own.itertuples(index=False):
            if r.series_id not in base_crps:
                continue
            c = score_row(r.prediction, r.outcome)["crps"]
            daily.append(
                {
                    "model": m,
                    "delivery_day": r.series_id,
                    "crps": c,
                    "crps_baseline": base_crps[r.series_id],
                    "crps_diff": c - base_crps[r.series_id],
                }
            )
    live = pd.DataFrame(live_rows, columns=list(_empty("track_record_live").columns))
    for col in ("first_day", "last_day"):
        live[col] = pd.to_datetime(live[col]).dt.date
    day = pd.DataFrame(daily, columns=list(_empty("track_record_daily").columns))
    if not day.empty:
        day["delivery_day"] = pd.to_datetime(day["delivery_day"]).dt.date
        day = day.sort_values(["model", "delivery_day"]).reset_index(drop=True)
    return live, day


def _pair_empty(model: str) -> dict[str, Any]:
    return {
        "paired_n": 0 if model != BASELINE else None,
        "paired_status": "baseline" if model == BASELINE else "n_too_small",
        "crps_diff": None,
        "dm_stat": None,
        "dm_p": None,
    }


def _backtest_table(bt: pd.DataFrame) -> pd.DataFrame:
    cols = list(_empty("track_record_backtest").columns)
    if bt.empty:
        return pd.DataFrame(columns=cols)
    bt = bt[bt["outcome"].map(_observed)]
    run_id, code_hash = str(bt["run_id"].iloc[0]), str(bt["code_hash"].iloc[0])
    assumptions = json.dumps(bt["assumptions"].iloc[0])
    year = bt["series_id"].str.slice(0, 4)
    rows = []
    for scope, part in [("all", bt), *[(y, bt[year == y]) for y in sorted(year.unique())]]:
        for m in MODELS:
            own = part[part["model"] == m]
            if own.empty:
                continue
            pair = _pair_backtest(part, m)
            rows.append(
                {
                    "scope": scope,
                    "model": m,
                    "run_id": run_id,
                    "code_hash": code_hash,
                    "first_day": own["series_id"].min(),
                    "last_day": own["series_id"].max(),
                    "n_days": int(len(own)),
                    "n_hours": int(sum(len(p["ts_utc"]) for p in own["prediction"])),
                    **_metrics(own),
                    **pair,
                    "assumptions": assumptions,
                }
            )
    df = pd.DataFrame(rows, columns=cols)
    for col in ("first_day", "last_day"):
        df[col] = pd.to_datetime(df[col]).dt.date
    return df


def _pair_backtest(part: pd.DataFrame, model: str) -> dict[str, Any]:
    out: dict[str, Any] = {"paired_n": None, "crps_diff": None, "dm_stat": None, "dm_p": None}
    if model == BASELINE:
        return out
    from quant_lib.forecast import score_pairs

    res = score_pairs(part, model=model, baseline=BASELINE)
    out["paired_n"] = int(res["n_days"])
    if res["dm"] is not None and res["n_days"] >= MIN_PAIRED_DAYS:
        out.update(
            crps_diff=float(res["dm"]["mean_diff"]),
            dm_stat=float(res["dm"]["statistic"]),
            dm_p=float(res["dm"]["pvalue"]),
        )
    return out


def build_tables(
    scored: pd.DataFrame, pending: pd.DataFrame, backtest: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """The four track-record tables from ledger frames (``loaders.ledger.load_scored`` /
    ``pending`` and ``loaders.backtest.load_backtest`` shapes). Pure: no database."""
    if scored.empty and pending.empty:
        live, daily, ledger = (
            _empty(n) for n in ("track_record_live", "track_record_daily", "track_record_ledger")
        )
    else:
        ledger = _ledger_table(scored, pending)
        live, daily = _live_tables(scored, pending)
    return {
        "track_record_ledger": ledger,
        "track_record_live": live,
        "track_record_daily": daily,
        "track_record_backtest": _backtest_table(backtest),
    }


def build_track_record_tables() -> dict[str, pd.DataFrame]:
    """Read the desk ledger and the stored backtest from market_data and build the tables."""
    from loaders.backtest import load_backtest
    from loaders.ledger import load_scored, pending

    kw = {"targets": [TARGET]}
    scored = load_scored(PROJECT, **kw)
    pend = pending(PROJECT, **kw)
    bt = load_backtest(PROJECT, TARGET)
    scored = scored[scored["subject"] == SUBJECT]
    pend = pend[pend["subject"] == SUBJECT]
    bt = bt[bt["subject"] == SUBJECT]
    tables = build_tables(scored, pend, bt)
    logger.info(
        "track_record: "
        + ", ".join(f"{k}={len(v)}" for k, v in tables.items())
        + f" (scored {len(scored)}, pending {len(pend)}, backtest {len(bt)})"
    )
    return tables
