
"""Read-only access to table rows for previews."""

import logging

from sqlalchemy import Engine, MetaData, Table, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.exceptions import NotFoundError, ServiceUnavailableError
from backend.schemas.schema_info import TablePreview

logger = logging.getLogger(__name__)


class TableRepository:
    """Fetch previews from tables discovered in the connected database."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def sample_rows(self, table_name: str, limit: int) -> TablePreview:
        """Return a limited preview of an existing database table."""
        try:
            inspector = inspect(self._engine)
            available_tables = set(inspector.get_table_names())

            if table_name not in available_tables:
                raise NotFoundError(f"Table '{table_name}' does not exist.")

            metadata = MetaData()
            table = Table(
                table_name,
                metadata,
                autoload_with=self._engine,
            )

            statement = (
                select(table)
                .order_by(*table.primary_key.columns)
                .limit(limit)
            )

            with self._engine.connect() as connection:
                result = connection.execute(statement)
                columns = list(result.keys())
                rows = [dict(row._mapping) for row in result]

        except NotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.error(
                "table preview failed",
                exc_info=True,
                extra={"table": table_name},
            )
            raise ServiceUnavailableError(
                "The table could not be read."
            ) from exc

        return TablePreview(
            table=table_name,
            columns=columns,
            rows=rows,
            limit=limit,
        )
