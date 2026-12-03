"""Deterministic contribution decomposition over a group comparison.

Phase 9, Checkpoint 9C. ``ContributionAnalyzer`` reuses ``ComparisonAnalyzer``
(not a duplicate of its logic) to answer "how much of the total change did
each group explain." Because every group's ``change_abs`` comes from the same
complete ``GROUP BY`` partition of the data, the contributions always sum
exactly to the total change (barring floating-point rounding) — this is a
structural property of the computation, not a check that can fail.
"""

from pydantic import BaseModel, Field

from backend.analysis.comparison import ComparisonAnalyzer, ComparisonGroup
from backend.analysis.errors import AnalysisIncompatibleError
from backend.schemas.sql_execution import ExecutionResult


class Contribution(BaseModel):
    """One group's share of the total change."""

    key: str
    status: str = Field(description="Same status as the underlying ComparisonGroup.")
    change_abs: float
    contribution_pct: float = Field(
        description="change_abs / total_change_abs. 0.0 when total_change_abs is 0 "
        "(the group's change is then reported, but as an undefined share of a net-zero "
        "total change)."
    )


class ContributionResult(BaseModel):
    """Every group's contribution to the total change, most impactful first."""

    value_column: str
    group_column: str
    baseline_total: float
    comparison_total: float
    total_change_abs: float
    total_change_pct: float | None
    contributions: list[Contribution]
    contributions_defined: bool = Field(
        description="False when total_change_abs is 0, so contribution_pct could not be "
        "meaningfully defined as a share of it (the raw change_abs values are still given)."
    )


class ContributionAnalyzer:
    """Decomposes a comparison's total change across one dimension's groups."""

    def __init__(self, comparison_analyzer: ComparisonAnalyzer | None = None) -> None:
        self._comparison = comparison_analyzer or ComparisonAnalyzer()

    def analyze(
        self,
        baseline: ExecutionResult,
        comparison: ExecutionResult,
        *,
        value_column: str,
        group_column: str,
    ) -> ContributionResult:
        """Decompose the change in ``value_column`` across ``group_column``'s groups.

        ``group_column`` is required (unlike ``ComparisonAnalyzer.compare``,
        which allows a scalar comparison) since there is nothing to decompose
        without groups. Validation and errors are inherited unchanged from
        ``ComparisonAnalyzer.compare``.
        """
        if not group_column:
            raise AnalysisIncompatibleError(
                "Contribution analysis requires a group_column to decompose across."
            )

        comparison_result = self._comparison.compare(
            baseline, comparison, value_column=value_column, group_column=group_column
        )

        contributions_defined = comparison_result.total_change_abs != 0
        contributions = [
            self._to_contribution(group, comparison_result.total_change_abs, contributions_defined)
            for group in comparison_result.groups
        ]
        contributions.sort(key=lambda c: abs(c.change_abs), reverse=True)

        return ContributionResult(
            value_column=value_column,
            group_column=group_column,
            baseline_total=comparison_result.baseline_total,
            comparison_total=comparison_result.comparison_total,
            total_change_abs=comparison_result.total_change_abs,
            total_change_pct=comparison_result.total_change_pct,
            contributions=contributions,
            contributions_defined=contributions_defined,
        )

    @staticmethod
    def _to_contribution(
        group: ComparisonGroup, total_change_abs: float, contributions_defined: bool
    ) -> Contribution:
        contribution_pct = group.change_abs / total_change_abs if contributions_defined else 0.0
        return Contribution(
            key=group.key,
            status=group.status,
            change_abs=group.change_abs,
            contribution_pct=contribution_pct,
        )
