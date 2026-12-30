"""Track record of the forecast desk (``~/quant/forecast-desk``) for the /track-record page.

The desk issues probabilistic DE-LU day-ahead price forecasts for delivery day D+1 at 09:35
Berlin on D-1, before the 12:00 auction, and logs them insert-only to ``forecast_ledger``
(PostgreSQL ``market_data``). Once the auction result is public each row is settled once with
its outcome (the realised hourly prices). This module reads that ledger and the stored
reference backtest (``forecast_backtest``) through the market-data loaders and builds the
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
* ``track_record_explain``: the "why this forecast" attribution of every live ledger row that
  carries ``prediction["explain"]`` (base + one contribution per family, per hour, long form).
* ``track_record_importance``: per model and day subset, the mean absolute and mean signed
  contribution of each family over the latest backtest run (rows that carry an explanation).
  Explanations are only read here, never computed or fitted.
* ``track_record_backtest``: the stored reference backtest (latest run only), overall
  (``scope = 'all'``) and per delivery year, with run id and code hash. The backtest is
  reconstructed history, never mixed into the live rows. Two columns score the tails, see below.
* ``track_record_evidence``: for each of ``EVIDENCE_PAIRS``, the live evidence that the first
  model beats the second (an e-value: it may be read every day, unlike a p-value).

**The tails are never picked by the outcome.** ``scarcity`` and ``below_zero`` are
threshold-weighted CRPS over every hour: the part of the price above ``SCARCITY_MULTIPLE`` x the
gas SRMC known when the forecast was issued, and the part below 0 EUR/MWh. The CRPS on the hours
that turned out dear would punish a perfect forecast and reward one that is always high. The
``scarcity`` importance subset uses the same threshold (it describes hours, it scores nothing).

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
#: table and in no live row, except those the desk issues live, their map fitted on the model's
#: own past forecasts: ``gbm_wx_q_cal`` from 2026-12-12 and, from 2026-12-13, ``gbm_wx_q_cal_xs``
#: (same map, far tails extended), ``fund_wx_dt_cal`` and ``gbm_wx_cal``. The last three are the
#: components of ``blend_wx_hb``, the headline model from that day (phase 8). ``blend_wx2_hb`` is its
#: challenger, issued from 2026-12-14, and four more follow it: ``blend_nbt_hb`` (neighbouring countries),
#: ``blend_pfc_hb`` (plus TabPFN), ``blend_pfs_hb`` (better solar) and ``blend_pfd_hb`` (plus the published
#: neural network). Their own components are in the ledger but not listed here. A page that shows one of
#: the last three must carry "Built with PriorLabs-TabPFN" (forecast-desk ``docs/LICENSE-TabPFN.md``).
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
    "gbm_wx_q_cal_xs",
    "blend_wx_hb",
    "blend_wx2_hb",
    "blend_nbt_hb",
    "blend_pfc_hb",
    "blend_pfs_hb",
    "blend_pfd_hb",
    "fund_d1fc_cal",
)
BASELINE = "naive_d1"
#: Paired days needed before a DM test is shown (below it the page says "n too small").
MIN_PAIRED_DAYS = 20
COVERAGES = (0.5, 0.8, 0.9, 0.98)
#: ``(model, reference)`` pairs of the live evidence table.
EVIDENCE_PAIRS = (
    ("blend_wx_hb", BASELINE),
    ("blend_wx2_hb", "blend_wx_hb"),
    ("blend_nbt_hb", "blend_wx_hb"),
    ("blend_pfc_hb", "blend_wx_hb"),
    ("blend_pfs_hb", "blend_wx_hb"),
    ("blend_pfd_hb", "blend_wx_hb"),
)
#: Same value as the desk's ``config.SCARCITY_MULTIPLE``. A multiple and not a price: the gas SRMC
#: doubled in 2026, so a fixed cut would select expensive gas instead of scarce power.
SCARCITY_MULTIPLE = 1.5
TZ = "Europe/Berlin"
#: A delivery day's forecast is issued on D-1 before that day's close, so it knows the close of D-2,
#: or the last one before it, at most this many days older (the desk's ``FUEL_MAX_STALE_DAYS``).
FUEL_LAG_DAYS = 2
FUEL_MAX_STALE_DAYS = 5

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
        scarcity DOUBLE, below_zero DOUBLE,
        paired_n INTEGER, crps_diff DOUBLE, dm_stat DOUBLE, dm_p DOUBLE, assumptions VARCHAR""",
    "track_record_evidence": """
        model VARCHAR, reference VARCHAR, n_days INTEGER, first_day DATE, last_day DATE,
        crps_diff DOUBLE, evalue DOUBLE, evalue_max DOUBLE""",
    "track_record_explain": """
        model VARCHAR, delivery_day DATE, issued_at VARCHAR, ts_utc VARCHAR,
        family VARCHAR, family_idx INTEGER, eur DOUBLE""",
    "track_record_importance": """
        model VARCHAR, subset VARCHAR, family VARCHAR, family_idx INTEGER,
        mean_abs_eur DOUBLE, mean_eur DOUBLE, n_hours INTEGER""",
}

