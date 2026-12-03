"""Schema discovery: inspect a live database and add business definitions.

Structure (tables, columns, keys, constraints, indexes) always comes from the
database itself. Descriptions come from the ORM models, because SQLite cannot
store comments and PostgreSQL only stores column ones.
"""

import logging
from inspect import getdoc

from sqlalchemy import Engine, Table, inspect
from sqlalchemy.engine.reflection import Inspector
from sqlalchemy.exc import SQLAlchemyError

from backend.core.exceptions import ServiceUnavailableError
from backend.models import Base
from backend.schemas.schema_info import (
    CheckConstraintInfo,
    ColumnInfo,
    DatabaseSchema,
    ForeignKeyInfo,
    IndexInfo,
    RelationshipInfo,
    TableInfo,
)

logger = logging.getLogger(__name__)

# Bookkeeping and application-internal tables that are not part of the
# business schema: never shown in the Schema Explorer, never sent to the LLM
# as schema context, and never queryable through Text-to-SQL. Phase 11's
# dashboards/dashboard_widgets tables store this app's own saved-question
# configuration, not retail data, so they are excluded the same way
# alembic_version always has been.
EXCLUDED_TABLES = frozenset({"alembic_version", "dashboards", "dashboard_widgets"})


class SchemaRepository:
    """Reads the structure of the connected database."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def discover(self) -> DatabaseSchema:
        """Inspect the database. Raises ``ServiceUnavailableError`` if it cannot be read."""
        try:
            inspector = inspect(self._engine)
            names = sorted(set(inspector.get_table_names()) - EXCLUDED_TABLES)
            descriptions = _table_descriptions()
            tables = [_describe_table(inspector, name, descriptions.get(name)) for name in names]
        except SQLAlchemyError as exc:
            logger.error("schema discovery failed", exc_info=True)
            raise ServiceUnavailableError("The database schema could not be read.") from exc

        return DatabaseSchema(
            dialect=self._engine.dialect.name,
            tables=tables,
            relationships=_relationships(tables),
        )


def _table_descriptions() -> dict[str, str]:
    """First line of each model's docstring, keyed by table name."""
    descriptions: dict[str, str] = {}
    for mapper in Base.registry.mappers:
        table = mapper.local_table
        doc = getdoc(mapper.class_)
        if isinstance(table, Table) and doc:
            descriptions[table.name] = doc.splitlines()[0]
    return descriptions


def _describe_table(inspector: Inspector, name: str, description: str | None) -> TableInfo:
    model_table = Base.metadata.tables.get(name)
    primary_key = list(inspector.get_pk_constraint(name).get("constrained_columns") or [])

    columns: list[ColumnInfo] = []
    for column in inspector.get_columns(name):
        comment = column.get("comment")
        if not comment and model_table is not None and column["name"] in model_table.columns:
            comment = model_table.columns[column["name"]].comment
        columns.append(
            ColumnInfo(
                name=column["name"],
                type=str(column["type"]),
                nullable=column["nullable"],
                primary_key=column["name"] in primary_key,
                description=comment,
            )
        )

    return TableInfo(
        name=name,
        description=description,
        columns=columns,
        primary_key=primary_key,
        foreign_keys=[
            ForeignKeyInfo(
                columns=list(fk["constrained_columns"]),
                referred_table=fk["referred_table"],
                referred_columns=list(fk["referred_columns"]),
            )
            for fk in inspector.get_foreign_keys(name)
        ],
        unique_constraints=[
            [column for column in unique["column_names"] if column is not None]
            for unique in inspector.get_unique_constraints(name)
        ],
        check_constraints=[
            CheckConstraintInfo(name=check.get("name"), expression=check["sqltext"])
            for check in inspector.get_check_constraints(name)
        ],
        indexes=[
            IndexInfo(
                name=index["name"] or "",
                columns=[column for column in index["column_names"] if column is not None],
                unique=bool(index["unique"]),
            )
            for index in inspector.get_indexes(name)
        ],
    )


def _relationships(tables: list[TableInfo]) -> list[RelationshipInfo]:
    return [
        RelationshipInfo(
            from_table=table.name,
            from_columns=fk.columns,
            to_table=fk.referred_table,
            to_columns=fk.referred_columns,
        )
        for table in tables
        for fk in table.foreign_keys
    ]
