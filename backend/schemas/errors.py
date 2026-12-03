"""Error response schemas."""

from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    """Details of a single error."""

    code: str
    message: str
    details: Any | None = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Envelope returned for every error response."""

    error: ErrorBody
