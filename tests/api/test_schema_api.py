"""API tests for schema discovery."""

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
