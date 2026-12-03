"""Orchestrates the Phase 9A-9C analyzers against one natural-language question.

Phase 9, Checkpoint 9D. ``AnalysisService.run()`` is the only new orchestration
logic this checkpoint adds — every number it returns still comes from the
existing, unmodified 9A (``KpiCalculator``), 9B (``TrendAnalyzer``,
``OutlierDetector``) and 9C (``ComparisonAnalyzer``, ``ContributionAnalyzer``,
``RootCauseAnalyzer``) analyzers.

No SQL is ever executed directly here: the primary question, and every
``RootCauseAnalyzer`` follow-up, is issued through the injected
``SqlExecutionPipeline.run`` — the same Checkpoint 8A-8F pipeline backing
``POST /api/v1/sql/execute`` — so every row reaching an analyzer has already
passed the full validation, retry, and read-only execution chain.

``QuerySpec.question_type`` (set by the Phase 7 intent stage, inside the one
pipeline call this service makes) is treated as a hint, not ground truth
(Phase 9 Decision 6): each branch below re-checks the actual
``ExecutionResult`` shape before computing anything, and a mismatch raises
one of ``backend.analysis.errors``'s typed errors (handled by the existing
``AppError`` envelope — see ``backend/middleware/error_handlers.py``) rather
than being silently reinterpreted. No branch here makes a second LLM call to
double-check the classification.
"""

import time
from collections.abc import Awaitable, Callable

from sqlglot import exp

from backend.agents.sql_execution_pipeline import SqlExecutionPipeline
from backend.analysis.comparison import ComparisonAnalyzer
from backend.analysis.contribution import ContributionAnalyzer
from backend.analysis.errors import AnalysisError, AnalysisIncompatibleError
from backend.analysis.kpi import KpiCalculator
from backend.analysis.outliers import OutlierDetector
from backend.analysis.root_cause import RootCauseAnalyzer

# Post-9D correctness fix (Priority 1): reused, not reimplemented, for
# ordering comparison rows chronologically instead of trusting row position.
# `_parse_period` is private to trend.py but is a pure, already-tested
# function with no side effects; importing it here avoids duplicating date
# parsing logic rather than writing a second, possibly-inconsistent copy.
from backend.analysis.trend import TrendAnalyzer, _parse_period
from backend.analysis.validation import require_min_rows, require_not_truncated
from backend.schemas.analysis import KpiOperation, KpiResult
from backend.schemas.analysis_response import AnalysisQueryRecord, AnalysisResponse, AnalysisResult
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_execution import ExecutionResult
from backend.schemas.text_to_sql import SqlExecuteResponse

# Post-9D correctness fix (Priority 2 & 3): the validated SQL's own AST
# (Checkpoint 8A's parser, reused unmodified) is a reliable source for which
# column holds a metric and which aggregate function produced it - a strictly
# better signal than guessing from column names or position.
from backend.sql_safety.ast_validator import parse_single_select
from backend.visualization import build_chart

# Used for a root-cause question whose QuerySpec did not itself name
# dimensions to break down by. Generic, schema-level column names, not a
# planted dataset pattern: RootCauseAnalyzer validates each one against the
# actual follow-up query result and simply skips a dimension that does not
# apply (see backend/analysis/root_cause.py), so a wrong guess here costs a
# query, not a wrong finding.
_DEFAULT_CANDIDATE_DIMENSIONS = ["category", "region"]

# Tried, in order, when more than one non-metric column remains and none of
# them is the metric column itself. A documented heuristic, not schema
# introspection: the first of these present wins, and if none match, the
# first remaining column is used instead (see _infer_period_column).
_COMMON_PERIOD_COLUMN_NAMES = ("period", "month", "order_month", "date", "order_date", "year")

# Maps a SQL AST's top-level aggregate expression class to the KpiOperation
# it corresponds to, for reading the real aggregate function straight out of
# the validated SQL (Priority 3) rather than guessing or hard-coding "sum".
_AGGREGATE_OPERATIONS: dict[type[exp.Expression], KpiOperation] = {
    exp.Sum: "sum",
    exp.Avg: "avg",
    exp.Count: "count",
    exp.Min: "min",
    exp.Max: "max",
}


def _record(purpose: str, question: str, response: SqlExecuteResponse) -> AnalysisQueryRecord:
    return AnalysisQueryRecord(
        purpose=purpose,
        question=question,
        sql=response.sql,
        result=response.result,
        attempts=response.attempts,
        retries=response.retries,
    )


