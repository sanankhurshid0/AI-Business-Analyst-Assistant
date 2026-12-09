"""Aggregates every router the application exposes."""

from fastapi import APIRouter

from backend.api import analysis, dashboards, databases, health, llm, schema, sql

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(schema.router)
api_router.include_router(llm.router)
api_router.include_router(sql.router)
api_router.include_router(analysis.router)
api_router.include_router(dashboards.router)
api_router.include_router(databases.router)
