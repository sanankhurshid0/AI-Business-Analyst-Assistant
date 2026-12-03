"""Shared FastAPI dependencies."""

from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy import Engine

from backend.agents import SqlExecutionPipeline, TextToSqlPipeline
from backend.analysis import AnalysisService
from backend.config import Settings
from backend.dashboards import DashboardService
from backend.llm import LLMProvider
from backend.services.schema_service import SchemaService


def get_app_settings(request: Request) -> Settings:
    """Return the settings the application was created with.

    Reading from ``app.state`` (instead of a global) keeps configuration
    injectable: tests and other entry points pass their own ``Settings`` to
    ``create_app``.
    """
    return cast(Settings, request.app.state.settings)


def get_engine(request: Request) -> Engine:
    """Return the database engine created with the application."""
    return cast(Engine, request.app.state.engine)


def get_schema_service(request: Request) -> SchemaService:
    """Return the schema service created with the application."""
    return cast(SchemaService, request.app.state.schema_service)


def get_llm(request: Request) -> LLMProvider:
    """Return the LLM provider (wrapped in the gateway) created with the application."""
    return cast(LLMProvider, request.app.state.llm)


def get_text_to_sql_pipeline(request: Request) -> TextToSqlPipeline:
    """Return the Text-to-SQL pipeline created with the application."""
    return cast(TextToSqlPipeline, request.app.state.text_to_sql_pipeline)


def get_sql_execution_pipeline(request: Request) -> SqlExecutionPipeline:
    """Return the validated SQL generation + safe execution pipeline (Checkpoint 8F)."""
    return cast(SqlExecutionPipeline, request.app.state.sql_execution_pipeline)


def get_analysis_service(request: Request) -> AnalysisService:
    """Return the deterministic analysis orchestrator created with the application (9D)."""
    return cast(AnalysisService, request.app.state.analysis_service)


def get_dashboard_service(request: Request) -> DashboardService:
    """Return the dashboard CRUD service created with the application (Phase 11C).

    Backed by the same writable engine (``app.state.engine``) used for schema
    discovery - no second database configuration and no per-request engine.
    """
    return cast(DashboardService, request.app.state.dashboard_service)


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
EngineDep = Annotated[Engine, Depends(get_engine)]
SchemaServiceDep = Annotated[SchemaService, Depends(get_schema_service)]
LLMDep = Annotated[LLMProvider, Depends(get_llm)]
TextToSqlPipelineDep = Annotated[TextToSqlPipeline, Depends(get_text_to_sql_pipeline)]
SqlExecutionPipelineDep = Annotated[SqlExecutionPipeline, Depends(get_sql_execution_pipeline)]
AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]
