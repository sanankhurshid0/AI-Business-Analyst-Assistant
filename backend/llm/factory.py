"""Build the configured LLM provider, wrapped in the gateway."""

from backend.config import Settings
from backend.llm.base import LLMProvider
from backend.llm.errors import LLMConfigurationError
from backend.llm.gateway import GatewayPolicy, LLMGateway
from backend.llm.gemini import GeminiProvider
from backend.llm.ollama import OllamaProvider
from backend.llm.unconfigured import UnconfiguredProvider


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Create the provider chosen by ``LLM_PROVIDER``, protected by the gateway.

    Never raises for missing configuration: the application must still start, so a
    provider that cannot be built is replaced by one that explains why when it is used.
    """
    try:
        provider: LLMProvider = _build(settings)
    except LLMConfigurationError as exc:
        name = settings.llm_provider
        model = settings.gemini_model if name == "gemini" else settings.ollama_model
        provider = UnconfiguredProvider(name=name, model=model, reason=exc.message)

    policy = GatewayPolicy(
        max_retries=settings.llm_max_retries,
        requests_per_minute=settings.llm_requests_per_minute,
        cache_size=settings.llm_cache_size,
        cache_ttl_seconds=settings.llm_cache_ttl_seconds,
        cacheable=settings.llm_temperature == 0,
    )
    return LLMGateway(provider, policy)


def _build(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "gemini":
        return GeminiProvider.from_settings(settings)
    return OllamaProvider.from_settings(settings)
