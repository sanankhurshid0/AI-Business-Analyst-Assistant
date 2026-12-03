"""The structured business intent extracted from a natural-language question.

This is stage 1 of the pipeline. It is deliberately small and auditable: no
reasoning, just the interpretation the rest of the pipeline acts on. Phase 12
(conversation memory) stores a ``QuerySpec`` alongside the SQL it produced so a
follow-up question ("only Electronics") can patch it instead of starting over.
"""

from typing import Literal

from pydantic import BaseModel, Field

FilterOperator = Literal["=", "!=", ">", "<", ">=", "<=", "in", "between", "like"]

QuestionType = Literal["lookup", "comparison", "ranking", "trend", "root_cause", "other"]


class QueryFilter(BaseModel):
    """One condition the question implies, such as "category = Electronics"."""

    field: str = Field(description="A business field or column, e.g. 'category' or 'region'.")
    operator: FilterOperator = "="
    value: str = Field(description="The value as stated in the question, e.g. 'Electronics'.")


class QuerySpec(BaseModel):
    """A structured reading of one business question.

    Free-text fields (``metric``, ``time_range``) are used rather than closed
    enums because the database's business vocabulary can grow; the SQL generator,
    not this schema, is responsible for grounding them against the real schema.
    """

    metric: str = Field(description="The measure asked about, e.g. 'revenue', 'profit'.")
    metrics: list[str] = Field(
        default_factory=list,
        description="All measures requested, when multiple metrics are needed.",
    )
    dimensions: list[str] = Field(
        default_factory=list, description="Fields to break the metric down by, e.g. ['month']."
    )
    filters: list[QueryFilter] = Field(default_factory=list)
    time_range: str | None = Field(
        default=None, description="The period mentioned, in the question's own words."
    )
    question_type: QuestionType = "lookup"
    assumptions: list[str] = Field(
        default_factory=list, description="Interpretations made where the question was ambiguous."
    )