#: Largest allowed |base + sum(contrib) - issued median| per hour (EUR/MWh): the producer
#: contract says "to 0.01 after rounding".
EXPLAIN_TOL = 0.01 + 1e-6
EXPLAIN_UNIT = "EUR/MWh"
#: ``family`` value of the base term in ``track_record_explain`` (family_idx -1).
BASE_FAMILY = "base"
#: Importance subsets, in display order; one subset per delivery year follows them. They
#: follow the desk's own day subsets (a bridge day is not a working day) and may overlap.
SUBSETS = (
    "all",
    "working",
    "saturday",
    "sunday",
    "holiday",
    "bridge",
    "next_to_holiday",
    "scarcity",
    "negative",
)


def _empty(name: str) -> pd.DataFrame:
    cols = [c.split()[0] for c in TABLE_SCHEMAS[name].replace("\n", " ").split(",")]
    return pd.DataFrame(columns=cols)


def empty_tables() -> dict[str, pd.DataFrame]:
    """Every table with no rows: the state before the first forecast is scored."""
    return {name: _empty(name) for name in TABLE_SCHEMAS}


def _explain_of(pred: Any) -> tuple[dict[str, Any] | None, str]:
    """Validated ``prediction["explain"]`` as arrays, or ``(None, reason)``.

    A row without the key is normal (naive models, rows stored before the key existed): the
    reason is then ``""``. A row that carries it but breaks the contract (shape, unit, level
    not in ``taus``, a non-finite number, ``base + sum(contrib)`` more than ``EXPLAIN_TOL``
    from the issued median in any hour) is not served: the reason says why.
    """
    ex = pred.get("explain") if isinstance(pred, dict) else None
    if ex is None:
        return None, ""
    try:
        fams = [str(f) for f in ex["families"]]
        level = float(ex["level"])
        base = np.asarray(ex["base"], dtype=float)
        contrib = np.asarray(ex["contrib"], dtype=float)
        ts = list(pred["ts_utc"])
        taus = np.asarray(pred["taus"], dtype=float)
        vals = np.asarray(pred["values"], dtype=float)
        unit = ex.get("unit", EXPLAIN_UNIT)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return None, f"malformed explain: {exc!r}"
    n = len(ts)
    if unit != EXPLAIN_UNIT:
        return None, f"unit {unit!r} is not {EXPLAIN_UNIT!r}"
    if not fams or len(set(fams)) != len(fams) or BASE_FAMILY in fams or "" in fams:
        return None, f"bad family list {fams!r}"
    if n == 0 or base.shape != (n,) or contrib.shape != (n, len(fams)):
        return None, f"misaligned: base {base.shape}, contrib {contrib.shape}, {n} hours"
    if vals.shape != (n, len(taus)):
        return None, f"prediction values {vals.shape} do not match {n} hours x {len(taus)} taus"
    if not (np.isfinite(base).all() and np.isfinite(contrib).all() and np.isfinite(vals).all()):
        return None, "non-finite number"
    j = int(np.argmin(np.abs(taus - level)))
    if abs(taus[j] - level) > 1e-9:
        return None, f"level {level} is not among the taus"
    err = float(np.max(np.abs(base + contrib.sum(axis=1) - vals[:, j])))
    if err > EXPLAIN_TOL:
        return None, f"invariant broken: max |base + sum(contrib) - median| = {err:.4f}"
    return {"families": fams, "ts": ts, "base": base, "contrib": contrib}, ""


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