def _match_metric_projection(primary: SqlExecuteResponse, metric: str) -> exp.Expression | None:
    """Find the single top-level SELECT projection that computes ``metric``.

    Parses ``primary.sql`` — already validated by Checkpoint 8A-8C, reusing
    that same parser — and looks for the one top-level ``SELECT`` expression
    whose tree references a source column named like ``metric`` (for example
    ``SUM(revenue) AS total_sales_amount`` matches ``metric="revenue"``
    through the ``SUM(...)`` argument, regardless of its own output alias).
    Returns ``None`` — never a guess — when the SQL can't be (re-)parsed, or
    when zero or more than one projection reference the metric, since either
    case makes the match unreliable.
    """
    try:
        select = parse_single_select(primary.sql, dialect=primary.dialect)
    except Exception:
        # primary.sql already passed Checkpoint 8A-8C validation once, so
        # this should not happen in practice; handled defensively so a
        # metadata-extraction failure here falls through to the other,
        # name-based signals in _infer_metric_column instead of crashing the
        # whole analysis.
        return None
    normalized = metric.strip().lower()
    matches = [
        projection
        for projection in select.expressions
        if any(column.name.lower() == normalized for column in projection.find_all(exp.Column))
    ]
    return matches[0] if len(matches) == 1 else None


def _infer_kpi_operation(primary: SqlExecuteResponse, metric_column: str) -> KpiOperation | None:
    """Identify which aggregate function the validated SQL used for ``metric_column``.

    Reads this from the SQL's own AST — never a keyword guess over the
    question text — by finding the top-level ``SELECT`` projection whose
    output name is ``metric_column`` and checking whether its expression is
    one top-level ``SUM``/``AVG``/``COUNT``/``MIN``/``MAX`` call. Returns
    ``None`` (not a default) when it isn't — for example a more complex
    expression such as a ratio — so the caller can report that honestly
    instead of mislabeling the result.
    """
    try:
        select = parse_single_select(primary.sql, dialect=primary.dialect)
    except Exception:
        return None
    for projection in select.expressions:
        if projection.alias_or_name != metric_column:
            continue
        inner = projection.this if isinstance(projection, exp.Alias) else projection
        return _AGGREGATE_OPERATIONS.get(type(inner))
    return None


def _infer_metric_column(query_spec: QuerySpec, primary: SqlExecuteResponse) -> str:
    """Pick which column of the executed result is the metric ``query_spec`` asked about.

    Tries three reliable signals, in order, and never guesses positionally
    (no "pick the last column" fallback, which could silently analyze an
    unrelated column such as a row count):

    1. The SQL's own validated AST (``_match_metric_projection``) — handles
       ``SUM(revenue) AS total_sales_amount``-style aliasing that a bare
       name match would miss.
    2. A result column whose name matches the metric exactly, case-insensitively.
    3. Elimination: columns ``query_spec.dimensions`` itself names are
       excluded as known non-metric columns; if exactly one column remains,
       it must be the metric.

    If none of these identifies exactly one column, raises
    ``AnalysisIncompatibleError`` — a wrong guess here would silently
    compute a KPI or trend over the wrong data with nothing to indicate it.
    """
    result = primary.result
    if not result.columns:
        raise AnalysisIncompatibleError("The query result has no columns to analyze.")

    projection = _match_metric_projection(primary, query_spec.metric)
    if projection is not None:
        output_name = projection.alias_or_name
        if output_name in result.columns:
            return output_name

    normalized_metric = query_spec.metric.strip().lower()
    exact_matches = [column for column in result.columns if column.lower() == normalized_metric]
    if len(exact_matches) == 1:
        return exact_matches[0]

    named_dimensions = {dimension.strip().lower() for dimension in query_spec.dimensions}
    remaining = [column for column in result.columns if column.lower() not in named_dimensions]
    if len(remaining) == 1:
        return remaining[0]

    raise AnalysisIncompatibleError(
        f"Could not unambiguously identify which column holds the metric "
        f"'{query_spec.metric}'. Columns: {result.columns}; "
        f"declared dimensions: {sorted(named_dimensions) or '(none)'}."
    )


