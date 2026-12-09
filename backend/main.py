"""FastAPI application factory.

Run locally with::

    uvicorn backend.main:create_app --factory --reload
"""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import __version__
from backend.agents import SqlExecutionPipeline, TextToSqlPipeline
from backend.analysis import AnalysisService
from backend.api.router import api_router
from backend.config import Settings, get_settings
from backend.core.logging_config import configure_logging
from backend.dashboards import DashboardService
from backend.database.connection_manager import DatabaseConnectionManager
from backend.database.engine import create_db_engine, create_session_factory
from backend.llm import create_llm_provider
from backend.middleware.error_handlers import register_exception_handlers
from backend.middleware.request_context import REQUEST_ID_HEADER, RequestContextMiddleware
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.services.schema_service import SchemaService
from backend.sql_safety.read_only_engine import create_read_only_engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Log startup and shutdown."""
    settings: Settings = app.state.settings
    logger.info(
        "application startup",
        extra={
            "app_name": settings.app_name,
            "version": __version__,
            "environment": settings.environment,
        },
    )
    yield
    app.state.connection_manager.dispose_all()
    app.state.engine.dispose()
    app.state.read_only_engine.dispose()
    logger.info("application shutdown")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Pass ``settings`` to override the environment."""
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, json_logs=settings.log_json)

    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.connection_manager = DatabaseConnectionManager(
        upload_dir=Path(settings.database_upload_dir),
        max_upload_size_bytes=settings.database_upload_max_size_bytes,
    )

    # Composition root: build the object graph once and share it through app.state.
    engine = create_db_engine(settings.database_url)
    app.state.engine = engine
    app.state.schema_service = SchemaService(SchemaRepository(engine), TableRepository(engine))

    # Phase 11C: ordinary ORM CRUD for saved dashboards, on the same writable
    # engine/database as everything else above - not a second database, and
    # not the read-only engine built below for SQL-safety execution, since
    # dashboard writes are plain ORM operations rather than LLM-proposed SQL.
    app.state.dashboard_service = DashboardService(create_session_factory(engine))

    app.state.llm = create_llm_provider(settings)
    app.state.text_to_sql_pipeline = TextToSqlPipeline(app.state.llm, app.state.schema_service)

    # A separate, read-only engine (Checkpoint 8E) backs both EXPLAIN validation and
    # execution for the full /sql/execute flow, so neither step can reach the
    # writable engine above, independent of the Checkpoint 8A statement allow-list.
    app.state.read_only_engine = create_read_only_engine(settings.database_url)
    app.state.sql_execution_pipeline = SqlExecutionPipeline(
        app.state.llm,
        app.state.schema_service,
        engine=app.state.read_only_engine,
        max_retries=settings.sql_max_retries,
        row_limit=settings.sql_row_limit,
        timeout_seconds=settings.sql_timeout_seconds,
    )

    # Phase 9, Checkpoint 9D: deterministic analysis reuses the exact same
    # sql_execution_pipeline instance above, so every query it issues (the
    # primary question, and any RootCauseAnalyzer follow-up) goes through the
    # same Checkpoint 8A-8F validation and safe read-only execution.
    app.state.analysis_service = AnalysisService(
        app.state.sql_execution_pipeline, max_root_cause_queries=settings.analysis_max_queries
    )

    # Middleware added last is outermost: the request context wraps everything,
    # so every response (including CORS preflights) carries a request ID.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(api_router)
    return app
