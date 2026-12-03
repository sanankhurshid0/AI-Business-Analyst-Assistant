"""Deterministic time-series analysis over a validated, executed query.

Phase 9, Checkpoint 9B. ``TrendAnalyzer`` is pure Python arithmetic over an
``ExecutionResult`` — the rows a validated, read-only SQL statement actually
produced (Phase 8). It never calls the LLM and never invents a change it
cannot compute: a missing baseline or a zero baseline yields ``None``, not an
invented or infinite percentage.

The result schemas (``TrendPoint``, ``LinearTrend``, ``TrendResult``) live
here, next to the analyzer that produces them, following Checkpoint 9B's
scope (``backend/schemas/analysis.py`` is not touched by this checkpoint).
"""

import re
import statistics
from datetime import date, datetime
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

Direction = Literal["up", "down", "flat"]

# A trend fit needs more than two points to say anything a point-to-point
# change doesn't already say; below this, `linear_trend` is left `None`
# rather than reporting a line through two points as a "trend".
_MIN_POINTS_FOR_LINEAR_TREND = 3

_YEAR_MONTH = re.compile(r"^(\d{4})-(\d{2})$")


def _parse_period(raw: object) -> date:
    """Parse a period value into a ``date`` so rows can be ordered reliably.

    Accepts a real ``date``/``datetime`` (if the driver ever returns one), an
    ISO date string (``"2026-07-01"``), or a year-month string
    (``"2026-07"``, as produced by ``strftime('%Y-%m', ...)`` grouping, which
    is how the existing SQL generator would typically produce a monthly
    breakdown). Anything else is rejected rather than guessed at, since a
    wrong guess here would silently reorder the series.
    """
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
        match = _YEAR_MONTH.fullmatch(text)
        if match:
            return date(int(match.group(1)), int(match.group(2)), 1)
    raise AnalysisIncompatibleError(
        f"Could not parse {raw!r} as a date-like period. Expected an ISO date "
        "(YYYY-MM-DD) or a year-month (YYYY-MM)."
    )


class TrendPoint(BaseModel):
    """One period's value and its change from the immediately preceding period."""

    period: str = Field(description="The period's own label from the query result, as given.")
    value: float
    change_abs: float | None = Field(
        default=None, description="value - previous period's value. None for the first period."
    )
    change_pct: float | None = Field(
        default=None,
        description=(
            "change_abs / previous period's value. None for the first period, and None "
            "(never inf/NaN) when the previous period's value is exactly zero."
        ),
    )
    direction: Direction | None = Field(
        default=None, description="Sign of change_abs. None for the first period."
    )


class LinearTrend(BaseModel):
    """A simple ordinary-least-squares line fit through the series.

    Fit against period *index* (0, 1, 2, ...), not elapsed calendar time, so
    it assumes the supplied periods are evenly spaced (for example one row
    per month). Unevenly spaced periods will still produce a line, but
    ``slope`` is "per period", not "per day" or "per month".
    """

    slope: float = Field(description="Change in value per period index.")
    intercept: float
    direction: Direction


class TrendResult(BaseModel):
    """The full period-over-period and overall trend for one metric column."""

    period_column: str
    value_column: str
    points: list[TrendPoint]
    overall_change_abs: float = Field(description="Last period's value minus the first period's.")
    overall_change_pct: float | None = Field(
        default=None, description="None (never inf/NaN) when the first period's value is zero."
    )
    linear_trend: LinearTrend | None = Field(
        default=None,
        description=f"None when fewer than {_MIN_POINTS_FOR_LINEAR_TREND} usable periods exist.",
    )
    row_count: int = Field(ge=0, description="Periods actually used (after excluding NULLs).")
    excluded_row_count: int = Field(
        default=0, ge=0, description="Rows skipped because the value column was NULL."
    )


