"""German reBAP imbalance price analytics.

Reads imbalance_prices_de from PostgreSQL market_data, sourced from the Netztransparenz
NrvSaldo/reBAP endpoint (fetcher: `ingest.py rebap-de`). The earlier SMARD-sourced rows were
the DE/LU day-ahead price mislabelled as reBAP and have been purged; see
`market-data/fetchers/smard_imbalance.py` for the post-mortem.

Sign convention: Germany runs a single-price balancing mechanism, so long_eur_mwh ==
short_eur_mwh on every row (verified: 0 of 439,960 rows differ). Reading long_eur_mwh alone
is therefore lossless. `nrv_mw` (the control block's net balancing volume, positive = long)
was NULL throughout until 2026-08-09, when `ingest.py nrv-saldo-de` backfilled it from the
same API's NrvSaldo/NRVSaldo endpoint (`fetchers/netztransparenz.py:fetch_nrv`) - quality
assured 2014-01-01 on, operational (current to ~yesterday) filling the recent tail. See
`market-data/docs/CHANGELOG.md` 2026-08-09.

Tables produced for energy_hub.duckdb:
  imbalance_recent         - trailing 10 days of 15-min prices
  imbalance_daily          - trailing 2 years of daily aggregates (mean/min/max reBAP,
                              plus nrv_mean_mw where NRV-Saldo coverage exists)
  imbalance_latest         - most recent 15-min snapshot + today's stats
  imbalance_hourly_profile - 90-day avg/p25/p75/neg_pct by hour-of-day (24 rows)

Walk-forward signal (frozen at build time, stored in frozen_rebap_signal by refresh.py):
  build_rebap_signal(query_fn) -> dict
    Predicts the *excess* of reBAP above its own 5-day trailing mean, not the level (the
    level is structurally positive 92-99% of every year, so a level-based baseline is not
    informative about anything this model actually forecasts).

    Features (D-1 gate-closure information set):
      wind_fc_d      - D DA wind forecast %-of-load (known D-1)
      rebap_dev_lag1 - D-1 deviation of reBAP from its 5-day mean (mean-reversion anchor)
      nrv_dev_lag1   - D-1 deviation of mean NRV-Saldo from ITS 5-day mean (system-imbalance
                       anchor, added 2026-08-19 - see docs/ROADMAP.md Phase 87)

    Dropped 2026-08-19 (docs/ROADMAP.md Phase 86): wind_err_lag1 and solar_err_lag1, the
    original renewable-forecast-error features this signal was named for. Revalidated on
    real reBAP (2026-07-31), wind_err_lag1 turned out to be noise (coefficient cv > 9 across
    the walk-forward window) and solar_err_lag1's coefficient sign was not stable either.
    Neither survives as a feature; both are still computed and logged in generation_forecast_daily
    for anyone who wants to re-test them.

    Walk-forward OLS (252-day window, 1-day OOS), P&L net of 2 EUR/MWh round-trip cost,
    booked on the EXCESS (not the level) so it is apples-to-apples with accuracy_pct, which
    is also measured on the excess. `structural_long` reports the separate, always-positive
    strategy of holding the level unconditionally long - a real number, but not a competing
    signal to `model`/`naive_excess`, and must not be displayed as though it were one.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
from da_fair_value.sharpe_payload import sharpe_or_none
from imbalance.models import tc_ols
from loaders._base import _query, get_read_conn

from quant_lib.power import time as pt


def build_imbalance_tables() -> dict[str, pd.DataFrame]:
    """Return imbalance DataFrames ready for energy_hub.duckdb."""
    empty_recent = pd.DataFrame(columns=["ts", "rebap_eur_mwh"])
    empty_daily = pd.DataFrame(
        columns=["price_date", "mean_eur", "min_eur", "max_eur", "count", "nrv_mean_mw"]
    )
    empty_latest = pd.DataFrame(
        columns=["current_ts", "rebap_eur_mwh", "today_mean", "today_min", "today_max"]
    )

    conn = get_read_conn()
    try:
        raw = _query(
            conn,
            """
            SELECT ts, long_eur_mwh AS rebap_eur_mwh
            FROM imbalance_prices_de
            WHERE long_eur_mwh IS NOT NULL
            ORDER BY ts
            """,
        )
        nrv_raw = _query(
            conn,
            """
            SELECT ts, nrv_mw
            FROM imbalance_prices_de
            WHERE nrv_mw IS NOT NULL
            ORDER BY ts
            """,
        )
    finally:
        conn.close()

    if raw.empty:
        return {
            "imbalance_recent": empty_recent,
            "imbalance_daily": empty_daily,
            "imbalance_latest": empty_latest,
        }

    raw["ts"] = pd.to_datetime(raw["ts"])
    raw["rebap_eur_mwh"] = pd.to_numeric(raw["rebap_eur_mwh"], errors="coerce")

    max_ts = raw["ts"].max()
    cutoff_recent = max_ts - pd.Timedelta(days=10)

    imbalance_recent = raw[raw["ts"] >= cutoff_recent].copy()
    imbalance_recent["ts"] = imbalance_recent["ts"].dt.strftime("%Y-%m-%dT%H:%M:%S")

    cutoff_daily = max_ts - pd.Timedelta(days=730)
    hist = raw[raw["ts"] >= cutoff_daily].copy()
    hist["price_date"] = pt.local_day(pd.DatetimeIndex(hist["ts"])).to_numpy()  # FP-D6
    imbalance_daily = (
        hist.groupby("price_date")["rebap_eur_mwh"]
        .agg(mean_eur="mean", min_eur="min", max_eur="max", count="count")
        .reset_index()
    )
    imbalance_daily["mean_eur"] = imbalance_daily["mean_eur"].round(2)
    imbalance_daily["min_eur"] = imbalance_daily["min_eur"].round(2)
    imbalance_daily["max_eur"] = imbalance_daily["max_eur"].round(2)

    # NRV-Saldo daily mean (system imbalance, positive = control block long), same window as
    # the reBAP aggregate above. Left-joined: NRV coverage need not match reBAP day-for-day,
    # and a day with no NRV value gets NaN rather than being dropped from imbalance_daily.
    if not nrv_raw.empty:
        nrv_raw["ts"] = pd.to_datetime(nrv_raw["ts"])
        nrv_raw["nrv_mw"] = pd.to_numeric(nrv_raw["nrv_mw"], errors="coerce")
        nrv_hist = nrv_raw[nrv_raw["ts"] >= cutoff_daily].copy()
        nrv_hist["price_date"] = pt.local_day(pd.DatetimeIndex(nrv_hist["ts"])).to_numpy()
        nrv_daily = nrv_hist.groupby("price_date")["nrv_mw"].mean().round(2)
        nrv_daily.name = "nrv_mean_mw"
        imbalance_daily = imbalance_daily.merge(nrv_daily, on="price_date", how="left")
    else:
        imbalance_daily["nrv_mean_mw"] = np.nan

    imbalance_daily["price_date"] = imbalance_daily["price_date"].dt.strftime("%Y-%m-%d")

    latest_row = raw.iloc[-1]
    today_str = latest_row["ts"].strftime("%Y-%m-%d")
    today_rows = raw[raw["ts"].dt.strftime("%Y-%m-%d") == today_str]["rebap_eur_mwh"]
    imbalance_latest = pd.DataFrame(
        [
            {
                "current_ts": latest_row["ts"].strftime("%Y-%m-%dT%H:%M:%S"),
                "rebap_eur_mwh": round(float(latest_row["rebap_eur_mwh"]), 2),
                "today_mean": round(float(today_rows.mean()), 2) if not today_rows.empty else None,
                "today_min": round(float(today_rows.min()), 2) if not today_rows.empty else None,
                "today_max": round(float(today_rows.max()), 2) if not today_rows.empty else None,
            }
        ]
    )

    # 90-day hourly reBAP profile (CET hour 0-23)
    cutoff_profile = max_ts - pd.Timedelta(days=90)
    profile_raw = raw[raw["ts"] >= cutoff_profile].copy()
    # Convert to CET (Europe/Berlin)
    profile_raw["ts_cet"] = profile_raw["ts"].dt.tz_localize("UTC").dt.tz_convert("Europe/Berlin")
    profile_raw["hour"] = profile_raw["ts_cet"].dt.hour

    if not profile_raw.empty:
        agg = (
            profile_raw.groupby("hour")["rebap_eur_mwh"]
            .agg(
                avg_eur="mean",
                p25_eur=lambda x: float(x.quantile(0.25)),
                p75_eur=lambda x: float(x.quantile(0.75)),
            )
            .reset_index()
        )
        neg_pct = (
            profile_raw.assign(is_neg=profile_raw["rebap_eur_mwh"] < 0)
            .groupby("hour")["is_neg"]
            .mean()
            .mul(100)
            .reset_index()
            .rename(columns={"is_neg": "neg_pct"})
        )
        imbalance_hourly_profile = agg.merge(neg_pct, on="hour")
        for col in ["avg_eur", "p25_eur", "p75_eur", "neg_pct"]:
            imbalance_hourly_profile[col] = imbalance_hourly_profile[col].round(2)
    else:
        imbalance_hourly_profile = pd.DataFrame(
            columns=["hour", "avg_eur", "p25_eur", "p75_eur", "neg_pct"]
        )

    return {
        "imbalance_recent": imbalance_recent,
        "imbalance_daily": imbalance_daily,
        "imbalance_latest": imbalance_latest,
        "imbalance_hourly_profile": imbalance_hourly_profile,
    }


# ---------------------------------------------------------------------------
# Walk-forward reBAP signal
# ---------------------------------------------------------------------------

# The model lives in power-balancing/imbalance (imbalance.models.tc_ols); these are its
# constants, re-exported under the names this module has always used.
_SIGNAL_TRAIN = tc_ols.TRAIN  # in-sample window (trading days)
_SIGNAL_MIN = tc_ols.MIN_OBS  # minimum obs before first OOS prediction
_SIGNAL_COST = tc_ols.COST_EUR_MWH  # EUR/MWh round-trip transaction cost
# Features for the magnitude OLS (predict excess rebap above rolling mean). wind_err_lag1 and
# solar_err_lag1 were dropped 2026-08-19 (see module docstring) after revalidation on real
# reBAP showed neither survives; nrv_dev_lag1 replaced them.
_FEAT_NAMES = list(tc_ols.FEATURES)


def _coef_stability(arr: np.ndarray) -> dict:
    m = float(np.mean(arr))
    s = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
    cv = round(abs(s / m), 4) if m != 0 else None
    return {"mean": round(m, 4), "std": round(s, 4), "cv": cv}


def weekday_baseline_signs(
    dow: np.ndarray, y: np.ndarray, start: int, train: int = _SIGNAL_TRAIN
) -> np.ndarray:
    """Causal day-of-week baseline: predict each OOS day's excess sign from its weekday alone.

    For every ``t >= start`` the share of positive excesses per weekday is taken over the same
    trailing window the model trains on (``[max(0, t - train), t)``, so day ``t`` never sees
    itself), and the prediction is +1 when that share is at least one half, else -1. A
    weekday absent from the window falls back to +1, the naive baseline's call.

    It exists because ``imbalance-compare`` (2026-11-01, now power-balancing/imbalance) found this signal's excess accuracy
    is what the weekday alone delivers (0.612 vs 0.646 on 2024-01..2025-03), and a page that
    shows only the always-above-trend baseline overstates the model.

    Args:
        dow: Weekday per row, 0 = Monday.
        y: The target excess per row.
        start: First out-of-sample row.
        train: Trailing window length in rows.

    Returns:
        Array of +1/-1 predictions, one per row from ``start`` to the end.
    """
    if not 0 <= start <= len(y):
        raise ValueError(f"start must be within [0, {len(y)}], got {start}")
    pos = (np.asarray(y, dtype=float) > 0).astype(float)
    dow = np.asarray(dow)
    out = np.empty(len(y) - start)
    for i, t in enumerate(range(start, len(y))):
        t0 = max(0, t - train)
        same = dow[t0:t] == dow[t]
        out[i] = 1.0 if not same.any() or pos[t0:t][same].mean() >= 0.5 else -1.0
    return out


def build_rebap_signal(query_fn: Callable) -> dict:
    """Walk-forward OLS reBAP excess-above-trend signal, as the frozen ``/api/imbalance/signal``.

    Build-time since Wave 3: ``refresh.py`` calls this on the freshly written snapshot and
    stores the result in ``frozen_rebap_signal``. The model itself is
    ``imbalance.models.tc_ols`` (frame, features, walk-forward predictions); this function
    adds the served payload around it: coefficient stability, accuracy against the naive and
    weekday baselines, Sharpe / drawdown, the equity curve and today's signal.

    The reBAP LEVEL is structurally positive 92-99% of every year, so a level-based
    baseline is not informative about anything this model forecasts. The model forecasts the
    *excess* of reBAP above its 5-day trailing mean (rebap_excess = mean_eur - rebap_roll5);
    position is +1 when it predicts above-trend and -1 when below.

    Features (all available at D-1 gate close): wind_fc_d (D's DA wind forecast %-of-load),
    rebap_dev_lag1 (D-1 reBAP vs its 5-day mean), nrv_dev_lag1 (D-1 NRV-Saldo vs ITS 5-day
    mean, added 2026-08-19, Phase 87).

    P&L is booked on the EXCESS, not the level: `model` and `naive_excess` are both scored
    against the excess, so they compare with accuracy_pct/naive_accuracy_pct. `structural_long`
    (always long the level) is reported separately and is not a competing signal.

    Args:
        query_fn: ``query_fn(sql, params=None) -> DataFrame`` over energy_hub.duckdb.

    Returns:
        The payload dict, or ``{}`` when the tables are missing or too short.
    """
    reb = query_fn(
        "SELECT price_date::VARCHAR AS price_date, mean_eur, nrv_mean_mw "
        "FROM imbalance_daily ORDER BY price_date"
    )
    gen = query_fn(
        "SELECT gen_date::VARCHAR AS gen_date, wind_pct "
        "FROM generation_forecast_daily WHERE zone='DE-LU' ORDER BY gen_date"
    )
    if reb is None or reb.empty or gen is None or gen.empty:
        return {}

    df = tc_ols.build_frame(reb, gen)
    n = len(df)
    if n < _SIGNAL_MIN + 2:
        return {}

    pred = tc_ols.rebap_signal_predictions(reb, gen, oos_tail=tc_ols.LIVE_OOS_TAIL)
    if pred.empty:
        return {}

    y_excess = df["rebap_excess"].to_numpy(float)
    y_level = df["mean_eur"].to_numpy(float)
    X = np.column_stack([np.ones(n), df[_FEAT_NAMES].to_numpy(float)])
    dates = df["price_date"]
    naive_pos_rate = round(float((y_level > 0).mean() * 100), 1)

    start = n - len(pred)
    preds_excess = pred["pred_excess"].to_numpy(float)
    actuals_excess = pred["actual_excess"].to_numpy(float)
    actuals_level = y_level[start:]
    date_list = [d.strftime("%Y-%m-%d") for d in pred["date"]]
    # Coefficient path of the same walk-forward fits (tc_ols returns predictions only).
    coef_arr = np.array(
        [
            np.linalg.lstsq(
                X[max(0, t - _SIGNAL_TRAIN) : t],
                y_excess[max(0, t - _SIGNAL_TRAIN) : t],
                rcond=None,
            )[0][1:]
            for t in range(start, n)
        ]
    )

    # Position: +1 when the model predicts above-trend, -1 when below.
    position = np.sign(preds_excess)

    # model / naive_excess: both booked on the EXCESS (apples-to-apples with the accuracy
    # figures). naive_excess always predicts a positive excess.
    net_pnl = position * actuals_excess - _SIGNAL_COST * np.abs(position)
    naive_excess_pnl = np.ones(len(position)) * actuals_excess - _SIGNAL_COST
    # structural_long: always long the LEVEL; a restatement of "reBAP is usually positive".
    structural_pnl = np.ones(len(position)) * actuals_level - _SIGNAL_COST

    def sharpe(pnl):
        return sharpe_or_none(pnl, min_obs=0)

    def max_dd(cum):
        roll_max = np.maximum.accumulate(cum)
        return round(float(np.min(cum - roll_max)), 2)

    cum_net = np.cumsum(net_pnl)
    cum_naive_excess = np.cumsum(naive_excess_pnl)
    cum_structural = np.cumsum(structural_pnl)

    excess_accuracy = round(
        float(np.mean(np.sign(preds_excess) == np.sign(actuals_excess)) * 100), 1
    )
    naive_excess_accuracy = round(float(np.mean(actuals_excess > 0) * 100), 1)
    # Weekday-only baseline on the same OOS days: what the features must beat.
    weekday_signs = weekday_baseline_signs(
        df["price_date"].dt.dayofweek.to_numpy(), y_excess, start
    )
    weekday_accuracy = round(float(np.mean(weekday_signs == np.sign(actuals_excess)) * 100), 1)

    # Equity curve: model vs naive_excess only (structural_long answers a different question).
    step = max(1, len(date_list) // 200)
    equity = [
        {
            "date": date_list[i],
            "cum_net_pnl": round(float(cum_net[i]), 2),
            "cum_naive_pnl": round(float(cum_naive_excess[i]), 2),
        }
        for i in range(0, len(date_list), step)
    ]
    if date_list[-1] != equity[-1]["date"]:
        equity.append(
            {
                "date": date_list[-1],
                "cum_net_pnl": round(float(cum_net[-1]), 2),
                "cum_naive_pnl": round(float(cum_naive_excess[-1]), 2),
            }
        )

    # Today's signal: the fit on the trailing window predicting the final row.
    t_sig = n - 1
    t0_sig = max(0, t_sig - _SIGNAL_TRAIN)
    c_sig, _, _, _ = np.linalg.lstsq(X[t0_sig:t_sig], y_excess[t0_sig:t_sig], rcond=None)
    pred_today = float(X[t_sig] @ c_sig)
    row = df.iloc[t_sig]
    signal_today = {
        "gen_date": dates.iloc[t_sig].strftime("%Y-%m-%d"),
        "pred_excess": round(pred_today, 2),
        "direction": "above-trend" if pred_today > 0 else "below-trend",
        "rebap_roll5": round(float(row["rebap_roll5"]), 2),
        "wind_fc_d": round(float(row["wind_fc_d"]), 3),
        "rebap_dev_lag1": round(float(row["rebap_dev_lag1"]), 2),
        "nrv_dev_lag1": round(float(row["nrv_dev_lag1"]), 2),
    }

    return {
        "n_oos": int(len(preds_excess)),
        "accuracy_pct": excess_accuracy,
        "naive_accuracy_pct": naive_excess_accuracy,
        "weekday_accuracy_pct": weekday_accuracy,
        "naive_pos_rate_pct": naive_pos_rate,
        "cost_per_mwh": _SIGNAL_COST,
        "model": {
            "sharpe": sharpe(net_pnl),
            "cum_pnl": round(float(cum_net[-1]), 2),
            "max_dd_eur": max_dd(cum_net),
        },
        "naive_excess": {
            "sharpe": sharpe(naive_excess_pnl),
            "cum_pnl": round(float(cum_naive_excess[-1]), 2),
            "max_dd_eur": max_dd(cum_naive_excess),
        },
        "structural_long": {
            "sharpe": sharpe(structural_pnl),
            "cum_pnl": round(float(cum_structural[-1]), 2),
            "max_dd_eur": max_dd(cum_structural),
        },
        "coef": {name: _coef_stability(coef_arr[:, i]) for i, name in enumerate(_FEAT_NAMES)},
        "equity_curve": equity,
        "signal_today": signal_today,
    }
