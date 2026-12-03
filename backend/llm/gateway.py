"""The LLM gateway: retries, rate limiting and caching around any provider.

The gateway is itself an ``LLMProvider``, so callers cannot tell it apart from the
provider it wraps. Business logic never changes when the model or policy does.
"""

import asyncio
import hashlib
import json
import logging
import random
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, replace

from pydantic import BaseModel

from backend.llm.base import (
    LLMMessage,
    LLMProvider,
    LLMResponse,
    LLMStatus,
    StructuredResponse,
)
from backend.llm.cache import TTLCache
from backend.llm.errors import LLMError
from backend.llm.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GatewayPolicy:
    """How the gateway protects and speeds up calls."""

    max_retries: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    requests_per_minute: int = 0  # 0 = no client-side limit
    cache_size: int = 256  # 0 disables the cache
    cache_ttl_seconds: float = 3600.0
    cacheable: bool = True  # only deterministic (temperature 0) answers should be cached


class LLMGateway:
    """Wraps a provider with retry with backoff, request pacing and a response cache."""

    def __init__(
        self,
        provider: LLMProvider,
        policy: GatewayPolicy | None = None,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] | None = None,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._provider = provider
        self._policy = policy or GatewayPolicy()
        self._sleep = sleep
        self._jitter = jitter
        limiter_kwargs = {"clock": clock} if clock else {}
        self._limiter = RateLimiter(self._policy.requests_per_minute, sleep=sleep, **limiter_kwargs)
        cache_kwargs = {"clock": clock} if clock else {}
        self._cache = TTLCache(
            self._policy.cache_size if self._policy.cacheable else 0,
            self._policy.cache_ttl_seconds,
            **cache_kwargs,
        )

    @property
    def policy(self) -> GatewayPolicy:
        return self._policy

    @property
    def name(self) -> str:
        return self._provider.name

    @property
    def model(self) -> str:
        return self._provider.model

    def status(self) -> LLMStatus:
        return self._provider.status()

    async def generate(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        key = self._cache_key("text", messages)
        cached = self._cache.get(key)
        if isinstance(cached, LLMResponse):
            return replace(cached, cached=True, latency_ms=0.0)

        response = await self._call(lambda: self._provider.generate(messages))
        self._cache.set(key, response)
        self._log(response.usage, response.latency_ms, cached=False)
        return response

    async def generate_structured[T: BaseModel](
        self, messages: Sequence[LLMMessage], schema: type[T]
    ) -> StructuredResponse[T]:
        key = self._cache_key("structured", messages, schema)
        cached = self._cache.get(key)
        if isinstance(cached, tuple):
            payload, template = cached
            return replace(
                template, data=schema.model_validate_json(payload), cached=True, latency_ms=0.0
            )

        response = await self._call(lambda: self._provider.generate_structured(messages, schema))
        # Store the JSON, not the object, so a caller changing its copy cannot alter the cache.
        self._cache.set(key, (response.data.model_dump_json(), response))
        self._log(response.usage, response.latency_ms, cached=False)
        return response

    async def stream(self, messages: Sequence[LLMMessage]) -> AsyncIterator[str]:
        """Stream text. Retries only while nothing has been sent, never mid-answer."""
        attempt = 0
        while True:
            await self._limiter.acquire()
            started = False
            try:
                async for fragment in self._provider.stream(messages):
                    started = True
                    yield fragment
                return
            except LLMError as exc:
                if started or not await self._wait_before_retry(exc, attempt):
                    raise
                attempt += 1

    async def _call[R](self, operation: Callable[[], Awaitable[R]]) -> R:
        attempt = 0
        while True:
            await self._limiter.acquire()
            try:
                return await operation()
            except LLMError as exc:
                if not await self._wait_before_retry(exc, attempt):
                    raise
                attempt += 1

    async def _wait_before_retry(self, exc: LLMError, attempt: int) -> bool:
        """Sleep and return True if the call should be retried; return False to give up."""
        policy = self._policy
        if not exc.retryable or attempt >= policy.max_retries:
            return False
        if exc.retry_after is not None and exc.retry_after > policy.max_delay_seconds:
            # The provider wants a wait far longer than we are willing to hold a request.
            return False

        if exc.retry_after is not None:
            delay = exc.retry_after + 0.1
        else:
            delay = min(policy.max_delay_seconds, policy.base_delay_seconds * 2**attempt)
            # Jitter keeps concurrent callers from retrying at the same moment.
            delay *= 0.5 + self._jitter() / 2
        logger.warning(
            "llm call failed, retrying",
            extra={
                "provider": self.name,
                "error_code": exc.code,
                "attempt": attempt + 1,
                "delay_seconds": round(delay, 2),
            },
        )
        await self._sleep(delay)
        return True

    def _cache_key(
        self,
        kind: str,
        messages: Sequence[LLMMessage],
        schema: type[BaseModel] | None = None,
    ) -> str:
        payload = {
            "kind": kind,
            "provider": self.name,
            "model": self.model,
            "messages": [(m.role, m.content) for m in messages],
            "schema": schema.model_json_schema() if schema else None,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def _log(self, usage: object, latency_ms: float, *, cached: bool) -> None:
        logger.info(
            "llm call",
            extra={
                "provider": self.name,
                "model": self.model,
                "latency_ms": latency_ms,
                "cached": cached,
                "input_tokens": getattr(usage, "input_tokens", None),
                "output_tokens": getattr(usage, "output_tokens", None),
            },
        )
