"""Read-only access to table rows for previews."""

import logging

from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.exceptions import NotFoundError, ServiceUnavailableError
from backend.models import Base
from backend.schemas.schema_info import TablePreview

logger = logging.getLogger(__name__)


class TableRepository:
    """Fetches the first rows of a table.

    Table names are resolved against the ORM metadata, never spliced into SQL,
    so a caller cannot use them to reach anything outside the retail schema.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def sample_rows(self, table_name: str, limit: int) -> TablePreview:
        table = Base.metadata.tables.get(table_name)
        if table is None:
            raise NotFoundError(f"Table '{table_name}' does not exist.")

        statement = select(table).order_by(*table.primary_key.columns).limit(limit)
        try:
            with self._engine.connect() as connection:
                result = connection.execute(statement)
                columns = list(result.keys())
                rows = [dict(row._mapping) for row in result]
        except SQLAlchemyError as exc:
            logger.error("table preview failed", exc_info=True, extra={"table": table_name})
            raise ServiceUnavailableError("The table could not be read.") from exc

        return TablePreview(table=table_name, columns=columns, rows=rows, limit=limit)
