
"""API tests for database connection management."""

import sqlite3
from typing import cast
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def create_sqlite_database() -> bytes:
    """Create a valid SQLite database in memory."""
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute(
            "CREATE TABLE customers (id INTEGER PRIMARY KEY)"
        )
        connection.execute(
            "INSERT INTO customers (id) VALUES (1)"
        )

        return connection.serialize()
    finally:
        connection.close()


def test_list_databases_returns_empty_list(client: TestClient) -> None:
    response = client.get("/api/v1/databases")

    assert response.status_code == 200
    assert response.json() == []


def test_list_databases_uses_safe_response_model(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/databases")

    assert response.status_code == 200

    for database in response.json():
        assert set(database) == {"connection_id", "name", "dialect"}


def test_upload_valid_sqlite_database(client: TestClient) -> None:
    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Customers"},
        files={
            "file": (
                "customers.db",
                create_sqlite_database(),
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Customers"
    assert body["dialect"] == "sqlite"
    assert body["connection_id"]

    listed = client.get("/api/v1/databases").json()
    assert len(listed) == 1
    assert listed[0]["connection_id"] == body["connection_id"]


@pytest.mark.parametrize(
    "filename",
    [
        "customers.db",
        "customers.sqlite",
        "customers.sqlite3",
        "customers.DB",
        "customers.SQLITE",
        "customers.SQLITE3",
    ],
)
def test_upload_accepts_supported_extensions(
    client: TestClient,
    filename: str,
) -> None:
    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Customers"},
        files={
            "file": (
                filename,
                create_sqlite_database(),
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Customers"
    assert response.json()["dialect"] == "sqlite"


def test_upload_rejects_unsupported_extension(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Customers"},
        files={"file": ("customers.txt", b"invalid", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_upload_rejects_empty_file(client: TestClient) -> None:
    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Empty"},
        files={"file": ("empty.db", b"", "application/octet-stream")},
    )

    assert response.status_code == 400


def test_upload_rejects_corrupted_sqlite_file(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Corrupted"},
        files={
            "file": (
                "corrupted.db",
                b"SQLite format 3\x00" + b"invalid database content",
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 400


def test_upload_rejects_empty_database_name(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "  "},
        files={
            "file": (
                "customers.db",
                create_sqlite_database(),
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 400


def test_upload_rejects_oversized_file(client: TestClient) -> None:
    app = cast(FastAPI, client.app)
    settings = app.state.settings
    oversized_content = b"x" * (
        settings.database_upload_max_size_bytes + 1
    )

    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Oversized"},
        files={
            "file": (
                "oversized.db",
                oversized_content,
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 400
    assert "maximum upload size" in response.json()["error"]["message"]
    assert client.get("/api/v1/databases").json() == []

    upload_dir = app.state.connection_manager.upload_dir
    assert list(upload_dir.iterdir()) == []


def test_failed_upload_leaves_no_files(client: TestClient) -> None:
    app = cast(FastAPI, client.app)

    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Invalid"},
        files={
            "file": (
                "invalid.db",
                b"not a valid SQLite database",
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 400

    upload_dir = app.state.connection_manager.upload_dir

    assert list(upload_dir.iterdir()) == []
    assert client.get("/api/v1/databases").json() == []


def test_registration_failure_cleans_up_uploaded_file(
    client: TestClient,
) -> None:
    app = cast(FastAPI, client.app)
    manager = app.state.connection_manager

    with patch.object(
        manager,
        "register_sqlite",
        side_effect=ValueError("Simulated registration failure."),
    ):
        response = client.post(
            "/api/v1/databases/upload",
            data={"name": "Customers"},
            files={
                "file": (
                    "customers.db",
                    create_sqlite_database(),
                    "application/octet-stream",
                )
            },
        )

    assert response.status_code == 400
    assert (
        "Simulated registration failure"
        in response.json()["error"]["message"]
    )

    upload_dir = manager.upload_dir

    assert list(upload_dir.iterdir()) == []
    assert client.get("/api/v1/databases").json() == []
