"""Tests for ``OutlierDetector`` (Phase 9, Checkpoint 9B).

The high-value-customer test queries the real seeded database and asserts
only that *some* customers score far above the rest (consistent with
``datasets/PATTERNS.md`` pattern 7), never the documented concentration
percentage itself — the detector never hard-codes the planted pattern.
"""

from decimal import Decimal

import pytest
from sqlalchemy import Engine

from backend.analysis.errors import AnalysisInsufficientDataError, AnalysisTruncatedResultError
from backend.analysis.outliers import OutlierDetector
from backend.schemas.sql_execution import ExecutionResult
from backend.sql_safety.read_only_engine import create_read_only_engine, execute_read_only


def _url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


def _result(
    rows: list[dict[str, object]], *, columns: list[str], truncated: bool = False
) -> ExecutionResult:
    return ExecutionResult(
        columns=columns, rows=rows, row_count=len(rows), truncated=truncated, elapsed_ms=1.0
    )


@pytest.fixture
def detector() -> OutlierDetector:
    return OutlierDetector()


# -- Synthetic series, known outliers (z-score) ----------------------------------------


def test_zscore_flags_a_single_obvious_outlier(detector: OutlierDetector) -> None:
    # 19 samples is deliberate, not arbitrary: a single extreme outlier among
    # only a handful of points inflates its own standard deviation too much to
    # ever clear a threshold of 3.0 (the "masking effect" — the maximum
    # achievable |z-score| for one outlier among n points is bounded by
    # (n-1)/sqrt(n), which is below 3.0 for any n <= 10). With n=20 that bound
    # is (19)/sqrt(20) ~= 4.25, comfortably above the threshold.
    values = [10.0] * 19 + [100.0]
    result = _result([{"x": v} for v in values], columns=["x"])

    outcome = detector.detect(result, column="x", method="zscore")

    assert outcome.method == "zscore"
    assert outcome.threshold == pytest.approx(3.0)
    assert len(outcome.outliers) == 1
    assert outcome.outliers[0].row_index == 19
    assert outcome.outliers[0].value == 100.0
    assert outcome.outliers[0].score > 3.0
    assert outcome.row_count == 20
    assert outcome.excluded_row_count == 0


def test_zscore_finds_nothing_in_a_tight_cluster(detector: OutlierDetector) -> None:
    values = [10.0, 10.1, 9.9, 10.2, 9.8]
    result = _result([{"x": v} for v in values], columns=["x"])

    outcome = detector.detect(result, column="x", method="zscore")

    assert outcome.outliers == []


def test_zscore_custom_threshold_changes_what_is_flagged(detector: OutlierDetector) -> None:
    values = [10.0, 11.0, 9.0, 10.5, 9.5, 14.0]
    result = _result([{"x": v} for v in values], columns=["x"])

    loose = detector.detect(result, column="x", method="zscore", threshold=3.0)
    strict = detector.detect(result, column="x", method="zscore", threshold=1.0)

    assert len(strict.outliers) >= len(loose.outliers)


# -- Synthetic series, known outliers (IQR) ---------------------------------------------


def test_iqr_flags_a_value_beyond_the_fence(detector: OutlierDetector) -> None:
    values = [10.0, 12.0, 11.0, 13.0, 12.5, 11.5, 50.0]
    result = _result([{"x": v} for v in values], columns=["x"])

    outcome = detector.detect(result, column="x", method="iqr")

    assert outcome.method == "iqr"
    assert outcome.threshold == pytest.approx(1.5)
    flagged_values = [o.value for o in outcome.outliers]
    assert 50.0 in flagged_values
    for outlier in outcome.outliers:
        assert outlier.score > 0


def test_iqr_finds_nothing_in_a_tight_cluster(detector: OutlierDetector) -> None:
    values = [10.0, 10.1, 9.9, 10.2, 9.8, 10.05]
    result = _result([{"x": v} for v in values], columns=["x"])

    outcome = detector.detect(result, column="x", method="iqr")

    assert outcome.outliers == []


