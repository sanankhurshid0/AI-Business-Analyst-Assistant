
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection_manager import DatabaseConnectionManager


@pytest.fixture
def manager(tmp_path: Path) -> DatabaseConnectionManager:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    return DatabaseConnectionManager(upload_dir)


def create_sqlite_database(path: Path, customer_id: int = 1) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE customers (id INTEGER PRIMARY KEY)"
        )
        connection.execute(
            "INSERT INTO customers (id) VALUES (?)", (customer_id,)
        )


def test_register_valid_sqlite_database(manager: DatabaseConnectionManager) -> None:
    database_path = manager.upload_dir / "customers.db"
    create_sqlite_database(database_path)

    registered = manager.register_sqlite(database_path, "Customers")

    assert registered.name == "Customers"
    assert registered.database_path == database_path.resolve()
    assert registered.connection_id
    assert registered.engine.dialect.name == "sqlite"

    registered.engine.dispose()


def test_reject_database_outside_upload_directory(
    manager: DatabaseConnectionManager, tmp_path: Path
) -> None:
    outside_path = tmp_path / "outside.db"
    create_sqlite_database(outside_path)

    with pytest.raises(ValueError, match="inside the upload directory"):
        manager.register_sqlite(outside_path, "Outside")


def test_reject_invalid_sqlite_file(manager: DatabaseConnectionManager) -> None:
    invalid_path = manager.upload_dir / "invalid.db"
    invalid_path.write_text("not a database")

    with pytest.raises(ValueError, match="valid SQLite database"):
        manager.register_sqlite(invalid_path, "Invalid")


def test_reject_empty_database_name(manager: DatabaseConnectionManager) -> None:
    database_path = manager.upload_dir / "customers.db"
    create_sqlite_database(database_path)

    with pytest.raises(ValueError, match="name cannot be empty"):
        manager.register_sqlite(database_path, "  ")


def test_list_and_get_connections(manager: DatabaseConnectionManager) -> None:
    database_path = manager.upload_dir / "customers.db"
    create_sqlite_database(database_path)

    registered = manager.register_sqlite(database_path, "Customers")

    assert manager.get_connection(registered.connection_id) is registered
    assert manager.list_connections() == [registered]

    registered.engine.dispose()


def test_remove_connection_disposes_engine(manager: DatabaseConnectionManager) -> None:
    database_path = manager.upload_dir / "customers.db"
    create_sqlite_database(database_path)

    registered = manager.register_sqlite(database_path, "Customers")
    connection_id = registered.connection_id

    manager.remove_connection(connection_id)

    assert manager.list_connections() == []

    with pytest.raises(KeyError):
        manager.get_connection(connection_id)


def test_reject_missing_database(manager: DatabaseConnectionManager) -> None:
    missing_path = manager.upload_dir / "missing.db"

    with pytest.raises(FileNotFoundError):
        manager.register_sqlite(missing_path, "Missing")


def test_two_databases_receive_different_connection_ids(
    manager: DatabaseConnectionManager,
) -> None:
    first_path = manager.upload_dir / "first.db"
    second_path = manager.upload_dir / "second.db"

    create_sqlite_database(first_path, customer_id=1)
    create_sqlite_database(second_path, customer_id=2)

    first = manager.register_sqlite(first_path, "First")
    second = manager.register_sqlite(second_path, "Second")

    assert first.connection_id != second.connection_id
    assert len(manager.list_connections()) == 2

    first.engine.dispose()
    second.engine.dispose()


def test_two_databases_have_isolated_data(
    manager: DatabaseConnectionManager,
) -> None:
    first_path = manager.upload_dir / "first.db"
    second_path = manager.upload_dir / "second.db"

    create_sqlite_database(first_path, customer_id=101)
    create_sqlite_database(second_path, customer_id=202)

    first = manager.register_sqlite(first_path, "First")
    second = manager.register_sqlite(second_path, "Second")

    try:
        with first.engine.connect() as connection:
            first_result = connection.exec_driver_sql(
                "SELECT id FROM customers"
            ).scalar_one()

        with second.engine.connect() as connection:
            second_result = connection.exec_driver_sql(
                "SELECT id FROM customers"
            ).scalar_one()

        assert first_result == 101
        assert second_result == 202
    finally:
        first.engine.dispose()
        second.engine.dispose()


