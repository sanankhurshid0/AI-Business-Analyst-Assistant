"""Deterministic KPI aggregates and ratios over a validated, executed query.

Phase 9, Checkpoint 9A. ``KpiCalculator`` is pure Python arithmetic over an
``ExecutionResult`` — the rows a validated, read-only SQL statement actually
produced (Phase 8). It never calls the LLM and never invents a number: every
value it returns is either a direct aggregate of returned rows or a ratio of
two such aggregates, matching the business definitions in
``datasets/DATA_DICTIONARY.md`` (for example profit margin = SUM(profit) /
SUM(revenue), return rate = COUNT(returns) / COUNT(sales)). Currency values
are US dollars, the dataset's only currency.

A truncated ``ExecutionResult`` is always rejected before any computation
(``backend.analysis.validation.require_not_truncated``) — see that module's
docstring for why this has no exceptions.
"""

from backend.analysis.errors import AnalysisInsufficientDataError
from backend.analysis.validation import (
    extract_numeric_column,
    require_column,
    require_non_empty,
    require_not_truncated,
)
from backend.schemas.analysis import KpiOperation, KpiResult
from backend.schemas.sql_execution import ExecutionResult


class KpiCalculator:
    """Computes a single deterministic KPI value from an ``ExecutionResult``."""

    def aggregate(
        self, result: ExecutionResult, *, column: str, operation: KpiOperation
    ) -> KpiResult:
        """Compute ``sum``, ``avg``, ``count``, ``min`` or ``max`` over ``column``.

        Raises ``AnalysisTruncatedResultError`` if ``result`` is truncated, and
        ``AnalysisInsufficientDataError`` if the result is empty, the column is
        missing, the column holds a non-numeric or non-finite value, or every
        value in the column is ``NULL`` (nothing usable to aggregate).
        """
        if operation == "ratio":
            raise AnalysisInsufficientDataError(
                "aggregate() does not compute ratios; use ratio() with a "
                "numerator and denominator column instead."
            )

        require_not_truncated(result)
        require_non_empty(result)
        require_column(result, column)
        values, excluded = extract_numeric_column(result, column)

        if operation == "count":
            # A deliberate choice: "count" counts non-NULL values of `column`,
            # consistent with every other operation here excluding NULLs — not
            # the total row count, which `len(result.rows)` already gives.
            return KpiResult(
                operation="count",
                column=column,
                value=float(len(values)),
                row_count=len(values),
                excluded_row_count=excluded,
            )

        if not values:
            raise AnalysisInsufficientDataError(
                f"Column '{column}' has no non-NULL values to compute '{operation}' from "
                f"({excluded} row(s) were NULL)."
            )

        value: float
        if operation == "sum":
            value = sum(values)
        elif operation == "avg":
            value = sum(values) / len(values)
        elif operation == "min":
            value = min(values)
        elif operation == "max":
            value = max(values)
        else:  # pragma: no cover - exhaustive over KpiOperation minus "ratio"/"count"
            raise AnalysisInsufficientDataError(f"Unsupported KPI operation: {operation!r}.")

        return KpiResult(
            operation=operation,
            column=column,
            value=value,
            row_count=len(values),
            excluded_row_count=excluded,
        )

    def ratio(
        self, result: ExecutionResult, *, numerator_column: str, denominator_column: str
    ) -> KpiResult:
        """Compute ``SUM(numerator_column) / SUM(denominator_column)``.

        This is the shape every ratio business definition in
        ``datasets/DATA_DICTIONARY.md`` takes (profit margin, return rate, net
        revenue after returns expressed as a rate). Raises
        ``AnalysisInsufficientDataError`` if either column is missing, holds a
        non-numeric or non-finite value, has no usable rows, or if the summed
        denominator is exactly zero — a zero denominator is never silently
        turned into ``0.0``, ``inf`` or ``NaN``.
        """
        require_not_truncated(result)
        require_non_empty(result)
        require_column(result, numerator_column)
        require_column(result, denominator_column)

        numerator_values, numerator_excluded = extract_numeric_column(result, numerator_column)
        denominator_values, denominator_excluded = extract_numeric_column(
            result, denominator_column
        )
        if not numerator_values or not denominator_values:
            raise AnalysisInsufficientDataError(
                f"'{numerator_column}' or '{denominator_column}' has no non-NULL values to "
                "compute a ratio from."
            )

        denominator_total = sum(denominator_values)
        if denominator_total == 0:
            raise AnalysisInsufficientDataError(
                f"SUM('{denominator_column}') is zero, so "
                f"'{numerator_column}/{denominator_column}' cannot be computed."
            )

        numerator_total = sum(numerator_values)
        usable_rows = min(len(numerator_values), len(denominator_values))
        excluded_rows = numerator_excluded + denominator_excluded

        return KpiResult(
            operation="ratio",
            column=f"{numerator_column}/{denominator_column}",
            value=numerator_total / denominator_total,
            row_count=usable_rows,
            excluded_row_count=excluded_rows,
        )
