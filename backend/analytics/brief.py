"""The daily brief: what moved since the previous day, ranked by how unusual the move is.

Last pass of the refresh, on the snapshot just written. This module does all the arithmetic and
writes every fact as a finished sentence (``Fact.text``). ``brief_writer`` may then ask a model to
reword the chosen facts; its text is checked against those sentences and dropped when it says
anything they do not. The template built here is what the page shows in that case.

A move is scored against the past changes of the same series: ``z`` is its distance from their mean
in standard deviations. Daily power series are compared with the same weekday only, because a fall
into a Saturday is normal. The score says "unusual", never "why".
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd
from loguru import logger

from analytics.freshness import DATASETS
from analytics.frozen import make_query_fn

#: Names without digits, so that a number in a sentence is always a quantity.
NAMES: dict[str, str] = {
    "DE-LU": "Germany",
    "FR": "France",
    "NL": "the Netherlands",
    "BE": "Belgium",
    "AT": "Austria",
    "CH": "Switzerland",
    "IT-NORD": "northern Italy",
    "ES": "Spain",
    "PL": "Poland",
    "CZ": "Czechia",
    "HU": "Hungary",
    "RO": "Romania",
    "GR": "Greece",
    "DK-1": "western Denmark",
    "NO-2": "southern Norway",
    "SE-3": "central Sweden",
    "FI": "Finland",
    "IE-SEM": "Ireland",
    # On borders only.
    "DK-2": "eastern Denmark",
    "SE-4": "southern Sweden",
    "LT": "Lithuania",
}
#: Day-ahead auction markets, one per country. Great Britain is left out: its index is only known
#: after delivery. Portugal is left out: it nearly always clears at Spain's price.
POWER_ZONES: tuple[str, ...] = tuple(NAMES)[:18]
HOME = "DE-LU"

MIN_HISTORY = 20  # past changes needed before a move can be called unusual
NOTABLE_Z = 1.5
MAX_IN_TEXT = 6
#: At most this many facts of a group in the text, so one windy day is not told five times.
GROUP_CAP = {"power": 3, "spread": 1, "fuel": 2, "storage": 1, "flow": 1}
#: Order of the groups in the text.
GROUP_ORDER = ("breadth", "power", "spread", "flow", "fuel", "storage")
CALLS_WINDOW_DAYS = 30
DESK_MODEL = "blend_wx_hb"  # the forecast desk's headline model (analytics/track_record.py)

TABLE = "daily_brief"
Query = Callable[[str], pd.DataFrame]


@dataclass(frozen=True)
class Fact:
    """One checked statement. ``directions`` are the senses ("up", "below", ...) it supports."""

    id: str
    group: str
    text: str
    day: str
    to: str
    directions: tuple[str, ...]
    places: tuple[str, ...] = ()
    z: float | None = None
    beats: int | None = None  # how many of the n past changes were closer to their mean
    n: int | None = None


@dataclass
class Facts:
    """Everything the brief knows for one day."""

    today: date
    facts: list[Fact] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    headline: str = ""


# ---------------------------------------------------------------- wording


def day_text(d: date) -> str:
    """ "Saturday 2 January"."""
    return f"{d:%A} {d.day} {d:%B}"


def _num(x: float, decimals: int = 1) -> str:
    """Rounded, with thousands separated, and never "-0.0"."""
    return f"{round(x, decimals) + 0.0:,.{decimals}f}"


def _sense(change: float, decimals: int = 1) -> str:
    """ "up", "down", or "" when the change rounds to nothing."""
    shown = round(change, decimals)
    return "up" if shown > 0 else "down" if shown < 0 else ""


def _moved(change: float, since: str, unit: str = "", decimals: int = 1) -> str:
    sense = _sense(change, decimals)
    return f"{sense} {_num(abs(change), decimals)}{unit} {since}" if sense else f"unchanged {since}"


# ---------------------------------------------------------------- scoring


def score(change: float, past: pd.Series) -> dict:
    """``z``, ``beats`` and ``n`` of a change against past ones; empty when they are too few."""
    past = past.dropna()
    spread = past.std()
    if len(past) < MIN_HISTORY or not spread > 0:
        return {}
    return {
        "z": round(float((change - past.mean()) / spread), 2),
        "beats": int(((past - past.mean()).abs() < abs(change - past.mean())).sum()),
        "n": len(past),
    }


def _daily(df: pd.DataFrame, day_col: str, value: str) -> pd.Series:
    """A series on a gap-free daily index, so that a change is always from the day before."""
    if df.empty:
        return pd.Series(dtype=float)
    s = pd.Series(df[value].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(df[day_col])))
    return s.sort_index().asfreq("D")


def _score_day(changes: pd.Series, day: pd.Timestamp, same_weekday: bool) -> dict:
    past = changes[(changes.index < day) & (changes.index >= day - pd.Timedelta(days=364))]
    if same_weekday:
        past = past[past.index.dayofweek == day.dayofweek]
    return score(float(changes[day]), past)


def _max_age(dataset: str, key: str) -> int:
    """The age in days a source normally stays within (``freshness`` is the only judge of it)."""
    return next(s.max_lag_days for s in DATASETS[dataset] if s.key == key)


def _too_old(day: date, today: date, dataset: str, key: str) -> bool:
    return (today - day).days > _max_age(dataset, key)


# ---------------------------------------------------------------- facts, one function per source


def power_facts(power: pd.DataFrame, today: date, out: Facts) -> None:
    """Day-ahead prices: each market against the day before, and how many rose or fell.

    The day is the latest one that at least half the markets reach. Markets without it, or without
    the day before, are named in ``missing`` and never stand in with an older price.
    """
    series = {z: _daily(power[power["zone"] == z], "price_date", "base_eur") for z in POWER_ZONES}
    last = [s.last_valid_index() for s in series.values() if s.notna().any()]
    days = sorted(set(last), reverse=True)
    day = next((d for d in days if 2 * sum(x >= d for x in last) >= len(last)), None)
    if day is None or _too_old(day.date(), today, "power", "power_prices"):
        out.missing.append("Day-ahead power: no recent prices")
        return

    changes: dict[str, pd.Series] = {}
    for zone, s in series.items():
        diff = s.diff()
        if pd.isna(diff.get(day)):
            continue
        changes[zone] = diff
        name = NAMES[zone]
        out.facts.append(
            Fact(
                id=f"power:{zone}",
                group="power",
                text=f"Day-ahead power in {name} averages {_num(s[day])} EUR/MWh for "
                f"{day_text(day)}, {_moved(float(diff[day]), 'from the day before')}.",
                day=f"{day:%Y-%m-%d}",
                to="/power",
                directions=tuple(filter(None, [_sense(float(diff[day]))])),
                places=(name,),
                **_score_day(diff, day, same_weekday=True),
            )
        )
    absent = [NAMES[z] for z in POWER_ZONES if z not in changes]
    if absent:
        out.missing.append(f"Day-ahead power for {day_text(day)}: {', '.join(absent)}")
    if not changes:
        return

    now = pd.Series({z: float(c[day]) for z, c in changes.items()}).round(1)
    up, down, n = int((now > 0).sum()), int((now < 0).sum()), len(now)
    mean = pd.DataFrame(changes).mean(axis=1)
    rose = up >= down
    lead, verb = (up, "rises") if rose else (down, "falls")
    rest = down if rose else up
    other = f" and {'falls' if rose else 'rises'} in {rest}" if rest else ""
    avg = _moved(float(mean[day]), "", " EUR/MWh").strip()
    out.facts.append(
        Fact(
            id="power:breadth",
            group="breadth",
            text=f"Day-ahead power {verb} in {lead} of {n} European markets for {day_text(day)}"
            f"{other}; the average change is {avg}.",
            day=f"{day:%Y-%m-%d}",
            to="/power",
            directions=("up", "down"),
            **_score_day(mean, day, same_weekday=True),
        )
    )
    out.headline = f"Power {verb} in {lead} of {n} European markets for {day_text(day)}"


def spread_facts(spreads: pd.DataFrame, today: date, out: Facts) -> None:
    """Clean spark spreads, as ``/spreads`` shows them, on the newest day of the table."""
    newest = pd.to_datetime(spreads["price_date"]).max()
    for zone in sorted(set(spreads["zone"]) & set(POWER_ZONES)):
        s = _daily(spreads[spreads["zone"] == zone], "price_date", "css")
        day = s.last_valid_index()
        diff = s.diff()
        if day != newest or pd.isna(diff[day]) or _too_old(day.date(), today, "spreads", "ttf"):
            continue
        change = float(diff[day])
        out.facts.append(
            Fact(
                id=f"spread:{zone}",
                group="spread",
                text=f"The clean spark spread in {NAMES[zone]} was {_num(s[day])} EUR/MWh on "
                f"{day_text(day)}, {_moved(change, 'from the day before')}.",
                day=f"{day:%Y-%m-%d}",
                to="/spreads",
                directions=tuple(filter(None, [_sense(change)])),
                places=(NAMES[zone],),
                **_score_day(diff, day, same_weekday=True),
            )
        )


_FUELS = (
    ("ttf", "ttf_eur_mwh", "TTF gas", "EUR/MWh"),
    ("eua", "eua_eur_t", "EU carbon", "EUR/t"),
)


def fuel_facts(prices: pd.DataFrame, today: date, out: Facts) -> None:
    """TTF and EUA on the days they traded.

    ``prices_daily`` carries the last price forward to today, so a repeated value is a day without
    a price, not a market that stood still: only the days on which the value changed are kept.
    """
    for key, col, label, unit in _FUELS:
        s = _daily(prices, "price_date", col).dropna()
        s = s[s != s.shift()]
        if len(s) < 2:
            out.missing.append(f"{label}: no price")
            continue
        day, before = s.index[-1], s.index[-2]
        if _too_old(day.date(), today, "prices", key):
            out.missing.append(f"{label}: last price is {day_text(day)}")
            continue
        change = float(s.iloc[-1] - s.iloc[-2])
        returns = s.pct_change()
        out.facts.append(
            Fact(
                id=f"fuel:{key}",
                group="fuel",
                text=f"{label} was {_num(s.iloc[-1])} {unit} on {day_text(day)}, "
                f"{_moved(change, f'from {day_text(before)}')}.",
                day=f"{day:%Y-%m-%d}",
                to="/prices",
                directions=tuple(filter(None, [_sense(change)])),
                **score(float(returns.iloc[-1]), returns.iloc[-251:-1]),
            )
        )


def _same_date(day: pd.Timestamp, year: int) -> pd.Timestamp:
    return day + pd.DateOffset(year=year)  # 29 February becomes the 28th


def storage_facts(storage: pd.DataFrame, today: date, out: Facts) -> None:
    """EU gas storage: the level against the five years before, and the week's change.

    The week is scored against the weeks ending within 10 days of the same date in those years.
    """
    s = _daily(storage, "gas_day", "full_pct")
    day = s.last_valid_index()
    if day is None or _too_old(day.date(), today, "gas", "gas_storage"):
        out.missing.append("EU gas storage: no recent level")
        return
    week = s.diff(7)
    years = [_same_date(day, day.year - k) for k in range(1, 6)]
    levels = [s.get(y) for y in years]
    text = f"EU gas storage was {_num(s[day])}% full on {day_text(day)}"
    directions: list[str] = []
    if not any(pd.isna(v) for v in levels):
        gap = float(s[day]) - sum(levels) / 5
        side = {"up": "above", "down": "below"}.get(_sense(gap))
        text += (
            f", {_num(abs(gap))} points {side} its 5-year average for the date"
            if side
            else ", level with its 5-year average for the date"
        )
        directions += [side] if side else []
    scored: dict = {}
    if not pd.isna(week[day]):
        change = float(week[day])
        text += f", and {_moved(change, 'in a week', ' points')}"
        directions += filter(None, [_sense(change)])
        near = [week[y - pd.Timedelta(days=10) : y + pd.Timedelta(days=10)] for y in years]
        scored = score(change, pd.concat(near))
    out.facts.append(
        Fact(
            id="storage:EU",
            group="storage",
            text=f"{text}.",
            day=f"{day:%Y-%m-%d}",
            to="/gas",
            directions=tuple(directions),
            **scored,
        )
    )


def flow_facts(flows: pd.DataFrame, today: date, out: Facts) -> None:
    """Daily mean net flow per border, on the newest day of the table, against the day before.

    A border that stops earlier is left out, or its old day would stand among the new ones.
    """
    newest = pd.to_datetime(flows["price_date"]).max()
    for (a, b), rows in flows.groupby(["from_zone", "to_zone"]):
        if a not in NAMES or b not in NAMES:
            continue
        s = _daily(rows, "price_date", "net_flow_mw")
        day, diff = s.last_valid_index(), s.diff()
        if (
            day != newest
            or pd.isna(diff[day])
            or _too_old(day.date(), today, "power", "power_flows")
        ):
            continue
        now, before = float(s[day]), float(s[day - pd.Timedelta(days=1)])
        src, dst = (NAMES[a], NAMES[b]) if now >= 0 else (NAMES[b], NAMES[a])
        lead = f"Power flow from {src} to {dst} averaged {_num(abs(now), 0)} MW on {day_text(day)}"
        if now * before < 0:
            text = f"{lead}, against {_num(abs(before), 0)} MW the other way the day before."
            senses: tuple[str, ...] = ()
        else:
            change = abs(now) - abs(before)
            text = f"{lead}, {_moved(change, 'from the day before', decimals=0)}."
            senses = tuple(filter(None, [_sense(change, 0)]))
        out.facts.append(
            Fact(
                id=f"flow:{a}:{b}",
                group="flow",
                text=text,
                day=f"{day:%Y-%m-%d}",
                to="/power",
                directions=senses,
                places=(NAMES[a], NAMES[b]),
                **_score_day(diff, day, same_weekday=False),
            )
        )


# ---------------------------------------------------------------- the brief of one day

_SQL = {
    "power": "SELECT zone, price_date, base_eur FROM power_daily",
    "spreads": "SELECT zone, price_date, css FROM multi_zone_spreads",
    "prices": "SELECT price_date, ttf_eur_mwh, eua_eur_t FROM prices_daily",
    "storage": "SELECT gas_day, full_pct FROM storage_history WHERE country = 'EU'",
    "flows": "SELECT price_date, from_zone, to_zone, net_flow_mw FROM borders_daily",
}


def load_frames(query: Query) -> dict[str, pd.DataFrame]:
    """The five tables the facts are built from."""
    return {name: query(sql) for name, sql in _SQL.items()}


def frames_as_of(frames: dict[str, pd.DataFrame], today: date) -> dict[str, pd.DataFrame]:
    """The frames without the days after ``today`` (tomorrow for auction prices): for replays.

    Publication delays are not rebuilt, so a replayed brief can know storage a day early.
    """
    out = {}
    for name, df in frames.items():
        col = "gas_day" if name == "storage" else "price_date"
        end = pd.Timestamp(today + timedelta(days=1 if name == "power" else 0))
        out[name] = df[pd.to_datetime(df[col]) <= end]
    return out


def build_facts(frames: dict[str, pd.DataFrame], today: date) -> Facts:
    """Every fact of the day, the most unusual first."""
    out = Facts(today=today)
    for name, make in (
        ("power", power_facts),
        ("spreads", spread_facts),
        ("flows", flow_facts),
        ("prices", fuel_facts),
        ("storage", storage_facts),
    ):
        df = frames[name]
        if df.empty:
            out.missing.append(f"No {name} data")
            continue
        make(df, today, out)
    out.facts.sort(key=lambda f: -abs(f.z or 0.0))
    return out


def select(facts: list[Fact]) -> list[Fact]:
    """The facts told in the text: three fixed ones, then the most unusual, in reading order.

    The fixed ones (how many markets rose, Germany, EU storage) say where things stand on a day
    when nothing stands out. ``facts`` come ranked.
    """
    fixed = {"power:breadth", f"power:{HOME}", "storage:EU"}
    chosen = [f for f in facts if f.id in fixed]
    used = pd.Series([f.group for f in chosen], dtype=object).value_counts().to_dict()
    for f in facts:
        if len(chosen) >= MAX_IN_TEXT:
            break
        if f in chosen or abs(f.z or 0.0) < NOTABLE_Z:
            continue
        if used.get(f.group, 0) < GROUP_CAP.get(f.group, 1):
            chosen.append(f)
            used[f.group] = used.get(f.group, 0) + 1
    # Germany leads its group, the rest keep their rank.
    return sorted(
        chosen,
        key=lambda f: (GROUP_ORDER.index(f.group), f.id != f"power:{HOME}", -abs(f.z or 0.0)),
    )


def template(facts: Facts) -> dict:
    """The brief in the facts' own words, used when no model text passed the checks."""
    chosen = select(facts.facts)
    return {
        "headline": facts.headline or "No day-ahead prices to report",
        "sentences": [{"text": f.text, "facts": [f.id]} for f in chosen],
    }


