"""Full question-to-rows flow: intent, schema, validated SQL, then safe execution.

Phase 8, Checkpoint 8F. This ties together stages already built in earlier phases
and checkpoints — it does not reimplement any of them:

- Stage 1 (``IntentExtractor``) and stage 2 (the live schema, via ``SchemaService``)
  are unchanged from Phase 7.
- Stage 4 (``SqlValidationPipeline``, Checkpoint 8D) generates and validates SQL,
  retrying with feedback on failure, exactly as it does standalone.
- Stage 5 (``execute_read_only``, Checkpoint 8E) runs the already-validated SQL
  read-only, exactly as it does standalone.

Backing ``SqlValidationPipeline`` by the dedicated read-only engine (rather than the
application's normal, writable one) means its ``EXPLAIN`` step and the later
execution both run under the same database-level write-rejection as Checkpoint 8E
— a second, independent safety layer on top of the Checkpoint 8A statement
allow-list, not a replacement for it.

``execute_read_only`` is a synchronous, blocking database call (Checkpoint 8E does
not define an async version), so it is run via ``asyncio.to_thread`` rather than
awaited directly — otherwise it would block the event loop for up to
``timeout_seconds`` on every request, not just the one being served. The ``EXPLAIN``
call inside ``SqlValidationPipeline.run`` (Checkpoint 8D) is similarly synchronous
but is not wrapped here, since that would mean reaching into and changing 8D's own
method rather than just how this module calls it; see the module's README for this
as a known limitation.
"""

import asyncio
import time

from sqlalchemy import Engine

from backend.agents.intent import IntentExtractor
from backend.agents.pipeline import DATASET_TODAY
from backend.agents.sql_generator import SqlGenerator
from backend.agents.sql_validation import SqlValidationPipeline
from backend.llm.base import LLMProvider
from backend.schemas.text_to_sql import SqlExecuteResponse
from backend.services.schema_service import SchemaService
from backend.sql_safety.read_only_engine import execute_read_only


class SqlExecutionPipeline:
    """Runs intent extraction, validated SQL generation, and safe execution."""

    def __init__(
        self,
        llm: LLMProvider,
        schema_service: SchemaService,
        *,
        engine: Engine,
        max_retries: int,
        row_limit: int,
        timeout_seconds: float,
    ) -> None:
        self._llm = llm
        self._intent = IntentExtractor(llm)
        self._validation = SqlValidationPipeline(
            SqlGenerator(llm), engine=engine, max_retries=max_retries
        )
        self._schema_service = schema_service
        self._engine = engine
        self._row_limit = row_limit
        self._timeout_seconds = timeout_seconds

    async def run(self, question: str) -> SqlExecuteResponse:
        schema = self._schema_service.get_schema()
        schema_text = self._schema_service.prompt_context()

        started = time.perf_counter()
        query_spec = await self._intent.extract(question, schema_text)
        after_intent = time.perf_counter()

        validated = await self._validation.run(
            question,
            query_spec,
            dialect=schema.dialect,
            today=DATASET_TODAY,
            schema_text=schema_text,
            schema=schema,
        )
        after_validation = time.perf_counter()

        result = await asyncio.to_thread(
            execute_read_only,
            validated.sql,
            engine=self._engine,
            row_limit=self._row_limit,
            timeout_seconds=self._timeout_seconds,
        )
        finished = time.perf_counter()

        return SqlExecuteResponse(
            question=question,
            query_spec=query_spec,
            sql=validated.sql,
            assumptions=[*query_spec.assumptions, *validated.assumptions],
            explanation=validated.explanation,
            attempts=validated.attempts,
            retries=validated.retries,
            dialect=schema.dialect,
            provider=self._llm.name,
            model=self._llm.model,
            result=result,
            intent_latency_ms=round((after_intent - started) * 1000, 1),
            validation_latency_ms=round((after_validation - after_intent) * 1000, 1),
            execution_latency_ms=round((finished - after_validation) * 1000, 1),
            total_latency_ms=round((finished - started) * 1000, 1),
        )
