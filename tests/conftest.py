"""Shared pytest fixtures."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.config import Settings
from backend.database.engine import create_db_engine
from backend.database.migrate import upgrade_to_head
from backend.database.seeding import SeedDataset, generate_dataset, load_dataset
from backend.main import create_app
from tests.helpers import sqlite_url


@pytest.fixture(autouse=True)
def isolate_from_local_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run every test from an empty directory so a developer's ``.env`` is never read."""
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.startswith(("LLM_", "GEMINI_", "OLLAMA_")):
            monkeypatch.delenv(name)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Test settings pointing at a private, not yet migrated SQLite file."""
    return Settings(
        environment="testing",
        log_level="WARNING",
        database_url=sqlite_url(tmp_path / "app.db"),
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def dataset() -> SeedDataset:
    """The default seeded dataset, generated once per test session."""
    return generate_dataset()


@pytest.fixture
def empty_engine(tmp_path: Path) -> Iterator[Engine]:
    """A migrated database with no rows."""
    url = sqlite_url(tmp_path / "empty.db")
    upgrade_to_head(url)
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def seeded_engine(
    tmp_path_factory: pytest.TempPathFactory, dataset: SeedDataset
) -> Iterator[Engine]:
    """A migrated database loaded with the default dataset (built once per session)."""
    url = sqlite_url(tmp_path_factory.mktemp("seeded") / "retail.db")
    upgrade_to_head(url)
    engine = create_db_engine(url)
    load_dataset(engine, dataset)
    yield engine
    engine.dispose()
