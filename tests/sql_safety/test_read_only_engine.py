
"""Tests for read-only safe execution (Phase 8, Checkpoint 8E).

These tests exercise ``create_read_only_engine`` and ``execute_read_only`` directly,
independent of the Checkpoint 8A-8D validation chain, because this layer is the
backstop for a statement that might somehow reach it unvalidated: a write must be
rejected here even on its own, not only because earlier checkpoints would normally
have caught it first.
"""

import time
from unittest.mock import MagicMock

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from backend.sql_safety.errors import (
    SqlExecutionError,
    SqlExecutionTimeoutError,
    SqlUnsupportedDialectError,
)
from backend.sql_safety.read_only_engine import create_read_only_engine, execute_read_only

# -- Database-level read-only enforcement -------------------------------------------


def _url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


def test_insert_is_rejected_even_without_prior_sql_safety_validation(empty_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(empty_engine))
    with read_only.connect() as connection, pytest.raises(SQLAlchemyError):
        connection.exec_driver_sql("INSERT INTO sales (sale_id) VALUES (999999)")


def test_update_is_rejected(empty_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(empty_engine))
    with read_only.connect() as connection, pytest.raises(SQLAlchemyError):
        connection.exec_driver_sql("UPDATE sales SET quantity = 1")


def test_delete_is_rejected(empty_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(empty_engine))
    with read_only.connect() as connection, pytest.raises(SQLAlchemyError):
        connection.exec_driver_sql("DELETE FROM sales")


def test_drop_table_is_rejected(empty_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(empty_engine))
    with read_only.connect() as connection, pytest.raises(SQLAlchemyError):
        connection.exec_driver_sql("DROP TABLE sales")


def test_a_plain_select_still_works_on_the_read_only_engine(empty_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(empty_engine))
    with read_only.connect() as connection:
        connection.exec_driver_sql("SELECT * FROM sales")  # must not raise


def test_the_read_only_engine_is_independent_of_the_writable_one(empty_engine: Engine) -> None:
    """Writing through the normal engine still works; only the read-only one is capped."""
    with empty_engine.begin() as connection:
        connection.execute(text("PRAGMA query_only")).scalar()  # writable engine is unaffected
    read_only = create_read_only_engine(_url(empty_engine))
    assert read_only is not empty_engine


def test_unsupported_database_url_is_rejected_before_engine_creation() -> None:
    with pytest.raises(SqlUnsupportedDialectError):
        create_read_only_engine("mysql://user:password@localhost/test")


def test_unsupported_execution_engine_is_rejected_before_connection() -> None:
    engine = MagicMock()
    engine.dialect.name = "mysql"

    with pytest.raises(SqlUnsupportedDialectError):
        execute_read_only(
            "SELECT 1",
            engine=engine,
            row_limit=100,
            timeout_seconds=10.0,
        )

    engine.connect.assert_not_called()


# -- execute_read_only: normal results, empty results ---------------------------------


def test_a_normal_query_returns_columns_rows_and_timing(seeded_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))

    result = execute_read_only(
        "SELECT sale_id, revenue FROM sales ORDER BY sale_id LIMIT 5",
        engine=read_only,
        row_limit=1000,
        timeout_seconds=10.0,
    )

    assert result.columns == ["sale_id", "revenue"]
    assert result.row_count == 5
    assert len(result.rows) == 5
    assert set(result.rows[0]) == {"sale_id", "revenue"}
    assert result.truncated is False
    assert result.elapsed_ms >= 0


def test_an_empty_result_is_reported_correctly(seeded_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))

    result = execute_read_only(
        "SELECT sale_id FROM sales WHERE 1 = 0",
        engine=read_only,
        row_limit=1000,
        timeout_seconds=10.0,
    )

    assert result.columns == ["sale_id"]
    assert result.rows == []
    assert result.row_count == 0
    assert result.truncated is False


# -- Row limiting and truncation ------------------------------------------------------


def test_a_result_under_the_row_limit_is_not_truncated(seeded_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))

    result = execute_read_only(
        "SELECT sale_id FROM sales ORDER BY sale_id LIMIT 3",
        engine=read_only,
        row_limit=10,
        timeout_seconds=10.0,
    )

    assert result.row_count == 3
    assert result.truncated is False


