# LLM gateway

The application talks to language models through one interface, `LLMProvider`. Which
model sits behind it is a configuration choice, not a code change.

```
            application code (agents, services, API)
                            │  depends only on LLMProvider
                    ┌───────▼────────┐
                    │   LLMGateway   │  retry with backoff · request pacing · response cache
                    └───────┬────────┘
             ┌──────────────┼───────────────┐
      GeminiProvider   OllamaProvider   UnconfiguredProvider
             └──────┬───────┘             (explains what is missing)
            LangChainProvider  ──►  LangChain chat model (Gemini or Ollama SDK)
```

## The interface

| Method | Purpose |
|---|---|
| `generate(messages)` | Full text answer, with token usage and latency. |
| `generate_structured(messages, schema)` | Answer parsed into a Pydantic model, or `LLMOutputError`. |
| `stream(messages)` | Text fragments as they are produced. |
| `status()` | Provider, model and whether it is configured. Makes no model call. |

Messages are plain `LLMMessage(role, content)` objects. LangChain types never leave the
`llm` package.

## Where LangChain is used

Only inside `LangChainProvider`: model integrations, message conversion and structured
output (`with_structured_output`). Prompt templates use `ChatPromptTemplate`. The
orchestration that will call all of this (Phase 7 onward) is explicit Python, so each stage
can be tested and evaluated on its own.

## Configuration

Set in `.env` (see `.env.example`). Changing the provider needs no code change.

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `gemini` | `gemini` or `ollama` |
| `LLM_TEMPERATURE` | `0` | 0 gives repeatable answers, and only those are cached |
| `LLM_TIMEOUT_SECONDS` | `60` | Per-call timeout |
| `LLM_MAX_RETRIES` | `3` | Retries for transient failures |
| `LLM_REQUESTS_PER_MINUTE` | `0` | Client-side pacing; 0 means none |
| `LLM_CACHE_SIZE` / `LLM_CACHE_TTL_SECONDS` | `256` / `3600` | Response cache; size 0 disables it |
| `GEMINI_API_KEY` | (empty) | Secret. Never logged, never returned by the API. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Any Gemini model name |
| `GEMINI_THINKING_BUDGET` | `0` | 0 turns model "thinking" off; empty uses the model default |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `http://localhost:11434` / `llama3.2` | Local model |
| `OLLAMA_REASONING` | (empty) | Set `false` for Qwen 3 or DeepSeek-R1 distills |

The application starts without a key. Calling the model then fails with
`llm_not_configured` and a message saying what to set.

## Protection around every call

- **Retry with exponential backoff and jitter** for rate limits, timeouts and server
  errors. A wait suggested by the provider (`retryDelay`) is honoured. A suggested wait
  longer than 30 seconds (such as a spent daily quota) is not retried. Bad keys, missing
  models and rejected requests are never retried. The SDKs' own retries are switched off,
  so there is exactly one retry policy.
- **Streaming** retries only while nothing has been sent, never in the middle of an answer.
- **Request pacing** (`LLM_REQUESTS_PER_MINUTE`) makes callers wait instead of hitting a
  429, which matters for the 50-question evaluation on a free tier.
- **Response cache** keyed by provider, model, messages and requested structure. Only
  successes are cached, only at temperature 0, and structured answers are stored as JSON so
  no caller can change a shared object. Repeated evaluation runs cost no quota.

## Errors

Every failure is an `LLMError`, which is also an `AppError`, so the API returns the standard
envelope.

| Error | HTTP | Retried | Typical cause |
|---|---|---|---|
| `llm_not_configured` | 503 | no | No key, key rejected, model not found, package missing |
| `llm_rate_limited` | 429 | yes | Quota or requests-per-minute limit |
| `llm_unavailable` | 503 | yes | Timeout, server error, Ollama not running |
| `llm_request_rejected` | 502 | no | The provider rejected the request |
| `llm_invalid_output` | 502 | no | The answer did not match the requested structure |
| `llm_error` | 502 | no | Anything else |

## Auditable output, no reasoning

Structured answers contain only `sql`, `assumptions` and a short `explanation`
(`SqlGeneration`). Prompts say not to include reasoning. Gemini "thinking" is off by
default and thought content is never requested (`include_thoughts=False`). If a model
returns reasoning blocks anyway, only the text blocks are kept.

## Gemini notes

- `gemini-2.5-flash` was listed without a shutdown date on Google's deprecation page
  (updated 17 September 2026), but newer Flash models exist. Change `GEMINI_MODEL` if it is
  retired.
- Google no longer lists free-tier numbers in its documentation. Check your own limits in
  Google AI Studio (Rate limits page) and set `LLM_REQUESTS_PER_MINUTE` to match.
  Limits apply per project, and daily quotas reset at midnight Pacific time.
- Secondary sources report that on the free tier Google may use prompts to improve its
  products. I did not confirm this against Google's terms, so read them
  (ai.google.dev/gemini-api/terms) before use. Prompts contain the schema and the question,
  and this project's data is synthetic. Do not point the assistant at real customer data on
  a free key.

## Ollama notes

Install Ollama, then `ollama pull llama3.2` (or another model) and
`pip install -e ".[ollama]"`. Small local models are much weaker at SQL than Gemini, and
the evaluation suite (Phase 13) is how that gap is measured.

## Try it

```bash
python -m backend.llm status                # no model call
python -m backend.llm check                 # one tiny real call
python -m backend.llm ask "Say hello" --stream
python -m backend.llm sql "Top 5 products by revenue"   # prints a proposal; never runs it
python -m backend.llm --provider ollama --model qwen3:8b check
```

## Adding a provider

Implement `LLMProvider` (or subclass `LangChainProvider` and translate errors with
`classify_exception`), then add a branch in `factory.py` and a settings entry. Nothing
else changes.
