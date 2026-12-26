
import pytest

from backend.sql_safety.dialects import to_sqlglot_dialect
from backend.sql_safety.errors import SqlUnsupportedDialectError


@pytest.mark.parametrize(
    ("engine_dialect", "expected"),
    [
        ("sqlite", "sqlite"),
        ("postgresql", "postgres"),
    ],
)
def test_supported_dialects_are_translated(
    engine_dialect: str,
    expected: str,
) -> None:
    assert to_sqlglot_dialect(engine_dialect) == expected


@pytest.mark.parametrize("engine_dialect", ["mysql", "oracle", "mssql"])
def test_unsupported_dialects_are_rejected(engine_dialect: str) -> None:
    with pytest.raises(SqlUnsupportedDialectError) as excinfo:
        to_sqlglot_dialect(engine_dialect)

    assert excinfo.value.code == "sql_unsupported_dialect"
    assert engine_dialect in excinfo.value.message