# ---------------------------------------------------------------- the site's own calls


def _rate(hits: pd.Series) -> float | None:
    hits = hits.dropna()
    return round(float(hits.astype(float).mean()), 3) if len(hits) else None


def build_calls(query: Query, today: date) -> dict:
    """Open calls and the last 30 days' score of each model, from the ledger tables."""
    since = today - timedelta(days=CALLS_WINDOW_DAYS)
    desk = query(
        f"SELECT delivery_day, crps, crps_baseline FROM track_record_daily "
        f"WHERE model = '{DESK_MODEL}' AND delivery_day >= DATE '{since}'"
    ).dropna()
    hub = query(
        f"SELECT zone, target_date, direction, strength, status, hit, naive_hit "
        f"FROM hub_calls_ledger WHERE counted AND target_date >= DATE '{since}'"
    )
    readings = []
    if not hub.empty:
        hub["target_date"] = pd.to_datetime(hub["target_date"]).dt.date
        for zone, rows in hub.groupby("zone"):
            open_ = rows[(rows["status"] == "pending") & (rows["target_date"] > today)]
            last = open_.sort_values("target_date").iloc[-1] if not open_.empty else None
            scored = rows[rows["hit"].notna()]
            readings.append(
                {
                    "zone": zone,
                    "direction": None if last is None else str(last["direction"]),
                    "strength": None if last is None else str(last["strength"]),
                    "target_date": None if last is None else str(last["target_date"]),
                    "n_scored": len(scored),
                    "hit_rate": _rate(scored["hit"]),
                    "naive_hit_rate": _rate(scored["naive_hit"]),
                }
            )
    return {
        "window_days": CALLS_WINDOW_DAYS,
        "desk": {
            "model": DESK_MODEL,
            "n_days": len(desk),
            "crps": round(float(desk["crps"].mean()), 2) if len(desk) else None,
            "crps_baseline": round(float(desk["crps_baseline"].mean()), 2) if len(desk) else None,
        },
        "readings": readings,
    }