def test_registered_database_rejects_writes(
    manager: DatabaseConnectionManager,
) -> None:
    database_path = manager.upload_dir / "customers.db"
    create_sqlite_database(database_path)

    registered = manager.register_sqlite(database_path, "Customers")

    try:
        with (
            registered.engine.connect() as connection,
            pytest.raises(SQLAlchemyError),
        ):
            connection.exec_driver_sql(
                "INSERT INTO customers (id) VALUES (999)"
            )
    finally:
        registered.engine.dispose()


def test_reject_database_exceeding_maximum_upload_size(
    tmp_path: Path,
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    manager = DatabaseConnectionManager(
        upload_dir,
        max_upload_size_bytes=10,
    )

    database_path = upload_dir / "customers.db"
    create_sqlite_database(database_path)

    with pytest.raises(ValueError, match="maximum upload size"):
        manager.register_sqlite(database_path, "Customers")

    assert manager.list_connections() == []


@pytest.mark.parametrize("max_upload_size_bytes", [0, -1])
def test_reject_non_positive_maximum_upload_size(
    tmp_path: Path,
    max_upload_size_bytes: int,
) -> None:
    with pytest.raises(
        ValueError,
        match="Maximum upload size must be positive",
    ):
        DatabaseConnectionManager(
            tmp_path / "uploads",
            max_upload_size_bytes=max_upload_size_bytes,
        )


def test_reject_unsupported_file_extension(
    manager: DatabaseConnectionManager,
) -> None:
    database_path = manager.upload_dir / "customers.txt"
    create_sqlite_database(database_path)

    with pytest.raises(ValueError, match="Unsupported database file extension"):
        manager.register_sqlite(database_path, "Customers")


def test_failed_registration_does_not_add_connection(
    manager: DatabaseConnectionManager,
) -> None:
    invalid_path = manager.upload_dir / "invalid.db"
    invalid_path.write_text("not a database")

    with pytest.raises(ValueError):
        manager.register_sqlite(invalid_path, "Invalid")

    assert manager.list_connections() == []


def test_dispose_all_clears_connections_and_disposes_engines(
    manager: DatabaseConnectionManager,
) -> None:
    first_path = manager.upload_dir / "first.db"
    second_path = manager.upload_dir / "second.db"

    create_sqlite_database(first_path)
    create_sqlite_database(second_path, customer_id=2)

    first = manager.register_sqlite(first_path, "First")
    second = manager.register_sqlite(second_path, "Second")

    with (
        patch.object(first.engine, "dispose") as first_dispose,
        patch.object(second.engine, "dispose") as second_dispose,
    ):
        manager.dispose_all()

        first_dispose.assert_called_once_with()
        second_dispose.assert_called_once_with()

    assert manager.list_connections() == []

    with pytest.raises(KeyError):
        manager.get_connection(first.connection_id)

    with pytest.raises(KeyError):
        manager.get_connection(second.connection_id)


def test_failed_integrity_check_disposes_engine(
    manager: DatabaseConnectionManager,
) -> None:
    database_path = manager.upload_dir / "customers.db"
    create_sqlite_database(database_path)

    with (
        patch(
            "backend.database.connection_manager.create_read_only_engine"
        ) as create_engine_mock,
        patch(
            "backend.database.connection_manager.is_database_reachable",
            return_value=True,
        ),
      ):
        engine = create_engine_mock.return_value
        connection = engine.connect.return_value.__enter__.return_value

        connection.exec_driver_sql.return_value.scalar_one.return_value = (
            "database disk image is malformed"
        )

        with pytest.raises(
            ValueError,
            match="failed its integrity check",
        ):
            manager.register_sqlite(database_path, "Customers")

        engine.dispose.assert_called_once_with()

    assert manager.list_connections() == []
