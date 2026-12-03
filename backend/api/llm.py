"""LLM status and connectivity endpoints."""

from uuid import uuid4

from fastapi import APIRouter

from backend.api.dependencies import LLMDep
from backend.prompts import get_prompt
from backend.schemas.llm import LLMCheckResponse, LLMStatusResponse

router = APIRouter(prefix="/api/v1/llm", tags=["llm"])


@router.get("/status", response_model=LLMStatusResponse, summary="Is the LLM configured?")
def get_status(llm: LLMDep) -> LLMStatusResponse:
    """Report the provider and model in use. Makes no call to the model."""
    status = llm.status()
    return LLMStatusResponse(
        provider=status.provider,
        model=status.model,
        configured=status.configured,
        detail=status.detail,
    )


@router.post("/check", response_model=LLMCheckResponse, summary="Make a real, tiny model call")
async def check_connection(llm: LLMDep) -> LLMCheckResponse:
    """Verify the provider end to end. Uses a few tokens of your quota each time."""
    # A fresh nonce keeps the response cache from answering instead of the model.
    messages = get_prompt("connectivity_check").render(nonce=uuid4().hex[:8])
    response = await llm.generate(messages)
    return LLMCheckResponse(
        provider=response.provider,
        model=response.model,
        reply=response.text.strip(),
        latency_ms=response.latency_ms,
        cached=response.cached,
        input_tokens=response.usage.input_tokens if response.usage else None,
        output_tokens=response.usage.output_tokens if response.usage else None,
    )
