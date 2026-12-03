"""Unit tests for the LangChain-backed providers, using a scripted fake chat model."""

import pytest
from ollama import ResponseError
from pydantic import BaseModel

from backend.llm.base import LLMMessage, TokenUsage
from backend.llm.errors import (
    LLMConfigurationError,
    LLMOutputError,
    LLMRateLimitError,
    LLMUnavailableError,
)
from backend.llm.gemini import GeminiProvider
from backend.llm.ollama import OllamaProvider
from tests.fakes import FakeChatModel

MESSAGES = [
    LLMMessage("system", "Be brief."),
    LLMMessage("user", "Hi"),
    LLMMessage("assistant", "Hello"),
    LLMMessage("user", "Again"),
]


class Point(BaseModel):
    x: int
    y: int


def gemini(model: FakeChatModel) -> GeminiProvider:
    return GeminiProvider(model="gemini-2.5-flash", chat_model=model)


async def test_generate_returns_text_usage_and_identity() -> None:
    fake = FakeChatModel(
        replies=["Hello there"],
        usage={"input_tokens": 12, "output_tokens": 3, "total_tokens": 15},
    )

    response = await gemini(fake).generate(MESSAGES)

    assert response.text == "Hello there"
    assert (response.provider, response.model) == ("gemini", "gemini-2.5-flash")
    assert response.usage == TokenUsage(12, 3)
    assert response.latency_ms >= 0
    assert not response.cached


async def test_messages_are_sent_with_the_right_roles_in_order() -> None:
    fake = FakeChatModel(replies=["ok"])

    await gemini(fake).generate(MESSAGES)

    sent = fake.received[0]
    assert [(m.type, m.content) for m in sent] == [
        ("system", "Be brief."),
        ("human", "Hi"),
        ("ai", "Hello"),
        ("human", "Again"),
    ]


async def test_reasoning_blocks_are_never_returned() -> None:
    blocks = [
        {"type": "reasoning", "reasoning": "private thoughts"},
        {"type": "text", "text": "The answer."},
    ]
    fake = FakeChatModel(replies=[blocks])

    response = await gemini(fake).generate(MESSAGES)

    assert response.text == "The answer."
    assert "private" not in response.text


async def test_structured_output_is_parsed_into_the_schema() -> None:
    fake = FakeChatModel(
        structured={"x": 1, "y": 2},
        usage={"input_tokens": 5, "output_tokens": 6, "total_tokens": 11},
    )

    response = await gemini(fake).generate_structured(MESSAGES, Point)

    assert response.data == Point(x=1, y=2)
    assert response.usage == TokenUsage(5, 6)
    assert response.provider == "gemini"


async def test_an_answer_that_does_not_match_the_schema_is_an_output_error() -> None:
    fake = FakeChatModel(structured={"x": "not a number"})

    with pytest.raises(LLMOutputError, match="Point"):
        await gemini(fake).generate_structured(MESSAGES, Point)


async def test_stream_yields_text_fragments() -> None:
    fake = FakeChatModel(stream_pieces=["Hel", "", "lo"])

    fragments = [f async for f in gemini(fake).stream(MESSAGES)]

    assert fragments == ["Hel", "lo"]  # empty fragments are skipped


@pytest.mark.parametrize("call", ["generate", "structured", "stream"])
async def test_sdk_errors_are_translated_in_every_call_style(call: str) -> None:
    boom = ConnectionError("Failed to connect")
    fake = FakeChatModel(replies=[boom], structured=boom, stream_pieces=[boom])
    provider = OllamaProvider(model="llama3.2", base_url="http://localhost:11434", chat_model=fake)

    with pytest.raises(LLMUnavailableError, match="localhost:11434"):
        if call == "generate":
            await provider.generate(MESSAGES)
        elif call == "structured":
            await provider.generate_structured(MESSAGES, Point)
        else:
            _ = [f async for f in provider.stream(MESSAGES)]


async def test_a_stream_failing_midway_raises_a_translated_error() -> None:
    fake = FakeChatModel(stream_pieces=["par", TimeoutError("cut")])
    received: list[str] = []

    with pytest.raises(LLMUnavailableError):
        async for fragment in gemini(fake).stream(MESSAGES):
            received.append(fragment)

    assert received == ["par"]


async def test_rate_limits_keep_their_retry_delay() -> None:
    fake = FakeChatModel(replies=[RuntimeError("429 Too many requests. Please retry in 3s.")])

    with pytest.raises(LLMRateLimitError) as info:
        await gemini(fake).generate(MESSAGES)

    assert info.value.retry_after == 3.0


async def test_ollama_model_not_found_explains_how_to_pull_it() -> None:
    fake = FakeChatModel(replies=[ResponseError("model 'llama3.2' not found", 404)])
    provider = OllamaProvider(model="llama3.2", base_url="http://x", chat_model=fake)

    with pytest.raises(LLMConfigurationError, match=r"ollama pull llama3\.2"):
        await provider.generate(MESSAGES)


def test_status_reports_a_configured_provider() -> None:
    status = gemini(FakeChatModel()).status()

    assert (status.provider, status.model, status.configured) == (
        "gemini",
        "gemini-2.5-flash",
        True,
    )
