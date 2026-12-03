"""Deterministic preconditions shared by the analysis layer (Phase 9).

Per the Phase 9 design decisions, this is deliberately a handful of plain
functions rather than a standalone "ResultValidator" component. Each analyzer
calls these against the ``ExecutionResult`` it was given, before computing
anything, and lets the typed errors in ``backend.analysis.errors`` propagate
rather than producing a value that looks fine but silently rests on missing,
truncated, or non-numeric data.
"""

import math
from decimal import Decimal

from backend.analysis.errors import AnalysisInsufficientDataError, AnalysisTruncatedResultError
from backend.schemas.sql_execution import ExecutionResult

# The numeric types a raw database value is accepted to be. `int` and `float`
# cover SQLite (and every PostgreSQL integer/floating column); `Decimal`
# additionally covers PostgreSQL's `NUMERIC`/`DECIMAL` columns, which the
# `psycopg` driver returns as `decimal.Decimal` by default. `bool` is a
# subclass of `int` in Python but is excluded explicitly: it is not a
# quantity to aggregate even though `isinstance(True, int)` is `True`.
_NUMERIC_TYPES = (int, float, Decimal)


def extract_numeric_value(raw: object, *, column: str, purpose: str) -> float | None:
    """Return ``raw`` as a finite ``float``, or ``None`` when ``raw`` is ``NULL``.

    Used by every analyzer's own row-extraction loop (``extract_numeric_column``
    below, and the equivalent loops in ``backend.analysis.trend``,
    ``backend.analysis.comparison``, and ``backend.analysis.outliers``) so the
    accepted-type and finiteness checks are defined once and applied
    identically everywhere a raw query-result value is treated as a number.

    This pipeline executes already-validated SQL as raw driver text
    (``backend.sql_safety.read_only_engine``), not through a typed SQLAlchemy
    ``Column``, so a numeric column's Python type is whichever type the
    configured database driver happens to return for it: SQLite's driver
    returns a plain ``float``, while PostgreSQL's (``psycopg``) returns
    ``decimal.Decimal`` for ``NUMERIC``/``DECIMAL`` columns. ``Decimal`` is
    deliberately not a subtype of ``numbers.Real`` (it does not support
    silent mixing with binary floats), so a check against ``Real`` alone
    rejects a perfectly ordinary PostgreSQL money value as "non-numeric" --
    a defect invisible under SQLite (both ecosystems agree there) and only
    caught by testing against a real PostgreSQL database.

    ``raw`` is converted to ``float`` here, immediately -- exactly as an
    ``int`` already was before ``Decimal`` support was added. Every caller
    already collects a ``list[float]`` and ultimately feeds it into this
    project's ``float``-typed Pydantic response fields (``KpiResult.value``,
    ``TrendPoint.value``, and so on -- the established API/chart precision
    boundary from Phase 9/10, unchanged by this fix). At this dataset's
    financial magnitudes, converting a 2-decimal-place ``Decimal`` to a
    64-bit float loses nothing a person would see in a report. The
    conversion is intentionally done once per raw value rather than
    deferred through each analyzer's arithmetic: deferring it would mean
    threading ``Decimal`` through calls this module's callers already make
    into ``statistics.fmean``/``stdev``/``quantiles`` (``backend.analysis.trend``,
    ``backend.analysis.outliers``), which force a ``float`` result
    internally regardless and raise ``TypeError`` on a ``Decimal``/``float``
    mix -- a broader, riskier change than this defect fix calls for.

    Raises ``AnalysisInsufficientDataError`` if ``raw`` is present but is not
    one of the accepted numeric types (``int``, ``float``, ``Decimal``,
    excluding ``bool``), or is not finite (``NaN`` or infinity).
    """
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, _NUMERIC_TYPES):
        raise AnalysisInsufficientDataError(
            f"Column '{column}' contains a non-numeric value ({raw!r}); it cannot "
            f"be used in {purpose}."
        )
    numeric = float(raw)
    if not math.isfinite(numeric):
        raise AnalysisInsufficientDataError(
            f"Column '{column}' contains a non-finite value ({numeric!r}); it cannot "
            f"be used in {purpose}."
        )
    return numeric


def require_not_truncated(result: ExecutionResult) -> None:
    """Reject a truncated result unconditionally.

    A truncated ``ExecutionResult`` means the database had more rows than were
    returned. Any Python-side aggregate (sum, average, count, min, max) over
    the returned rows could then be wrong, whether or not the query happened
    to use ``GROUP BY`` — truncation is rejected regardless of the query's
    shape, with no exception for results that "look" pre-aggregated.
    """
    if result.truncated:
        raise AnalysisTruncatedResultError(
            "The query result was truncated by the row limit, so an aggregate "
            "computed over the returned rows could be wrong. Narrow the "
            "question (a shorter time range, an added filter) so the full "
            "result fits within the row limit."
        )


def require_non_empty(result: ExecutionResult) -> None:
    """Reject a result with no rows at all."""
    if not result.rows:
        raise AnalysisInsufficientDataError("The query result has no rows to analyze.")


def require_column(result: ExecutionResult, column: str) -> None:
    """Reject a result that does not contain the named column."""
    if column not in result.columns:
        raise AnalysisInsufficientDataError(
            f"Column '{column}' is not present in the query result. "
            f"Available columns: {', '.join(result.columns) or '(none)'}."
        )


def require_min_rows(result: ExecutionResult, minimum: int, *, purpose: str) -> None:
    """Reject a result with fewer than ``minimum`` rows for the given ``purpose``."""
    if len(result.rows) < minimum:
        raise AnalysisInsufficientDataError(
            f"{purpose} requires at least {minimum} row(s); the query result has "
            f"{len(result.rows)}."
        )


def extract_numeric_column(result: ExecutionResult, column: str) -> tuple[list[float], int]:
    """Return the usable numeric values of ``column``, and how many rows were excluded.

    A ``NULL`` (``None``) value is treated as a legitimate, expected gap and
    excluded from the returned list; the count of such rows is returned
    separately so callers can report it rather than hide it. A present value
    that is not an accepted numeric type (see :func:`extract_numeric_value`),
    or is not finite (``NaN``/infinity), is treated as a data problem, not an
    expected gap, and raises immediately rather than being skipped or
    silently coerced.

    Does not call :func:`require_column`; callers that have not already
    checked the column exists should do so first.
    """
    values: list[float] = []
    excluded = 0
    for row in result.rows:
        numeric = extract_numeric_value(
            row.get(column), column=column, purpose="a numeric KPI calculation"
        )
        if numeric is None:
            excluded += 1
            continue
        values.append(numeric)
    return values, excluded
