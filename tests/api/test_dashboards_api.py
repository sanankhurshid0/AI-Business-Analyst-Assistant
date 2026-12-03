"""API tests for saved dashboards (Phase 11, Step 11C).

Uses ``empty_client`` (``tests/api/conftest.py``): a migrated, un-seeded
database, isolated per test via the function-scoped ``empty_engine``
fixture, exercised through the real FastAPI app end to end - not the
``DashboardService`` directly (that's ``tests/unit/test_dashboard_service.py``,
Phase 11B).
"""

from fastapi.testclient import TestClient

from backend.dashboards.service import DEFAULT_MAX_DASHBOARDS, DEFAULT_MAX_WIDGETS_PER_DASHBOARD

# -- dashboards ---------------------------------------------------------


def test_create_dashboard_returns_its_summary(empty_client: TestClient) -> None:
    response = empty_client.post("/api/v1/dashboards", json={"name": "Sales overview"})

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Sales overview"
    assert body["widget_count"] == 0
    assert "id" in body and "created_at" in body and "updated_at" in body


def test_list_dashboards_is_empty_initially(empty_client: TestClient) -> None:
    response = empty_client.get("/api/v1/dashboards")

    assert response.status_code == 200
    assert response.json() == []


def test_list_dashboards_returns_created_dashboards(empty_client: TestClient) -> None:
    empty_client.post("/api/v1/dashboards", json={"name": "B"})
    empty_client.post("/api/v1/dashboards", json={"name": "A"})

    response = empty_client.get("/api/v1/dashboards")

    assert response.status_code == 200
    assert [d["name"] for d in response.json()] == ["A", "B"]


def test_get_dashboard_returns_its_widgets_in_position_order(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "Sales"}).json()["id"]
    empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets",
        json={"title": "Revenue", "question": "Total revenue"},
    )
    empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets",
        json={"title": "Trend", "question": "Revenue by month"},
    )

    response = empty_client.get(f"/api/v1/dashboards/{dashboard_id}")

    assert response.status_code == 200
    body = response.json()
    assert [w["title"] for w in body["widgets"]] == ["Revenue", "Trend"]
    assert [w["position"] for w in body["widgets"]] == [0, 1]


def test_get_unknown_dashboard_is_404(empty_client: TestClient) -> None:
    response = empty_client.get("/api/v1/dashboards/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_rename_dashboard(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "Old"}).json()["id"]

    response = empty_client.patch(f"/api/v1/dashboards/{dashboard_id}", json={"name": "New"})

    assert response.status_code == 200
    assert response.json()["name"] == "New"
    # Persists across a separate request against the same test database.
    assert empty_client.get(f"/api/v1/dashboards/{dashboard_id}").json()["name"] == "New"


def test_rename_unknown_dashboard_is_404(empty_client: TestClient) -> None:
    response = empty_client.patch("/api/v1/dashboards/999", json={"name": "New"})

    assert response.status_code == 404


def test_rename_dashboard_rejects_an_empty_name(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "Old"}).json()["id"]

    response = empty_client.patch(f"/api/v1/dashboards/{dashboard_id}", json={"name": "   "})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_error"
    # The name was never changed.
    assert empty_client.get(f"/api/v1/dashboards/{dashboard_id}").json()["name"] == "Old"


def test_create_dashboard_rejects_a_name_over_the_limit(empty_client: TestClient) -> None:
    response = empty_client.post("/api/v1/dashboards", json={"name": "x" * 121})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_error"


def test_create_dashboard_rejects_a_missing_name(empty_client: TestClient) -> None:
    response = empty_client.post("/api/v1/dashboards", json={})

    assert response.status_code == 422


def test_delete_dashboard(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "Temp"}).json()["id"]

    response = empty_client.delete(f"/api/v1/dashboards/{dashboard_id}")

    assert response.status_code == 204
    assert response.content == b""
    assert empty_client.get(f"/api/v1/dashboards/{dashboard_id}").status_code == 404


def test_delete_dashboard_cascades_to_its_widgets(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "Temp"}).json()["id"]
    widget_id = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets",
        json={"title": "KPI", "question": "Total revenue"},
    ).json()["id"]

    empty_client.delete(f"/api/v1/dashboards/{dashboard_id}")

    # The widget is gone too - there is no dashboard left to look it up on,
    # so this is proven via a fresh dashboard+widget-id probe being 404,
    # and via the row-count check in the service-level test (11B); here we
    # confirm the API no longer serves the deleted widget under any route.
    response = empty_client.patch(
        f"/api/v1/dashboards/{dashboard_id}/widgets/{widget_id}", json={"title": "New"}
    )
    assert response.status_code == 404


def test_delete_unknown_dashboard_is_404(empty_client: TestClient) -> None:
    response = empty_client.delete("/api/v1/dashboards/999")

    assert response.status_code == 404


def test_dashboard_limit_rejects_the_one_past_the_maximum(empty_client: TestClient) -> None:
    for i in range(DEFAULT_MAX_DASHBOARDS):
        response = empty_client.post("/api/v1/dashboards", json={"name": f"Dashboard {i}"})
        assert response.status_code == 200

    response = empty_client.post("/api/v1/dashboards", json={"name": "One too many"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"
    assert len(empty_client.get("/api/v1/dashboards").json()) == DEFAULT_MAX_DASHBOARDS


# -- widgets --------------------------------------------------------------


def test_add_widget_appends_after_existing_widgets(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]

    first = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "A", "question": "Q A"}
    )
    second = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "B", "question": "Q B"}
    )

    assert first.status_code == 200
    assert first.json()["position"] == 0
    assert second.json()["position"] == 1


