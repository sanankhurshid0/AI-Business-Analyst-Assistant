"""API tests for schema discovery."""
import sqlite3

from fastapi.testclient import TestClient


def test_schema_endpoint_lists_tables_keys_and_relationships(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/schema")

    body = response.json()
    tables = {table["name"]: table for table in body["tables"]}
    assert response.status_code == 200
    assert len(tables) == 9
    assert "alembic_version" not in tables
    assert tables["sales"]["primary_key"] == ["sale_id"]
    assert {fk["referred_table"] for fk in tables["sales"]["foreign_keys"]} == {
        "orders",
        "products",
    }
    assert {"from_table": "sales", "from_columns": ["order_id"]}.items() <= next(
        r for r in body["relationships"] if r["from_table"] == "sales" and r["to_table"] == "orders"
    ).items()


def test_schema_exposes_business_definitions_and_allowed_values(
    seeded_client: TestClient,
) -> None:
    tables = {t["name"]: t for t in seeded_client.get("/api/v1/schema").json()["tables"]}

    revenue = next(c for c in tables["sales"]["columns"] if c["name"] == "revenue")
    assert "Net revenue" in revenue["description"]
    assert any("Corporate" in c["expression"] for c in tables["customers"]["check_constraints"])


def test_refresh_flag_is_accepted(seeded_client: TestClient) -> None:
    assert seeded_client.get("/api/v1/schema", params={"refresh": "true"}).status_code == 200


def test_single_table_endpoint(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/schema/tables/orders")

    assert response.status_code == 200
    assert response.json()["name"] == "orders"


def test_unknown_table_returns_a_structured_404(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/schema/tables/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_sample_endpoint_returns_json_safe_rows(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/schema/tables/orders/sample", params={"limit": 3})

    body = response.json()
    assert response.status_code == 200
    assert body["limit"] == 3
    assert [row["order_id"] for row in body["rows"]] == [1, 2, 3]
    assert body["rows"][0]["order_date"].startswith("2025-01-")


def test_sample_defaults_to_ten_rows(seeded_client: TestClient) -> None:
    body = seeded_client.get("/api/v1/schema/tables/sales/sample").json()

    assert len(body["rows"]) == 10


def test_sample_limit_is_bounded(seeded_client: TestClient) -> None:
    for limit in (0, 101):
        response = seeded_client.get("/api/v1/schema/tables/sales/sample", params={"limit": limit})

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "request_validation_error"


def test_sample_of_unknown_table_is_404(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/schema/tables/sqlite_master/sample")

    assert response.status_code == 404


def test_unmigrated_database_gives_a_helpful_503(client: TestClient) -> None:
    response = client.get("/api/v1/schema")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "seeding" in response.json()["error"]["message"]


def create_uploaded_database() -> bytes:
    """Create a small SQLite database for connection-selection tests."""
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute(
            "CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO customers (id, name) VALUES (1, 'Test Customer')"
        )
        return connection.serialize()
    finally:
        connection.close()


def upload_test_database(client: TestClient) -> str:
    """Upload a test database and return its connection ID."""
    response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Test Customers"},
        files={
            "file": (
                "customers.db",
                create_uploaded_database(),
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 201
    return response.json()["connection_id"]


def test_schema_endpoint_uses_selected_database(client: TestClient) -> None:
    connection_id = upload_test_database(client)

    response = client.get(
        "/api/v1/schema",
        params={"connection_id": connection_id},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["dialect"] == "sqlite"
    assert [table["name"] for table in body["tables"]] == ["customers"]


def test_schema_endpoint_rejects_unknown_connection(client: TestClient) -> None:
    response = client.get(
        "/api/v1/schema",
        params={"connection_id": "unknown-connection"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_table_endpoint_uses_selected_database(client: TestClient) -> None:
    connection_id = upload_test_database(client)

    response = client.get(
        "/api/v1/schema/tables/customers",
        params={"connection_id": connection_id},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "customers"


def test_table_sample_uses_selected_database(client: TestClient) -> None:
    connection_id = upload_test_database(client)

    response = client.get(
        "/api/v1/schema/tables/customers/sample",
        params={"connection_id": connection_id, "limit": 5},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["columns"] == ["id", "name"]
    assert body["rows"] == [{"id": 1, "name": "Test Customer"}]
