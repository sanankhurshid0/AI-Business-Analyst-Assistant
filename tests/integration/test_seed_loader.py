"""Integration tests for loading, clearing and the seeding command line."""

from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select, text

from backend.database.engine import create_db_engine
from backend.database.seeding import (
    SeedConfig,
    SeedDataset,
    SeedingError,
    clear_data,
    generate_dataset,
    is_empty,
    load_dataset,
)
from backend.database.seeding.__main__ import main
from backend.models import Base
from tests.helpers import sqlite_url


@pytest.fixture(scope="module")
def small_dataset() -> SeedDataset:
    return generate_dataset(SeedConfig(customer_count=150))


# Phase 11's dashboards/dashboard_widgets are application tables, not seeded
# retail data (see backend/database/seeding/generator.py:SeedDataset, which
# only ever describes the 9 retail tables) - excluded here the same way the
# schema-discovery layer excludes them from the business schema.
_NON_SEEDED_TABLES = frozenset({"dashboards", "dashboard_widgets"})


def _row_counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as connection:
        return {
            table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
            for table in Base.metadata.sorted_tables
            if table.name not in _NON_SEEDED_TABLES
        }


def _assert_dashboard_tables_untouched(engine: Engine) -> None:
    """Seeding retail data must never write to the application's own tables."""
    with engine.connect() as connection:
        for table_name in sorted(_NON_SEEDED_TABLES):
            table = Base.metadata.tables[table_name]
            count = connection.execute(select(func.count()).select_from(table)).scalar_one()
            assert count == 0, f"seeding wrote to {table_name!r}, an application table"


def test_load_inserts_every_row(empty_engine: Engine, small_dataset: SeedDataset) -> None:
    assert is_empty(empty_engine)

    counts = load_dataset(empty_engine, small_dataset)

    assert counts == small_dataset.counts()
    assert _row_counts(empty_engine) == small_dataset.counts()
    assert not is_empty(empty_engine)
    _assert_dashboard_tables_untouched(empty_engine)


def test_loaded_data_has_no_foreign_key_violations(
    empty_engine: Engine, small_dataset: SeedDataset
) -> None:
    load_dataset(empty_engine, small_dataset)

    with empty_engine.connect() as connection:
        violations = connection.execute(text("PRAGMA foreign_key_check")).all()

    assert violations == []


def test_load_refuses_a_database_that_already_has_data(
    empty_engine: Engine, small_dataset: SeedDataset
) -> None:
    load_dataset(empty_engine, small_dataset)

    with pytest.raises(SeedingError, match="already contains data"):
        load_dataset(empty_engine, small_dataset)


def test_clear_data_allows_a_reload(empty_engine: Engine, small_dataset: SeedDataset) -> None:
    load_dataset(empty_engine, small_dataset)

    clear_data(empty_engine)
    assert is_empty(empty_engine)

    load_dataset(empty_engine, small_dataset)
    assert _row_counts(empty_engine) == small_dataset.counts()


def test_load_uses_chunks_without_losing_rows(
    empty_engine: Engine, small_dataset: SeedDataset
) -> None:
    load_dataset(empty_engine, small_dataset, chunk_size=7)

    assert _row_counts(empty_engine) == small_dataset.counts()


def test_command_line_creates_schema_and_loads_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    url = sqlite_url(tmp_path / "cli.db")

    assert main(["--database-url", url]) == 0
    assert "orders" in capsys.readouterr().out

    engine = create_db_engine(url)
    assert _row_counts(engine)["customers"] == 1800
    engine.dispose()


def test_command_line_refuses_to_overwrite_without_reset(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    url = sqlite_url(tmp_path / "cli.db")
    assert main(["--database-url", url]) == 0
    capsys.readouterr()

    assert main(["--database-url", url]) == 1
    assert "--reset" in capsys.readouterr().out

    assert main(["--database-url", url, "--reset", "--seed", "7"]) == 0
