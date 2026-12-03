"""Unit tests for AST-based SQL statement validation (Phase 8, Checkpoint 8A)."""

import pytest
from sqlglot import exp

from backend.sql_safety.ast_validator import parse_single_select
from backend.sql_safety.errors import (
    SqlMultipleStatementsError,
    SqlStatementNotAllowedError,
    SqlSyntaxError,
)

DIALECT = "sqlite"


def _parse(sql: str) -> exp.Select:
    return parse_single_select(sql, dialect=DIALECT)


# -- Allowed ------------------------------------------------------------------


def test_a_simple_select_is_accepted() -> None:
    statement = _parse("SELECT 1")
    assert isinstance(statement, exp.Select)


def test_a_select_with_where_is_accepted() -> None:
    statement = _parse("SELECT * FROM sales WHERE revenue > 100")
    assert isinstance(statement, exp.Select)


def test_a_select_with_join_is_accepted() -> None:
    statement = _parse("SELECT s.id FROM sales s JOIN orders o ON s.order_id = o.id")
    assert isinstance(statement, exp.Select)


def test_a_select_with_aggregation_is_accepted() -> None:
    statement = _parse("SELECT category_id, SUM(revenue) FROM sales GROUP BY category_id")
    assert isinstance(statement, exp.Select)


def test_a_select_with_a_cte_is_accepted() -> None:
    statement = _parse("WITH recent AS (SELECT 1 AS x) SELECT * FROM recent")
    assert isinstance(statement, exp.Select)
    assert statement.args.get("with_") is not None


# -- Rejected: not a SELECT ----------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO sales (id) VALUES (1)",
        "UPDATE sales SET revenue = 0",
        "DELETE FROM sales",
        "DROP TABLE sales",
        "ALTER TABLE sales ADD COLUMN x INT",
        "TRUNCATE TABLE sales",
        "CREATE TABLE x (id INT)",
        "GRANT SELECT ON sales TO some_user",
        "REVOKE SELECT ON sales FROM some_user",
    ],
)
def test_a_non_select_statement_is_rejected(sql: str) -> None:
    with pytest.raises(SqlStatementNotAllowedError):
        _parse(sql)


# -- Rejected: multiple statements --------------------------------------------


def test_multiple_select_statements_are_rejected() -> None:
    with pytest.raises(SqlMultipleStatementsError):
        _parse("SELECT 1; SELECT 2")


def test_a_select_followed_by_a_write_statement_is_rejected_as_multiple_statements() -> None:
    with pytest.raises(SqlMultipleStatementsError):
        _parse("SELECT 1; DROP TABLE sales")


def test_a_single_statement_with_a_trailing_semicolon_is_not_treated_as_multiple() -> None:
    """A trailing semicolon is normal formatting, not a second statement."""
    statement = _parse("SELECT 1;")
    assert isinstance(statement, exp.Select)


# -- Rejected: invalid syntax --------------------------------------------------


def test_invalid_sql_syntax_is_rejected() -> None:
    with pytest.raises(SqlSyntaxError):
        _parse("SELEC * FROM sales WHERE")


def test_empty_sql_is_rejected() -> None:
    with pytest.raises(SqlSyntaxError):
        _parse("")


def test_whitespace_only_sql_is_rejected() -> None:
    with pytest.raises(SqlSyntaxError):
        _parse("   \n  ")


def test_comment_only_sql_is_rejected() -> None:
    with pytest.raises(SqlSyntaxError):
        _parse("-- just a comment, no statement")


# -- Not fooled by keyword matching -------------------------------------------


def test_a_select_naming_a_dangerous_keyword_in_a_string_literal_is_accepted() -> None:
    """A SELECT is judged by its AST node type, not by scanning its text."""
    statement = _parse("SELECT 'please do not DROP TABLE sales' AS note")
    assert isinstance(statement, exp.Select)


def test_a_select_with_a_column_named_like_a_dangerous_keyword_is_accepted() -> None:
    statement = _parse('SELECT 1 AS "delete"')
    assert isinstance(statement, exp.Select)
