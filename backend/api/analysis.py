"""Deterministic analysis endpoint (Phase 9, Checkpoint 9D).

``POST /api/v1/analysis/execute`` runs the same Checkpoint 8A-8F pipeline as
``POST /api/v1/sql/execute`` and then, depending on the question's inferred
type, one of the Phase 9A-9C deterministic analyzers over the resulting rows
(see ``backend.analysis.service.AnalysisService``). It never bypasses SQL
validation or safe execution, and never changes ``/api/v1/sql/*``'s own
behavior.
"""

from fastapi import APIRouter

from backend.api.dependencies import AnalysisServiceDep
from backend.core.exceptions import BadRequestError
from backend.schemas.analysis_response import AnalysisResponse
from backend.schemas.text_to_sql import TextToSqlRequest

router = APIRouter(prefix="/api/v1/analysis", tags=["analysis"])


@router.post(
    "/execute",
    response_model=AnalysisResponse,
    summary="Answer a question, then run the one deterministic analysis it implies",
)
async def execute_analysis(
    request: TextToSqlRequest, service: AnalysisServiceDep
) -> AnalysisResponse:
    """Run the primary query, then one of the Phase 9A-9C analyzers over its rows.

    Raises the standard error envelope for every failure already defined by
    the underlying pipeline (``sql_validation_exhausted``,
    ``sql_execution_error`` / ``sql_execution_timeout``) plus the Phase 9
    analysis errors (``analysis_truncated_result``, ``analysis_insufficient_data``,
    ``analysis_incompatible``) when the executed result cannot support the
    requested analysis.
    """
    question = request.question.strip()
    if not question:
        raise BadRequestError("question must not be empty.")
    return await service.run(question)