def _tail_metrics(rows: pd.DataFrame, srmc: pd.Series) -> dict[str, float | None]:
    """The two tail scores over all hours of a model's observed days, pooled like the CRPS.

    ``srmc`` is the gas SRMC known at issue, by delivery day (``YYYY-MM-DD``). A day without one
    leaves ``scarcity`` empty rather than averaged over fewer days than its neighbours.
    """
    from quant_lib.forecast import threshold_crps

    n = [len(o["actual"]) for o in rows["outcome"]]
    y = np.concatenate([np.asarray(o["actual"], dtype=float) for o in rows["outcome"]])
    Q = np.vstack([np.asarray(p["values"], dtype=float) for p in rows["prediction"]])
    taus = rows["prediction"].iloc[0]["taus"]
    cut = SCARCITY_MULTIPLE * np.repeat(srmc.reindex(rows["series_id"]).to_numpy(dtype=float), n)
    known = bool(np.isfinite(cut).all())
    return {
        "scarcity": float(threshold_crps(y, Q, taus, cut)) if known else None,
        "below_zero": float(threshold_crps(y, Q, taus, 0.0, tail="lower")),
    }


def _evidence_table(scored: pd.DataFrame) -> pd.DataFrame:
    """Live evidence that a model beats its reference on the daily CRPS, per ``EVIDENCE_PAIRS``.

    The e-value starts at 1 and, if the model is never expected to be better, reaches 20 with
    probability at most 5% however often one looks. ``evalue_max`` is the highest it has been.
    Days are those both models logged and that were observed, in order of delivery. Same
    computation as ``desk live-compare``. A pair with no common day yet has no row.
    """
    from quant_lib.forecast import crps_from_quantiles, crps_worst_gap
    from quant_lib.validation.sequential import betting_evalue

    cols = list(_empty("track_record_evidence").columns)
    if scored.empty:
        return pd.DataFrame(columns=cols)
    obs = scored[scored["outcome"].map(_observed)]
    rows = []
    for model, ref in EVIDENCE_PAIRS:
        a, b = (obs[obs["model"] == m].set_index("series_id") for m in (model, ref))
        days = sorted(a.index.intersection(b.index))
        if not days:
            continue
        a, b = a.loc[days], b.loc[days]
        if len(a) != len(days) or len(b) != len(days):
            raise ValueError(f"{model} or {ref} has several ledger rows for one delivery day")
        gain, worst = [], []
        for pa, pb, o, ob in zip(
            a["prediction"], b["prediction"], a["outcome"], b["outcome"], strict=True
        ):
            if pa["taus"] != pb["taus"] or o["ts_utc"] != ob["ts_utc"]:
                raise ValueError(f"{model} and {ref} do not share levels and hours")
            y, taus = np.asarray(o["actual"], dtype=float), pa["taus"]
            Qa, Qb = (np.asarray(p["values"], dtype=float) for p in (pa, pb))
            gain.append(crps_from_quantiles(y, Qb, taus) - crps_from_quantiles(y, Qa, taus))
            worst.append(crps_worst_gap(Qa, Qb, taus).mean())
        r = betting_evalue(gain, worst)
        rows.append(
            {
                "model": model,
                "reference": ref,
                "n_days": r.n,
                "first_day": days[0],
                "last_day": days[-1],
                "crps_diff": -float(np.mean(gain)),
                "evalue": r.evalue,
                "evalue_max": float(max(1.0, r.path.max())),
            }
        )
    df = pd.DataFrame(rows, columns=cols)
    for col in ("first_day", "last_day"):
        df[col] = pd.to_datetime(df[col]).dt.date
    return df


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


def _prediction_json(pred: dict) -> str:
    """The prediction as stored in the ledger table, without the (large) ``explain`` blob:
    that lives in ``track_record_explain`` and must never ride along to the browser."""
    return json.dumps({k: v for k, v in pred.items() if k != "explain"})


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
            "prediction": _prediction_json(r.prediction),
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
                "prediction": _prediction_json(r.prediction),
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


def _backtest_table(bt: pd.DataFrame, srmc: pd.Series) -> pd.DataFrame:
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
                    **_tail_metrics(own, srmc),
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


def _warn_dropped(what: str, dropped: dict[str, list[str]]) -> None:
    for model, reasons in dropped.items():
        logger.warning(
            f"track_record: dropped {len(reasons)} {what} explanation(s) of {model}; "
            f"first: {reasons[0]}"
        )


