"""Errors raised by the analysis layer (Phase 9).

Every error here is also an ``AppError``, so the API turns it into the standard
JSON error envelope (see ``backend/middleware/error_handlers.py``). ``code``
identifies which deterministic check failed. None of these errors are ever
raised because the LLM said something was wrong — only because the actual
``ExecutionResult`` data failed a concrete, explainable check.
"""

from backend.core.exceptions import AppError


class AnalysisError(AppError):
    """Base class for analysis-layer failures."""

    status_code = 400
    code = "analysis_error"


class AnalysisInsufficientDataError(AnalysisError):
    """The result lacks the rows or columns the requested analysis needs.

    Covers an empty result, a missing column, too few periods, a non-numeric
    value where a numeric one was required, and similar deterministic gaps.
    """

    code = "analysis_insufficient_data"


class AnalysisTruncatedResultError(AnalysisError):
    """The underlying ``ExecutionResult`` was truncated by the row limit.

    A truncated result means rows were cut off before the database finished
    returning them, so any aggregate computed in Python over the returned rows
    (sum, average, count) could silently be wrong. This is rejected
    unconditionally: there is no case in which a truncated result is treated as
    safe to aggregate, aggregated-looking or not.
    """

    code = "analysis_truncated_result"


class AnalysisIncompatibleError(AnalysisError):
    """The requested analysis does not match the shape of the available data.

    For example, a trend analysis was requested but the result has no
    date-like column, or a contribution analysis was requested but the result
    is not grouped by the requested dimension.
    """

    code = "analysis_incompatible"
