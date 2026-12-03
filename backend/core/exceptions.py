"""Application exception hierarchy.

Every error the API raises deliberately derives from ``AppError`` so the error
handlers can turn it into one consistent JSON shape. Later phases add
subclasses (for example SQL validation errors) here.
"""

from typing import Any


class AppError(Exception):
    """Base class for expected, user-facing application errors."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, details: Any | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class BadRequestError(AppError):
    """The request was understood but cannot be processed as sent."""

    status_code = 400
    code = "bad_request"


class NotFoundError(AppError):
    """A requested resource does not exist."""

    status_code = 404
    code = "not_found"


class ServiceUnavailableError(AppError):
    """A dependency the request needs (such as the database) is not available."""

    status_code = 503
    code = "service_unavailable"