def test_a_low_outlier_gets_a_negative_score() -> None:
    detector = OutlierDetector()
    values = [10.0, 11.0, 9.0, 10.5, 9.5, -40.0]
    result = _result([{"x": v} for v in values], columns=["x"])

    outcome = detector.detect(result, column="x", method="iqr")

    low = [o for o in outcome.outliers if o.value == -40.0]
    assert len(low) == 1
    assert low[0].score < 0


# -- Constant-valued series: explicitly rejected, not silently "no outliers" ----------


def test_zscore_rejects_a_constant_series(detector: OutlierDetector) -> None:
    result = _result([{"x": 5.0} for _ in range(6)], columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError, match="identical"):
        detector.detect(result, column="x", method="zscore")


def test_iqr_rejects_a_series_with_zero_interquartile_range() -> None:
    detector = OutlierDetector()
    # Over 3/4 identical values collapses Q1 and Q3 to the same value.
    values = [5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 100.0]
    result = _result([{"x": v} for v in values], columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError, match="interquartile range"):
        detector.detect(result, column="x", method="iqr")


# -- Insufficient samples ---------------------------------------------------------------


def test_fewer_than_minimum_samples_is_rejected(detector: OutlierDetector) -> None:
    result = _result([{"x": 1.0}, {"x": 2.0}, {"x": 3.0}], columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError, match="at least 4"):
        detector.detect(result, column="x", method="zscore")


def test_an_empty_result_is_rejected(detector: OutlierDetector) -> None:
    result = _result([], columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError):
        detector.detect(result, column="x")


# -- Missing and invalid values -----------------------------------------------------------


def test_null_values_are_excluded_and_counted(detector: OutlierDetector) -> None:
    rows: list[dict[str, object]] = [{"x": v} for v in [10.0, 11.0, 9.0, 10.5, 9.5]]
    rows.insert(2, {"x": None})
    result = _result(rows, columns=["x"])

    outcome = detector.detect(result, column="x", method="zscore")

    assert outcome.row_count == 5
    assert outcome.excluded_row_count == 1


