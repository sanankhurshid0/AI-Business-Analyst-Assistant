"""LLM error types and classification of provider exceptions.

Every failure that leaves the ``llm`` package is an ``LLMError``. It is also an
``AppError``, so the API turns it into the standard JSON error envelope with a
suitable status code. ``retryable`` tells the gateway whether trying again can help.
"""

import re
from collections.abc import Iterator
from typing import Any

from backend.core.exceptions import AppError

_MAX_CHAIN_DEPTH = 6


class LLMError(AppError):
    """Base class for LLM failures."""

    status_code = 502
    code = "llm_error"
    retryable = False

    def __init__(
        self,
        message: str,
        *,
        retry_after: float | None = None,
        details: Any | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.retry_after = retry_after


class LLMConfigurationError(LLMError):
    """The provider is missing configuration (API key, model, package) or rejected it."""

    status_code = 503
    code = "llm_not_configured"


class LLMRateLimitError(LLMError):
    """The provider's quota or rate limit was hit. Retrying after a delay can help."""

    status_code = 429
    code = "llm_rate_limited"
    retryable = True


class LLMUnavailableError(LLMError):
    """The provider could not be reached, timed out, or had a server error."""

    status_code = 503
    code = "llm_unavailable"
    retryable = True


class LLMRequestError(LLMError):
    """The provider rejected the request itself. Retrying the same request will not help."""

    code = "llm_request_rejected"


class LLMOutputError(LLMError):
    """The model answered, but not in the requested structure."""

    code = "llm_invalid_output"


def classify_exception(
    exc: BaseException, *, provider: str, model: str, base_url: str | None = None
) -> LLMError:
    """Translate an exception raised by a provider SDK into an ``LLMError``."""
    if isinstance(exc, LLMError):
        return exc

    chain = list(_chain(exc))
    status = _status_code(chain)
    text = " ".join(str(item) for item in chain).lower()
    names = {cls.__name__ for item in chain for cls in type(item).__mro__}
    label = f"{provider} model '{model}'"

    if (
        status == 429
        or "resource_exhausted" in text
        or "ResourceExhausted" in names
        or re.search(r"\b429\b", text)
    ):
        retry_after = _retry_after(chain)
        message = f"The {provider} rate limit or quota was reached."
        if retry_after is not None:
            message += f" Retry in about {retry_after:.0f} seconds."
        return LLMRateLimitError(message, retry_after=retry_after)

    if (
        status in (401, 403)
        or "api key not valid" in text
        or "api_key_invalid" in text
        or "permission_denied" in text
    ):
        return LLMConfigurationError(f"The {provider} API key was rejected. Check its value.")

    if status == 404 or ("not found" in text and "model" in text):
        hint = f" Run: ollama pull {model}" if provider == "ollama" else ""
        return LLMConfigurationError(f"The {label} was not found.{hint}")

    if names & {"ConnectError", "ConnectTimeout", "ConnectionError", "ConnectionRefusedError"}:
        where = f" at {base_url}" if base_url else ""
        return LLMUnavailableError(f"Cannot reach {provider}{where}. Is it running?")

    if status in (408, 500, 502, 503, 504) or any("Timeout" in name for name in names):
        return LLMUnavailableError(f"The {provider} service is unavailable or timed out.")

    if status == 400:
        return LLMRequestError(f"The {label} rejected the request.")

    return LLMError(f"The {provider} call failed ({type(exc).__name__}).")


def _chain(exc: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(seen) < _MAX_CHAIN_DEPTH:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _status_code(chain: list[BaseException]) -> int | None:
    for item in chain:
        for attribute in ("code", "status_code"):
            value = getattr(item, attribute, None)
            if isinstance(value, int) and 100 <= value < 600:
                return value
    return None


_RETRY_IN_TEXT = re.compile(r"retry in (\d+(?:\.\d+)?)s", re.IGNORECASE)


def _retry_after(chain: list[BaseException]) -> float | None:
    """Find the server's suggested wait, from structured details or the message text."""
    for item in chain:
        delay = _find_retry_delay(getattr(item, "details", None))
        if delay is not None:
            return delay
        match = _RETRY_IN_TEXT.search(str(item))
        if match:
            return float(match.group(1))
    return None


def _find_retry_delay(value: Any) -> float | None:
    """Look for a Google RPC ``retryDelay`` such as ``"49s"`` anywhere in ``value``."""
    if isinstance(value, dict):
        raw = value.get("retryDelay")
        if isinstance(raw, str) and raw.endswith("s"):
            try:
                return float(raw[:-1])
            except ValueError:
                return None
        return next((d for v in value.values() if (d := _find_retry_delay(v)) is not None), None)
    if isinstance(value, list):
        return next((d for v in value if (d := _find_retry_delay(v)) is not None), None)
    return None