def _explain_table(scored: pd.DataFrame, pending: pd.DataFrame) -> pd.DataFrame:
    """Long-form attribution of every live ledger row that carries a valid explanation.

    One row per (ledger row, hour, family), the base term as family ``base`` (``family_idx``
    -1) and the families in the producer's order (``family_idx`` 0..F-1). A row that breaks
    the contract is dropped with a warning, never served.
    """
    cols = list(_empty("track_record_explain").columns)
    parts, dropped = [], {}
    for frame in (scored, pending):
        for r in frame.itertuples(index=False):
            ex, why = _explain_of(r.prediction)
            if ex is None:
                if why:
                    msg = f"ledger row {r.ledger_id} ({r.series_id}): {why}"
                    logger.warning(f"track_record: dropped explanation of {r.model}, {msg}")
                    dropped.setdefault(r.model, []).append(msg)
                continue
            n, names = len(ex["ts"]), [BASE_FAMILY, *ex["families"]]
            eur = np.column_stack([ex["base"], ex["contrib"]])
            parts.append(
                pd.DataFrame(
                    {
                        "model": r.model,
                        "delivery_day": r.series_id,
                        "issued_at": _iso(r.issued_at),
                        "ts_utc": np.repeat(ex["ts"], len(names)),
                        "family": np.tile(names, n),
                        "family_idx": np.tile(np.arange(-1, len(names) - 1), n),
                        "eur": eur.reshape(-1),
                    },
                    columns=cols,
                )
            )
    if not parts:
        return pd.DataFrame(columns=cols)
    df = pd.concat(parts, ignore_index=True)
    df["delivery_day"] = pd.to_datetime(df["delivery_day"]).dt.date
    return df.sort_values(
        ["model", "delivery_day", "issued_at", "ts_utc", "family_idx"]
    ).reset_index(drop=True)


def _day_flags(days: list[str]) -> dict[str, dict[str, bool]]:
    """Calendar subset membership of each local delivery day (Germany, Europe/Berlin)."""
    from quant_lib.features.day_type import day_type_features

    if not days:
        return {}
    noon = pd.DatetimeIndex([pd.Timestamp(f"{d} 12:00", tz="Europe/Berlin") for d in days])
    f = day_type_features(noon, "DE", tz="Europe/Berlin")
    out = {}
    for d, (_, row) in zip(days, f.iterrows(), strict=True):
        out[d] = {
            "working": row["day_type"] == 0 and not row["is_bridge"],
            "saturday": row["day_type"] == 1,
            "sunday": row["day_type"] == 2 and not row["is_holiday"],
            "holiday": bool(row["is_holiday"]),
            "bridge": bool(row["is_bridge"]),
            "next_to_holiday": bool(row["next_to_holiday"]),
        }
    return out


def _importance_table(bt: pd.DataFrame, srmc: pd.Series) -> pd.DataFrame:
    """Mean |contribution| and mean contribution per (model, subset, family) over the latest
    backtest run, on the rows that carry a valid explanation and an observed outcome."""
    cols = list(_empty("track_record_importance").columns)
    if bt.empty:
        return pd.DataFrame(columns=cols)
    entries: dict[str, list[tuple[str, dict, np.ndarray]]] = {}
    dropped: dict[str, list[str]] = {}
    for r in bt[bt["outcome"].map(_observed)].itertuples(index=False):
        ex, why = _explain_of(r.prediction)
        if ex is None:
            if why:
                dropped.setdefault(r.model, []).append(f"{r.series_id}: {why}")
            continue
        if list(r.outcome["ts_utc"]) != ex["ts"]:
            dropped.setdefault(r.model, []).append(f"{r.series_id}: outcome hours differ")
            continue
        actual = np.asarray(r.outcome["actual"], dtype=float)
        entries.setdefault(r.model, []).append((r.series_id, ex, actual))
    _warn_dropped("backtest", dropped)
    flags = _day_flags(sorted({d for e in entries.values() for d, _, _ in e}))
    rows = []
    for model in (m for m in MODELS if m in entries):
        # without a gas SRMC for every day the subset would miss hours: leave it out
        cuts = SCARCITY_MULTIPLE * srmc.reindex([d for d, _, _ in entries[model]])
        has_cut = bool(np.isfinite(cuts.to_numpy(dtype=float)).all())
        acc: dict[tuple[str, str], list[float]] = {}  # (subset, family) -> sum|x|, sum x, n
        fam_idx: dict[str, int] = {}
        for day, ex, actual in entries[model]:
            n = len(actual)
            masks = {"all": np.ones(n, bool)}
            masks.update({k: np.full(n, v) for k, v in flags[day].items()})
            if has_cut:
                masks["scarcity"] = actual > cuts[day]
            masks["negative"] = actual < 0
            masks[day[:4]] = np.ones(n, bool)
            for j, fam in enumerate(ex["families"]):
                fam_idx.setdefault(fam, j)
                for subset, mask in masks.items():
                    x = ex["contrib"][mask, j]
                    if x.size:
                        a = acc.setdefault((subset, fam), [0.0, 0.0, 0])
                        a[0] += float(np.abs(x).sum())
                        a[1] += float(x.sum())
                        a[2] += int(x.size)
        years = sorted({s for s, _ in acc if s not in SUBSETS})
        for subset in (*SUBSETS, *years):
            for fam in sorted(fam_idx, key=fam_idx.get):
                if (subset, fam) in acc:
                    s_abs, s_sum, cnt = acc[(subset, fam)]
                    rows.append(
                        {
                            "model": model,
                            "subset": subset,
                            "family": fam,
                            "family_idx": fam_idx[fam],
                            "mean_abs_eur": s_abs / cnt,
                            "mean_eur": s_sum / cnt,
                            "n_hours": cnt,
                        }
                    )
    return pd.DataFrame(rows, columns=cols)


