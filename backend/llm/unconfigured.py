"""A provider that explains why it cannot be used.

The application must start without an API key so the rest of it (schema explorer,
health check) keeps working. Calling the model then fails with a clear message.
"""

from collections.abc import AsyncIterator, Sequence

from pydantic import BaseModel

from backend.llm.base import LLMMessage, LLMResponse, LLMStatus, StructuredResponse
from backend.llm.errors import LLMConfigurationError


class UnconfiguredProvider:
    """Stands in for a provider that could not be created."""

    def __init__(self, *, name: str, model: str, reason: str) -> None:
        self._name = name
        self._model = model
        self._reason = reason

    @property
    def name(self) -> str:
        return self._name

    @property
    def model(self) -> str:
        return self._model

    def status(self) -> LLMStatus:
        return LLMStatus(
            provider=self._name, model=self._model, configured=False, detail=self._reason
        )

    async def generate(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        raise LLMConfigurationError(self._reason)

    async def generate_structured[T: BaseModel](
        self, messages: Sequence[LLMMessage], schema: type[T]
    ) -> StructuredResponse[T]:
        raise LLMConfigurationError(self._reason)

    async def stream(self, messages: Sequence[LLMMessage]) -> AsyncIterator[str]:
        raise LLMConfigurationError(self._reason)
        yield ""  # Unreachable: makes this an async generator, like the real providers.
