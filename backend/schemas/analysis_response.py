"""Composed analysis results for ``POST /api/v1/analysis/execute`` (Checkpoint 9D).

Kept separate from ``backend.schemas.analysis`` (which defines ``KpiResult``,
Checkpoint 9A) because these schemas import each analyzer's own result type
from ``backend.analysis``'s submodules (``TrendResult``, ``OutlierResult``,
``ComparisonResult``, ``RootCauseResult``) — and ``backend.analysis.kpi``, part
of that same package, imports ``KpiOperation``/``KpiResult`` from
``backend.schemas.analysis``. Importing the analyzer submodules from
``backend.schemas.analysis`` itself would be a circular import: loading
``backend.schemas.analysis`` would trigger ``backend.analysis.__init__``
(via the analyzer submodule import), which imports ``backend.analysis.kpi``,
which in turn imports names from ``backend.schemas.analysis`` before it has
finished defining them. Living in this separate module avoids that cycle.
"""

from typing import Literal

from pydantic import BaseModel, Field

from backend.analysis.comparison import ComparisonResult
from backend.analysis.outliers import OutlierResult
from backend.analysis.root_cause import RootCauseResult
from backend.analysis.trend import TrendResult
from backend.schemas.analysis import KpiResult
from backend.schemas.chart import ChartSpec
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_execution import ExecutionResult
from backend.schemas.sql_validation import RetryAttempt

AnalysisKind = Literal["kpi", "multi_kpi", "trend", "comparison", "root_cause", "unsupported"]


class AnalysisResult(BaseModel):
    """The one analysis actually performed for a question, tagged by ``kind``.

    Exactly the field(s) matching ``kind`` are populated; the rest are
    ``None``. ``kind="unsupported"`` means no deterministic analyzer is wired
    up yet for the question's ``question_type`` (see ``AnalysisService``) —
    the executed query's own result is still returned in the response's
    ``queries``, just without further computation on it.
    """

    kind: AnalysisKind
    kpi: KpiResult | None = None
    kpis: list[KpiResult] | None = None
    trend: TrendResult | None = None
    outliers: OutlierResult | None = None
    comparison: ComparisonResult | None = None
    root_cause: RootCauseResult | None = None


class AnalysisQueryRecord(BaseModel):
    """One SQL query actually run (via the Phase 8 pipeline) in support of an analysis."""

    purpose: str = Field(description='e.g. "primary", "category breakdown".')
    question: str = Field(description="The exact question sent through SqlExecutionPipeline.")
    sql: str
    result: ExecutionResult
    attempts: int
    retries: list[RetryAttempt] = Field(default_factory=list)


class AnalysisResponse(BaseModel):
    """The full ``POST /api/v1/analysis/execute`` result.

    Every number in ``analysis`` traces back to one of ``queries`` — each of
    which passed the complete Checkpoint 8A-8F validation and safe-execution
    chain before its rows reached any analyzer. ``limitations`` is non-empty
    whenever the analysis is partial or unavailable for a stated, concrete
    reason (never a fabricated finding standing in for one).
    """

    question: str
    query_spec: QuerySpec
    analysis: AnalysisResult
    queries: list[AnalysisQueryRecord]
    query_count: int = Field(ge=0)
    max_queries: int = Field(ge=1, description="The configured root-cause query budget.")
    chart: ChartSpec | None = Field(
        default=None,
        description=(
            "A deterministic chart built from `analysis` (Phase 10), or `None` when no "
            "chart could honestly be built — see `limitations` for why in that case. "
            "Never LLM-generated; every label and value traces back to `analysis`."
        ),
    )
    limitations: list[str] = Field(default_factory=list)
    provider: str
    model: str
    total_latency_ms: float = Field(ge=0)
