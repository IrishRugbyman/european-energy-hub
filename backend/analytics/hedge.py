"""Hedging-policy backtest for an industrial gas consumer, on the real ICE TTF curve.

A consumer burns a flat volume of gas every month (weighted by the days in the month) and
pays the monthly index on whatever it has not fixed in advance. The question a treasury desk
asks is not "which policy is cheapest" (no policy beats the forward on average if the forward
is unbiased) but "what does each policy do to the *level and dispersion* of the cost, and how
far does the realised cost land from the budget set the autumn before".

Policies (all evaluated on the same delivery months, so the numbers are comparable):

* ``spot``: no hedge, pays the monthly index.
* ``ladder_H_R``: fixes R of month M's volume in H equal tranches, one per month from M-H to
  M-1, each at contract M's settlement on the first trading day of that month. The rest
  (1-R) pays the index. This is the "couverture par tranches" of a corporate hedging policy.
* ``budget_R``: fixes R of the whole year Y on the first trading day of October Y-1, at the
  Cal Y strip: what a budget-fixing treasury does once a year.

Monthly index. The month contract's final settlement (ICE TTF expires two business days
before the delivery month). This is the standard monthly index proxy, not the day-ahead
average actually paid by a site on a daily index; the difference is a basis term the
backtest ignores. DB.nomics sometimes stops publishing a contract weeks before expiry
(MAR-26 stops 2026-02-02) and sometimes keeps printing after it (DEC-24 runs to 2025-11),
so the index is the curve value *on the expiry date*, else the front-month history
(`ttf_prices`) on that date, which is the same contract on its last day.

Coverage. DB.nomics holds no contract that expired before late 2022, so the earliest delivery
month with a full 24-month purchase history is January 2023. The backtest therefore measures
the hedges *bought during* the 2021-22 crisis and delivered in 2023-26: the period when
hedged industrials paid well above spot. That is a real result, not an artefact, and the page
says so.

Not modelled: margin calls on the futures (a liquidity cost, real and large in 2022),
transaction costs (a few cents/MWh on TTF), basis between TTF and the delivered gas, and
volume risk (a plant that stops leaves the hedge open).
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

import holidays
import numpy as np
import pandas as pd

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

HORIZONS = (3, 6, 12, 18, 24)
RATIOS = (0.5, 0.75, 1.0)
FIRST_DELIVERY = date(2023, 1, 1)
BUDGET_FIX_MONTH = 10  # budget fixed on the first trading day of October Y-1
# How far after the first of the month a tranche may slip to find a settlement.
TRADE_SEARCH_DAYS = 10
# DB.nomics occasionally skips a contract's last day: accept its last print from at most
# this many business days before expiry, never anything staler (MAR-26 stops 3 weeks early).
INDEX_TOLERANCE_BDAYS = 2
# ICE TTF trades on the London calendar (SEP-26 expired 2026-08-27, the Thursday before the
# 31 August bank holiday).
_UK = holidays.UK(subdiv="ENG", years=range(2015, 2040))


def is_business_day(d: date) -> bool:
    """Weekday that is not an England bank holiday."""
    return d.weekday() < 5 and d not in _UK


def business_days_before(d: date, n: int) -> date:
    """The n-th business day strictly before d."""
    k = 0
    while k < n:
        d -= timedelta(days=1)
        if is_business_day(d):
            k += 1
    return d


@dataclass(frozen=True)
class Policy:
    """One hedging policy of the grid."""

    key: str
    family: str  # 'spot' | 'ladder' | 'budget'
    horizon_m: int  # 0 for spot and budget
    ratio: float  # share of volume fixed in advance
    label: str


def policy_grid() -> list[Policy]:
    """Spot, every ladder (horizon x ratio) and every budget ratio, in display order."""
    out = [Policy("spot", "spot", 0, 0.0, "Spot (monthly index)")]
    for r in RATIOS:
        out.append(
            Policy(f"budget_{int(r * 100)}", "budget", 0, r, f"Cal budget, {int(r * 100)} %")
        )
    for h in HORIZONS:
        for r in RATIOS:
            out.append(
                Policy(
                    f"ladder_{h}_{int(r * 100)}",
                    "ladder",
                    h,
                    r,
                    f"{h}-month tranches, {int(r * 100)} %",
                )
            )
    return out


# ---------------------------------------------------------------- calendar


def month_label(d: date) -> str:
    """ICE/DB.nomics canonical month label of the month containing d, e.g. 'JAN-27'."""
    return f"{MONTHS[d.month - 1]}-{d.year % 100:02d}"


def add_months(d: date, n: int) -> date:
    """First day of the month n months after (or before, n < 0) the month of d."""
    k = d.year * 12 + (d.month - 1) + n
    return date(k // 12, k % 12 + 1, 1)


def ttf_month_expiry(delivery: date) -> date:
    """Last trading day of the ICE TTF month contract: two London business days before the
    first day of delivery (checked against the stored last settlements of DEC-22, JAN-23
    and SEP-26).
    """
    return business_days_before(date(delivery.year, delivery.month, 1), 2)


def days_in_month(d: date) -> int:
    """Number of calendar days in the month of d (the volume weight of a flat consumer)."""
    return calendar.monthrange(d.year, d.month)[1]


# ---------------------------------------------------------------- prices


def settlement_on_or_after(
    series: pd.Series, start: date, limit: date, search_days: int = TRADE_SEARCH_DAYS
) -> tuple[date, float] | None:
    """First (date, settlement) of a contract on or after `start`, within `search_days`.

    `limit` is exclusive (the contract's expiry + 1 day): a tranche can never be bought on a
    date the contract no longer trades. `series` is indexed by date and sorted.
    """
    end = min(start + timedelta(days=search_days), limit - timedelta(days=1))
    window = series.loc[(series.index >= start) & (series.index <= end)].dropna()
    if window.empty:
        return None
    return window.index[0], float(window.iloc[0])


def monthly_index(contract: pd.Series, expiry: date, front_history: pd.Series) -> float | None:
    """Final settlement of a month contract: its curve value on the expiry date.

    Falls back to the front-month history on that date (same contract on its last day),
    then to the latest value of either within `INDEX_TOLERANCE_BDAYS` business days before
    expiry. Never takes a later print (DB.nomics keeps publishing some contracts after
    expiry) and never a staler one (a value weeks before expiry is not the index).
    """
    floor = business_days_before(expiry, INDEX_TOLERANCE_BDAYS)
    for s in (contract, front_history):
        v = s.get(expiry)
        if v is not None and np.isfinite(v):
            return float(v)
    for s in (contract, front_history):
        w = s.loc[(s.index >= floor) & (s.index < expiry)].dropna()
        if not w.empty:
            return float(w.iloc[-1])
    return None


# ---------------------------------------------------------------- policy costs


def ladder_cost(tranche_prices: list[float], index: float, ratio: float) -> float:
    """Unit cost of a month hedged in equal tranches: ratio at their mean, the rest at index."""
    if ratio > 0 and not tranche_prices:
        raise ValueError("a hedged month needs at least one tranche price")
    hedged = float(np.mean(tranche_prices)) if tranche_prices else 0.0
    return ratio * hedged + (1.0 - ratio) * index


def weighted_mean(values: pd.Series, weights: pd.Series) -> float:
    """Volume-weighted mean (days in month), NaN-safe."""
    m = values.notna() & weights.notna()
    if not m.any():
        return float("nan")
    return float(np.average(values[m], weights=weights[m]))


def summarise(monthly: pd.DataFrame, yearly: pd.DataFrame) -> pd.DataFrame:
    """One row per policy: level, dispersion, tail and distance to budget.

    `monthly`: policy, delivery_month, days, cost, spot.  `yearly`: policy, year, cost, budget.
    """
    rows = []
    for key, g in monthly.groupby("policy", sort=False):
        y = yearly[yearly["policy"] == key]
        dev = (y["cost"] - y["budget"]).abs()
        rows.append(
            {
                "policy": key,
                "mean_cost": weighted_mean(g["cost"], g["days"]),
                "std_cost": float(g["cost"].std(ddof=1)) if len(g) > 1 else float("nan"),
                "max_cost": float(g["cost"].max()),
                "min_cost": float(g["cost"].min()),
                "vs_spot": weighted_mean(g["cost"] - g["spot"], g["days"]),
                "max_year_vs_budget": float(dev.max()) if len(dev) else float("nan"),
                "mean_year_vs_budget": float(dev.mean()) if len(dev) else float("nan"),
                "n_months": int(len(g)),
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- build


def run_backtest(
    curve: pd.DataFrame, front_history: pd.Series, last_date: date
) -> dict[str, pd.DataFrame]:
    """Evaluate every policy on every delivery month whose index is known by `last_date`.

    `curve`: long format, columns price_date (date), contract (str), settlement (float).
    `front_history`: front-month settlements indexed by date (ttf_prices).
    """
    wide = curve.pivot_table(index="price_date", columns="contract", values="settlement")
    wide = wide.sort_index()
    policies = policy_grid()

    # delivery months: from FIRST_DELIVERY while the month has expired by last_date
    deliveries = []
    m = FIRST_DELIVERY
    while ttf_month_expiry(m) <= last_date:
        deliveries.append(m)
        m = add_months(m, 1)

    empty_col = pd.Series(dtype=float)
    monthly_rows, purchase_rows = [], []
    for dm in deliveries:
        label = month_label(dm)
        contract = wide[label].dropna() if label in wide.columns else empty_col
        expiry = ttf_month_expiry(dm)
        index = monthly_index(contract, expiry, front_history)
        if index is None:
            raise ValueError(f"no index for {label} (expiry {expiry})")

        cal_label = f"CAL-{dm.year % 100:02d}"
        cal = wide[cal_label].dropna() if cal_label in wide.columns else empty_col
        fix_start = date(dm.year - 1, BUDGET_FIX_MONTH, 1)
        budget_fix = settlement_on_or_after(cal, fix_start, date(dm.year, 1, 1))
        if budget_fix is None:
            raise ValueError(f"no {cal_label} settlement near {fix_start}")

        # tranche prices per horizon (the longest horizon's set includes every shorter one)
        tranche: dict[int, list[tuple[date, float]]] = {}
        for h in HORIZONS:
            trades = []
            for k in range(h, 0, -1):
                t = settlement_on_or_after(contract, add_months(dm, -k), expiry + timedelta(1))
                if t is None:
                    raise ValueError(
                        f"no {label} settlement in the month starting {add_months(dm, -k)}"
                    )
                trades.append(t)
            tranche[h] = trades

        for p in policies:
            if p.family == "spot":
                cost = index
            elif p.family == "budget":
                cost = p.ratio * budget_fix[1] + (1 - p.ratio) * index
                purchase_rows.append((p.key, dm, budget_fix[0], budget_fix[1], p.ratio))
            else:
                trades = tranche[p.horizon_m]
                cost = ladder_cost([px for _, px in trades], index, p.ratio)
                for d, px in trades:
                    purchase_rows.append((p.key, dm, d, px, p.ratio / p.horizon_m))
            monthly_rows.append(
                {
                    "policy": p.key,
                    "delivery_month": dm,
                    "days": days_in_month(dm),
                    "cost": cost,
                    "spot": index,
                    "budget": budget_fix[1],
                }
            )

    monthly = pd.DataFrame(monthly_rows)
    monthly["year"] = [d.year for d in monthly["delivery_month"]]
    yearly = (
        monthly.groupby(["policy", "year"], sort=False)
        .apply(
            lambda g: pd.Series(
                {
                    "cost": weighted_mean(g["cost"], g["days"]),
                    "spot": weighted_mean(g["spot"], g["days"]),
                    "budget": float(g["budget"].iloc[0]),
                    "n_months": len(g),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )
    # a partial current year is not a budget year: keep it in the monthly view only
    full_years = yearly[yearly["n_months"] == 12]
    summary = summarise(monthly, full_years)
    meta = pd.DataFrame(
        [
            {
                "policy": p.key,
                "family": p.family,
                "horizon_m": p.horizon_m,
                "ratio": p.ratio,
                "label": p.label,
            }
            for p in policies
        ]
    )
    summary = meta.merge(summary, on="policy", how="left")
    purchases = pd.DataFrame(
        purchase_rows, columns=["policy", "delivery_month", "trade_date", "price", "share"]
    )
    return {
        "hedge_monthly": monthly.drop(columns=["year"]),
        "hedge_yearly": yearly,
        "hedge_summary": summary,
        "hedge_purchases": purchases,
    }


def build_hedge_tables() -> dict[str, pd.DataFrame]:
    """Read the ICE TTF curve and front-month history, return the four hedge tables."""
    from loaders.gas import load_ttf_curve, load_ttf_daily

    today = date.today()
    curve = load_ttf_curve(date(2020, 1, 1), today)
    if curve.empty:
        return {}
    hist = load_ttf_daily(date(2020, 1, 1), today)
    hist.index = hist.index.date
    return run_backtest(curve, hist, max(curve["price_date"]))
