"""Cuts EDF has announced at its nuclear plants for environmental reasons, from its own notices.

EDF publishes every unit reduction on ENTSO-E (document A80), and a cut made to protect the water the
plant cools with says so in its reason ("Environmental issues", "Causes externes liees a
l'environnement"). The outage recorder in market-data keeps the notices as they appear and looks seven
days ahead. :func:`build_heat_cuts` is what ``/generation`` shows first: the cuts in force or announced
at the recorder's last poll, for every French nuclear plant and all year. :mod:`analytics.heat_calls`
settles its calls on the same reading of a notice.

A hole in the recording must never read as "no cut": without a recent poll ``polled_at`` is None.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime

import pandas as pd
from loguru import logger

CANCELLED = "A09"
#: The recorder polls every nine hours at most; older than this, what it last saw is not current.
MAX_POLL_AGE_H = 12.0
COLUMNS = [
    "notice_id", "plant_code", "unit_name", "start_ts", "end_ts", "available_mw", "nominal_mw",
]  # fmt: skip
_ENVIRONMENT = re.compile(r"environ", re.IGNORECASE)
#: ENTSO-E's plant name to the code used here, where they differ.
_CODES = {"ST ALBAN": "SAINT_ALBAN", "ST LAURENT": "SAINT_LAURENT"}


def plant_code(unit_name: str | None) -> str | None:
    """Plant code of an ENTSO-E unit name (``ST ALBAN 2`` -> ``SAINT_ALBAN``), None without a name."""
    name = re.sub(r"\s*\d+$", "", (unit_name or "").strip().upper())
    return _CODES.get(name, name) or None


def is_environmental_cut(notice: dict) -> bool:
    """A notice still in force that gives the environment as its reason."""
    return notice["doc_status"] != CANCELLED and bool(
        _ENVIRONMENT.search(str(notice["reason"] or ""))
    )


def cut_segments(notice: dict) -> Iterator[tuple[pd.Timestamp, pd.Timestamp, float]]:
    """``(start, end, available MW)`` of the parts of a notice below the unit's nominal power.

    ``available`` is as the recorder stores it: ``[[start, end, MW], ...]``.
    """
    for a, b, mw in notice["available"]:
        start, end = pd.Timestamp(a), pd.Timestamp(b)
        if end > start and (notice["nominal_mw"] is None or mw < notice["nominal_mw"]):
            yield start, end, float(mw)


def open_cuts(notices: Iterable[dict], now: datetime) -> pd.DataFrame:
    """One row per unit and reduced period not over at ``now`` (``COLUMNS``), by start then unit."""
    rows = [
        (
            n["mrid"], plant_code(n["unit_name"]), n["unit_name"].strip(),
            start.tz_convert(UTC), end.tz_convert(UTC), mw, n["nominal_mw"],
        )
        for n in notices
        if plant_code(n["unit_name"]) and is_environmental_cut(n)
        for start, end, mw in cut_segments(n)
        if end > now
    ]  # fmt: skip
    return pd.DataFrame(rows, columns=COLUMNS).sort_values(
        ["start_ts", "unit_name"], ignore_index=True
    )


def build_heat_cuts(now: datetime | None = None) -> tuple[pd.DataFrame, datetime | None]:
    """Cuts in force or announced, and when EDF's notices were last read.

    Never raises. The time is None, and the frame empty, when the last successful poll is older than
    ``MAX_POLL_AGE_H`` or the tables cannot be read.
    """
    from loaders._base import _query, get_read_conn
    from loaders.recorders import known_revisions

    now = now or datetime.now(UTC)
    none = pd.DataFrame(columns=COLUMNS)
    try:
        conn = get_read_conn()
        try:
            last = _query(
                conn,
                "SELECT max(poll_at) AS at FROM recorder_polls WHERE recorder = 'outages' "
                "AND item = 'FR/A80' AND error IS NULL AND poll_at <= %s",
                [now],
            )["at"].iloc[0]
            last = pd.to_datetime(last, utc=True)
            if pd.isna(last) or now - last > pd.Timedelta(hours=MAX_POLL_AGE_H):
                logger.warning(f"heat_cuts: last outage poll {last}, too old to say what is cut")
                return none, None
            rev = _query(
                conn,
                "SELECT mrid, revision, doc_status, unit_name, reason, nominal_mw, available, "
                "first_seen_at, last_seen_at FROM entsoe_outage_revision WHERE zone = 'FR' "
                "AND doc_type = 'A80' AND psr_type = 'B14' AND last_seen_at >= %s",
                [last.to_pydatetime()],
            )
        finally:
            conn.close()
        for c in ("first_seen_at", "last_seen_at"):
            rev[c] = pd.to_datetime(rev[c], utc=True)
        live = known_revisions(rev, pd.Timestamp(now), last).astype(object)
        cuts = open_cuts(live.where(live.notna(), None).to_dict("records"), now)
    except Exception as exc:
        logger.warning(f"heat_cuts: EDF's notices could not be read: {exc!r}")
        return none, None
    logger.info(f"heat_cuts: {len(cuts)} open, notices read {last:%Y-%m-%d %H:%M} UTC")
    return cuts, last.to_pydatetime()
