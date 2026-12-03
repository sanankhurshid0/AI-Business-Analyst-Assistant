"""The data dictionary must document exactly the columns the models define."""

import re
from pathlib import Path

import pytest

from backend.models import Base

DICTIONARY = Path(__file__).resolve().parents[2] / "datasets" / "DATA_DICTIONARY.md"


def _documented_columns() -> dict[str, set[str]]:
    documented: dict[str, set[str]] = {}
    current: str | None = None
    for line in DICTIONARY.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"^### `(\w+)`", line)
        if heading:
            current = heading.group(1)
            documented[current] = set()
            continue
        row = re.match(r"^\| `(\w+)` \|", line)
        if row and current:
            documented[current].add(row.group(1))
    return documented


def test_every_table_is_documented() -> None:
    assert set(_documented_columns()) == set(Base.metadata.tables)


@pytest.mark.parametrize("table", sorted(Base.metadata.tables))
def test_every_column_is_documented(table: str) -> None:
    model_columns = {column.name for column in Base.metadata.tables[table].columns}

    assert _documented_columns()[table] == model_columns
