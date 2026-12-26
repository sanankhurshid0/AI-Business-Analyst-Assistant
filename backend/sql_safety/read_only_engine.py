"""Read-only, safe execution of a validated SQL statement (Phase 8, Checkpoint 8E).

This is stage 5 of the pipeline, deliberately separate from generation (stage 3)
and validation/retry (stage 4, Checkpoint 8D): by the time a statement reaches
here, it has already passed AST parsing, the statement allow-list, schema
validation and ``EXPLAIN`` (Checkpoints 8A-8C). This module does not re-validate
anything; it only runs the statement, under two independent safety layers:

1. Database-level read-only enforcement: ``create_read_only_engine`` builds a
   dedicated ``Engine`` — separate from the application's normal one — that
   refuses writes at the driver/session level (SQLite ``PRAGMA query_only=ON``;
   PostgreSQL's ``postgresql_readonly`` execution option), so even a statement
   that slipped past every earlier check cannot modify data.
2. Application-level limits: ``execute_read_only`` wraps the statement so at
   most ``row_limit`` rows (plus one, to detect truncation) are ever fetched,
   and enforces a wall-clock ``timeout_seconds`` so a slow query cannot hang
   the request.

As with ``explain_validator``, statements are sent with ``exec_driver_sql``, not
SQLAlchemy's ``text()``, because ``text()`` treats a colon as a bind-parameter
marker — which a generated query can easily contain, e.g. in a time literal such
as ``'12:30:00'``.
"""

import sqlite3
import time
from typing import cast

from sqlalchemy import Connection, Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import ConnectionPoolEntry

from backend.database.engine import is_sqlite
from backend.schemas.sql_execution import ExecutionResult
from backend.sql_safety.dialects import to_sqlglot_dialect
from backend.sql_safety.errors import SqlExecutionError, SqlExecutionTimeoutError

_RESULT_ALIAS = "_sql_safety_limited"
_TIMEOUT_MARKERS = ("interrupted", "statement timeout", "canceling statement")


