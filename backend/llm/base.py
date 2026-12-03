"""Provider-independent LLM types and the interface every provider implements.

The rest of the application depends only on this module. Nothing outside the ``llm``
package needs to know which model or SDK is behind an ``LLMProvider``.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class LLMMessage:
    """One message of a conversation."""

    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Tokens used by one call, when the provider reports them."""

    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """A plain-text answer."""

    text: str
    provider: str
    model: str
    usage: TokenUsage | None = None
    latency_ms: float = 0.0
    cached: bool = False


@dataclass(frozen=True, slots=True)
class StructuredResponse[T: BaseModel]:
    """An answer parsed into a Pydantic model."""

    data: T
    provider: str
    model: str
    usage: TokenUsage | None = None
    latency_ms: float = 0.0
    cached: bool = False


@dataclass(frozen=True, slots=True)
class LLMStatus:
    """Whether a provider is ready to be called. Never includes secrets."""

    provider: str
    model: str
    configured: bool
    detail: str | None = None


class LLMProvider(Protocol):
    """What the application needs from a language model."""

    @property
    def name(self) -> str: ...

    @property
    def model(self) -> str: ...

    def status(self) -> LLMStatus: ...

    async def generate(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        """Return the model's full text answer."""
        ...

    async def generate_structured[T: BaseModel](
        self, messages: Sequence[LLMMessage], schema: type[T]
    ) -> StructuredResponse[T]:
        """Return an answer parsed into ``schema``, or raise ``LLMOutputError``."""
        ...

    def stream(self, messages: Sequence[LLMMessage]) -> AsyncIterator[str]:
        """Yield the answer as text fragments as they are produced."""
        ...
