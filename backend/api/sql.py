
"""Text-to-SQL generation and execution endpoints.

``/generate`` only proposes SQL for a question; it is never executed. ``/execute``
(Phase 8, Checkpoint 8F) runs the full pipeline — intent, validated SQL generation
with retry (Checkpoint 8D), and safe read-only execution (Checkpoint 8E) — and
returns the resulting rows alongside the SQL that produced them.
"""

from fastapi import APIRouter

from backend.agents import TextToSqlPipeline
from backend.agents.sql_execution_pipeline import SqlExecutionPipeline
from backend.api.dependencies import (
    ConnectionManagerDep,
    LLMDep,
    SettingsDep,
    SqlExecutionPipelineDep,
    TextToSqlPipelineDep,
)
from backend.core.exceptions import BadRequestError, NotFoundError
from backend.database.connection_manager import DatabaseConnection
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.schemas.text_to_sql import (
    SqlExecuteResponse,
    TextToSqlRequest,
    TextToSqlResponse,
)
from backend.services.schema_service import SchemaService

router = APIRouter(prefix="/api/v1/sql", tags=["sql"])


def get_selected_connection(
    connection_id: str,
    manager: ConnectionManagerDep,
) -> DatabaseConnection:
    """Return a registered database connection or raise a standard 404."""
    try:
        return manager.get_connection(connection_id)
    except KeyError as exc:
        raise NotFoundError(
            f"Database connection not found: {connection_id}"
        ) from exc


def get_selected_schema_service(
    connection_id: str,
    manager: ConnectionManagerDep,
) -> SchemaService:
    """Build a schema service for a registered database connection."""
    connection = get_selected_connection(connection_id, manager)

    return SchemaService(
        SchemaRepository(connection.engine),
        TableRepository(connection.engine),
    )


@router.post(
    "/generate",
    response_model=TextToSqlResponse,
    summary="Propose SQL for a question",
)
async def generate_sql(
    request: TextToSqlRequest,
    pipeline: TextToSqlPipelineDep,
    manager: ConnectionManagerDep,
    llm: LLMDep,
) -> TextToSqlResponse:
    """Extract intent, then propose one read-only SQL query. Makes two model calls."""
    question = request.question.strip()

    if not question:
        raise BadRequestError("question must not be empty.")

    if request.connection_id is not None:
        schema_service = get_selected_schema_service(
            request.connection_id,
            manager,
        )
        pipeline = TextToSqlPipeline(llm, schema_service)

    return await pipeline.run(question)


@router.post(
    "/execute",
    response_model=SqlExecuteResponse,
    summary="Answer a question: validate the generated SQL, run it read-only, return the rows",
)
async def execute_sql(
    request: TextToSqlRequest,
    pipeline: SqlExecutionPipelineDep,
    manager: ConnectionManagerDep,
    llm: LLMDep,
    settings: SettingsDep,
) -> SqlExecuteResponse:
    """Extract intent, generate and validate SQL (retrying on failure), then run it.

    Raises the standard error envelope if validation is exhausted
    (``sql_validation_exhausted``) or execution fails (``sql_execution_error`` /
    ``sql_execution_timeout``); nothing is ever executed that did not first pass
    the full Checkpoint 8A-8C validation chain.
    """
    question = request.question.strip()

    if not question:
        raise BadRequestError("question must not be empty.")

    if request.connection_id is not None:
        connection = get_selected_connection(
            request.connection_id,
            manager,
        )

        schema_service = SchemaService(
            SchemaRepository(connection.engine),
            TableRepository(connection.engine),
        )

        pipeline = SqlExecutionPipeline(
            llm,
            schema_service,
            engine=connection.engine,
            max_retries=settings.sql_max_retries,
            row_limit=settings.sql_row_limit,
            timeout_seconds=settings.sql_timeout_seconds,
        )

    return await pipeline.run(question)