def create_read_only_engine(database_url: str, *, echo: bool = False) -> Engine:
    """Build a dedicated ``Engine`` that refuses writes, independent of validation.

    SQLite: every connection gets ``PRAGMA query_only=ON``, which makes the
    SQLite driver itself reject any data-modifying statement. PostgreSQL: the
    engine is created with ``postgresql_readonly=True``, which starts each
    transaction in read-only mode. Either way, this is a second, independent
    safety layer — it does not replace the Checkpoint 8A statement allow-list,
    it backstops it.
    """
    dialect = make_url(database_url).get_backend_name()
    to_sqlglot_dialect(dialect)
    if is_sqlite(database_url):
        engine = create_engine(database_url, echo=echo, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _enforce_read_only(
            dbapi_connection: DBAPIConnection, _record: ConnectionPoolEntry
        ) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA query_only=ON")
            cursor.close()

        return engine

    engine = create_engine(database_url, echo=echo, pool_pre_ping=True)
    return engine.execution_options(postgresql_readonly=True)


def execute_read_only(
    sql: str, *, engine: Engine, row_limit: int, timeout_seconds: float
) -> ExecutionResult:
    """Run ``sql`` (already validated) against ``engine`` and return its result.

    Args:
        sql: A single, already-validated read-only SELECT statement.
        engine: A read-only engine built by ``create_read_only_engine``.
        row_limit: The maximum number of rows to return. One extra row is
            fetched internally to detect whether the result was truncated.
        timeout_seconds: The wall-clock budget for the query.

    Raises:
        SqlExecutionTimeoutError: the statement did not finish in time.
        SqlExecutionError: the database rejected the statement, or any other
            execution failure occurred.
    """
    to_sqlglot_dialect(engine.dialect.name)
    wrapped_sql = _wrap_with_limit(sql, row_limit=row_limit)
    started = time.perf_counter()
    try:
        with engine.connect() as connection:
            columns, fetched = _run(connection, wrapped_sql, timeout_seconds=timeout_seconds)
    except SQLAlchemyError as exc:
        raise _classify_failure(exc, timeout_seconds=timeout_seconds) from exc
    elapsed_ms = (time.perf_counter() - started) * 1000

    truncated = len(fetched) > row_limit
    limited = fetched[:row_limit]
    rows = [dict(zip(columns, row, strict=True)) for row in limited]
    return ExecutionResult(
        columns=columns,
        rows=rows,
        row_count=len(rows),
        truncated=truncated,
        elapsed_ms=round(elapsed_ms, 2),
    )


def _wrap_with_limit(sql: str, *, row_limit: int) -> str:
    """Cap the rows a statement can return, fetching one extra to detect truncation."""
    cleaned_sql = sql.strip().rstrip(";").strip()
    return f"SELECT * FROM ({cleaned_sql}) AS {_RESULT_ALIAS} LIMIT {row_limit + 1}"


def _run(
    connection: Connection, wrapped_sql: str, *, timeout_seconds: float
) -> tuple[list[str], list[tuple[object, ...]]]:
    """Execute ``wrapped_sql`` under the dialect-appropriate timeout, then clear it."""
    dialect = connection.engine.dialect.name
    sqlite_connection = (
        _start_sqlite_timeout(connection, timeout_seconds) if dialect == "sqlite" else None
    )
    if dialect == "postgresql":
        _start_postgres_timeout(connection, timeout_seconds)
    try:
        cursor_result = connection.exec_driver_sql(wrapped_sql)
        columns = list(cursor_result.keys())
        fetched = [tuple(row) for row in cursor_result.fetchall()]
        return columns, fetched
    finally:
        if sqlite_connection is not None:
            _clear_sqlite_timeout(sqlite_connection)
        elif dialect == "postgresql":
            _reset_postgres_timeout(connection)


def _start_sqlite_timeout(
    connection: Connection, timeout_seconds: float
) -> sqlite3.Connection | None:
    """Install a progress handler that interrupts the query once the deadline passes.

    SQLite has no server-side statement timeout, so the wall-clock budget is
    enforced client-side: the driver calls this handler periodically while the
    query runs, and returning non-zero makes it abort with ``sqlite3.OperationalError``.
    """
    raw = connection.connection.dbapi_connection
    if raw is None:
        return None
    sqlite_connection = cast(sqlite3.Connection, raw)
    deadline = time.monotonic() + timeout_seconds

    def _deadline_exceeded() -> int:
        return 1 if time.monotonic() > deadline else 0

    sqlite_connection.set_progress_handler(_deadline_exceeded, 1000)
    return sqlite_connection


def _clear_sqlite_timeout(sqlite_connection: sqlite3.Connection) -> None:
    sqlite_connection.set_progress_handler(None, 0)


def _start_postgres_timeout(connection: Connection, timeout_seconds: float) -> None:
    milliseconds = max(1, round(timeout_seconds * 1000))
    connection.exec_driver_sql(f"SET statement_timeout = {milliseconds}")


def _reset_postgres_timeout(connection: Connection) -> None:
    connection.exec_driver_sql("SET statement_timeout = 0")


def _classify_failure(exc: SQLAlchemyError, *, timeout_seconds: float) -> SqlExecutionError:
    """Tell a timeout apart from any other execution failure, by message content.

    Neither driver raises a dedicated timeout exception class here: SQLite's
    progress-handler interruption and PostgreSQL's ``statement_timeout`` both
    surface as an ordinary database error, distinguishable only by its text.
    """
    if _looks_like_a_timeout(str(exc)):
        return SqlExecutionTimeoutError(
            f"The query did not finish within the {timeout_seconds:g}s execution timeout."
        )
    return SqlExecutionError(f"The database rejected the generated SQL during execution: {exc}")


def _looks_like_a_timeout(message: str) -> bool:
    lowered = message.lower()
    return any(marker in lowered for marker in _TIMEOUT_MARKERS)
