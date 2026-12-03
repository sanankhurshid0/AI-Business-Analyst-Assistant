"""Unit tests for the gateway: retry with backoff, pacing and caching."""

import pytest
from pydantic import BaseModel

from backend.llm.base import LLMMessage, StructuredResponse, TokenUsage
from backend.llm.errors import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMUnavailableError,
)
from backend.llm.gateway import GatewayPolicy, LLMGateway
from tests.fakes import ScriptedProvider, reply

MESSAGES = [LLMMessage("system", "You are terse."), LLMMessage("user", "Hi")]


class Sleeper:
    """Records requested delays. Also moves a fake clock forward, like a real sleep would."""

    def __init__(self) -> None:
        self.delays: list[float] = []
        self.now = 0.0

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)
        self.now += seconds


def make_gateway(
    provider: ScriptedProvider, sleeper: Sleeper | None = None, **policy: object
) -> LLMGateway:
    return LLMGateway(
        provider,
        GatewayPolicy(**policy),  # type: ignore[arg-type]
        sleep=sleeper or Sleeper(),
        jitter=lambda: 1.0,  # no randomness: delay = base * 2**attempt
    )


class Answer(BaseModel):
    value: int


async def test_a_successful_call_is_passed_through() -> None:
    provider = ScriptedProvider([reply("hello")])

    response = await make_gateway(provider).generate(MESSAGES)

    assert response.text == "hello"
    assert not response.cached
    assert provider.received == [MESSAGES]


async def test_transient_errors_are_retried_with_exponential_backoff() -> None:
    sleeper = Sleeper()
    provider = ScriptedProvider([LLMUnavailableError("a"), LLMUnavailableError("b"), reply("ok")])

    response = await make_gateway(provider, sleeper).generate(MESSAGES)

    assert response.text == "ok"
    assert provider.calls == 3
    assert sleeper.delays == [1.0, 2.0]


async def test_the_servers_retry_delay_is_honoured() -> None:
    sleeper = Sleeper()
    provider = ScriptedProvider([LLMRateLimitError("slow down", retry_after=7.0), reply("ok")])

    await make_gateway(provider, sleeper).generate(MESSAGES)

    assert sleeper.delays == [pytest.approx(7.1)]


async def test_a_wait_longer_than_the_limit_is_not_retried() -> None:
    sleeper = Sleeper()
    provider = ScriptedProvider([LLMRateLimitError("daily quota", retry_after=3600.0)])

    with pytest.raises(LLMRateLimitError):
        await make_gateway(provider, sleeper, max_delay_seconds=30.0).generate(MESSAGES)

    assert provider.calls == 1
    assert sleeper.delays == []


async def test_gives_up_after_the_maximum_number_of_retries() -> None:
    errors = [LLMUnavailableError(str(i)) for i in range(10)]
    provider = ScriptedProvider(errors)

    with pytest.raises(LLMUnavailableError):
        await make_gateway(provider, max_retries=3).generate(MESSAGES)

    assert provider.calls == 4  # the first attempt plus three retries


async def test_errors_that_cannot_be_fixed_by_retrying_are_raised_at_once() -> None:
    sleeper = Sleeper()
    provider = ScriptedProvider([LLMConfigurationError("bad key")])

    with pytest.raises(LLMConfigurationError):
        await make_gateway(provider, sleeper).generate(MESSAGES)

    assert provider.calls == 1
    assert sleeper.delays == []


async def test_identical_requests_are_answered_from_the_cache() -> None:
    provider = ScriptedProvider([reply("first")])
    gateway = make_gateway(provider)

    first = await gateway.generate(MESSAGES)
    second = await gateway.generate(MESSAGES)

    assert provider.calls == 1
    assert (first.text, first.cached) == ("first", False)
    assert (second.text, second.cached, second.latency_ms) == ("first", True, 0.0)