def _infer_metric_columns(query_spec: QuerySpec, primary: SqlExecuteResponse) -> list[str]:
    """Resolve requested metrics to verified result columns without guessing."""
    metrics = query_spec.metrics or [query_spec.metric]
    resolved: list[str] = []

    try:
        select = parse_single_select(primary.sql, dialect=primary.dialect)
    except Exception as exc:
        raise AnalysisIncompatibleError(
            "Could not safely inspect the validated SQL projections for multiple metrics."
        ) from exc

    for metric in metrics:
        normalized = metric.strip().lower()

        # Match a direct projection of the requested metric's source column.
        direct_matches = []
        for projection in select.expressions:
            expression = projection.this if isinstance(projection, exp.Alias) else projection

            if isinstance(expression, (exp.Sum, exp.Avg, exp.Count, exp.Min, exp.Max)):
                columns = list(expression.find_all(exp.Column))
                if (
                    len(columns) == 1
                    and columns[0].name.lower() == normalized
                    and projection.alias_or_name in primary.result.columns
                ):
                    direct_matches.append(projection.alias_or_name)

        if len(direct_matches) == 1:
            resolved.append(direct_matches[0])
            continue

        # Exact output-column match is a safe fallback.
        exact_matches = [
            column for column in primary.result.columns if column.lower() == normalized
        ]
        if len(exact_matches) == 1:
            resolved.append(exact_matches[0])
            continue

        raise AnalysisIncompatibleError(
            f"Could not unambiguously identify the result column for "
            f"requested metric '{metric}'. Available columns: "
            f"{primary.result.columns}."
        )

    return resolved


def _infer_ratio_label(
    primary: SqlExecuteResponse, column: str
) -> tuple[str, bool] | None:
    """Return numerator/denominator and whether SQL scales the ratio by 100."""
    try:
        select = parse_single_select(primary.sql, dialect=primary.dialect)
    except Exception:
        return None

    for projection in select.expressions:
        if projection.alias_or_name != column:
            continue

        inner = projection.this if isinstance(projection, exp.Alias) else projection
        percentage_scaled = False

        while isinstance(inner, exp.Paren):
            inner = inner.this

        # Accept (SUM(a) / SUM(b)) * 100.
        if isinstance(inner, exp.Mul):
            left, right = inner.this, inner.expression

            while isinstance(left, exp.Paren):
                left = left.this

            while isinstance(right, exp.Paren):
                right = right.this

            if isinstance(left, exp.Literal) and isinstance(right, exp.Div):
                left, right = right, left

            if isinstance(left, exp.Div) and isinstance(right, exp.Literal):
                if not right.is_number or float(right.this) != 100.0:
                    return None
                inner = left
                percentage_scaled = True
            else:
                return None

        while isinstance(inner, exp.Paren):
            inner = inner.this

        if not isinstance(inner, exp.Div):
            return None

        numerator, denominator = inner.this, inner.expression

        while isinstance(numerator, exp.Paren):
            numerator = numerator.this

        while isinstance(denominator, exp.Paren):
            denominator = denominator.this

        # Allow SUM(a) * 1.0 / SUM(b).
        if isinstance(numerator, exp.Mul):
            left, right = numerator.this, numerator.expression

            while isinstance(left, exp.Paren):
                left = left.this

            while isinstance(right, exp.Paren):
                right = right.this

            if isinstance(left, exp.Sum) and isinstance(right, exp.Literal):
                if right.is_number and float(right.this) == 1.0:
                    numerator = left
                else:
                    return None
            elif isinstance(right, exp.Sum) and isinstance(left, exp.Literal):
                if left.is_number and float(left.this) == 1.0:
                    numerator = right
                else:
                    return None
            else:
                return None

        if not (
            isinstance(numerator, exp.Sum)
            and isinstance(denominator, exp.Sum)
        ):
            return None

        numerator_column = numerator.this
        denominator_column = denominator.this

        if (
            isinstance(numerator_column, exp.Column)
            and isinstance(denominator_column, exp.Column)
        ):
            label = f"{numerator_column.name}/{denominator_column.name}"
            return label, percentage_scaled

        return None

    return None

def _infer_period_column(result: ExecutionResult, metric_column: str) -> str:
    """Pick which remaining column of ``result`` is the time period, for trend analysis."""
    remaining = [column for column in result.columns if column != metric_column]
    if len(remaining) == 1:
        return remaining[0]
    for candidate in _COMMON_PERIOD_COLUMN_NAMES:
        for column in remaining:
            if column.lower() == candidate:
                return column
    if remaining:
        return remaining[0]
    raise AnalysisIncompatibleError(
        f"Could not identify a period column distinct from the metric column "
        f"'{metric_column}' among {result.columns}."
    )


