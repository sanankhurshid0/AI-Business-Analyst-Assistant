"""Schema validation of generated SQL (Phase 8, Checkpoint 8B).

Checks that every table and column a validated ``SELECT`` (Checkpoint 8A)
refers to actually exists in the live, discovered database schema — so a
hallucinated table or column name is caught here, before ``EXPLAIN`` or
execution, rather than surfacing as a confusing database error.

Table existence is checked explicitly, because SQLGlot's own qualifier does
not validate that a table in ``FROM``/``JOIN`` exists in the given schema — it
only uses the schema to resolve column references. Column existence (and
ambiguity between joined tables) is then checked by running SQLGlot's
qualifier against the same schema.
"""

from sqlglot import exp
from sqlglot.errors import OptimizeError, SqlglotError
from sqlglot.optimizer.qualify import qualify

from backend.schemas.schema_info import DatabaseSchema
from backend.sql_safety.dialects import to_sqlglot_dialect
from backend.sql_safety.errors import SqlSchemaError, SqlUnknownColumnError, SqlUnknownTableError


def build_schema_mapping(schema: DatabaseSchema) -> dict[str, object]:
    """Turn a discovered ``DatabaseSchema`` into the table/column mapping SQLGlot expects.

    Typed ``dict[str, object]`` (rather than the more precise nested-dict type) because
    that is what SQLGlot's ``qualify(schema=...)`` accepts — ``dict`` is invariant in its
    value type, so a more specific annotation would not be assignable there.
    """
    return {
        table.name: {column.name: column.type for column in table.columns}
        for table in schema.tables
    }


def validate_schema(statement: exp.Select, *, schema: DatabaseSchema, dialect: str) -> None:
    """Validate ``statement`` against ``schema``.

    Args:
        dialect: The engine's SQLAlchemy dialect name (e.g. ``"sqlite"`` or
            ``"postgresql"``), translated internally to SQLGlot's own dialect
            name (``to_sqlglot_dialect``) before being passed to SQLGlot.

    Raises:
        SqlUnknownTableError: a referenced table does not exist.
        SqlUnknownColumnError: a referenced column does not exist, or is
            ambiguous between joined tables.
        SqlSchemaError: some other schema-resolution failure.
    """
    mapping = build_schema_mapping(schema)
    known_tables = {name.lower() for name in mapping}

    unknown = sorted(_referenced_table_names(statement) - known_tables)
    if unknown:
        raise SqlUnknownTableError(f"Unknown table(s): {', '.join(unknown)}.")

    try:
        qualify(
            statement.copy(),
            schema=mapping,
            dialect=to_sqlglot_dialect(dialect),
            validate_qualify_columns=True,
        )
    except OptimizeError as exc:
        raise SqlUnknownColumnError(f"Unknown or ambiguous column: {exc}") from exc
    except SqlglotError as exc:
        raise SqlSchemaError(
            f"The generated SQL could not be validated against the schema: {exc}"
        ) from exc


def _referenced_table_names(statement: exp.Select) -> set[str]:
    """Names of real tables ``statement`` reads from, excluding its own CTE names."""
    cte_names = {cte.alias_or_name.lower() for cte in _ctes(statement)}
    return {
        table.name.lower()
        for table in statement.find_all(exp.Table)
        if table.name and table.name.lower() not in cte_names
    }


def _ctes(statement: exp.Select) -> list[exp.CTE]:
    with_clause = statement.args.get("with_")
    if with_clause is None:
        return []
    return list(with_clause.expressions)
