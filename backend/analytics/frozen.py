"""Second pass of the refresh: freeze every model result the API serves (Wave 3).

``freeze_snapshot(path)`` opens the freshly written ``energy_hub_new.duckdb`` (market tables
already committed), runs the DA fair-value stack (``da_fair_value.build.build_frozen``) and the
reBAP signal on it, and writes one ``frozen_*`` table per endpoint into the same file in a
second transaction. ``scripts/refresh.py`` calls it BEFORE the atomic swap, so a snapshot
that reaches the API always carries frozen tables that were built from its own market tables.

Failure policy (decided 2026-12-11): the market tables are the product of a ~10 minute rebuild
and must not be lost to a model bug. If the build or its write raises, the second transaction
is rolled back, every ``frozen_*`` table is created EMPTY, ``meta`` gets
``frozen_build_status = 'failed'`` plus the error text, and the swap still happens. The
endpoints then answer 503 with that error text until the next successful refresh. Only a
failure to write that marker itself (the file is unusable) raises, which makes ``refresh.py``
unlink the temp file and exit 1 as before.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import duckdb
import pandas as pd
from da_fair_value.build import (
    FROZEN_COLUMNS,
    FROZEN_TABLES,
    build_frozen,
    empty_frozen,
    frozen_frame,
    make_stamp,
)
from loguru import logger

from .imbalance import build_rebap_signal

REBAP_TABLE = "frozen_rebap_signal"
ALL_FROZEN_TABLES: list[str] = [*FROZEN_TABLES, REBAP_TABLE]

_DDL = (
    "(key VARCHAR, payload VARCHAR, as_of VARCHAR, built_at VARCHAR, "
    "model_version VARCHAR, data_end VARCHAR)"
)


def make_query_fn(conn: duckdb.DuckDBPyConnection) -> Callable:
    """``db.query``-shaped reader over an open connection: a missing table gives an empty frame.

    Unlike ``db.query`` it does not swallow any other error, so a broken model fails the
    build visibly instead of freezing an empty result.
    """

    def query_fn(sql: str, params: list | None = None) -> pd.DataFrame:
        try:
            return conn.execute(sql, params or []).df()
        except duckdb.CatalogException:
            return pd.DataFrame()

    return query_fn


def build_all(query_fn: Callable, built_at: datetime | None = None) -> dict[str, pd.DataFrame]:
    """DA fair-value tables plus the reBAP signal table, all with one ``built_at``."""
    built_at = built_at or datetime.now(UTC)
    frames = build_frozen(query_fn, built_at=built_at)
    rebap = build_rebap_signal(query_fn)
    stamp = make_stamp(query_fn, built_at, version="imbalance tc_ols (power-balancing)")
    frames[REBAP_TABLE] = frozen_frame(
        [("", rebap, rebap["signal_today"]["gen_date"])] if rebap else [], stamp
    )
    return frames


def _write_tables(conn: duckdb.DuckDBPyConnection, frames: dict[str, pd.DataFrame]) -> None:
    for name in ALL_FROZEN_TABLES:
        conn.execute(f"CREATE OR REPLACE TABLE {name} {_DDL}")
        df = frames.get(name)
        if df is not None and not df.empty:
            conn.register("_frozen", df[FROZEN_COLUMNS])
            conn.execute(f"INSERT INTO {name} SELECT * FROM _frozen")
            conn.unregister("_frozen")


def _set_meta(conn: duckdb.DuckDBPyConnection, status: str, error: str, now_iso: str) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
    for key, value in (
        ("frozen_build_status", status),
        ("frozen_build_error", error),
        ("frozen_built_at", now_iso),
    ):
        conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", [key, value])


def freeze_snapshot(
    path,
    builder: Callable[[Callable], dict[str, pd.DataFrame]] = build_all,
) -> str | None:
    """Write the frozen tables into the DuckDB file at ``path`` (see the module docstring).

    Args:
        path: The new snapshot file, market tables already committed.
        builder: ``builder(query_fn) -> {table: DataFrame}``; injectable for tests.

    Returns:
        ``None`` on success, otherwise the error text that was stored in ``meta``.
    """
    conn = duckdb.connect(str(path))
    now_iso = datetime.now(UTC).isoformat()
    try:
        error: str | None = None
        try:
            frames = builder(make_query_fn(conn))
            conn.execute("BEGIN TRANSACTION")
            try:
                _write_tables(conn, frames)
                _set_meta(conn, "ok", "", now_iso)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            counts = {k: len(v) for k, v in frames.items()}
            logger.info(f"frozen: {sum(counts.values())} rows in {len(counts)} tables")
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            logger.error(f"frozen build failed, writing empty frozen tables: {error}")
            conn.execute("BEGIN TRANSACTION")
            try:
                _write_tables(conn, empty_frozen())
                _set_meta(conn, "failed", error[:500], now_iso)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return error
    finally:
        conn.close()
