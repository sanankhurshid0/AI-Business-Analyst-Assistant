"""Errors raised by the SQL safety pipeline.

Every error here is also an ``AppError``, so the API turns it into the standard
JSON error envelope. ``code`` identifies which safety check failed.
"""

from backend.core.exceptions import AppError


class SqlSafetyError(AppError):
    """Base class for SQL safety-pipeline failures."""

    status_code = 400
    code = "sql_safety_error"

class SqlUnsupportedDialectError(SqlSafetyError):
    """The database dialect is not supported by the SQL safety pipeline."""

    code = "sql_unsupported_dialect"

class SqlSyntaxError(SqlSafetyError):
    """The generated text could not be parsed as SQL."""

    code = "sql_syntax_error"


class SqlMultipleStatementsError(SqlSafetyError):
    """The generated SQL contains more than one statement."""

    code = "sql_multiple_statements"


class SqlStatementNotAllowedError(SqlSafetyError):
    """The statement is not a read-only SELECT (optionally with a WITH clause)."""

    code = "sql_statement_not_allowed"


class SqlSchemaError(SqlSafetyError):
    """The statement references something that does not exist in the database schema."""

    code = "sql_schema_error"


class SqlUnknownTableError(SqlSchemaError):
    """The statement references a table that does not exist."""

    code = "sql_unknown_table"


class SqlUnknownColumnError(SqlSchemaError):
    """The statement references a column that does not exist (or is ambiguous)."""

    code = "sql_unknown_column"


class SqlExplainError(SqlSafetyError):
    """The database rejected the statement when asked to plan it (``EXPLAIN``)."""

    code = "sql_explain_error"


class SqlValidationExhaustedError(SqlSafetyError):
    """Every SQL-generation attempt (1 initial + up to 3 retries) was rejected.

    ``details`` carries the structured retry history (see
    ``backend.schemas.sql_validation.RetryAttempt``) for debugging/auditing. It
    never contains model reasoning — only the rejected SQL and the concrete
    validation error for each attempt.
    """

    code = "sql_validation_exhausted"


class SqlExecutionError(SqlSafetyError):
    """A statement that passed AST, schema and EXPLAIN validation failed when actually run."""

    code = "sql_execution_error"


class SqlExecutionTimeoutError(SqlExecutionError):
    """The statement did not finish within the configured execution timeout."""

    code = "sql_execution_timeout"
