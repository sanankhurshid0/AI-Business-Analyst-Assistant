"""SQLGlot-based validation of generated SQL."""

from backend.sql_safety.ast_validator import parse_single_select
from backend.sql_safety.errors import (
    SqlExecutionError,
    SqlExecutionTimeoutError,
    SqlExplainError,
    SqlMultipleStatementsError,
    SqlSafetyError,
    SqlSchemaError,
    SqlStatementNotAllowedError,
    SqlSyntaxError,
    SqlUnknownColumnError,
    SqlUnknownTableError,
    SqlValidationExhaustedError,
)
from backend.sql_safety.explain_validator import run_explain
from backend.sql_safety.read_only_engine import create_read_only_engine, execute_read_only
from backend.sql_safety.schema_validator import validate_schema

__all__ = [
    "SqlExecutionError",
    "SqlExecutionTimeoutError",
    "SqlExplainError",
    "SqlMultipleStatementsError",
    "SqlSafetyError",
    "SqlSchemaError",
    "SqlStatementNotAllowedError",
    "SqlSyntaxError",
    "SqlUnknownColumnError",
    "SqlUnknownTableError",
    "SqlValidationExhaustedError",
    "create_read_only_engine",
    "execute_read_only",
    "parse_single_select",
    "run_explain",
    "validate_schema",
]
