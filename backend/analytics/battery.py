"""Oracle battery dispatch against German reBAP prices.

Runs the quant-lib price-taker LP (``quant_lib.power.battery``) for a 1 MW / 2 MWh battery,
one **local delivery day** (Europe/Berlin, 23/24/25 hours; FP-D6) at a time, over the
trailing 30 days of realised hourly reBAP prices (oracle = perfect foresight of that day).

Conventions (wave 2, FP-D4/FP-D6): ``sqrt(roundtrip)`` on each SOC leg, degradation of
28 EUR/MWh on discharged meter energy plus the 1.5 cycles/day cap on charged and discharged
meter energy (scaled to the 23/24/25 h day), each day independent (starts and ends at the
minimum SOC). A day whose LP is not a proven optimum is skipped and counted in
``days_failed``; it is never reported as a zero-profit day.
"""

from __future__ import annotations

import logging

import pandas as pd
from loaders._base import _query, get_read_conn

from quant_lib.opt import SolverStatusError
from quant_lib.power import time as pt
from quant_lib.power.battery import Battery, IncompleteDayError, solve_day

logger = logging.getLogger(__name__)

# Battery physical parameters (from the de_lu_v1 config of ~/quant/archive/battery-dispatch)
POWER_MW = 1.0
CAPACITY_MWH = 2.0
ROUNDTRIP_EFF = 0.92 * 0.92  # old per-leg 0.92 x 0.92 round trip, now split as sqrt per leg
SOC_MIN_FRAC = 0.10
DEGR_EUR_PER_MWH = 28.0  # EUR per discharged MWh (FP-D4)
MAX_CYCLES_DAY = 1.5  # full cycles per local day, charged and discharged meter energy
TRAILING_DAYS = 30
DELIVERY_TZ = pt.DEFAULT_TZ  # Europe/Berlin, the DE-LU delivery day (FP-D6)

BATTERY = Battery(
    power_mw=POWER_MW,
    energy_mwh=CAPACITY_MWH,
    roundtrip_eff=ROUNDTRIP_EFF,
    soc_min_frac=SOC_MIN_FRAC,
)

DISPATCH_COLS = [
    "ts",
    "rebap_price",
    "charge_mw",
    "discharge_mw",
    "soc_mwh",
    "cumulative_pnl_eur",
]


def build_battery_tables() -> dict[str, pd.DataFrame]:
    """Return battery_dispatch_recent ready for energy_hub.duckdb."""
    prices_df = _load_prices()
    if prices_df.empty:
        return {
            "battery_dispatch_recent": pd.DataFrame(columns=DISPATCH_COLS),
            "battery_summary": pd.DataFrame(),
        }

    dispatch_df, days_failed = _oracle_dispatch(prices_df)
    summary_df = _summarize(dispatch_df, days_failed)
    return {"battery_dispatch_recent": dispatch_df, "battery_summary": summary_df}


def _load_prices() -> pd.DataFrame:
    """Load hourly reBAP prices (UTC) for the trailing 31 days from market_data."""
    try:
        conn = get_read_conn()
        df = _query(
            conn,
            """
            SELECT
                date_trunc('hour', ts) AS hour_ts,
                AVG(long_eur_mwh) AS price
            FROM imbalance_prices_de
            WHERE ts >= current_date - INTERVAL '31 days'
              AND long_eur_mwh IS NOT NULL
            GROUP BY hour_ts
            ORDER BY hour_ts
            """,
        )
        conn.close()
    except Exception:
        return pd.DataFrame()

    if df.empty:
        return df
    df["hour_ts"] = pd.to_datetime(df["hour_ts"])
    return df


def _oracle_dispatch(prices_df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Solve one LP per complete local delivery day.

    Returns the hourly dispatch frame (ts in UTC, naive) with cumulative P&L, and the number
    of complete days whose LP was not a proven optimum (skipped, logged).
    """
    prices = prices_df.set_index("hour_ts")["price"].sort_index()
    local = pt.local_day(prices.index, DELIVERY_TZ).to_numpy()

    cum_pnl = 0.0
    days_failed = 0
    rows = []
    for day, chunk in prices.groupby(local, sort=True):
        try:
            sched = solve_day(
                chunk,
                BATTERY,
                DELIVERY_TZ,
                degradation_eur_per_mwh=DEGR_EUR_PER_MWH,
                cycles_per_day=MAX_CYCLES_DAY,
            )
        except IncompleteDayError:
            continue  # partial day (clipped window edge or a data gap)
        except SolverStatusError as exc:
            days_failed += 1
            logger.warning(
                f"battery: LP for {pd.Timestamp(day).date()} not optimal, skipped: {exc}"
            )
            continue

        p = chunk.to_numpy(dtype=float)
        ch, dh = sched.charge_mw, sched.discharge_mw
        hour_pnl = p * (dh - ch) - DEGR_EUR_PER_MWH * dh
        for h, ts in enumerate(chunk.index):
            cum_pnl += float(hour_pnl[h])
            rows.append(
                {
                    "ts": ts,
                    "rebap_price": round(float(p[h]), 2),
                    "charge_mw": round(float(ch[h]), 4),
                    "discharge_mw": round(float(dh[h]), 4),
                    "soc_mwh": round(float(sched.soc_mwh[h]), 4),
                    "cumulative_pnl_eur": round(cum_pnl, 2),
                }
            )

    if not rows:
        return pd.DataFrame(columns=DISPATCH_COLS), days_failed

    df = pd.DataFrame(rows)
    df["ts"] = pd.to_datetime(df["ts"])
    return df, days_failed


def _summarize(df: pd.DataFrame, days_failed: int = 0) -> pd.DataFrame:
    if df.empty:
        if days_failed:
            return pd.DataFrame([{"key": "days_failed", "value": str(days_failed)}])
        return pd.DataFrame(columns=["key", "value"])

    total_pnl = df["cumulative_pnl_eur"].iloc[-1]
    n_charge = int((df["charge_mw"] > 0.01).sum())
    n_discharge = int((df["discharge_mw"] > 0.01).sum())
    charge_hrs = df[df["charge_mw"] > 0.01]
    disch_hrs = df[df["discharge_mw"] > 0.01]
    avg_buy = charge_hrs["rebap_price"].mean() if not charge_hrs.empty else 0.0
    avg_sell = disch_hrs["rebap_price"].mean() if not disch_hrs.empty else 0.0
    avg_spread = avg_sell - avg_buy

    return pd.DataFrame(
        [
            {"key": "total_pnl_eur", "value": str(round(total_pnl, 2))},
            {"key": "n_charge_hours", "value": str(n_charge)},
            {"key": "n_discharge_hours", "value": str(n_discharge)},
            {"key": "avg_spread_captured_eur", "value": str(round(avg_spread, 2))},
            {"key": "avg_buy_price_eur", "value": str(round(avg_buy, 2))},
            {"key": "avg_sell_price_eur", "value": str(round(avg_sell, 2))},
            {"key": "trailing_days", "value": str(TRAILING_DAYS)},
            {"key": "days_failed", "value": str(days_failed)},
        ]
    )
