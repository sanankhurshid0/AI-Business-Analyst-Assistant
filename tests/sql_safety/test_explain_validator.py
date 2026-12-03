"""Tests for EXPLAIN validation (Phase 8, Checkpoint 8C)."""

import pytest
from sqlalchemy import Engine

from backend.sql_safety.errors import SqlExplainError
from backend.sql_safety.explain_validator import _explain_sql, run_explain

# -- Dialect-specific EXPLAIN syntax ----------------------------------------------


def test_sqlite_uses_explain_query_plan() -> None:
    assert _explain_sql("SELECT 1", dialect="sqlite") == "EXPLAIN QUERY PLAN SELECT 1"


def test_postgresql_uses_plain_explain() -> None:
    assert _explain_sql("SELECT 1", dialect="postgresql") == "EXPLAIN SELECT 1"


def test_an_unrecognized_dialect_falls_back_to_plain_explain() -> None:
    assert _explain_sql("SELECT 1", dialect="mysql") == "EXPLAIN SELECT 1"


# -- Against the real, migrated (but empty) database -----------------------------


def test_a_valid_query_against_a_real_table_is_accepted(empty_engine: Engine) -> None:
    run_explain("SELECT sale_id, revenue FROM sales", engine=empty_engine)


def test_a_valid_join_against_real_tables_is_accepted(empty_engine: Engine) -> None:
    run_explain(
        "SELECT s.sale_id FROM sales s JOIN orders o ON s.order_id = o.order_id",
        engine=empty_engine,
    )


def test_an_unsupported_function_is_rejected(empty_engine: Engine) -> None:
    """SQLite has no STDDEV; AST/schema validation can't know that, only the planner can."""
    with pytest.raises(SqlExplainError):
        run_explain("SELECT STDDEV(revenue) FROM sales", engine=empty_engine)


def test_explain_does_not_return_or_require_any_result_rows(empty_engine: Engine) -> None:
    """A query with a time literal containing a colon must not be mistaken for a bind param."""
    run_explain(
        "SELECT * FROM sales WHERE sale_id > 0 AND '12:30:00' = '12:30:00'", engine=empty_engine
    )
