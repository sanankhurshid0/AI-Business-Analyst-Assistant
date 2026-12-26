"""Tests for SQL validation schemas and the retry pipeline (Phase 8, Checkpoint 8D)."""

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine

from backend.agents.sql_generator import SqlGenerator
from backend.agents.sql_validation import SqlValidationPipeline
from backend.llm.base import StructuredResponse
from backend.repositories.schema_repository import SchemaRepository
from backend.schemas.query_spec import QuerySpec
from backend.schemas.schema_info import DatabaseSchema
from backend.schemas.sql_generation import SqlGeneration
from backend.schemas.sql_validation import RetryAttempt, ValidatedSql
from backend.sql_safety.errors import (
    SqlUnsupportedDialectError,
    SqlValidationExhaustedError,
)
from tests.fakes import ScriptedProvider

# -- Schemas -----------------------------------------------------------------------


def test_retry_attempt_requires_a_positive_attempt_number() -> None:
    with pytest.raises(ValidationError):
        RetryAttempt(attempt=0, sql="SELECT 1", error_code="x", error_message="x")


def test_retry_attempt_holds_only_auditable_fields() -> None:
    # No chain-of-thought field exists to populate: these four are everything.
    assert set(RetryAttempt.model_fields) == {"attempt", "sql", "error_code", "error_message"}


def test_validated_sql_defaults_to_no_retries() -> None:
    validated = ValidatedSql(sql="SELECT 1", explanation="A constant.", attempts=1)

    assert validated.assumptions == []
    assert validated.retries == []


def test_validated_sql_requires_at_least_one_attempt() -> None:
    with pytest.raises(ValidationError):
        ValidatedSql(sql="SELECT 1", explanation="x", attempts=0)


# -- Pipeline ------------------------------------------------------------------------


def _structured(proposal: SqlGeneration) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=proposal, provider="scripted", model="test-model")


def _schema(engine: Engine) -> DatabaseSchema:
    return SchemaRepository(engine).discover()


async def test_a_valid_first_attempt_needs_no_retry(empty_engine: Engine) -> None:
    proposal = SqlGeneration(
        sql="SELECT sale_id, revenue FROM sales", assumptions=["x"], explanation="Sales rows."
    )
    provider = ScriptedProvider([_structured(proposal)])
    pipeline = SqlValidationPipeline(SqlGenerator(provider), engine=empty_engine, max_retries=3)

    result = await pipeline.run(
        "Show sales",
        QuerySpec(metric="revenue"),
        dialect="sqlite",
        today="2026-08-31",
        schema_text="TABLE sales ...",
        schema=_schema(empty_engine),
    )

    assert result.sql == proposal.sql
    assert result.assumptions == ["x"]
    assert result.attempts == 1
    assert result.retries == []
    assert provider.calls == 1


async def test_a_rejected_first_attempt_retries_with_the_error_fed_back(
    empty_engine: Engine,
) -> None:
    bad = SqlGeneration(sql="SELECT revenue FROM saless", assumptions=[], explanation="x")
    good = SqlGeneration(sql="SELECT revenue FROM sales", assumptions=[], explanation="Revenue.")
    provider = ScriptedProvider([_structured(bad), _structured(good)])
    pipeline = SqlValidationPipeline(SqlGenerator(provider), engine=empty_engine, max_retries=3)

    result = await pipeline.run(
        "Total revenue",
        QuerySpec(metric="revenue"),
        dialect="sqlite",
        today="2026-08-31",
        schema_text="TABLE sales ...",
        schema=_schema(empty_engine),
    )

    assert result.sql == good.sql
    assert result.attempts == 2
    assert len(result.retries) == 1
    assert result.retries[0].attempt == 1
    assert result.retries[0].sql == bad.sql
    assert result.retries[0].error_code == "sql_unknown_table"
    assert "saless" in result.retries[0].error_message

    # The second generation call was primed with exactly that rejection.
    assert provider.calls == 2
    _, retry_user = provider.received[1]
    assert bad.sql in retry_user.content
    assert "saless" in retry_user.content


async def test_retries_exhausted_raises_with_the_full_history_preserved(
    empty_engine: Engine,
) -> None:
    bad_1 = SqlGeneration(sql="SELECT revenue FROM saless", assumptions=[], explanation="x")
    bad_2 = SqlGeneration(sql="SELECT nope FROM sales", assumptions=[], explanation="x")
    provider = ScriptedProvider([_structured(bad_1), _structured(bad_2)])
    pipeline = SqlValidationPipeline(SqlGenerator(provider), engine=empty_engine, max_retries=1)

    with pytest.raises(SqlValidationExhaustedError) as excinfo:
        await pipeline.run(
            "Total revenue",
            QuerySpec(metric="revenue"),
            dialect="sqlite",
            today="2026-08-31",
            schema_text="TABLE sales ...",
            schema=_schema(empty_engine),
        )

    assert provider.calls == 2  # 1 initial attempt + max_retries(1) = 2 total
    details = excinfo.value.details
    assert details is not None
    attempts = details["attempts"]
    assert len(attempts) == 2
    assert attempts[0]["sql"] == bad_1.sql
    assert attempts[0]["error_code"] == "sql_unknown_table"
    assert attempts[1]["sql"] == bad_2.sql
    assert attempts[1]["error_code"] == "sql_unknown_column"


async def test_max_retries_zero_allows_exactly_one_attempt(empty_engine: Engine) -> None:
    bad = SqlGeneration(sql="SELECT revenue FROM saless", assumptions=[], explanation="x")
    provider = ScriptedProvider([_structured(bad)])
    pipeline = SqlValidationPipeline(SqlGenerator(provider), engine=empty_engine, max_retries=0)

    with pytest.raises(SqlValidationExhaustedError) as excinfo:
        await pipeline.run(
            "Total revenue",
            QuerySpec(metric="revenue"),
            dialect="sqlite",
            today="2026-08-31",
            schema_text="TABLE sales ...",
            schema=_schema(empty_engine),
        )

    assert provider.calls == 1
    details = excinfo.value.details
    assert details is not None
    assert len(details["attempts"]) == 1


async def test_unparseable_sql_is_also_retried(empty_engine: Engine) -> None:
    """A syntax error (Checkpoint 8A) retries the same way as a schema error (8B)."""
    bad = SqlGeneration(sql="SELEC revenue FROM sales", assumptions=[], explanation="x")
    good = SqlGeneration(sql="SELECT revenue FROM sales", assumptions=[], explanation="Revenue.")
    provider = ScriptedProvider([_structured(bad), _structured(good)])
    pipeline = SqlValidationPipeline(SqlGenerator(provider), engine=empty_engine, max_retries=3)

    result = await pipeline.run(
        "Total revenue",
        QuerySpec(metric="revenue"),
        dialect="sqlite",
        today="2026-08-31",
        schema_text="TABLE sales ...",
        schema=_schema(empty_engine),
    )

    assert result.sql == good.sql
    assert result.retries[0].error_code == "sql_syntax_error"


async def test_unsupported_dialect_is_rejected_before_sql_generation(
    empty_engine: Engine,
) -> None:
    provider = ScriptedProvider([])
    pipeline = SqlValidationPipeline(SqlGenerator(provider), engine=empty_engine, max_retries=3)

    with pytest.raises(SqlUnsupportedDialectError) as excinfo:
        await pipeline.run(
            "Show total revenue",
            QuerySpec(metric="revenue"),
            dialect="mysql",
            today="2026-08-31",
            schema_text="TABLE sales ...",
            schema=_schema(empty_engine),
        )

    assert excinfo.value.code == "sql_unsupported_dialect"
    assert provider.calls == 0
