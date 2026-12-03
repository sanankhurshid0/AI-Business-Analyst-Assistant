"""Health check endpoint."""

from fastapi import APIRouter

from backend import __version__
from backend.api.dependencies import EngineDep, LLMDep, SettingsDep
from backend.database.engine import is_database_reachable
from backend.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Health check")
def health(settings: SettingsDep, engine: EngineDep, llm: LLMDep) -> HealthResponse:
    """Report that the service is up and whether the database answers.

    Always returns 200 so it works as a liveness probe; ``status`` is
    ``degraded`` when the database cannot be reached. The LLM entry only says whether a
    provider is configured; it makes no model call, so polling health costs no quota.
    """
    database_ok = is_database_reachable(engine)
    llm_status = llm.status()
    return HealthResponse(
        status="ok" if database_ok else "degraded",
        service=settings.app_name,
        version=__version__,
        environment=settings.environment,
        database="ok" if database_ok else "unavailable",
        llm="configured" if llm_status.configured else "not_configured",
        llm_provider=llm_status.provider,
    )
