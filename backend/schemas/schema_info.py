"""Response schemas for schema discovery."""

from typing import Any

from pydantic import BaseModel


class ColumnInfo(BaseModel):
    """One column of a table."""

    name: str
    type: str
    nullable: bool
    primary_key: bool
    description: str | None = None


class ForeignKeyInfo(BaseModel):
    """A foreign key from this table to another."""

    columns: list[str]
    referred_table: str
    referred_columns: list[str]


class CheckConstraintInfo(BaseModel):
    """A CHECK constraint. Often lists the allowed values of a column."""

    name: str | None = None
    expression: str


class IndexInfo(BaseModel):
    """A database index."""

    name: str
    columns: list[str]
    unique: bool


class TableInfo(BaseModel):
    """Everything discovered about one table."""

    name: str
    description: str | None = None
    columns: list[ColumnInfo]
    primary_key: list[str]
    foreign_keys: list[ForeignKeyInfo]
    unique_constraints: list[list[str]]
    check_constraints: list[CheckConstraintInfo]
    indexes: list[IndexInfo]


class RelationshipInfo(BaseModel):
    """A join path between two tables, derived from a foreign key."""

    from_table: str
    from_columns: list[str]
    to_table: str
    to_columns: list[str]


class DatabaseSchema(BaseModel):
    """The discovered schema of the whole database."""

    dialect: str
    tables: list[TableInfo]
    relationships: list[RelationshipInfo]


class TablePreview(BaseModel):
    """The first rows of a table, ordered by primary key."""

    table: str
    columns: list[str]
    rows: list[dict[str, Any]]
    limit: int

class DatabaseConnectionInfo(BaseModel):
    """Safe public information about a registered analytics database."""

    connection_id: str
    name: str
    dialect: str
