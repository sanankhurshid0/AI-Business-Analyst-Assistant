"""Structured, deterministic KPI results (Phase 9, Checkpoint 9A).

These schemas carry only numbers computed in Python from an
``ExecutionResult`` (``backend.schemas.sql_execution``) — never LLM-generated
text. ``TrendResult``/``OutlierResult`` (9B) and ``ComparisonResult``/
``ContributionResult``/``RootCauseResult`` (9C) are defined next to the
analyzer that produces each. The Checkpoint 9D composition schemas
(``AnalysisResult``, ``AnalysisQueryRecord``, ``AnalysisResponse`` for
``POST /api/v1/analysis/execute``) live in ``backend.schemas.analysis_response``
instead of here, because they need to import from ``backend.analysis``'s
submodules (for the per-analyzer result types) — importing those here, where
``backend.analysis.kpi`` in turn imports ``KpiOperation``/``KpiResult`` from
this module, would be a circular import. See ``backend/analysis/README.md``.
"""

from typing import Literal

from pydantic import BaseModel, Field

KpiOperation = Literal["sum", "avg", "count", "min", "max", "ratio"]


class KpiResult(BaseModel):
    """One deterministic KPI value computed over an ``ExecutionResult``.

    For ``sum``/``avg``/``count``/``min``/``max``, ``column`` names the single
    column the value was computed from. For ``ratio``, ``column`` is
    ``"<numerator>/<denominator>"`` (for example ``"profit/revenue"`` for
    profit margin, or ``"returns/sales"`` for return rate), matching the
    business definitions in ``datasets/DATA_DICTIONARY.md``.

    Rows whose value for the relevant column is ``NULL`` are excluded from the
    computation (consistent with SQL aggregate semantics) and counted in
    ``excluded_row_count``, never silently treated as zero.
    """

    operation: KpiOperation
    column: str
    value: float = Field(description="The computed value. Currency values are US dollars.")
    row_count: int = Field(ge=0, description="Rows actually used in the computation.")
    excluded_row_count: int = Field(
        default=0, ge=0, description="Rows skipped because the relevant value was NULL."
    )
