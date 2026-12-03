"""SQLGlot AST parsing and statement allow-list (Phase 8, Checkpoint 8A).

Generated SQL is parsed into an AST and classified by its SQLGlot expression
type — never by scanning the text for keywords, which a comment, a string
literal, or unusual casing could defeat. Only a single ``SELECT`` statement
(optionally introduced by a ``WITH`` clause, which SQLGlot attaches to the
``Select`` node) is allowed through; everything else — DML, DDL, DCL, or more
than one statement — is rejected before it ever reaches schema validation,
``EXPLAIN``, or execution, which later checkpoints add on top of this.
"""

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from backend.sql_safety.dialects import to_sqlglot_dialect
from backend.sql_safety.errors import (
    SqlMultipleStatementsError,
    SqlStatementNotAllowedError,
    SqlSyntaxError,
)


def parse_single_select(sql: str, *, dialect: str) -> exp.Select:
    """Parse ``sql`` and return its single, allowed ``SELECT`` statement.

    Args:
        sql: The SQL text proposed by the generator.
        dialect: The engine's SQLAlchemy dialect name (e.g. ``"sqlite"`` or
            ``"postgresql"``), translated internally to SQLGlot's own dialect
            name (``to_sqlglot_dialect``) before being passed to SQLGlot.

    Raises:
        SqlSyntaxError: ``sql`` is not valid SQL, or contains no statement.
        SqlMultipleStatementsError: ``sql`` contains more than one statement.
        SqlStatementNotAllowedError: the one statement present is not a SELECT.
    """
    try:
        statements = sqlglot.parse(sql, read=to_sqlglot_dialect(dialect))
    except SqlglotError as exc:
        raise SqlSyntaxError(f"Could not parse the generated SQL: {exc}") from exc

    # A stray leading/trailing/doubled semicolon parses as a ``None`` placeholder
    # statement; it carries no SQL of its own, so it is not counted.
    found = [statement for statement in statements if statement is not None]

    if not found:
        raise SqlSyntaxError("The generated SQL contains no statement.")
    if len(found) > 1:
        raise SqlMultipleStatementsError(
            f"The generated SQL contains {len(found)} statements; only one is allowed."
        )

    statement = found[0]
    if not isinstance(statement, exp.Select):
        raise SqlStatementNotAllowedError(
            "Only a SELECT statement (optionally with a WITH clause) is allowed; "
            f"got {type(statement).__name__}."
        )
    return statement
