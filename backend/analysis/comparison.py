"""Deterministic period/group comparison over validated, executed queries.

Phase 9, Checkpoint 9C. ``ComparisonAnalyzer`` is pure Python arithmetic over
two ``ExecutionResult``s — the rows validated, read-only SQL statements
actually produced (Phase 8). It never calls the LLM.

A group present in only one side is never silently treated as absent or as
zero: it is reported with an explicit ``status`` ("appeared"/"disappeared")
and its raw ``baseline_value``/``comparison_value`` left ``None`` on the
missing side, while ``change_abs`` is still always a real, well-defined
number (treating the missing side as 0 for arithmetic purposes only — the
group simply did not contribute in that period). ``change_pct`` is ``None``,
never inf/NaN, whenever the baseline side is missing or exactly zero.
"""

from typing import Literal

from pydantic import BaseModel, Field

from backend.analysis.errors import AnalysisIncompatibleError, AnalysisInsufficientDataError
from backend.analysis.validation import (
    extract_numeric_value,
    require_column,
    require_non_empty,
    require_not_truncated,
)
from backend.schemas.sql_execution import ExecutionResult

GroupStatus = Literal["present_in_both", "appeared", "disappeared"]


class ComparisonGroup(BaseModel):
    """One group's value on each side of the comparison, and its change."""

    key: str
    status: GroupStatus
    baseline_value: float | None
    comparison_value: float | None
    change_abs: float = Field(
        description="comparison_value - baseline_value, treating a missing side as 0."
    )
    change_pct: float | None = Field(
        default=None,
        description="change_abs / baseline_value. None when baseline_value is None or 0.",
    )


class ComparisonResult(BaseModel):
    """The full group-by-group comparison between two ``ExecutionResult``s."""

    value_column: str
    group_column: str | None = Field(
        default=None, description="None for a scalar (single-row) comparison."
    )
    groups: list[ComparisonGroup]
    baseline_total: float
    comparison_total: float
    total_change_abs: float
    total_change_pct: float | None = Field(
        default=None, description="None (never inf/NaN) when baseline_total is 0."
    )


def _extract_keyed_values(
    result: ExecutionResult, *, value_column: str, group_column: str | None
) -> dict[str, float]:
    """Return {group key: value}, excluding NULL values.

    When ``group_column`` is ``None``, the result is treated as a single
    scalar row under the key ``"(all)"``. Raises on a non-numeric or
    non-finite value (via ``backend.analysis.validation.extract_numeric_value``,
    the same check ``extract_numeric_column`` uses for a plain column) or a
    duplicate group key, since a duplicate key here would make the
    comparison ambiguous.
    """
    values: dict[str, float] = {}
    for row in result.rows:
        numeric = extract_numeric_value(
            row.get(value_column), column=value_column, purpose="a comparison"
        )
        if numeric is None:
            continue
        key = "(all)" if group_column is None else str(row.get(group_column))
        if key in values:
            raise AnalysisIncompatibleError(
                f"Group key {key!r} appears more than once; a comparison requires one "
                "row per group."
            )
        values[key] = numeric
    return values


class ComparisonAnalyzer:
    """Compares one numeric column between two ``ExecutionResult``s."""

    def compare(
        self,
        baseline: ExecutionResult,
        comparison: ExecutionResult,
        *,
        value_column: str,
        group_column: str | None = None,
    ) -> ComparisonResult:
        """Compare ``value_column`` between ``baseline`` and ``comparison``.

        When ``group_column`` is given, both results are expected to have one
        row per group value (for example a ``GROUP BY category`` result); when
        it is ``None``, both are expected to be a single aggregate row.

        Raises ``AnalysisTruncatedResultError`` if either result is
        truncated, ``AnalysisInsufficientDataError`` if either is empty,
        either column is missing, or a value is non-numeric/non-finite, and
        ``AnalysisIncompatibleError`` if a group key repeats within one side.
        """
        for result in (baseline, comparison):
            require_not_truncated(result)
            require_non_empty(result)
            require_column(result, value_column)
            if group_column is not None:
                require_column(result, group_column)

        baseline_values = _extract_keyed_values(
            baseline, value_column=value_column, group_column=group_column
        )
        comparison_values = _extract_keyed_values(
            comparison, value_column=value_column, group_column=group_column
        )
        if not baseline_values or not comparison_values:
            raise AnalysisInsufficientDataError(
                f"'{value_column}' has no non-NULL values on one side of the comparison."
            )

        # Preserve the order groups first appear in (baseline first, then any
        # new groups from comparison), rather than an unordered set, so output
        # is deterministic for identical inputs.
        ordered_keys = list(baseline_values) + [
            key for key in comparison_values if key not in baseline_values
        ]

        groups: list[ComparisonGroup] = []
        for key in ordered_keys:
            base = baseline_values.get(key)
            comp = comparison_values.get(key)
            status: GroupStatus
            if base is not None and comp is not None:
                status = "present_in_both"
            elif base is None:
                status = "appeared"
            else:
                status = "disappeared"
            change_abs = (comp or 0.0) - (base or 0.0)
            change_pct = None if not base else change_abs / base
            groups.append(
                ComparisonGroup(
                    key=key,
                    status=status,
                    baseline_value=base,
                    comparison_value=comp,
                    change_abs=change_abs,
                    change_pct=change_pct,
                )
            )

        baseline_total = sum(baseline_values.values())
        comparison_total = sum(comparison_values.values())
        total_change_abs = comparison_total - baseline_total
        total_change_pct = None if baseline_total == 0 else total_change_abs / baseline_total

        return ComparisonResult(
            value_column=value_column,
            group_column=group_column,
            groups=groups,
            baseline_total=baseline_total,
            comparison_total=comparison_total,
            total_change_abs=total_change_abs,
            total_change_pct=total_change_pct,
        )
