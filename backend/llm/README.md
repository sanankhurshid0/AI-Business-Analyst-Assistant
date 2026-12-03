# backend/llm

Provider-agnostic LLM gateway. See `docs/llm-gateway.md`.

| File | Purpose |
|---|---|
| `base.py` | `LLMProvider` interface, message and response types. |
| `gateway.py` | `LLMGateway`: retry with backoff, request pacing, response cache. |
| `langchain_provider.py` | Shared implementation on a LangChain chat model. |
| `gemini.py`, `ollama.py` | The two adapters. |
| `unconfigured.py` | Explains what is missing when a provider cannot be built. |
| `factory.py` | Builds the provider chosen by `LLM_PROVIDER`. |
| `errors.py` | `LLMError` hierarchy and classification of SDK exceptions. |
| `cache.py`, `rate_limiter.py` | Building blocks used by the gateway. |
| `__main__.py` | `python -m backend.llm status|check|ask|sql`. |

**Status:** Implemented in Phase 6.
