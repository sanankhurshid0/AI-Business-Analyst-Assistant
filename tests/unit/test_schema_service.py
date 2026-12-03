"""Unit tests for the schema service, using in-memory fakes instead of a database."""

import pytest

from backend.core.exceptions import NotFoundError, ServiceUnavailableError
from backend.schemas.schema_info import ColumnInfo, DatabaseSchema, TableInfo, TablePreview
from backend.services.schema_service import SchemaService


def _table(name: str) -> TableInfo:
    return TableInfo(
        name=name,
        columns=[ColumnInfo(name="id", type="INTEGER", nullable=False, primary_key=True)],
        primary_key=["id"],
        foreign_keys=[],
        unique_constraints=[],
        check_constraints=[],
        indexes=[],
    )


class FakeSource:
    """Serves a schema and counts how often it is asked."""

    def __init__(self, tables: list[TableInfo]) -> None:
        self.tables = tables
        self.discover_calls = 0
        self.sampled: list[tuple[str, int]] = []

    def discover(self) -> DatabaseSchema:
        self.discover_calls += 1
        return DatabaseSchema(dialect="sqlite", tables=self.tables, relationships=[])

    def sample_rows(self, table_name: str, limit: int) -> TablePreview:
        self.sampled.append((table_name, limit))
        return TablePreview(table=table_name, columns=["id"], rows=[{"id": 1}], limit=limit)


def test_schema_is_cached_after_the_first_discovery() -> None:
    source = FakeSource([_table("orders")])
    service = SchemaService(source, source)

    service.get_schema()
    service.get_schema()

    assert source.discover_calls == 1


def test_refresh_rediscovers_the_schema() -> None:
    source = FakeSource([_table("orders")])
    service = SchemaService(source, source)

    service.get_schema()
    source.tables = [_table("orders"), _table("sales")]

    assert len(service.get_schema(refresh=True).tables) == 2
    assert source.discover_calls == 2


def test_an_empty_database_is_an_error_and_is_not_cached() -> None:
    source = FakeSource([])
    service = SchemaService(source, source)

    with pytest.raises(ServiceUnavailableError, match="seeding"):
        service.get_schema()

    source.tables = [_table("orders")]
    assert [table.name for table in service.get_schema().tables] == ["orders"]


def test_unknown_table_raises_not_found_and_is_never_sampled() -> None:
    source = FakeSource([_table("orders")])
    service = SchemaService(source, source)

    with pytest.raises(NotFoundError):
        service.get_sample("users; DROP TABLE orders", 5)

    assert source.sampled == []


def test_known_table_is_sampled_with_the_requested_limit() -> None:
    source = FakeSource([_table("orders")])
    service = SchemaService(source, source)

    preview = service.get_sample("orders", 3)

    assert preview.limit == 3
    assert source.sampled == [("orders", 3)]


def test_prompt_context_describes_the_discovered_tables() -> None:
    source = FakeSource([_table("orders")])

    text = SchemaService(source, source).prompt_context()

    assert "TABLE orders" in text
    assert "  id INTEGER PRIMARY KEY" in text