async def test_different_requests_are_not_confused() -> None:
    provider = ScriptedProvider([reply("a"), reply("b")])
    gateway = make_gateway(provider)

    a = await gateway.generate([LLMMessage("user", "one")])
    b = await gateway.generate([LLMMessage("user", "two")])

    assert (a.text, b.text) == ("a", "b")
    assert provider.calls == 2


async def test_nothing_is_cached_when_answers_are_not_deterministic() -> None:
    provider = ScriptedProvider([reply("a"), reply("b")])
    gateway = make_gateway(provider, cacheable=False)

    await gateway.generate(MESSAGES)
    second = await gateway.generate(MESSAGES)

    assert provider.calls == 2
    assert second.text == "b"


async def test_failures_are_never_cached() -> None:
    provider = ScriptedProvider([LLMConfigurationError("x"), reply("ok")])
    gateway = make_gateway(provider)

    with pytest.raises(LLMConfigurationError):
        await gateway.generate(MESSAGES)

    assert (await gateway.generate(MESSAGES)).text == "ok"


def structured(value: int) -> StructuredResponse[Answer]:
    return StructuredResponse(
        data=Answer(value=value), provider="scripted", model="test-model", usage=TokenUsage(3, 4)
    )


async def test_structured_answers_are_cached_as_independent_copies() -> None:
    provider = ScriptedProvider([structured(7)])
    gateway = make_gateway(provider)

    first = await gateway.generate_structured(MESSAGES, Answer)
    first.data.value = 999  # a caller changing its copy must not alter the cache
    second = await gateway.generate_structured(MESSAGES, Answer)

    assert provider.calls == 1
    assert second.data.value == 7
    assert second.cached
    assert second.usage == TokenUsage(3, 4)


async def test_the_requested_structure_is_part_of_the_cache_key() -> None:
    class Other(BaseModel):
        value: int

    provider = ScriptedProvider([structured(1), structured(2)])
    gateway = make_gateway(provider)

    await gateway.generate_structured(MESSAGES, Answer)
    await gateway.generate_structured(MESSAGES, Other)

    assert provider.calls == 2


async def test_streaming_yields_fragments_in_order() -> None:
    provider = ScriptedProvider(streams=[["Hel", "lo"]])

    fragments = [f async for f in make_gateway(provider).stream(MESSAGES)]

    assert fragments == ["Hel", "lo"]


async def test_a_stream_that_fails_before_any_output_is_retried() -> None:
    sleeper = Sleeper()
    provider = ScriptedProvider(streams=[[LLMUnavailableError("down")], ["ok"]])

    fragments = [f async for f in make_gateway(provider, sleeper).stream(MESSAGES)]

    assert fragments == ["ok"]
    assert sleeper.delays == [1.0]


async def test_a_stream_that_fails_midway_is_not_retried() -> None:
    provider = ScriptedProvider(streams=[["par", LLMUnavailableError("cut off")], ["again"]])
    received: list[str] = []

    with pytest.raises(LLMUnavailableError):
        async for fragment in make_gateway(provider).stream(MESSAGES):
            received.append(fragment)

    assert received == ["par"]
    assert provider.calls == 1


async def test_requests_are_paced_by_the_rate_limit() -> None:
    sleeper = Sleeper()
    gateway = LLMGateway(
        ScriptedProvider([reply("a"), reply("b"), reply("c")]),
        GatewayPolicy(requests_per_minute=2, cache_size=0),
        sleep=sleeper,
        clock=lambda: sleeper.now,
    )

    for i in range(3):
        await gateway.generate([LLMMessage("user", str(i))])

    assert sleeper.delays == [60.0]


def test_the_gateway_reports_the_wrapped_provider() -> None:
    gateway = make_gateway(ScriptedProvider(name="gemini", model="gemini-2.5-flash"))

    assert (gateway.name, gateway.model) == ("gemini", "gemini-2.5-flash")
    assert gateway.status().configured
