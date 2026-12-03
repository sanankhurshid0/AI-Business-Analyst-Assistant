"""Deterministic outlier detection over a validated, executed query.

Phase 9, Checkpoint 9B. ``OutlierDetector`` is pure Python arithmetic
(standard-library ``statistics`` only — no pandas, NumPy or SciPy) over an
``ExecutionResult`` — the rows a validated, read-only SQL statement actually
produced (Phase 8). It never calls the LLM.

Two methods are offered, both standard and both documented here rather than
hidden behind a single hard-coded choice:

- **z-score** (``method="zscore"``, the default): for a value ``x``, score =
  ``(x - mean) / sample_stdev``. A value is flagged when ``abs(score)`` is at
  least ``threshold`` (default ``3.0`` — the conventional "more than 3
  standard deviations from the mean" rule of thumb). Undefined, and rejected
  outright, for a constant series (``sample_stdev == 0``).
- **IQR** (``method="iqr"``): a value is flagged when it falls more than
  ``threshold`` interquartile ranges (default ``1.5`` — Tukey's classic
  "outlier fence" multiplier) below Q1 or above Q3. Undefined, and rejected
  outright, when the interquartile range is exactly 0 (more than a quarter of
  the values are identical), since every fence would then sit exactly on the
  bulk of the data.

**Limitations, stated plainly:** both methods assume a roughly unimodal
distribution — on a bimodal or heavily skewed series, "outlier" by either
method may not mean what a business user intuitively expects. Neither method
is a correctness guarantee; they are the same conventional heuristics widely
used for a first pass over a numeric series, not a replacement for domain
judgment.

The result schemas (``Outlier``, ``OutlierResult``) live here, next to the
analyzer that produces them, following Checkpoint 9B's scope
(``backend/schemas/analysis.py`` is not touched by this checkpoint).
"""

import statistics
from typing import Literal

from pydantic import BaseModel, Field

from backend.analysis.errors import AnalysisInsufficientDataError
from backend.analysis.validation import (
    extract_numeric_value,
    require_column,
    require_non_empty,
    require_not_truncated,
)
from backend.schemas.sql_execution import ExecutionResult

OutlierMethod = Literal["zscore", "iqr"]

_DEFAULT_ZSCORE_THRESHOLD = 3.0
_DEFAULT_IQR_THRESHOLD = 1.5

# Below this many usable values, a z-score or an IQR fence is not statistically
# meaningful enough to report with any confidence.
_MIN_SAMPLES = 4


class Outlier(BaseModel):
    """One row flagged as unusual, with the score that flagged it."""

    row_index: int = Field(description="Index into the original ExecutionResult.rows list.")
    value: float
    score: float = Field(
        description="z-score for method='zscore'; signed IQR-multiples beyond the "
        "nearer fence for method='iqr'."
    )


class OutlierResult(BaseModel):
    """Every outlier found in one numeric column, by one method."""

    column: str
    method: OutlierMethod
    threshold: float
    outliers: list[Outlier]
    row_count: int = Field(ge=0, description="Usable (non-NULL) values considered.")
    excluded_row_count: int = Field(
        default=0, ge=0, description="Rows skipped because the column was NULL."
    )


