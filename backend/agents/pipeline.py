"""Text-to-SQL pipeline: schema retrieval, intent extraction, then SQL generation.

Combines pipeline stages 1 through 3. Validation and retry (stage 4) and execution
(stage 5) are built in Phase 8; this pipeline only proposes a query.
"""

import time

from backend.agents.intent import IntentExtractor
from backend.agents.sql_generator import SqlGenerator
from backend.database.seeding.generator import SeedConfig
from backend.llm.base import LLMProvider
from backend.schemas.text_to_sql import TextToSqlResponse
from backend.services.schema_service import SchemaService

# Relative dates ("this month", "last quarter") resolve against the dataset's last day,
# not the system clock, so demos and the evaluation suite stay reproducible. See
# datasets/PATTERNS.md and the assumptions in docs/architecture.md.
DATASET_TODAY = SeedConfig().end_date.isoformat()


class TextToSqlPipeline:
    """Runs intent extraction and SQL generation against the live database schema."""

    def __init__(self, llm: LLMProvider, schema_service: SchemaService) -> None:
        self._llm = llm
        self._intent = IntentExtractor(llm)
        self._sql = SqlGenerator(llm)
        self._schema_service = schema_service

    async def run(self, question: str) -> TextToSqlResponse:
        schema = self._schema_service.get_schema()
        schema_text = self._schema_service.prompt_context()

        started = time.perf_counter()
        query_spec = await self._intent.extract(question, schema_text)
        after_intent = time.perf_counter()

        proposal = await self._sql.generate(
            question,
            query_spec,
            dialect=schema.dialect,
            today=DATASET_TODAY,
            schema_text=schema_text,
        )
        finished = time.perf_counter()

        return TextToSqlResponse(
            question=question,
            query_spec=query_spec,
            sql=proposal.sql,
            assumptions=[*query_spec.assumptions, *proposal.assumptions],
            explanation=proposal.explanation,
            dialect=schema.dialect,
            provider=self._llm.name,
            model=self._llm.model,
            intent_latency_ms=round((after_intent - started) * 1000, 1),
            sql_latency_ms=round((finished - after_intent) * 1000, 1),
            total_latency_ms=round((finished - started) * 1000, 1),
        )
