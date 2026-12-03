"""Test doubles for the LLM layer. No network, no SDK calls."""

from collections.abc import AsyncIterator, Sequence
from typing import Any

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, Field, ValidationError

from backend.llm.base import LLMMessage, LLMResponse, LLMStatus, StructuredResponse, TokenUsage
from backend.llm.errors import LLMError


class FakeChatModel(BaseChatModel):
    """A LangChain chat model that replays scripted replies.

    ``replies`` items are text, a list of content blocks, or an exception to raise.
    ``structured`` is the payload returned by ``with_structured_output``.
    """

    replies: list[Any] = Field(default_factory=list)
    stream_pieces: list[Any] = Field(default_factory=list)
    structured: Any = None
    usage: dict[str, int] | None = None
    received: list[list[BaseMessage]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.received.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        message = AIMessage(content=reply, usage_metadata=self.usage)
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        self.received.append(list(messages))
        for piece in self.stream_pieces:
            if isinstance(piece, BaseException):
                raise piece
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))

    def with_structured_output(
        self, schema: Any, *, include_raw: bool = False, **kwargs: Any
    ) -> Runnable[Any, Any]:
        def run(messages: Any) -> dict[str, Any]:
            self.received.append(list(messages))
            if isinstance(self.structured, BaseException):
                raise self.structured
            raw = AIMessage(content="", usage_metadata=self.usage)
            try:
                parsed: Any = schema.model_validate(self.structured)
                error: Exception | None = None
            except ValidationError as exc:
                parsed, error = None, exc
            return {"raw": raw, "parsed": parsed, "parsing_error": error}

        return RunnableLambda(run)


class ScriptedProvider:
    """An ``LLMProvider`` that replays scripted results and counts calls."""

    def __init__(
        self,
        results: Sequence[LLMResponse | StructuredResponse[Any] | LLMError] = (),
        streams: Sequence[Sequence[str | LLMError]] = (),
        *,
        name: str = "scripted",
        model: str = "test-model",
        configured: bool = True,
    ) -> None:
        self._results = list(results)
        self._streams = [list(stream) for stream in streams]
        self._name = name
        self._model = model
        self._configured = configured
        self.calls = 0
        self.received: list[list[LLMMessage]] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def model(self) -> str:
        return self._model

    def status(self) -> LLMStatus:
        return LLMStatus(provider=self._name, model=self._model, configured=self._configured)

    def _next(self, messages: Sequence[LLMMessage]) -> Any:
        self.calls += 1
        self.received.append(list(messages))
        result = self._results.pop(0)
        if isinstance(result, LLMError):
            raise result
        return result

    async def generate(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        result: LLMResponse = self._next(messages)
        return result

    async def generate_structured[T: BaseModel](
        self, messages: Sequence[LLMMessage], schema: type[T]
    ) -> StructuredResponse[T]:
        result: StructuredResponse[T] = self._next(messages)
        return result

    async def stream(self, messages: Sequence[LLMMessage]) -> AsyncIterator[str]:
        self.calls += 1
        self.received.append(list(messages))
        for item in self._streams.pop(0):
            if isinstance(item, LLMError):
                raise item
            yield item


def reply(text: str = "OK", *, usage: TokenUsage | None = None) -> LLMResponse:
    """A canned plain-text response."""
    return LLMResponse(text=text, provider="scripted", model="test-model", usage=usage)
