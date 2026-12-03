"""The structured answer requested from the model when it writes SQL.

Only auditable fields: the query, the interpretations it made, and a short
explanation. The model is never asked for, and nothing here stores, its reasoning.
"""

from pydantic import BaseModel, Field


class SqlGeneration(BaseModel):
    """A proposed query. It is only a proposal until it passes validation (Phase 8)."""

    sql: str = Field(min_length=1, description="One read-only SELECT statement.")
    assumptions: list[str] = Field(
        default_factory=list,
        description="Interpretations made where the question was ambiguous.",
    )
    explanation: str = Field(
        max_length=600,
        description="One or two sentences describing what the query returns.",
    )
