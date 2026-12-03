"""Shared implementation of ``LLMProvider`` on top of a LangChain chat model.

LangChain is used here, and only here, for what it is good at: model integrations,
message handling and structured output. The application's own orchestration stays in
plain Python and never sees LangChain types.
"""

import time
from collections.abc import AsyncIterator, Sequence
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from backend.llm.base import LLMMessage, LLMResponse, LLMStatus, StructuredResponse, TokenUsage
from backend.llm.errors import LLMError, LLMOutputError


class LangChainProvider:
    """Base class for providers backed by a LangChain ``BaseChatModel``.

    Subclasses supply the chat model and translate SDK exceptions (``_translate``).
    """

    def __init__(self, *, name: str, model: str, chat_model: BaseChatModel) -> None:
        self._name = name
        self._model = model
        self._chat_model = chat_model

    @property
    def name(self) -> str:
        return self._name

    @property
    def model(self) -> str:
        return self._model

    def status(self) -> LLMStatus:
        return LLMStatus(provider=self._name, model=self._model, configured=True)

    def _translate(self, exc: Exception) -> LLMError:
        raise NotImplementedError

    async def generate(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        started = time.perf_counter()
        try:
            reply = await self._chat_model.ainvoke(_to_langchain(messages))
        except Exception as exc:
            raise self._translate(exc) from exc
        return LLMResponse(
            text=_text_of(reply),
            provider=self._name,
            model=self._model,
            usage=_usage_of(reply),
            latency_ms=_elapsed_ms(started),
        )

    async def generate_structured[T: BaseModel](
        self, messages: Sequence[LLMMessage], schema: type[T]
    ) -> StructuredResponse[T]:
        started = time.perf_counter()
        runnable = self._chat_model.with_structured_output(schema, include_raw=True)
        try:
            output: Any = await runnable.ainvoke(_to_langchain(messages))
        except Exception as exc:
            raise self._translate(exc) from exc

        parsed = output.get("parsed")
        raw = output.get("raw")
        if output.get("parsing_error") is not None or parsed is None:
            raise LLMOutputError(
                f"The {self._name} model did not return the requested structure "
                f"({schema.__name__})."
            )
        if not isinstance(parsed, schema):
            try:
                parsed = schema.model_validate(parsed)
            except ValidationError as exc:
                raise LLMOutputError(
                    f"The {self._name} answer does not match {schema.__name__}."
                ) from exc
        return StructuredResponse(
            data=parsed,
            provider=self._name,
            model=self._model,
            usage=_usage_of(raw) if isinstance(raw, AIMessage) else None,
            latency_ms=_elapsed_ms(started),
        )

    async def stream(self, messages: Sequence[LLMMessage]) -> AsyncIterator[str]:
        try:
            async for chunk in self._chat_model.astream(_to_langchain(messages)):
                text = _text_of(chunk)
                if text:
                    yield text
        except Exception as exc:
            raise self._translate(exc) from exc


def _to_langchain(messages: Sequence[LLMMessage]) -> list[BaseMessage]:
    converted: list[BaseMessage] = []
    for message in messages:
        if message.role == "system":
            converted.append(SystemMessage(content=message.content))
        elif message.role == "user":
            converted.append(HumanMessage(content=message.content))
        else:
            converted.append(AIMessage(content=message.content))
    return converted


def _text_of(message: BaseMessage) -> str:
    """The visible answer only. Reasoning blocks, if a model emits any, are dropped."""
    return str(message.text)


def _usage_of(message: BaseMessage | None) -> TokenUsage | None:
    usage = getattr(message, "usage_metadata", None)
    if not usage:
        return None
    return TokenUsage(
        input_tokens=int(usage.get("input_tokens", 0)),
        output_tokens=int(usage.get("output_tokens", 0)),
    )


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)
