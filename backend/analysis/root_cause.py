"""Deterministic, multi-query root-cause decomposition.

Phase 9, Checkpoint 9C. ``RootCauseAnalyzer`` orchestrates the already-built
``TrendAnalyzer`` (9B) and ``ContributionAnalyzer`` (9C) across one or more
queries to answer a "why did this metric move" question, per Phase 9
Decision 1 (multi-query root cause):

- Every query goes through the caller-supplied ``query_runner`` — bound, in
  real use, to the existing, unmodified ``SqlExecutionPipeline.run`` (Phase
  8F) — so every query still passes the full Checkpoint 8A-8C validation
  chain and 8E's read-only execution. Nothing here bypasses or duplicates
  that safety. ``query_runner`` is injected specifically so unit tests can
  supply a cheap fake instead of a real pipeline.
- ``max_queries`` bounds the total number of queries (the primary trend query
  plus any per-dimension breakdowns) issued for one call. The default of 4
  (1 primary + up to 3 breakdowns) matches the Phase 9 plan; the actual
  ``Settings``-backed configuration of this value is wired up in Checkpoint
  9D, not here.
- Follow-up questions are deterministically templated (not free text), and
  skipped if an identical question was already asked, so the same breakdown
  is never issued twice.
- Every finding records the index of the ``SupportingQuery`` that produced
  it; nothing is reported without a cited, actually-executed query behind it.
- If no dimension explains enough of the change within the query budget, the
  result says so in ``limitations`` rather than naming an unsupported cause.

Each per-dimension follow-up query asks the LLM-backed SQL pipeline for both
the baseline and target periods broken down by one dimension in a single
query, then matches rows back to each period. **Post-9D correctness fix**:
that matching compares *parsed dates* (``backend.analysis.trend._parse_period``,
reused unmodified), not raw period-column text — so a breakdown query
formatting its period column differently from the primary trend (for example
``"2026-07-01"`` vs the primary's ``"2026-07"``) still matches correctly, as
long as both are machine-parseable (an ISO date or a ``YYYY-MM`` year-month).
**Known limitation**, stated plainly: this still cannot reconcile a format
``_parse_period`` doesn't recognize at all (for example ``"July 2026"``) — a
genuinely unparseable period value is excluded from both slices rather than
guessed into either one, which still yields an empty slice for that period.
``ContributionAnalyzer`` then rejects that as insufficient data, and the
dimension is skipped with no finding — it does not produce a wrong finding.
"""

from collections.abc import Awaitable, Callable
from datetime import date

from pydantic import BaseModel, Field

from backend.analysis.contribution import ContributionAnalyzer, ContributionResult
from backend.analysis.errors import AnalysisError
from backend.analysis.trend import TrendAnalyzer, _parse_period
from backend.schemas.sql_execution import ExecutionResult
from backend.schemas.text_to_sql import SqlExecuteResponse

QueryRunner = Callable[[str], Awaitable[SqlExecuteResponse]]

_DEFAULT_MAX_QUERIES = 4
_DEFAULT_CONTRIBUTION_THRESHOLD = 0.5


class SupportingQuery(BaseModel):
    """One query actually run in support of a root-cause finding."""

    purpose: str = Field(description='e.g. "primary trend", "category breakdown".')
    question: str = Field(description="The exact question sent to query_runner.")
    sql: str
    result: ExecutionResult
    attempts: int


class RootCauseFinding(BaseModel):
    """One dimension value identified as explaining part of the change."""

    dimension: str
    key: str = Field(
        description="The dimension's value, e.g. 'Electronics' for dimension='category'."
    )
    change_abs: float
    contribution_pct: float
    supporting_query_index: int = Field(description="Index into RootCauseResult.queries.")


class RootCauseResult(BaseModel):
    """The full root-cause decomposition of one metric's period-over-period change."""

    metric_column: str
    period_column: str
    baseline_period: str
    target_period: str
    overall_change_abs: float
    overall_change_pct: float | None
    findings: list[RootCauseFinding]
    queries: list[SupportingQuery]
    resolved: bool = Field(
        description="True when at least one finding explains a meaningful share of the change."
    )
    limitations: list[str] = Field(default_factory=list)


