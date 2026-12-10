
"""Deterministic analysis endpoint (Phase 9, Checkpoint 9D).

POST /api/v1/analysis/execute runs the SQL execution pipeline and then
the appropriate Phase 9 deterministic analyzer over the resulting rows.
An optional connection_id selects an uploaded database.
"""

from fastapi import APIRouter

from backend.agents import SqlExecutionPipeline
from backend.analysis import AnalysisService
from backend.api.dependencies import (
    AnalysisServiceDep,
    ConnectionManagerDep,
    LLMDep,
    SettingsDep,
)
from backend.core.exceptions import BadRequestError, NotFoundError
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.schemas.analysis_response import AnalysisResponse
from backend.schemas.text_to_sql import TextToSqlRequest
from backend.services.schema_service import SchemaService

router = APIRouter(prefix="/api/v1/analysis", tags=["analysis"])


@router.post(
    "/execute",
    response_model=AnalysisResponse,
    summary="Answer a question, then run the one deterministic analysis it implies",
)
async def execute_analysis(
    request: TextToSqlRequest,
    service: AnalysisServiceDep,
    manager: ConnectionManagerDep,
    llm: LLMDep,
    settings: SettingsDep,
) -> AnalysisResponse:
    """Run analysis using the default or selected database connection."""
    question = request.question.strip()
    if not question:
        raise BadRequestError("question must not be empty.")

    analysis_service = service

    if request.connection_id is not None:
        try:
            connection = manager.get_connection(request.connection_id)
        except KeyError as exc:
            raise NotFoundError(
                f"Database connection not found: {request.connection_id}"
            ) from exc

        schema_service = SchemaService(
            SchemaRepository(connection.engine),
            TableRepository(connection.engine),
        )

        selected_pipeline = SqlExecutionPipeline(
            llm,
            schema_service,
            engine=connection.engine,
            max_retries=settings.sql_max_retries,
            row_limit=settings.sql_row_limit,
            timeout_seconds=settings.sql_timeout_seconds,
        )

        analysis_service = AnalysisService(
            selected_pipeline,
            max_root_cause_queries=settings.analysis_max_queries,
        )

    return await analysis_service.run(question)
