"""Stage 1 of the pipeline: extract a structured ``QuerySpec`` from a question."""

from backend.llm.base import LLMProvider
from backend.prompts import get_prompt
from backend.schemas.query_spec import QuerySpec


class IntentExtractor:
    """Turns a natural-language question into a ``QuerySpec``, grounded in the schema."""

    def __init__(self, llm: LLMProvider) -> None:
        self._llm = llm

    async def extract(self, question: str, schema_text: str) -> QuerySpec:
        messages = get_prompt("intent_extraction").render(schema=schema_text, question=question)
        response = await self._llm.generate_structured(messages, QuerySpec)
        return response.data
