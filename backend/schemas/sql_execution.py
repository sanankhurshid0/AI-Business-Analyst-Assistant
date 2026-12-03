"""The structured result of actually running a validated SQL statement.

Phase 8, Checkpoint 8E. ``ExecutionResult`` carries exactly what the database
returned — rows, columns, and whether the result was capped by the row limit —
and nothing else. It never contains model-generated text.
"""

from typing import Any

from pydantic import BaseModel, Field


class ExecutionResult(BaseModel):
    """The rows a validated, read-only SQL statement actually produced."""

    columns: list[str] = Field(description="Column names, in result order.")
    rows: list[dict[str, Any]] = Field(description="Result rows, each keyed by column name.")
    row_count: int = Field(ge=0, description="Number of rows in ``rows`` (after any capping).")
    truncated: bool = Field(
        default=False,
        description="True when more rows were available than the configured row limit.",
    )
    elapsed_ms: float = Field(ge=0, description="Wall-clock time spent executing the query.")