class RootCauseAnalyzer:
    """Explains a declining (or rising) period in a time series by dimension."""

    def __init__(
        self,
        trend_analyzer: TrendAnalyzer | None = None,
        contribution_analyzer: ContributionAnalyzer | None = None,
    ) -> None:
        self._trend = trend_analyzer or TrendAnalyzer()
        self._contribution = contribution_analyzer or ContributionAnalyzer()

    async def run(
        self,
        question: str,
        *,
        metric_column: str,
        period_column: str,
        candidate_dimensions: list[str],
        query_runner: QueryRunner,
        max_queries: int = _DEFAULT_MAX_QUERIES,
        contribution_threshold: float = _DEFAULT_CONTRIBUTION_THRESHOLD,
    ) -> RootCauseResult:
        """Find which, if any, of ``candidate_dimensions`` explains a decline.

        ``question`` must be a question whose answer is a time series over
        ``period_column`` and ``metric_column`` (for example "monthly revenue
        for Q2 and Q3 2026") — it is sent to ``query_runner`` unchanged as the
        primary query. ``candidate_dimensions`` are tried in order, cheapest
        (most likely to matter) first, until ``contribution_threshold`` of the
        change is explained or ``max_queries`` is reached.
        """
        queries: list[SupportingQuery] = []

        primary = await query_runner(question)
        queries.append(self._record("primary trend", question, primary))
        trend = self._trend.analyze(
            primary.result, period_column=period_column, value_column=metric_column
        )

        decline_points = [p for p in trend.points if p.direction == "down"]

        # Investigate the first-to-last movement for an overall increase.
        if trend.overall_change_abs is not None and trend.overall_change_abs > 0:
            baseline_period = trend.points[0].period
            target_period = trend.points[-1].period
            target = trend.points[-1]
        elif decline_points:
            target = min(
                decline_points,
                key=lambda p: p.change_pct if p.change_pct is not None else 0.0,
            )
            target_index = trend.points.index(target)
            baseline_period = trend.points[target_index - 1].period
            target_period = target.period
        else:
            return self._empty_result(
                metric_column,
                period_column,
                queries,
                limitations=[
                    "No declining period was found in the primary metric; there is "
                    "nothing to explain."
                ],
            )

        assert target.change_abs is not None
        findings: list[RootCauseFinding] = []
        explained = 0.0
        asked_questions = {q.question for q in queries}

        for dimension in candidate_dimensions:
            if len(queries) >= max_queries or explained >= contribution_threshold:
                break
            followup_question = (
                f"{metric_column} by {dimension} and {period_column} for "
                f"{baseline_period} and {target_period}"
            )
            if followup_question in asked_questions:
                continue
            asked_questions.add(followup_question)

            response = await query_runner(followup_question)
            queries.append(self._record(f"{dimension} breakdown", followup_question, response))
            query_index = len(queries) - 1

            contribution = self._try_contribution(
                response.result,
                dimension=dimension,
                metric_column=metric_column,
                period_column=period_column,
                baseline_period=baseline_period,
                target_period=target_period,
            )
            if contribution is None:
                continue

            for item in contribution.contributions:
                if not contribution.contributions_defined:
                    continue
                if abs(item.contribution_pct) < 0.05:  # below 5% is noise, not a finding
                    continue
                findings.append(
                    RootCauseFinding(
                        dimension=dimension,
                        key=item.key,
                        change_abs=item.change_abs,
                        contribution_pct=item.contribution_pct,
                        supporting_query_index=query_index,
                    )
                )
                explained = max(explained, abs(item.contribution_pct))

        findings.sort(key=lambda f: abs(f.contribution_pct), reverse=True)
        resolved = explained >= contribution_threshold
        limitations = []
        if not resolved:
            limitations.append(
                f"Insufficient evidence after {len(queries)} quer"
                f"{'y' if len(queries) == 1 else 'ies'}: no single dimension's breakdown "
                f"explained at least {contribution_threshold:.0%} of the change within the "
                "query budget."
            )

        return RootCauseResult(
            metric_column=metric_column,
            period_column=period_column,
            baseline_period=baseline_period,
            target_period=target_period,
            overall_change_abs=trend.overall_change_abs,
            overall_change_pct=trend.overall_change_pct,
            findings=findings,
            queries=queries,
            resolved=resolved,
            limitations=limitations,
        )

    def _try_contribution(
        self,
        result: ExecutionResult,
        *,
        dimension: str,
        metric_column: str,
        period_column: str,
        baseline_period: str,
        target_period: str,
    ) -> ContributionResult | None:
        """Split a (dimension, period, metric) result by period and decompose it.

        Returns ``None`` (rather than raising) when the split or the
        contribution analysis is not possible for this breakdown — an
        unusable follow-up query must not abort the whole root-cause run, only
        skip that one dimension. See the module docstring's stated limitation
        on period-label matching.

        ``baseline_period``/``target_period`` and each row's own
        ``period_column`` value are compared as *parsed dates*, not raw text
        (post-9D correctness fix): the breakdown query's SQL is independently
        LLM-generated, so its period column may use a different but
        equivalent format (``"2026-07-01"`` instead of the primary trend's
        ``"2026-07"``). A period value that cannot be parsed at all is
        excluded from both slices rather than guessed into either one.
        """
        try:
            baseline_date = _parse_period(baseline_period)
            target_date = _parse_period(target_period)
        except AnalysisError:
            # baseline_period/target_period are themselves labels
            # TrendAnalyzer already parsed successfully while building the
            # primary trend, so this should not happen in practice; handled
            # defensively rather than letting a parse failure here abort the
            # whole root-cause run.
            return None

        def _matches(row: dict[str, object], period: date) -> bool:
            try:
                return _parse_period(row.get(period_column)) == period
            except AnalysisError:
                return False

        baseline_rows = [
            {k: v for k, v in row.items() if k != period_column}
            for row in result.rows
            if _matches(row, baseline_date)
        ]
        target_rows = [
            {k: v for k, v in row.items() if k != period_column}
            for row in result.rows
            if _matches(row, target_date)
        ]
        baseline_slice = ExecutionResult(
            columns=[c for c in result.columns if c != period_column],
            rows=baseline_rows,
            row_count=len(baseline_rows),
            truncated=result.truncated,
            elapsed_ms=result.elapsed_ms,
        )
        target_slice = ExecutionResult(
            columns=[c for c in result.columns if c != period_column],
            rows=target_rows,
            row_count=len(target_rows),
            truncated=result.truncated,
            elapsed_ms=result.elapsed_ms,
        )
        try:
            return self._contribution.analyze(
                baseline_slice,
                target_slice,
                value_column=metric_column,
                group_column=dimension,
            )
        except AnalysisError:
            # A truncated, empty, or otherwise unusable breakdown for this one
            # dimension must not abort the whole root-cause run — it only
            # means this dimension contributes no finding, same as any other
            # dimension that turns out not to explain the change.
            return None

    @staticmethod
    def _record(purpose: str, question: str, response: SqlExecuteResponse) -> SupportingQuery:
        return SupportingQuery(
            purpose=purpose,
            question=question,
            sql=response.sql,
            result=response.result,
            attempts=response.attempts,
        )

    @staticmethod
    def _empty_result(
        metric_column: str,
        period_column: str,
        queries: list[SupportingQuery],
        *,
        limitations: list[str],
    ) -> RootCauseResult:
        return RootCauseResult(
            metric_column=metric_column,
            period_column=period_column,
            baseline_period="",
            target_period="",
            overall_change_abs=0.0,
            overall_change_pct=None,
            findings=[],
            queries=queries,
            resolved=False,
            limitations=limitations,
        )
