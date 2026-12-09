"""Request and response schemas for Text-to-SQL generation and execution."""

from pydantic import BaseModel

from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_execution import ExecutionResult
from backend.schemas.sql_validation import RetryAttempt


class TextToSqlRequest(BaseModel):
    """A natural-language business question and optional database selection."""

    question: str
    connection_id: str | None = None


class TextToSqlResponse(BaseModel):
    """The pipeline's proposal. The SQL is not executed here — see Phase 8."""

    question: str
    query_spec: QuerySpec
    sql: str
    assumptions: list[str]
    explanation: str
    dialect: str
    provider: str
    model: str
    intent_latency_ms: float
    sql_latency_ms: float
    total_latency_ms: float


class SqlExecuteResponse(BaseModel):
    """The full ``POST /api/v1/sql/execute`` result: validated SQL plus its rows.

    Unlike ``TextToSqlResponse``, ``sql`` here has passed the full Checkpoint
    8A-8C validation chain (and any retries) before being run read-only
    (Checkpoint 8E) to produce ``result``. ``retries`` lists any rejected
    attempts that preceded the one actually run — never model reasoning, only
    the rejected SQL and the concrete validation error for each.
    """

    question: str
    query_spec: QuerySpec
    sql: str
    assumptions: list[str]
    explanation: str
    attempts: int
    retries: list[RetryAttempt]
    dialect: str
    provider: str
    model: str
    result: ExecutionResult
    intent_latency_ms: float
    validation_latency_ms: float
    execution_latency_ms: float
    total_latency_ms: float
