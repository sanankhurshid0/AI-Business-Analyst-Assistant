"""Stage 4 of the pipeline: validate generated SQL and retry on failure.

Phase 8, Checkpoint 8D.

Wraps SQL generation (stage 3) with the Checkpoint 8A-8C validation chain — AST
parsing and the statement allow-list, schema validation, then ``EXPLAIN`` — and,
when a generated query is rejected, retries with the exact rejection fed back to
the model. The LLM is never shown its own past reasoning, only the concrete error;
no chain-of-thought is ever requested or stored, here or anywhere else in the
pipeline.

Semantics: one initial attempt plus up to ``max_retries`` further attempts (the
default, ``settings.sql_max_retries == 3``, allows up to 4 SQL-generation attempts
in total). If every attempt is rejected, the full retry history is raised in
``SqlValidationExhaustedError.details`` rather than silently discarded.
"""

from sqlalchemy import Engine

from backend.agents.sql_generator import SqlGenerator
from backend.schemas.query_spec import QuerySpec
from backend.schemas.schema_info import DatabaseSchema
from backend.schemas.sql_validation import RetryAttempt, ValidatedSql
from backend.sql_safety.ast_validator import parse_single_select
from backend.sql_safety.dialects import to_sqlglot_dialect
from backend.sql_safety.errors import SqlSafetyError, SqlValidationExhaustedError
from backend.sql_safety.explain_validator import run_explain
from backend.sql_safety.schema_validator import validate_schema


class SqlValidationPipeline:
    """Generates SQL and validates it, retrying with feedback until it passes or is exhausted."""

    def __init__(self, sql_generator: SqlGenerator, *, engine: Engine, max_retries: int) -> None:
        self._sql_generator = sql_generator
        self._engine = engine
        self._max_retries = max_retries

    async def run(
        self,
        question: str,
        query_spec: QuerySpec,
        *,
        dialect: str,
        today: str,
        schema_text: str,
        schema: DatabaseSchema,
    ) -> ValidatedSql:
        """Generate and validate SQL for ``question``, retrying on validation failure.

        Raises:
            SqlValidationExhaustedError: every attempt (1 initial + up to
                ``max_retries`` retries) was rejected. ``details["attempts"]`` holds
                the structured retry history.
        """
        to_sqlglot_dialect(dialect)
        retries: list[RetryAttempt] = []
        previous_attempt: RetryAttempt | None = None

        for attempt in range(1, self._max_retries + 2):
            proposal = await self._sql_generator.generate(
                question,
                query_spec,
                dialect=dialect,
                today=today,
                schema_text=schema_text,
                previous_attempt=previous_attempt,
            )
            try:
                statement = parse_single_select(proposal.sql, dialect=dialect)
                validate_schema(statement, schema=schema, dialect=dialect)
                run_explain(proposal.sql, engine=self._engine)
            except SqlSafetyError as exc:
                previous_attempt = RetryAttempt(
                    attempt=attempt,
                    sql=proposal.sql,
                    error_code=exc.code,
                    error_message=exc.message,
                )
                retries.append(previous_attempt)
                continue

            return ValidatedSql(
                sql=proposal.sql,
                assumptions=proposal.assumptions,
                explanation=proposal.explanation,
                attempts=attempt,
                retries=retries,
            )

        raise SqlValidationExhaustedError(
            "All SQL-generation attempts were rejected by validation.",
            details={"attempts": [r.model_dump() for r in retries]},
        )
