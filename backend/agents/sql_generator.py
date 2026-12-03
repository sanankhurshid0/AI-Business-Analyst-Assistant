"""Stage 3 of the pipeline: propose SQL for a question, guided by its ``QuerySpec``.

The proposal is not validated or executed here — that is the SQL safety pipeline
built in Phase 8. This stage only asks the model for a single structured answer.

When a previous attempt was rejected by validation (Checkpoint 8D), the concrete
rejection reason is fed back in the retry prompt — never the model's own past
reasoning, since none is ever requested or stored.
"""

from backend.llm.base import LLMProvider
from backend.prompts import get_prompt
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_generation import SqlGeneration
from backend.schemas.sql_validation import RetryAttempt


class SqlGenerator:
    """Proposes one read-only SQL query for a question."""

    def __init__(self, llm: LLMProvider) -> None:
        self._llm = llm

    async def generate(
        self,
        question: str,
        query_spec: QuerySpec,
        *,
        dialect: str,
        today: str,
        schema_text: str,
        previous_attempt: RetryAttempt | None = None,
    ) -> SqlGeneration:
        if previous_attempt is None:
            messages = get_prompt("sql_generation").render(
                dialect=dialect,
                today=today,
                schema=schema_text,
                question=question,
                query_spec=query_spec.model_dump_json(),
            )
        else:
            messages = get_prompt("sql_generation_retry").render(
                dialect=dialect,
                today=today,
                schema=schema_text,
                question=question,
                query_spec=query_spec.model_dump_json(),
                previous_sql=previous_attempt.sql,
                error_message=previous_attempt.error_message,
            )
        response = await self._llm.generate_structured(messages, SqlGeneration)
        return response.data