def _order_comparison_rows(
    result: ExecutionResult, *, metric_column: str
) -> tuple[ExecutionResult, ExecutionResult]:
    """Split a validated, non-truncated 2-row comparison result into (baseline, comparison).

    Post-9D correctness fix (Priority 1): this never infers which row is the
    "baseline" from row position or however the executed SQL happened to
    order its rows. A period/date column is required — the same heuristic
    ``_infer_period_column`` uses for trend analysis — and each row's value
    in it is parsed with the same date parser ``TrendAnalyzer`` uses
    (``_parse_period``), so the two rows are ordered chronologically
    regardless of SQL row order. Truncation must be checked by the caller
    first: the synthetic single-row results returned here are never
    truncated by construction, so this must not be the first place
    truncation is checked.

    Raises ``AnalysisIncompatibleError`` — never a guess — if no period
    column can be identified, if either row's period value can't be parsed,
    or if both rows parse to the same period.
    """
    period_column = _infer_period_column(result, metric_column)
    first_period = _parse_period(result.rows[0].get(period_column))
    second_period = _parse_period(result.rows[1].get(period_column))
    if first_period == second_period:
        raise AnalysisIncompatibleError(
            "Comparison analysis requires two distinct periods; both rows parsed to "
            f"the same period ('{first_period.isoformat()}') in column '{period_column}'."
        )
    baseline_row, comparison_row = (
        (result.rows[0], result.rows[1])
        if first_period < second_period
        else (result.rows[1], result.rows[0])
    )
    return (
        ExecutionResult(
            columns=result.columns,
            rows=[baseline_row],
            row_count=1,
            truncated=False,
            elapsed_ms=0.0,
        ),
        ExecutionResult(
            columns=result.columns,
            rows=[comparison_row],
            row_count=1,
            truncated=False,
            elapsed_ms=0.0,
        ),
    )


