"""How old the served data is, per source, judged on the data's own dates.

The refresh stamp says when the job ran, not what it found: on 2026-12-17 it was five hours old
while the TTF curve stood at 2026-12-11 and Danish generation at 2026-11-04. At build time
``build_freshness`` records the newest date of every source behind each page; at request time
``assess`` compares those dates with today, so a snapshot that stops being rebuilt ages too.

Dates come from the snapshot being written, except for the series the price table carries
forward over missing days (TTF, EUA, coal, NBP, Henry Hub, the TTF curve): there the snapshot's
last row is always today, so the date is read from ``market_data``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd

from analytics.spreads import SPREAD_ZONES

FRESHNESS_COLUMNS = [
    "dataset",
    "source",
    "label",
    "dim",
    "latest",
    "max_lag_days",
    "zone_lag_days",
]

# A zone or country silent for longer than this has left the source (GB gas storage, 2020): it
# is history, not a fault to report.
ENDED_AFTER_DAYS = 180


@dataclass(frozen=True)
class Source:
    """One data source: where its newest date is, and the age it normally never exceeds.

    ``zone_lag_days`` is the limit of a single zone when some publish later than the rest.
    """

    key: str
    label: str
    table: str
    date_col: str
    max_lag_days: int
    dim_col: str | None = None
    where: str | None = None
    db: str = "hub"  # "hub" = the snapshot being written, "market" = market_data
    zone_lag_days: int | None = None

    def sql(self) -> str:
        """Newest date per ``dim_col``, or one row when there is none (spec literals only)."""
        dim = self.dim_col or "NULL"
        where = f" WHERE {self.where}" if self.where else ""
        group = f" GROUP BY {self.dim_col}" if self.dim_col else ""
        return (
            f"SELECT {dim} AS dim, CAST(MAX({self.date_col}) AS DATE) AS latest "
            f"FROM {self.table}{where}{group}"
        )


# Limits are the age in days that a healthy source stays within. Traded prices: Friday's value
# on a Tuesday is 4 days old, 5 leaves room for a holiday. reBAP: 11 to 20 days measured daily
# over 2026-11-04..2026-12-17 (same limit as the fetcher's alarm). Coal: monthly, keyed on the
# 1st and published about 80 days later. EIA storage: weekly, the next week lands 13 days later.
_PRICE_LAG = 5
_STORAGE = Source("gas_storage", "Gas storage", "storage_history", "gas_day", 4, "country")
_LNG = Source("lng", "LNG terminals", "lng_history", "gas_day", 4, "country")
_GAS_FLOWS = Source("gas_flows", "Gas flows", "gas_flows_daily", "period_date", 5)
_POWER = Source("power_prices", "Power prices", "power_daily", "price_date", 2, "zone")
_FLOWS = Source("power_flows", "Cross-border flows", "borders_daily", "price_date", 5)
_NTC = Source("ntc", "Interconnector capacity", "congestion_daily", "price_date", 4)
_HYDRO = Source("hydro", "Hydro reservoirs", "hydro_reservoir_latest", "week_date", 24, "country")
# Most zones publish within the day; IE-SEM and NO-5 run 5-6 days behind. A day without one of the
# zone's main fuels does not count: Germany went on without wind or solar from 28 December 2026.
_GENERATION = Source(
    "generation",
    "Generation",
    "generation_daily",
    "gen_date",
    3,
    "zone",
    where="total_mw IS NOT NULL",
    zone_lag_days=7,
)
_SPREAD_POWER = Source(
    "spread_power",
    "Power prices",
    "power_daily",
    "price_date",
    2,
    "zone",
    where="zone IN ({})".format(", ".join(f"'{z}'" for z in SPREAD_ZONES)),
)
_TTF = Source("ttf", "TTF", "ttf_prices", "price_date", _PRICE_LAG, db="market")
_TTF_CURVE = Source(
    "ttf_curve", "TTF forward curve", "ttf_curve", "price_date", _PRICE_LAG, db="market"
)
_EUA = Source("eua", "EUA", "carbon_prices", "price_date", _PRICE_LAG, db="market")
_COAL = Source("coal", "Coal (monthly)", "coal_prices", "price_date", 85, db="market")
_NBP = Source("nbp", "NBP", "nbp_prices", "price_date", _PRICE_LAG, db="market")
_HH = Source(
    "henry_hub",
    "Henry Hub",
    "natgas_futures",
    "price_date",
    _PRICE_LAG,
    where="product = 'NG'",
    db="market",
)
_REBAP = Source("rebap", "reBAP", "imbalance_daily", "price_date", 24)
_US_STORAGE = Source("us_storage", "US gas storage", "us_storage_history", "week_date", 14)
_US_POWER = Source("us_power", "US generation", "us_power_hourly", "CAST(period AS TIMESTAMP)", 3)

DATASETS: dict[str, tuple[Source, ...]] = {
    "gas": (_STORAGE, _LNG, _GAS_FLOWS),
    "power": (_POWER, _GENERATION, _FLOWS, _NTC, _HYDRO),
    "generation": (_GENERATION,),
    "spreads": (_SPREAD_POWER, _TTF, _EUA, _COAL),
    "prices": (_TTF, _TTF_CURVE, _EUA, _COAL, _NBP, _HH),
    "imbalance": (_REBAP,),
    "hedge": (_TTF, _TTF_CURVE),
    "brief": (_POWER, _FLOWS, _STORAGE, _TTF, _EUA),
    "us-gas": (_US_STORAGE,),
    "us-power": (_US_POWER,),
}

Query = Callable[[str], pd.DataFrame]


def _as_date(value: object) -> date | None:
    if value is None or pd.isna(value):
        return None
    return value.date() if isinstance(value, datetime) else value


def build_freshness(hub: Query, market: Query) -> pd.DataFrame:
    """Newest date of every source in ``DATASETS``, one row per dataset, source and zone.

    A source with no row at all is recorded with an empty date, which ``assess`` reports as
    stale: an empty table is the worst case of old data, not the absence of a problem.
    """
    found: dict[Source, list[tuple[str | None, date | None]]] = {}
    for source in {s for sources in DATASETS.values() for s in sources}:
        df = (hub if source.db == "hub" else market)(source.sql())
        found[source] = [
            (None if pd.isna(r.dim) else str(r.dim), _as_date(r.latest)) for r in df.itertuples()
        ] or [(None, None)]
    rows = [
        (
            dataset,
            s.key,
            s.label,
            dim,
            latest,
            s.max_lag_days,
            s.max_lag_days if s.zone_lag_days is None else s.zone_lag_days,
        )
        for dataset, sources in DATASETS.items()
        for s in sources
        for dim, latest in found[s]
    ]
    return pd.DataFrame(rows, columns=FRESHNESS_COLUMNS)


def assess(rows: pd.DataFrame, today: date) -> list[dict]:
    """Age of each source as of ``today``, in the order the rows were recorded.

    ``latest`` is the date that at least half of the zones have reached, so one live zone cannot
    hide forty dead ones; the source is ``stale`` when that date is past its limit. Zones past
    the limit while the source itself is fine are listed in ``behind``.
    """
    out = []
    for (dataset, key), group in rows.groupby(["dataset", "source"], sort=False):
        limit = int(group["max_lag_days"].iloc[0])
        zone_limit = int(group["zone_lag_days"].iloc[0])
        dated = sorted(
            ((_as_date(r.latest), r.dim) for r in group.itertuples() if _as_date(r.latest)),
            key=lambda pair: pair[0],
            reverse=True,
        )
        active = [(d, dim) for d, dim in dated if (today - d).days <= ENDED_AFTER_DAYS]
        # every zone silent past the cut-off is a dead source, not a set of retired zones
        pool = active or dated
        latest = pool[len(pool) // 2][0] if pool else None
        age = (today - latest).days if latest else None
        stale = age is None or age > limit
        behind = [
            {"name": str(dim), "latest": d.isoformat(), "age_days": (today - d).days}
            for d, dim in pool
            if not stale and (today - d).days > zone_limit
        ]
        out.append(
            {
                "dataset": dataset,
                "source": key,
                "label": str(group["label"].iloc[0]),
                "latest": latest.isoformat() if latest else None,
                "age_days": age,
                "max_lag_days": limit,
                "stale": stale,
                "behind": behind,
            }
        )
    return out
