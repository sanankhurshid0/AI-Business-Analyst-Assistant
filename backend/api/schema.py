"""Schema discovery endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query

from backend.api.dependencies import SchemaServiceDep
from backend.schemas.schema_info import DatabaseSchema, TableInfo, TablePreview

router = APIRouter(prefix="/api/v1/schema", tags=["schema"])


@router.get("", response_model=DatabaseSchema, summary="Discover the database schema")
def get_schema(
    service: SchemaServiceDep,
    refresh: Annotated[
        bool, Query(description="Re-inspect the database instead of using the cache.")
    ] = False,
) -> DatabaseSchema:
    """Tables, columns, primary and foreign keys, constraints, indexes and relationships."""
    return service.get_schema(refresh=refresh)


@router.get("/tables/{table_name}", response_model=TableInfo, summary="Describe one table")
def get_table(table_name: str, service: SchemaServiceDep) -> TableInfo:
    return service.get_table(table_name)


@router.get(
    "/tables/{table_name}/sample",
    response_model=TablePreview,
    summary="Preview the first rows of a table",
)
def get_table_sample(
    table_name: str,
    service: SchemaServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> TablePreview:
    return service.get_sample(table_name, limit)
