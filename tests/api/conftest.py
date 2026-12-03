"""Fixtures for API tests that need data."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.config import Settings
from backend.main import create_app


@pytest.fixture
def seeded_app(settings: Settings, seeded_engine: Engine) -> FastAPI:
    """A FastAPI app wired to the fully seeded database, not yet wrapped in a client."""
    url = seeded_engine.url.render_as_string(hide_password=False)
    return create_app(settings.model_copy(update={"database_url": url}))


@pytest.fixture
def seeded_client(seeded_app: FastAPI) -> Iterator[TestClient]:
    """A client whose application uses the fully seeded database."""
    with TestClient(seeded_app) as client:
        yield client


@pytest.fixture
def empty_app(settings: Settings, empty_engine: Engine) -> FastAPI:
    """A FastAPI app wired to a migrated but empty database (no retail data).

    Used by dashboard API tests (Phase 11C): dashboards/dashboard_widgets
    need the migration applied, but not the retail dataset ``seeded_app``
    loads - a plain ``client`` (``tests/conftest.py``) is deliberately
    *unmigrated* (see ``test_unmigrated_database_gives_a_helpful_503``), so
    it can't be used for dashboard endpoints either.
    """
    url = empty_engine.url.render_as_string(hide_password=False)
    return create_app(settings.model_copy(update={"database_url": url}))


@pytest.fixture
def empty_client(empty_app: FastAPI) -> Iterator[TestClient]:
    """A client whose application uses a migrated, empty database."""
    with TestClient(empty_app) as client:
        yield client
