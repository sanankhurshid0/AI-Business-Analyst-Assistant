"""Unit tests for the intent extractor, SQL generator and the pipeline that ties them."""

from backend.agents import IntentExtractor, SqlGenerator, TextToSqlPipeline
from backend.agents.pipeline import DATASET_TODAY
from backend.llm.base import StructuredResponse, TokenUsage
from backend.schemas.query_spec import QueryFilter, QuerySpec
from backend.schemas.schema_info import ColumnInfo, DatabaseSchema, TableInfo, TablePreview
from backend.schemas.sql_generation import SqlGeneration
from backend.schemas.sql_validation import RetryAttempt
from backend.services.schema_service import SchemaService
from tests.fakes import ScriptedProvider


def structured_spec(spec: QuerySpec) -> StructuredResponse[QuerySpec]:
    return StructuredResponse(data=spec, provider="scripted", model="test-model")


def structured_sql(
    sql: SqlGeneration, usage: TokenUsage | None = None
) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=sql, provider="scripted", model="test-model", usage=usage)


async def test_intent_extractor_sends_the_schema_and_returns_the_parsed_spec() -> None:
    spec = QuerySpec(metric="revenue", dimensions=["month"])
    provider = ScriptedProvider([structured_spec(spec)])

    result = await IntentExtractor(provider).extract("Revenue by month", "TABLE sales ...")

    assert result == spec
    system, user = provider.received[0]
    assert system.role == "system"
    assert "TABLE sales" in system.content
    assert user.content == "Question: Revenue by month"


async def test_sql_generator_sends_the_query_spec_as_json() -> None:
    proposal = SqlGeneration(sql="SELECT 1", assumptions=[], explanation="A constant.")
    provider = ScriptedProvider([structured_sql(proposal)])
    spec = QuerySpec(metric="revenue", filters=[QueryFilter(field="category", value="Electronics")])

    result = await SqlGenerator(provider).generate(
        "Revenue for Electronics",
        spec,
        dialect="sqlite",
        today="2026-08-31",
        schema_text="TABLE sales ...",
    )

    assert result == proposal
    system, user = provider.received[0]
    assert "sqlite" in system.content
    assert "2026-08-31" in system.content
    assert "TABLE sales" in system.content
    assert "Revenue for Electronics" in user.content
    assert '"category"' in user.content and '"Electronics"' in user.content


async def test_sql_generator_without_a_previous_attempt_uses_the_plain_prompt() -> None:
    proposal = SqlGeneration(sql="SELECT 1", assumptions=[], explanation="A constant.")
    provider = ScriptedProvider([structured_sql(proposal)])
    spec = QuerySpec(metric="revenue")

    await SqlGenerator(provider).generate(
        "Total revenue", spec, dialect="sqlite", today="2026-08-31", schema_text="TABLE sales ..."
    )

    system, _ = provider.received[0]
    assert "previous query" not in system.content.lower()


async def test_sql_generator_with_a_previous_attempt_feeds_back_the_rejection() -> None:
    proposal = SqlGeneration(sql="SELECT revenue FROM sales", assumptions=[], explanation="x")
    provider = ScriptedProvider([structured_sql(proposal)])
    spec = QuerySpec(metric="revenue")
    previous = RetryAttempt(
        attempt=1,
        sql="SELECT revenue FROM saless",
        error_code="sql_unknown_table",
        error_message="Unknown table(s): saless.",
    )

    result = await SqlGenerator(provider).generate(
        "Total revenue",
        spec,
        dialect="sqlite",
        today="2026-08-31",
        schema_text="TABLE sales ...",
        previous_attempt=previous,
    )

    assert result == proposal
    system, user = provider.received[0]
    # Same rules and schema as the plain prompt — only the human turn changes.
    assert "sqlite" in system.content
    assert "TABLE sales" in system.content
    assert "SELECT revenue FROM saless" in user.content
    assert "Unknown table(s): saless." in user.content
    assert "previous query was rejected" in user.content.lower()


class FakeSchemaSource:
    """Serves a fixed, minimal schema without touching a database."""

    def __init__(self, dialect: str = "sqlite") -> None:
        self.discover_calls = 0
        table = TableInfo(
            name="sales",
            columns=[ColumnInfo(name="revenue", type="NUMERIC", nullable=False, primary_key=False)],
            primary_key=[],
            foreign_keys=[],
            unique_constraints=[],
            check_constraints=[],
            indexes=[],
        )
        self._schema = DatabaseSchema(dialect=dialect, tables=[table], relationships=[])

    def discover(self) -> DatabaseSchema:
        self.discover_calls += 1
        return self._schema

    def sample_rows(self, table_name: str, limit: int) -> TablePreview:
        raise NotImplementedError


def make_schema_service(dialect: str = "sqlite") -> tuple[SchemaService, FakeSchemaSource]:
    source = FakeSchemaSource(dialect)
    return SchemaService(source, source), source


async def test_pipeline_runs_intent_then_sql_and_merges_assumptions() -> None:
    spec = QuerySpec(metric="revenue", assumptions=["Assumed all regions"])
    proposal = SqlGeneration(
        sql="SELECT SUM(revenue) FROM sales",
        assumptions=["Used the full date range"],
        explanation="Total revenue.",
    )
    provider = ScriptedProvider(
        [structured_spec(spec), structured_sql(proposal, usage=TokenUsage(10, 5))],
        name="gemini",
        model="gemini-2.5-flash",
    )
    schema_service, source = make_schema_service()

    result = await TextToSqlPipeline(provider, schema_service).run("Total revenue")

    assert result.question == "Total revenue"
    assert result.query_spec == spec
    assert result.sql == "SELECT SUM(revenue) FROM sales"
    assert result.assumptions == ["Assumed all regions", "Used the full date range"]
    assert result.explanation == "Total revenue."
    assert (result.dialect, result.provider, result.model) == (
        "sqlite",
        "gemini",
        "gemini-2.5-flash",
    )
    assert result.intent_latency_ms >= 0
    assert result.sql_latency_ms >= 0
    assert result.total_latency_ms >= result.intent_latency_ms + result.sql_latency_ms - 0.5
    assert provider.calls == 2
    assert source.discover_calls == 1  # schema fetched once, reused for both stages


async def test_pipeline_sends_the_extracted_spec_into_sql_generation() -> None:
    spec = QuerySpec(metric="profit", dimensions=["category"])
    proposal = SqlGeneration(sql="SELECT 1", assumptions=[], explanation="x")
    provider = ScriptedProvider([structured_spec(spec), structured_sql(proposal)])

    schema_service, _ = make_schema_service()
    await TextToSqlPipeline(provider, schema_service).run("Profit by category")

    _, sql_user = provider.received[1]
    assert '"metric":"profit"' in sql_user.content.replace(" ", "")
    assert '"category"' in sql_user.content


def test_dataset_today_matches_the_seeded_datasets_last_day() -> None:
    assert DATASET_TODAY == "2026-08-31"
