"""Unit tests for structured logging."""

import json
import logging
import sys

from backend.core.logging_config import (
    JsonFormatter,
    RequestIdFilter,
    configure_logging,
    request_id_ctx,
)


def _record(message: str = "hello %s", args: tuple[str, ...] = ("world",)) -> logging.LogRecord:
    return logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=args,
        exc_info=None,
    )


def test_json_formatter_includes_core_fields_and_extras() -> None:
    record = _record()
    record.request_id = "abc123"
    record.status_code = 200

    payload = json.loads(JsonFormatter().format(record))

    assert payload["message"] == "hello world"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.logger"
    assert payload["request_id"] == "abc123"
    assert payload["status_code"] == 200
    assert "timestamp" in payload


def test_json_formatter_includes_exception_details() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = _record()
        record.exc_info = sys.exc_info()

    payload = json.loads(JsonFormatter().format(record))

    assert "ValueError: boom" in payload["exception"]


def test_request_id_filter_reads_context_variable() -> None:
    token = request_id_ctx.set("req-42")
    try:
        record = _record()
        assert RequestIdFilter().filter(record) is True
        assert record.__dict__["request_id"] == "req-42"
    finally:
        request_id_ctx.reset(token)


def test_configure_logging_is_idempotent() -> None:
    root = logging.getLogger()
    original_level = root.level
    try:
        configure_logging("INFO", json_logs=False)
        handler_count = len(root.handlers)

        configure_logging("DEBUG", json_logs=True)

        assert len(root.handlers) == handler_count
        assert root.level == logging.DEBUG
    finally:
        root.setLevel(original_level)
