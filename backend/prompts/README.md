# backend/prompts

Versioned prompt templates (LangChain `ChatPromptTemplate`) that render to
provider-independent messages. `get_prompt(name)` returns the highest version unless
one is requested.

| Prompt | Purpose |
|---|---|
| `connectivity_check` | A tiny prompt used by `/api/v1/llm/check` and the command line. |
| `sql_generation_preview` | The Phase 6 single-call preview prompt. Superseded by `sql_generation`; kept for the `docs/llm-gateway.md` walkthrough. |
| `intent_extraction` | Stage 1: question + schema → `QuerySpec`. |
| `sql_generation` | Stage 3: question + `QuerySpec` + schema → `SqlGeneration`. |

**Status:** Implemented in Phase 6 and extended in Phase 7.
