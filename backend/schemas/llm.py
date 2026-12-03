"""Response schemas for the LLM endpoints."""

from pydantic import BaseModel


class LLMStatusResponse(BaseModel):
    """Whether the configured provider is ready. Never includes secrets."""

    provider: str
    model: str
    configured: bool
    detail: str | None = None


class LLMCheckResponse(BaseModel):
    """The result of a real (tiny) call to the model."""

    provider: str
    model: str
    reply: str
    latency_ms: float
    cached: bool
    input_tokens: int | None = None
    output_tokens: int | None = None
