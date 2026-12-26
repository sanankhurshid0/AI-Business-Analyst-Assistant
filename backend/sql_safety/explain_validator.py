"""EXPLAIN validation of generated SQL (Phase 8, Checkpoint 8C).

Runs the database's own query planner over a statement that has already passed
AST and schema validation (Checkpoints 8A-8B), to catch failures only the
database itself knows about — an unsupported function, an invalid expression,
or anything else that parses fine and names only real tables/columns but still
cannot actually run. ``EXPLAIN`` (SQLite's ``EXPLAIN QUERY PLAN``, Postgres's
``EXPLAIN``) builds the query plan without returning any result rows, so no
data is read at this stage — execution happens in a later checkpoint.

The statement is sent to the driver with ``exec_driver_sql``, not SQLAlchemy's
``text()``, because ``text()`` treats a colon as a bind-parameter marker — which
a generated query can easily contain, in a time literal such as ``'12:30:00'``.
"""

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.sql_safety.dialects import to_sqlglot_dialect
from backend.sql_safety.errors import SqlExplainError


def run_explain(sql: str, *, engine: Engine) -> None:
    """Ask the database to plan ``sql`` without running it.

    Raises:
        SqlExplainError: the database rejected the statement (for example, an
            unsupported function or an invalid expression).
    """
    explain_sql = _explain_sql(sql, dialect=engine.dialect.name)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql(explain_sql)
    except SQLAlchemyError as exc:
        raise SqlExplainError(f"The database rejected the generated SQL: {exc}") from exc



def _explain_sql(sql: str, *, dialect: str) -> str:
    """Build the dialect-appropriate EXPLAIN form of sql."""
    to_sqlglot_dialect(dialect)

    if dialect == "sqlite":
        return f"EXPLAIN QUERY PLAN {sql}"

    if dialect == "postgresql":
        return f"EXPLAIN {sql}"

    # Defensive guard: supported dialects are explicitly handled above.
    raise AssertionError(f"Unhandled supported dialect: {dialect}")