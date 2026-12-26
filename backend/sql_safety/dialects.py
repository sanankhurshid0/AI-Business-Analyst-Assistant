
"""Translate SQLAlchemy engine dialect names into SQLGlot dialect names."""

from backend.sql_safety.errors import SqlUnsupportedDialectError

_ENGINE_TO_SQLGLOT_DIALECT = {
    "sqlite": "sqlite",
    "postgresql": "postgres",
}


def to_sqlglot_dialect(engine_dialect: str) -> str:
    """Return the SQLGlot dialect name for a supported SQLAlchemy dialect.

    Supported database engines:
        - SQLite
        - PostgreSQL

    Raises:
        SqlUnsupportedDialectError: if the engine dialect is not supported.
    """
    try:
        return _ENGINE_TO_SQLGLOT_DIALECT[engine_dialect]
    except KeyError as exc:
        supported = ", ".join(sorted(_ENGINE_TO_SQLGLOT_DIALECT))
        raise SqlUnsupportedDialectError(
            f"Database dialect '{engine_dialect}' is not supported. "
            f"Supported dialects: {supported}."
        ) from exc