def test_a_non_numeric_value_raises_rather_than_being_skipped(detector: OutlierDetector) -> None:
    rows: list[dict[str, object]] = [{"x": v} for v in [10.0, 11.0, 9.0, 10.5]]
    rows.append({"x": "oops"})
    result = _result(rows, columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-numeric"):
        detector.detect(result, column="x")


def test_a_non_finite_value_raises(detector: OutlierDetector) -> None:
    rows: list[dict[str, object]] = [{"x": v} for v in [10.0, 11.0, 9.0, 10.5]]
    rows.append({"x": float("nan")})
    result = _result(rows, columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-finite"):
        detector.detect(result, column="x")


# -- Truncation and missing columns ------------------------------------------------------


def test_a_truncated_result_is_rejected(detector: OutlierDetector) -> None:
    result = _result([{"x": v} for v in [1.0, 2.0, 3.0, 4.0]], columns=["x"], truncated=True)
    with pytest.raises(AnalysisTruncatedResultError, match="truncated"):
        detector.detect(result, column="x")


def test_a_missing_column_is_rejected(detector: OutlierDetector) -> None:
    result = _result([{"x": v} for v in [1.0, 2.0, 3.0, 4.0]], columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError):
        detector.detect(result, column="y")


# -- decimal.Decimal values (PostgreSQL NUMERIC/DECIMAL columns) -----------------------
#
# psycopg (PostgreSQL's driver) returns `decimal.Decimal` for `NUMERIC`/`DECIMAL`
# columns; these tests exercise that shape directly, independent of which database
# the rest of the suite happens to run against.


def test_zscore_flags_an_outlier_among_decimal_values(detector: OutlierDetector) -> None:
    values = [Decimal("10.00")] * 19 + [Decimal("100.00")]
    result = _result([{"x": v} for v in values], columns=["x"])

    outcome = detector.detect(result, column="x", method="zscore")

    assert len(outcome.outliers) == 1
    assert outcome.outliers[0].value == pytest.approx(100.0)
    assert outcome.row_count == 20
    assert outcome.excluded_row_count == 0


def test_decimal_values_including_negative_and_zero_are_accepted(
    detector: OutlierDetector,
) -> None:
    values = [Decimal("0.00"), Decimal("-5.50"), Decimal("1.25"), Decimal("2.75"), Decimal("-1.00")]
    result = _result([{"x": v} for v in values], columns=["x"])

    outcome = detector.detect(result, column="x", method="iqr")

    assert outcome.row_count == 5
    assert outcome.excluded_row_count == 0


def test_null_among_decimal_values_is_excluded_and_counted(detector: OutlierDetector) -> None:
    rows: list[dict[str, object]] = [
        {"x": v} for v in [Decimal("10.0"), Decimal("11.0"), Decimal("9.0"), Decimal("10.5")]
    ]
    rows.insert(2, {"x": None})
    result = _result(rows, columns=["x"])

    outcome = detector.detect(result, column="x", method="zscore")

    assert outcome.row_count == 4
    assert outcome.excluded_row_count == 1


def test_a_non_finite_decimal_value_raises(detector: OutlierDetector) -> None:
    rows: list[dict[str, object]] = [
        {"x": v} for v in [Decimal("10.0"), Decimal("11.0"), Decimal("9.0"), Decimal("10.5")]
    ]
    rows.append({"x": Decimal("NaN")})
    result = _result(rows, columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-finite"):
        detector.detect(result, column="x")


def test_ordinary_int_and_float_inputs_still_work_alongside_decimal_support(
    detector: OutlierDetector,
) -> None:
    values: list[object] = [10, 11.5, 9, 10.5, 9.5, 100]
    result = _result([{"x": v} for v in values], columns=["x"])

    # threshold=1.0 (not the 3.0 default): with only 6 samples, one extreme value
    # inflates its own standard deviation enough that the masking effect (see
    # test_zscore_flags_a_single_obvious_outlier above) keeps it under a 3.0
    # threshold; the point here is that mixing `int` and `float` inputs is
    # still accepted and still flags the extreme value, not sensitivity tuning.
    outcome = detector.detect(result, column="x", method="zscore", threshold=1.0)

    assert outcome.row_count == 6
    assert any(o.value == pytest.approx(100.0) for o in outcome.outliers)


# -- Determinism --------------------------------------------------------------------------


def test_identical_inputs_produce_identical_output(detector: OutlierDetector) -> None:
    rows: list[dict[str, object]] = [{"x": v} for v in [10.0, 11.0, 9.0, 10.5, 9.5, 100.0]]
    first = detector.detect(_result(list(rows), columns=["x"]), column="x", method="zscore")
    second = detector.detect(_result(list(rows), columns=["x"]), column="x", method="zscore")
    assert first == second


# -- Real seeded data: high-value customers (datasets/PATTERNS.md, pattern 7) ----------


def test_high_value_customers_stand_out_in_the_real_seeded_database(
    seeded_engine: Engine,
) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    raw = execute_read_only(
        "SELECT customer_id, SUM(s.revenue) AS total_revenue "
        "FROM sales s JOIN orders o ON o.order_id = s.order_id "
        "GROUP BY customer_id",
        engine=read_only,
        row_limit=5000,
        timeout_seconds=30.0,
    )
    assert raw.truncated is False

    detector = OutlierDetector()
    outcome = detector.detect(raw, column="total_revenue", method="iqr")

    # Every flagged outlier must be a high spender, not a low one — consistent
    # with a concentrated top tail of customers, without asserting the
    # documented percentage itself.
    assert len(outcome.outliers) > 0
    assert all(o.score > 0 for o in outcome.outliers)
