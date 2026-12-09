
"""API endpoints for managing analytics database connections."""

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, UploadFile

from backend.api.dependencies import ConnectionManagerDep
from backend.core.exceptions import BadRequestError
from backend.schemas.schema_info import DatabaseConnectionInfo

router = APIRouter(prefix="/api/v1/databases", tags=["databases"])

ALLOWED_EXTENSIONS = {".db", ".sqlite", ".sqlite3"}
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MB


@router.get(
    "",
    response_model=list[DatabaseConnectionInfo],
    summary="List registered analytics databases",
)
def list_databases(
    manager: ConnectionManagerDep,
) -> list[DatabaseConnectionInfo]:
    """Return safe public information about registered databases."""
    return [
        DatabaseConnectionInfo(
            connection_id=connection.connection_id,
            name=connection.name,
            dialect=connection.engine.dialect.name,
        )
        for connection in manager.list_connections()
    ]


@router.post(
    "/upload",
    response_model=DatabaseConnectionInfo,
    status_code=201,
    summary="Upload a SQLite analytics database",
)
def upload_database(
    manager: ConnectionManagerDep,
    file: UploadFile = File(...),  # noqa: B008
    name: str = Form(...),
) -> DatabaseConnectionInfo:
    """Upload, validate, and register a SQLite database."""
    if not name.strip():
        raise BadRequestError("Database name cannot be empty.")

    extension = Path(file.filename or "").suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise BadRequestError(
            "Unsupported file type. Upload a .db, .sqlite, or .sqlite3 file."
        )

    upload_id = uuid4().hex
    temporary_path = manager.upload_dir / f".{upload_id}.part"
    database_path = manager.upload_dir / f"{upload_id}{extension}"

    total_bytes = 0
    registered = False

    try:
        with temporary_path.open("xb") as destination:
            while chunk := file.file.read(UPLOAD_CHUNK_SIZE):
                total_bytes += len(chunk)

                if total_bytes > manager.max_upload_size_bytes:
                    raise BadRequestError(
                        "Database file exceeds the maximum upload size."
                    )

                destination.write(chunk)

        if total_bytes == 0:
            raise BadRequestError("Uploaded database file is empty.")

        temporary_path.replace(database_path)

        connection = manager.register_sqlite(database_path, name)
        registered = True

        return DatabaseConnectionInfo(
            connection_id=connection.connection_id,
            name=connection.name,
            dialect=connection.engine.dialect.name,
        )

    except ValueError as exc:
        raise BadRequestError(str(exc)) from exc

    finally:
        temporary_path.unlink(missing_ok=True)

        if not registered:
            database_path.unlink(missing_ok=True)