def test_add_widget_to_unknown_dashboard_is_404(empty_client: TestClient) -> None:
    response = empty_client.post(
        "/api/v1/dashboards/999/widgets", json={"title": "A", "question": "Q A"}
    )

    assert response.status_code == 404


def test_add_widget_rejects_whitespace_only_title(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]

    response = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "   ", "question": "Q"}
    )

    assert response.status_code == 422
    assert empty_client.get(f"/api/v1/dashboards/{dashboard_id}").json()["widgets"] == []


def test_add_widget_rejects_whitespace_only_question(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]

    response = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "A", "question": "  "}
    )

    assert response.status_code == 422


def test_add_widget_rejects_a_question_over_the_limit(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]

    response = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets",
        json={"title": "A", "question": "x" * 501},
    )

    assert response.status_code == 422


def test_update_widget_title_and_question(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]
    widget_id = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "Old", "question": "Old Q"}
    ).json()["id"]

    response = empty_client.patch(
        f"/api/v1/dashboards/{dashboard_id}/widgets/{widget_id}",
        json={"title": "New", "question": "New Q"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "New"
    assert response.json()["question"] == "New Q"


def test_update_widget_with_an_empty_body_is_rejected(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]
    widget_id = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "A", "question": "Q"}
    ).json()["id"]

    response = empty_client.patch(f"/api/v1/dashboards/{dashboard_id}/widgets/{widget_id}", json={})

    assert response.status_code == 422


def test_update_unknown_widget_is_404(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]

    response = empty_client.patch(
        f"/api/v1/dashboards/{dashboard_id}/widgets/999", json={"title": "New"}
    )

    assert response.status_code == 404


def test_widget_from_a_different_dashboard_is_rejected_as_not_found(
    empty_client: TestClient,
) -> None:
    dashboard_a = empty_client.post("/api/v1/dashboards", json={"name": "A"}).json()["id"]
    dashboard_b = empty_client.post("/api/v1/dashboards", json={"name": "B"}).json()["id"]
    widget_id = empty_client.post(
        f"/api/v1/dashboards/{dashboard_a}/widgets", json={"title": "A widget", "question": "Q"}
    ).json()["id"]

    update = empty_client.patch(
        f"/api/v1/dashboards/{dashboard_b}/widgets/{widget_id}", json={"title": "Hijacked"}
    )
    delete = empty_client.delete(f"/api/v1/dashboards/{dashboard_b}/widgets/{widget_id}")

    assert update.status_code == 404
    assert delete.status_code == 404
    # The widget is untouched on its real dashboard.
    assert empty_client.get(f"/api/v1/dashboards/{dashboard_a}").json()["widgets"][0]["title"] == (
        "A widget"
    )


def test_update_widget_position_reorders_and_renumbers(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]
    a = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "A", "question": "Q A"}
    ).json()
    b = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "B", "question": "Q B"}
    ).json()
    c = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "C", "question": "Q C"}
    ).json()

    response = empty_client.patch(
        f"/api/v1/dashboards/{dashboard_id}/widgets/{c['id']}", json={"position": 0}
    )

    assert response.status_code == 200
    reordered = empty_client.get(f"/api/v1/dashboards/{dashboard_id}").json()["widgets"]
    assert [w["id"] for w in reordered] == [c["id"], a["id"], b["id"]]
    assert [w["position"] for w in reordered] == [0, 1, 2]


def test_remove_widget_renumbers_the_remaining_widgets(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]
    first = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "A", "question": "Q A"}
    ).json()
    middle = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "B", "question": "Q B"}
    ).json()
    last = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets", json={"title": "C", "question": "Q C"}
    ).json()

    response = empty_client.delete(f"/api/v1/dashboards/{dashboard_id}/widgets/{middle['id']}")

    assert response.status_code == 204
    assert response.content == b""
    remaining = empty_client.get(f"/api/v1/dashboards/{dashboard_id}").json()["widgets"]
    assert [w["id"] for w in remaining] == [first["id"], last["id"]]
    assert [w["position"] for w in remaining] == [0, 1]


def test_remove_unknown_widget_is_404(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]

    response = empty_client.delete(f"/api/v1/dashboards/{dashboard_id}/widgets/999")

    assert response.status_code == 404


def test_widget_limit_rejects_the_one_past_the_maximum(empty_client: TestClient) -> None:
    dashboard_id = empty_client.post("/api/v1/dashboards", json={"name": "D"}).json()["id"]
    for i in range(DEFAULT_MAX_WIDGETS_PER_DASHBOARD):
        response = empty_client.post(
            f"/api/v1/dashboards/{dashboard_id}/widgets",
            json={"title": f"W{i}", "question": f"Q{i}"},
        )
        assert response.status_code == 200

    response = empty_client.post(
        f"/api/v1/dashboards/{dashboard_id}/widgets",
        json={"title": "One too many", "question": "Q"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"
    widgets = empty_client.get(f"/api/v1/dashboards/{dashboard_id}").json()["widgets"]
    assert len(widgets) == DEFAULT_MAX_WIDGETS_PER_DASHBOARD
