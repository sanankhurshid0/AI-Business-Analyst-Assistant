"""Translate a SQLAlchemy engine dialect name into SQLGlot's dialect name.

SQLAlchemy's ``Engine.dialect.name`` is ``"postgresql"`` for every PostgreSQL
driver (``psycopg``, ``psycopg2``, ...) and ``"sqlite"`` for SQLite - the two
backends this application supports (``backend/database/engine.py``). SQLGlot
uses the same name for SQLite but calls PostgreSQL ``"postgres"``; passing
``"postgresql"`` straight through raises a bare ``ValueError`` from SQLGlot's
dialect registry (not a ``SqlglotError``, so callers catching that type do not
see it), which is never exercised against SQLite and so was never caught by
the test suite until a validated query was parsed against a real PostgreSQL
engine (Phase 11H's integration audit).
"""

_ENGINE_TO_SQLGLOT_DIALECT = {"postgresql": "postgres"}


def to_sqlglot_dialect(engine_dialect: str) -> str:
    """Return the SQLGlot dialect name for a SQLAlchemy ``engine.dialect.name``."""
    return _ENGINE_TO_SQLGLOT_DIALECT.get(engine_dialect, engine_dialect)