def build_tables(
    scored: pd.DataFrame, pending: pd.DataFrame, backtest: pd.DataFrame, srmc: pd.Series
) -> dict[str, pd.DataFrame]:
    """The track-record tables from ledger frames (``loaders.ledger.load_scored`` /
    ``pending`` and ``loaders.backtest.load_backtest`` shapes) and the gas SRMC known at issue
    by delivery day (:func:`issue_srmc`). Pure: no database."""
    if scored.empty and pending.empty:
        live, daily, ledger, explain = (
            _empty(n)
            for n in (
                "track_record_live",
                "track_record_daily",
                "track_record_ledger",
                "track_record_explain",
            )
        )
    else:
        ledger = _ledger_table(scored, pending)
        live, daily = _live_tables(scored, pending)
        explain = _explain_table(scored, pending)
    return {
        "track_record_ledger": ledger,
        "track_record_live": live,
        "track_record_daily": daily,
        "track_record_backtest": _backtest_table(backtest, srmc),
        "track_record_evidence": _evidence_table(scored),
        "track_record_explain": explain,
        "track_record_importance": _importance_table(backtest, srmc),
    }


def issue_srmc(days: list[str], ttf: pd.Series, eua: pd.Series) -> pd.Series:
    """Gas SRMC (EUR/MWh_e) known when each delivery day was forecast, by ``YYYY-MM-DD``.

    From the daily closes of TTF (EUR/MWh_th) and EUA (EUR/t); NaN where either is too old.
    """
    from quant_lib.power import spreads
    from quant_lib.power.time import join_daily_to_intraday

    noon = pd.DatetimeIndex([f"{d} 12:00" for d in days]).tz_localize(TZ)
    fuel = [
        join_daily_to_intraday(
            s, noon, TZ, lag_days=FUEL_LAG_DAYS, max_stale_days=FUEL_MAX_STALE_DAYS
        ).to_numpy()
        for s in (ttf, eua)
    ]
    tech = spreads.PRESET_MARKET_DATA["gas_ccgt"]
    return pd.Series(spreads.srmc(*fuel, tech), index=list(days), dtype=float)


def _load_issue_srmc(days: list[str]) -> pd.Series:
    from datetime import timedelta

    from loaders.carbon import load_eua_calibrated_daily
    from loaders.gas import load_ttf_daily

    if not days:
        return pd.Series(dtype=float)
    start = pd.Timestamp(days[0]).date() - timedelta(days=FUEL_LAG_DAYS + FUEL_MAX_STALE_DAYS + 14)
    end = pd.Timestamp(days[-1]).date()
    srmc = issue_srmc(days, load_ttf_daily(start, end), load_eua_calibrated_daily(start, end))
    missing = srmc.index[srmc.isna()]
    if len(missing):
        logger.warning(
            f"track_record: no gas SRMC at issue for {len(missing)} delivery day(s), first "
            f"{missing[0]}: scarcity is left empty where they are involved"
        )
    return srmc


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
    tables = build_tables(scored, pend, bt, _load_issue_srmc(sorted(set(bt["series_id"]))))
    logger.info(
        "track_record: "
        + ", ".join(f"{k}={len(v)}" for k, v in tables.items())
        + f" (scored {len(scored)}, pending {len(pend)}, backtest {len(bt)})"
    )
    return tables