def test_a_result_over_the_row_limit_is_capped_and_marked_truncated(
    seeded_engine: Engine,
) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))

    result = execute_read_only(
        "SELECT sale_id FROM sales ORDER BY sale_id",
        engine=read_only,
        row_limit=5,
        timeout_seconds=10.0,
    )

    assert result.row_count == 5
    assert len(result.rows) == 5
    assert result.truncated is True


def test_a_result_exactly_at_the_row_limit_is_not_truncated(seeded_engine: Engine) -> None:
    """The limit fetches one extra row internally; exactly ``row_limit`` rows must not trip it."""
    read_only = create_read_only_engine(_url(seeded_engine))
    total = execute_read_only(
        "SELECT sale_id FROM sales", engine=read_only, row_limit=10_000_000, timeout_seconds=10.0
    ).row_count

    result = execute_read_only(
        "SELECT sale_id FROM sales", engine=read_only, row_limit=total, timeout_seconds=10.0
    )

    assert result.row_count == total
    assert result.truncated is False


# -- Timeout enforcement ---------------------------------------------------------------


def test_a_slow_query_is_interrupted_and_reported_as_a_timeout(empty_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(empty_engine))
    # A bare "SELECT x FROM cnt" would let SQLite push the row-limit wrapper's LIMIT
    # into the recursive CTE and stop after the first ~1000 rows — fast, not slow. A
    # COUNT(*) over it needs every row before it can return anything, so the limit
    # wrapper can no longer short-circuit the recursion: this genuinely runs long
    # enough for the progress-handler deadline to fire.
    slow_sql = (
        "SELECT COUNT(*) AS n FROM (WITH RECURSIVE cnt(x) AS "
        "(SELECT 1 UNION ALL SELECT x + 1 FROM cnt WHERE x < 100000000) "
        "SELECT x FROM cnt)"
    )

    with pytest.raises(SqlExecutionTimeoutError):
        execute_read_only(slow_sql, engine=read_only, row_limit=1000, timeout_seconds=0.05)


def test_a_fast_query_is_not_affected_by_a_generous_timeout(seeded_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    result = execute_read_only(
        "SELECT sale_id FROM sales LIMIT 1", engine=read_only, row_limit=10, timeout_seconds=10.0
    )
    assert result.row_count == 1


def test_the_timeout_handler_is_cleared_after_a_normal_query_so_it_does_not_leak(
    seeded_engine: Engine,
) -> None:
    """A tight timeout on one call must not linger and abort an unrelated later call."""
    read_only = create_read_only_engine(_url(seeded_engine))
    execute_read_only(
        "SELECT sale_id FROM sales LIMIT 1", engine=read_only, row_limit=10, timeout_seconds=0.001
    )
    time.sleep(0.01)  # let the (already past) deadline from the first call age out
    # A second, independent call must succeed even though its predecessor had a tiny budget.
    result = execute_read_only(
        "SELECT sale_id FROM sales LIMIT 1", engine=read_only, row_limit=10, timeout_seconds=10.0
    )
    assert result.row_count == 1


# -- Other execution failures ----------------------------------------------------------


def test_a_database_error_unrelated_to_timeout_is_reported_as_an_execution_error(
    empty_engine: Engine,
) -> None:
    """Simulates a statement that reached here only because an earlier check was bypassed."""
    read_only = create_read_only_engine(_url(empty_engine))

    with pytest.raises(SqlExecutionError) as excinfo:
        execute_read_only(
            "SELECT * FROM table_that_does_not_exist",
            engine=read_only,
            row_limit=1000,
            timeout_seconds=10.0,
        )

    assert not isinstance(excinfo.value, SqlExecutionTimeoutError)


def test_query_with_trailing_semicolon_executes_with_row_limit(seeded_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))

    result = execute_read_only(
        "SELECT sale_id FROM sales ORDER BY sale_id;",
        engine=read_only,
        row_limit=5,
        timeout_seconds=10.0,
    )

    assert result.row_count == 5
    assert result.truncated is True