class TrendAnalyzer:
    """Computes period-over-period change and an optional linear trend."""

    def analyze(
        self, result: ExecutionResult, *, period_column: str, value_column: str
    ) -> TrendResult:
        """Analyze ``value_column`` over time, ordered by ``period_column``.

        Raises ``AnalysisTruncatedResultError`` if ``result`` is truncated,
        ``AnalysisInsufficientDataError`` if the result is empty, either
        column is missing, there are fewer than two usable periods, or
        ``value_column`` holds a non-numeric/non-finite value, and
        ``AnalysisIncompatibleError`` if ``period_column`` cannot be parsed as
        a date-like value or contains a duplicate period (both of which make
        chronological ordering unreliable).
        """
        require_not_truncated(result)
        require_non_empty(result)
        require_column(result, period_column)
        require_column(result, value_column)

        pairs, excluded = self._extract_period_value_pairs(result, period_column, value_column)
        if len(pairs) < 2:
            raise AnalysisInsufficientDataError(
                f"Trend analysis requires at least 2 periods with a non-NULL "
                f"'{value_column}'; found {len(pairs)} ({excluded} row(s) were NULL)."
            )

        # Rows are not assumed to arrive in chronological order; they are
        # explicitly sorted by the parsed period before any change is computed.
        pairs.sort(key=lambda pair: pair[0])
        periods = [pair[0] for pair in pairs]
        if len(set(periods)) != len(periods):
            raise AnalysisIncompatibleError(
                f"'{period_column}' contains duplicate periods once parsed; a trend "
                "requires one row per period."
            )

        points = self._build_points(pairs)
        values = [pair[2] for pair in pairs]

        overall_change_abs = values[-1] - values[0]
        overall_change_pct = None if values[0] == 0 else overall_change_abs / values[0]

        linear_trend = None
        if len(values) >= _MIN_POINTS_FOR_LINEAR_TREND:
            linear_trend = self._fit_linear_trend(values)

        return TrendResult(
            period_column=period_column,
            value_column=value_column,
            points=points,
            overall_change_abs=overall_change_abs,
            overall_change_pct=overall_change_pct,
            linear_trend=linear_trend,
            row_count=len(pairs),
            excluded_row_count=excluded,
        )

    @staticmethod
    def _extract_period_value_pairs(
        result: ExecutionResult, period_column: str, value_column: str
    ) -> tuple[list[tuple[date, str, float]], int]:
        """Return (period, original_label, value) tuples, skipping NULL values.

        Uses ``backend.analysis.validation.extract_numeric_value`` for the
        accepted-type/finiteness check (NULL is an expected gap and excluded;
        a present non-numeric or non-finite value is a data problem and
        raises), but keeps the period attached to each value, which that
        shared helper does not do.
        """
        pairs: list[tuple[date, str, float]] = []
        excluded = 0
        for row in result.rows:
            numeric = extract_numeric_value(
                row.get(value_column), column=value_column, purpose="a trend calculation"
            )
            if numeric is None:
                excluded += 1
                continue
            raw_period = row.get(period_column)
            period = _parse_period(raw_period)
            pairs.append((period, str(raw_period), numeric))
        return pairs, excluded

    @staticmethod
    def _build_points(pairs: list[tuple[date, str, float]]) -> list[TrendPoint]:
        points: list[TrendPoint] = []
        previous_value: float | None = None
        for _period, label, value in pairs:
            if previous_value is None:
                points.append(TrendPoint(period=label, value=value))
            else:
                change_abs = value - previous_value
                change_pct = None if previous_value == 0 else change_abs / previous_value
                direction: Direction = (
                    "flat" if change_abs == 0 else ("up" if change_abs > 0 else "down")
                )
                points.append(
                    TrendPoint(
                        period=label,
                        value=value,
                        change_abs=change_abs,
                        change_pct=change_pct,
                        direction=direction,
                    )
                )
            previous_value = value
        return points

    @staticmethod
    def _fit_linear_trend(values: list[float]) -> LinearTrend:
        """Ordinary least squares of ``values`` against period index (0, 1, 2, ...)."""
        n = len(values)
        xs = list(range(n))
        mean_x = statistics.fmean(xs)
        mean_y = statistics.fmean(values)
        numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values, strict=True))
        denominator = sum((x - mean_x) ** 2 for x in xs)
        # denominator is 0 only if n < 2, already excluded by the caller's
        # _MIN_POINTS_FOR_LINEAR_TREND >= 3 guard.
        slope = numerator / denominator
        intercept = mean_y - slope * mean_x
        direction: Direction = "flat" if slope == 0 else ("up" if slope > 0 else "down")
        return LinearTrend(slope=slope, intercept=intercept, direction=direction)
