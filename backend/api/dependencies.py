
"""Shared FastAPI dependencies."""

from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy import Engine

from backend.agents import SqlExecutionPipeline, TextToSqlPipeline
from backend.analysis import AnalysisService
from backend.config import Settings
from backend.dashboards import DashboardService
from backend.database.connection_manager import DatabaseConnectionManager
from backend.llm import LLMProvider
from backend.services.schema_service import SchemaService


def get_app_settings(request: Request) -> Settings:
    """Return the settings the application was created with."""
    return cast(Settings, request.app.state.settings)


def get_engine(request: Request) -> Engine:
    """Return the application database engine."""
    return cast(Engine, request.app.state.engine)


def get_connection_manager(request: Request) -> DatabaseConnectionManager:
    """Return the shared analytics database connection manager."""
    return cast(DatabaseConnectionManager, request.app.state.connection_manager)


def get_schema_service(request: Request) -> SchemaService:
    """Return the default database schema service."""
    return cast(SchemaService, request.app.state.schema_service)


def get_llm(request: Request) -> LLMProvider:
    """Return the LLM provider."""
    return cast(LLMProvider, request.app.state.llm)


def get_text_to_sql_pipeline(request: Request) -> TextToSqlPipeline:
    """Return the Text-to-SQL pipeline."""
    return cast(TextToSqlPipeline, request.app.state.text_to_sql_pipeline)


def get_sql_execution_pipeline(request: Request) -> SqlExecutionPipeline:
    """Return the validated SQL generation and safe execution pipeline."""
    return cast(SqlExecutionPipeline, request.app.state.sql_execution_pipeline)


def get_analysis_service(request: Request) -> AnalysisService:
    """Return the deterministic analysis service."""
    return cast(AnalysisService, request.app.state.analysis_service)


def get_dashboard_service(request: Request) -> DashboardService:
    """Return the dashboard CRUD service."""
    return cast(DashboardService, request.app.state.dashboard_service)


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
EngineDep = Annotated[Engine, Depends(get_engine)]
ConnectionManagerDep = Annotated[
    DatabaseConnectionManager, Depends(get_connection_manager)
]
SchemaServiceDep = Annotated[SchemaService, Depends(get_schema_service)]
LLMDep = Annotated[LLMProvider, Depends(get_llm)]
TextToSqlPipelineDep = Annotated[TextToSqlPipeline, Depends(get_text_to_sql_pipeline)]
SqlExecutionPipelineDep = Annotated[
    SqlExecutionPipeline, Depends(get_sql_execution_pipeline)
]
AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]