class AnalysisService:
    """Runs one deterministic analysis for a natural-language business question."""

    def __init__(
        self, sql_execution_pipeline: SqlExecutionPipeline, *, max_root_cause_queries: int
    ) -> None:
        self._pipeline = sql_execution_pipeline
        self._max_root_cause_queries = max_root_cause_queries
        self._kpi = KpiCalculator()
        self._trend = TrendAnalyzer()
        self._outliers = OutlierDetector()
        self._comparison = ComparisonAnalyzer()
        self._contribution = ContributionAnalyzer()
        self._root_cause = RootCauseAnalyzer(self._trend, self._contribution)

    async def run(self, question: str) -> AnalysisResponse:
        """Run the primary query once, then the one analyzer its question_type implies.

        Every typed analysis error (truncated, incompatible, insufficient
        data) raised by an analyzer propagates unchanged — it is never caught
        and downgraded into a 200 response with a fabricated or empty
        result. The one case that returns normally without a confirmed
        answer is ``RootCauseAnalyzer`` finding no explanation within its
        query budget: that is itself a specific, typed outcome
        (``RootCauseResult.resolved=False`` with its own ``limitations``),
        not a caught exception.
        """
        started = time.perf_counter()
        primary = await self._pipeline.run(question)
        queries = [_record("primary", question, primary)]
        limitations: list[str] = []

        query_spec = primary.query_spec
        if query_spec.question_type == "lookup" and len(query_spec.metrics) > 1:
            # Several metrics requested in one lookup: resolved and verified one
            # by one (see _run_multi_kpi). Deliberately before the strict
            # single-metric resolver, which only knows `query_spec.metric`.
            analysis = AnalysisResult(kind="multi_kpi", kpis=self._run_multi_kpi(primary))
        else:
            metric_column = _infer_metric_column(query_spec, primary)

            if query_spec.question_type == "root_cause":
                analysis, followups, root_cause_limitations = await self._run_root_cause(
                    question, primary, metric_column
                )
                queries.extend(followups)
                limitations.extend(root_cause_limitations)
            elif query_spec.question_type == "lookup":
                # KpiCalculator.aggregate() is always called with operation="sum":
                # for the single, already-aggregated row this branch expects,
                # summing one value always returns that value, whatever aggregate
                # function (sum, avg, count, min, max) actually produced it - so
                # the computed *value* is always correct here. Only the reported
                # `operation` label needs to say which aggregate the SQL itself
                # really used, which _infer_kpi_operation reads from the
                # validated SQL's own AST (Priority 3 fix) instead of guessing.
                kpi_result = self._kpi.aggregate(
                    primary.result, column=metric_column, operation="sum"
                )
                detected_operation = _infer_kpi_operation(primary, metric_column)
                if detected_operation is not None and detected_operation != kpi_result.operation:
                    kpi_result = kpi_result.model_copy(update={"operation": detected_operation})
                elif detected_operation is None:
                    limitations.append(
                        f"Could not reliably confirm which aggregate operation produced "
                        f"'{metric_column}' from the executed SQL; reporting it as "
                        "'sum', which is numerically correct for a single pre-aggregated row."
                    )
                analysis = AnalysisResult(kind="kpi", kpi=kpi_result)
            elif query_spec.question_type == "trend":
                period_column = _infer_period_column(primary.result, metric_column)
                trend_result = self._trend.analyze(
                    primary.result, period_column=period_column, value_column=metric_column
                )
                outlier_result = None
                try:
                    outlier_result = self._outliers.detect(primary.result, column=metric_column)
                except AnalysisError as exc:
                    # Outlier detection is best-effort alongside a trend: too few
                    # points or a constant series does not make the trend itself
                    # invalid, so this is reported as a limitation, not raised.
                    limitations.append(f"Outlier detection was skipped: {exc.message}")
                analysis = AnalysisResult(kind="trend", trend=trend_result, outliers=outlier_result)
            elif query_spec.question_type == "comparison":
                # Truncation is checked here, before splitting, because the
                # synthetic 1-row halves built by _split_two_rows are never
                # truncated by construction and so cannot catch it themselves.
                require_not_truncated(primary.result)
                require_min_rows(primary.result, 2, purpose="Comparison analysis")
                if primary.result.row_count != 2:
                    raise AnalysisIncompatibleError(
                        "Comparison analysis needs exactly 2 rows (one baseline period, one "
                        f"comparison period); the query returned {primary.result.row_count}."
                    )
                baseline, comparison = _order_comparison_rows(
                    primary.result, metric_column=metric_column
                )
                comparison_result = self._comparison.compare(
                    baseline, comparison, value_column=metric_column
                )
                analysis = AnalysisResult(kind="comparison", comparison=comparison_result)
            else:
                # question_type is "ranking" or "other": no deterministic analyzer
                # is planned for these in Phase 9. The primary query's own rows
                # are still returned in `queries`, just without further
                # computation — never a fabricated finding standing in for one.
                analysis = AnalysisResult(kind="unsupported")
                limitations.append(
                    f"No deterministic analyzer is available yet for question_type="
                    f"{query_spec.question_type!r}; returning the executed query's rows only."
                )

        # Phase 10: chart building is purely reshaping `analysis`'s own already
        # -computed numbers (backend.visualization.builder) - it runs no SQL,
        # calls no LLM, and cannot change `analysis` or `limitations` above;
        # when it declines to produce a chart, the reason is appended here as
        # one more limitation, same as every other partial-result case.
        chart, chart_unavailable_reason = build_chart(analysis)
        if chart_unavailable_reason is not None and analysis.kind != "unsupported":
            # For "unsupported" kinds, the "no deterministic analyzer" limitation
            # above already explains the absence of a chart; repeating it here
            # would be redundant, not additionally informative.
            limitations.append(chart_unavailable_reason)

        finished = time.perf_counter()
        return AnalysisResponse(
            question=question,
            query_spec=query_spec,
            analysis=analysis,
            queries=queries,
            query_count=len(queries),
            max_queries=self._max_root_cause_queries,
            chart=chart,
            limitations=limitations,
            provider=primary.provider,
            model=primary.model,
            total_latency_ms=round((finished - started) * 1000, 1),
        )

    def _run_multi_kpi(self, primary: SqlExecuteResponse) -> list[KpiResult]:
        """Compute one verified ``KpiResult`` per requested metric from one result row.

        Every KPI's operation is read from the validated SQL's AST: a top-level
        ``SUM``/``AVG``/``COUNT``/``MIN``/``MAX`` of one column, or exactly
        ``SUM(a) / SUM(b)`` (reported as a ``"ratio"`` over ``"a/b"``). The value
        is always the one the database returned for that column, computed once
        through ``KpiCalculator``. Anything that cannot be verified this way
        raises ``AnalysisIncompatibleError``; nothing is reported under a
        guessed operation label.
        """
        result = primary.result
        require_not_truncated(result)
        if result.row_count != 1:
            raise AnalysisIncompatibleError(
                "Multi-KPI analysis needs exactly 1 row (one value per requested metric); "
                f"the query returned {result.row_count}."
            )

        columns = _infer_metric_columns(primary.query_spec, primary)
        if len(set(columns)) != len(columns):
            raise AnalysisIncompatibleError(
                "Two or more requested metrics resolve to the same result column "
                f"({columns}); each metric needs its own column."
            )

        kpis: list[KpiResult] = []

        for column in columns:
            operation = _infer_kpi_operation(primary, column)
            label = column
            percentage_scaled = False

            if operation is None:
                ratio_info = _infer_ratio_label(primary, column)

                if ratio_info is None:
                    raise AnalysisIncompatibleError(
                        f"Could not verify how '{column}' was computed from the validated SQL. "
                        "Multi-KPI analysis supports a plain SUM/AVG/COUNT/MIN/MAX of one "
                        "column, or SUM(a) / SUM(b) for a ratio."
                    )

                label, percentage_scaled = ratio_info
                operation = "ratio"

            # One row, so aggregating with "sum" returns that row's value unchanged.
            kpi = self._kpi.aggregate(
                result,
                column=column,
                operation="sum",
            )

            # Convert percentage points to a decimal for frontend percentage formatting.
            if operation == "ratio" and percentage_scaled:
                kpi = kpi.model_copy(
                    update={"value": kpi.value / 100.0}
                )

            kpis.append(
                kpi.model_copy(
                    update={
                        "operation": operation,
                        "column": label,
                    }
                )
            )

        return kpis

    async def _run_root_cause(
        self, question: str, primary: SqlExecuteResponse, metric_column: str
    ) -> tuple[AnalysisResult, list[AnalysisQueryRecord], list[str]]:
        """Delegate to the unmodified 9C ``RootCauseAnalyzer`` as a black box.

        ``RootCauseAnalyzer.run`` always issues its own primary query as its
        first action. ``runner`` below returns the already-fetched ``primary``
        response for that one call (matched by exact question text, the only
        call made before any follow-up has been recorded) instead of asking
        the pipeline again, so the question is never sent to the LLM twice;
        every subsequent call is a genuine follow-up, run through the same
        ``SqlExecutionPipeline`` and recorded for the response's ``queries``.
        """
        period_column = _infer_period_column(primary.result, metric_column)
        # QuerySpec.dimensions describes the primary query's own grouping, which
        # for a root-cause question is typically just the time period itself
        # (e.g. "monthly revenue for June and July" -> dimensions=["month"]).
        # That period dimension is excluded here: it is not a breakdown
        # candidate (the primary query already breaks the metric down by it),
        # and asking RootCauseAnalyzer to break a period down "by month" a
        # second time would just repeat the primary query under a different
        # name. What remains, if anything, are real candidate breakdown
        # dimensions the question spec named; otherwise fall back to a
        # generic, schema-level default.
        named_dimensions = [d for d in primary.query_spec.dimensions if d != period_column]
        candidate_dimensions = named_dimensions or list(_DEFAULT_CANDIDATE_DIMENSIONS)
        followups: list[AnalysisQueryRecord] = []
        primary_consumed = False

        async def runner(asked_question: str) -> SqlExecuteResponse:
            nonlocal primary_consumed
            if not primary_consumed and asked_question == question:
                primary_consumed = True
                return primary
            response = await self._pipeline.run(asked_question)
            followups.append(_record("root-cause follow-up", asked_question, response))
            return response

        query_runner: Callable[[str], Awaitable[SqlExecuteResponse]] = runner
        result = await self._root_cause.run(
            question,
            metric_column=metric_column,
            period_column=period_column,
            candidate_dimensions=candidate_dimensions,
            query_runner=query_runner,
            max_queries=self._max_root_cause_queries,
        )
        return (
            AnalysisResult(kind="root_cause", root_cause=result),
            followups,
            list(result.limitations),
        )
