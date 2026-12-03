"""Load a generated dataset into a database, and clear it again."""

from sqlalchemy import Engine, delete, func, insert, select

from backend.database.seeding.generator import SeedDataset
from backend.models import Base

CHUNK_SIZE = 5000


class SeedingError(RuntimeError):
    """Raised when the dataset cannot be loaded."""


def is_empty(engine: Engine) -> bool:
    """Return True when every retail table has no rows."""
    with engine.connect() as connection:
        return all(
            connection.execute(select(func.count()).select_from(table)).scalar_one() == 0
            for table in Base.metadata.sorted_tables
        )


def clear_data(engine: Engine) -> None:
    """Delete every row, children first so foreign keys are respected."""
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(delete(table))


def load_dataset(
    engine: Engine, dataset: SeedDataset, *, chunk_size: int = CHUNK_SIZE
) -> dict[str, int]:
    """Insert ``dataset`` in one transaction and return the row count per table.

    Refuses to run against a database that already contains data, so a dataset is
    never silently mixed with existing rows. Call ``clear_data`` first to replace.
    """
    if not is_empty(engine):
        raise SeedingError("The database already contains data. Clear it before loading.")

    tables = Base.metadata.tables
    with engine.begin() as connection:
        for name, rows in dataset.tables():
            for start in range(0, len(rows), chunk_size):
                connection.execute(insert(tables[name]), rows[start : start + chunk_size])
    return dataset.counts()
