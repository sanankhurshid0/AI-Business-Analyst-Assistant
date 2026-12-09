
"""Manage registered analytics database connections."""

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Engine
from sqlalchemy.engine import URL

from backend.database.engine import is_database_reachable
from backend.sql_safety.read_only_engine import create_read_only_engine


@dataclass
class DatabaseConnection:
    """Store metadata and the engine for a registered analytics database."""

    connection_id: str
    name: str
    database_path: Path
    engine: Engine


class DatabaseConnectionManager:
    """Manage the lifecycle of registered analytics databases."""

    def __init__(
        self,
        upload_dir: Path,
        max_upload_size_bytes: int = 50 * 1024 * 1024,
    ) -> None:
        """Initialize the manager with a dedicated upload directory."""
        if max_upload_size_bytes < 1:
            raise ValueError("Maximum upload size must be positive.")

        self.upload_dir = upload_dir.resolve()
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.max_upload_size_bytes = max_upload_size_bytes
        self._connections: dict[str, DatabaseConnection] = {}

    def register_sqlite(self, database_path: Path, name: str) -> DatabaseConnection:
        """Validate and register an uploaded SQLite database."""
        path = database_path.resolve(strict=True)

        if not path.is_relative_to(self.upload_dir):
            raise ValueError("Database file must be inside the upload directory.")

        if not path.is_file():
            raise ValueError("Database path must point to a file.")

        if path.suffix.lower() not in {".db", ".sqlite", ".sqlite3"}:
            raise ValueError("Unsupported database file extension.")

        if not name.strip():
            raise ValueError("Database name cannot be empty.")

        if path.stat().st_size > self.max_upload_size_bytes:
            raise ValueError("Database file exceeds the maximum upload size.")

        with path.open("rb") as file:
            if file.read(16) != b"SQLite format 3\x00":
                raise ValueError("File is not a valid SQLite database.")

        connection_id = str(uuid4())
        database_url = URL.create(
            "sqlite",
            database=str(path),
        )

        engine = create_read_only_engine(
            database_url.render_as_string(hide_password=False)
        )

        try:
            if not is_database_reachable(engine):
                raise ValueError("SQLite database is not reachable.")

            with engine.connect() as connection:
                integrity_result = connection.exec_driver_sql(
                    "PRAGMA quick_check"
                ).scalar_one()

            if integrity_result != "ok":
                raise ValueError("SQLite database failed its integrity check.")

            registered = DatabaseConnection(
                connection_id=connection_id,
                name=name.strip(),
                database_path=path,
                engine=engine,
            )
            self._connections[connection_id] = registered
            return registered

        except Exception:
            engine.dispose()
            raise

    def get_connection(self, connection_id: str) -> DatabaseConnection:
        """Return a registered database connection."""
        try:
            return self._connections[connection_id]
        except KeyError:
            raise KeyError(
                f"Database connection not found: {connection_id}"
            ) from None

    def list_connections(self) -> list[DatabaseConnection]:
        """Return all registered database connections."""
        return list(self._connections.values())

    def remove_connection(self, connection_id: str) -> None:
        """Remove a connection and dispose of its engine."""
        connection = self.get_connection(connection_id)
        connection.engine.dispose()
        del self._connections[connection_id]

    def dispose_all(self) -> None:
        """Dispose all registered database engines and clear the registry."""
        for connection in self._connections.values():
            connection.engine.dispose()

        self._connections.clear()
