"""Schema discovery use cases: the schema, one table, samples, and prompt context."""

from typing import Protocol

from backend.core.exceptions import NotFoundError, ServiceUnavailableError
from backend.schemas.schema_info import DatabaseSchema, TableInfo, TablePreview
from backend.services.schema_context import format_schema_for_prompt


class SchemaSource(Protocol):
    """Anything that can discover a database schema."""

    def discover(self) -> DatabaseSchema: ...


class SampleSource(Protocol):
    """Anything that can return the first rows of a table."""

    def sample_rows(self, table_name: str, limit: int) -> TablePreview: ...


class SchemaService:
    """Serves the database schema, caching it after the first successful discovery."""

    def __init__(self, schema_source: SchemaSource, sample_source: SampleSource) -> None:
        self._schema_source = schema_source
        self._sample_source = sample_source
        self._cached: DatabaseSchema | None = None

    def get_schema(self, *, refresh: bool = False) -> DatabaseSchema:
        """Return the schema. An empty database is never cached, so seeding it later works."""
        if self._cached is not None and not refresh:
            return self._cached

        schema = self._schema_source.discover()
        if not schema.tables:
            self._cached = None
            raise ServiceUnavailableError(
                "The database has no tables. Create it with: "
                "python -m backend.database.seeding --reset"
            )
        self._cached = schema
        return schema

    def get_table(self, name: str) -> TableInfo:
        for table in self.get_schema().tables:
            if table.name == name:
                return table
        raise NotFoundError(f"Table '{name}' does not exist.")

    def get_sample(self, name: str, limit: int) -> TablePreview:
        """Return the first ``limit`` rows of a table that exists in the discovered schema."""
        self.get_table(name)
        return self._sample_source.sample_rows(name, limit)

    def prompt_context(self) -> str:
        """The schema as compact text for the SQL-generation prompt (used from Phase 7)."""
        return format_schema_for_prompt(self.get_schema())
