"""Text-to-SQL generation and execution endpoints.

``/generate`` only proposes SQL for a question; it is never executed. ``/execute``
(Phase 8, Checkpoint 8F) runs the full pipeline — intent, validated SQL generation
with retry (Checkpoint 8D), and safe read-only execution (Checkpoint 8E) — and
returns the resulting rows alongside the SQL that produced them.
"""

from fastapi import APIRouter

from backend.api.dependencies import SqlExecutionPipelineDep, TextToSqlPipelineDep
from backend.core.exceptions import BadRequestError
from backend.schemas.text_to_sql import SqlExecuteResponse, TextToSqlRequest, TextToSqlResponse

router = APIRouter(prefix="/api/v1/sql", tags=["sql"])


@router.post("/generate", response_model=TextToSqlResponse, summary="Propose SQL for a question")
async def generate_sql(
    request: TextToSqlRequest, pipeline: TextToSqlPipelineDep
) -> TextToSqlResponse:
    """Extract intent, then propose one read-only SQL query. Makes two model calls."""
    question = request.question.strip()
    if not question:
        raise BadRequestError("question must not be empty.")
    return await pipeline.run(question)


@router.post(
    "/execute",
    response_model=SqlExecuteResponse,
    summary="Answer a question: validate the generated SQL, run it read-only, return the rows",
)
async def execute_sql(
    request: TextToSqlRequest, pipeline: SqlExecutionPipelineDep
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
    return await pipeline.run(question)
