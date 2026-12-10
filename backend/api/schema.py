
"""Schema discovery endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query

from backend.api.dependencies import ConnectionManagerDep, SchemaServiceDep
from backend.core.exceptions import NotFoundError
from backend.database.connection_manager import DatabaseConnectionManager
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.schemas.schema_info import DatabaseSchema, TableInfo, TablePreview
from backend.services.schema_service import SchemaService

router = APIRouter(prefix="/api/v1/schema", tags=["schema"])


def get_selected_schema_service(
    connection_id: str,
    manager: DatabaseConnectionManager,
) -> SchemaService:
    """Build a schema service for a registered database connection."""
    try:
        connection = manager.get_connection(connection_id)
    except KeyError as exc:
        raise NotFoundError(
            f"Database connection not found: {connection_id}"
        ) from exc

    return SchemaService(
        SchemaRepository(connection.engine),
        TableRepository(connection.engine),
    )


@router.get("", response_model=DatabaseSchema, summary="Discover the database schema")
def get_schema(
    service: SchemaServiceDep,
    manager: ConnectionManagerDep,
    connection_id: Annotated[str | None, Query()] = None,
    refresh: Annotated[
        bool, Query(description="Re-inspect the database instead of using the cache.")
    ] = False,
) -> DatabaseSchema:
    """Discover the default or selected database schema."""
    if connection_id is not None:
        service = get_selected_schema_service(connection_id, manager)

    return service.get_schema(refresh=refresh)


@router.get("/tables/{table_name}", response_model=TableInfo, summary="Describe one table")
def get_table(
    table_name: str,
    service: SchemaServiceDep,
    manager: ConnectionManagerDep,
    connection_id: Annotated[str | None, Query()] = None,
) -> TableInfo:
    """Describe a table in the default or selected database."""
    if connection_id is not None:
        service = get_selected_schema_service(connection_id, manager)

    return service.get_table(table_name)


@router.get(
    "/tables/{table_name}/sample",
    response_model=TablePreview,
    summary="Preview the first rows of a table",
)
def get_table_sample(
    table_name: str,
    service: SchemaServiceDep,
    manager: ConnectionManagerDep,
    connection_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> TablePreview:
    """Preview rows from the default or selected database."""
    if connection_id is not None:
        service = get_selected_schema_service(connection_id, manager)

    return service.get_sample(table_name, limit)