class OutlierDetector:
    """Flags unusually high or low values in one numeric column."""

    def detect(
        self,
        result: ExecutionResult,
        *,
        column: str,
        method: OutlierMethod = "zscore",
        threshold: float | None = None,
    ) -> OutlierResult:
        """Detect outliers in ``column`` using ``method``.

        ``threshold`` defaults to ``3.0`` standard deviations for
        ``"zscore"`` or ``1.5`` interquartile ranges for ``"iqr"`` when not
        given explicitly.

        Raises ``AnalysisTruncatedResultError`` if ``result`` is truncated,
        and ``AnalysisInsufficientDataError`` if the result is empty, the
        column is missing, the column holds a non-numeric/non-finite value,
        there are fewer than ``4`` usable values, or the series is constant
        (zero standard deviation for ``"zscore"``, zero interquartile range
        for ``"iqr"``) — in every case because the method is mathematically
        undefined or meaningless there, not because nothing was found.
        """
        require_not_truncated(result)
        require_non_empty(result)
        require_column(result, column)

        indexed_values, excluded = self._extract_indexed_values(result, column)
        if len(indexed_values) < _MIN_SAMPLES:
            raise AnalysisInsufficientDataError(
                f"Outlier detection requires at least {_MIN_SAMPLES} non-NULL values in "
                f"'{column}'; found {len(indexed_values)} ({excluded} row(s) were NULL)."
            )

        if method == "zscore":
            resolved_threshold = _DEFAULT_ZSCORE_THRESHOLD if threshold is None else threshold
            outliers = self._detect_zscore(indexed_values, column, resolved_threshold)
        elif method == "iqr":
            resolved_threshold = _DEFAULT_IQR_THRESHOLD if threshold is None else threshold
            outliers = self._detect_iqr(indexed_values, column, resolved_threshold)
        else:  # pragma: no cover - exhaustive over OutlierMethod
            raise AnalysisInsufficientDataError(f"Unsupported outlier method: {method!r}.")

        return OutlierResult(
            column=column,
            method=method,
            threshold=resolved_threshold,
            outliers=outliers,
            row_count=len(indexed_values),
            excluded_row_count=excluded,
        )

    @staticmethod
    def _extract_indexed_values(
        result: ExecutionResult, column: str
    ) -> tuple[list[tuple[int, float]], int]:
        """Return (original_row_index, value) pairs, skipping NULLs.

        Uses ``backend.analysis.validation.extract_numeric_value`` for the
        accepted-type/finiteness check (NULL excluded and counted;
        non-numeric/non-finite raises) but keeps each value's original row
        index for traceable outlier reports.
        """
        indexed: list[tuple[int, float]] = []
        excluded = 0
        for index, row in enumerate(result.rows):
            numeric = extract_numeric_value(
                row.get(column), column=column, purpose="outlier detection"
            )
            if numeric is None:
                excluded += 1
                continue
            indexed.append((index, numeric))
        return indexed, excluded

    @staticmethod
    def _detect_zscore(
        indexed_values: list[tuple[int, float]], column: str, threshold: float
    ) -> list[Outlier]:
        values = [value for _index, value in indexed_values]
        mean = statistics.fmean(values)
        stdev = statistics.stdev(values)  # sample standard deviation (n - 1 denominator)
        if stdev == 0:
            raise AnalysisInsufficientDataError(
                f"Every usable value in '{column}' is identical, so a z-score "
                "(which divides by the standard deviation) is undefined."
            )
        outliers = []
        for row_index, value in indexed_values:
            score = (value - mean) / stdev
            if abs(score) >= threshold:
                outliers.append(Outlier(row_index=row_index, value=value, score=score))
        return outliers

    @staticmethod
    def _detect_iqr(
        indexed_values: list[tuple[int, float]], column: str, threshold: float
    ) -> list[Outlier]:
        values = [value for _index, value in indexed_values]
        q1, _q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
        iqr = q3 - q1
        if iqr == 0:
            raise AnalysisInsufficientDataError(
                f"The interquartile range of '{column}' is zero (at least a quarter of "
                "the values are identical), so an IQR fence is undefined."
            )
        lower_fence = q1 - threshold * iqr
        upper_fence = q3 + threshold * iqr
        outliers = []
        for row_index, value in indexed_values:
            if value < lower_fence:
                score = (lower_fence - value) / iqr
                outliers.append(Outlier(row_index=row_index, value=value, score=-score))
            elif value > upper_fence:
                score = (value - upper_fence) / iqr
                outliers.append(Outlier(row_index=row_index, value=value, score=score))
        return outliers