# ---------------------------------------------------------------- last pass of the refresh


def build_brief(query: Query, today: date, write: Callable[[Facts], dict]) -> dict:
    """The whole payload. ``write(facts)`` returns the text and where it came from."""
    facts = build_facts(load_frames(query), today)
    in_text = {f.id for f in select(facts.facts)}
    return {
        "as_of": str(today),
        "text": write(facts),
        "moves": [{**asdict(f), "in_text": f.id in in_text} for f in facts.facts],
        "missing": facts.missing,
        "calls": build_calls(query, today),
    }


def finish_snapshot(
    path, now: datetime | None = None, *, write: Callable[[Facts], dict] | None = None
) -> str:
    """Write the ``daily_brief`` table into the new snapshot, before the swap.

    A table that is missing costs the brief its section only. Nothing here may take the refresh
    down: an error leaves the table empty and its text in
    ``meta.brief_build_error``, which the page shows. Returns that text, ``""`` on success.
    """
    if write is None:
        from analytics.brief_writer import write
    now = now or datetime.now(UTC)
    conn = duckdb.connect(str(path))
    try:
        error, payload = "", None
        try:
            today = now.astimezone(ZoneInfo("Europe/Berlin")).date()
            payload = json.dumps(build_brief(make_query_fn(conn), today, write))
        except Exception as exc:
            error = repr(exc)
            logger.warning(f"daily brief failed, table left empty: {error}")
        conn.execute("BEGIN TRANSACTION")
        try:
            conn.execute(f"CREATE OR REPLACE TABLE {TABLE} (payload VARCHAR, built_at VARCHAR)")
            if payload:
                conn.execute(f"INSERT INTO {TABLE} VALUES (?, ?)", [payload, now.isoformat()])
            conn.execute("CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
            conn.execute("INSERT OR REPLACE INTO meta VALUES ('brief_build_error', ?)", [error])
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return error
    finally:
        conn.close()
