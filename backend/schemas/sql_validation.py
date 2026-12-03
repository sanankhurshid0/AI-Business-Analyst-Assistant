"""Structured records for SQL validation and retry (Phase 8, Checkpoint 8D).

Each retry carries only auditable facts: the SQL that was rejected and why. There
is no model reasoning here, by design — the LLM is never asked for, and nothing
here stores, its intermediate thinking.
"""

from pydantic import BaseModel, Field


class RetryAttempt(BaseModel):
    """One rejected SQL-generation attempt, kept for audit and to prime the next try."""

    attempt: int = Field(ge=1, description="1-indexed attempt number.")
    sql: str = Field(description="The SQL that was rejected.")
    error_code: str = Field(description="The AppError.code of the validation failure.")
    error_message: str = Field(description="A concise, user-safe description of the failure.")


class ValidatedSql(BaseModel):
    """A SQL proposal that has passed the full Checkpoint 8A-8C validation pipeline."""

    sql: str = Field(min_length=1, description="The validated, read-only SELECT statement.")
    assumptions: list[str] = Field(
        default_factory=list,
        description="Interpretations made where the question was ambiguous.",
    )
    explanation: str = Field(
        max_length=600,
        description="One or two sentences describing what the query returns.",
    )
    attempts: int = Field(ge=1, description="Total SQL-generation attempts, including retries.")
    retries: list[RetryAttempt] = Field(
        default_factory=list,
        description="Rejected attempts that preceded the validated SQL, oldest first.",
    )
