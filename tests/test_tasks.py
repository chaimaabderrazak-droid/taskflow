import pytest
from fastapi.testclient import TestClient

from app.main import app, tasks

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store():
    tasks.clear()


def create_task():
    return client.post("/tasks", json={"title": "Learn DevOps"})


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_create_task():
    response = create_task()
    assert response.status_code == 201
    assert response.json()["completed"] is False
    assert "created_at" in response.json()


def test_list_and_get_task():
    task_id = create_task().json()["id"]
    assert len(client.get("/tasks").json()) == 1
    assert client.get(f"/tasks/{task_id}").json()["title"] == "Learn DevOps"


def test_update_task():
    task_id = create_task().json()["id"]
    response = client.put(f"/tasks/{task_id}", json={"title": "Learn Docker"})
    assert response.json()["title"] == "Learn Docker"


def test_complete_task():
    task_id = create_task().json()["id"]
    response = client.patch(f"/tasks/{task_id}/complete")
    assert response.json()["completed"] is True


def test_delete_task():
    task_id = create_task().json()["id"]
    assert client.delete(f"/tasks/{task_id}").status_code == 204
    assert client.get(f"/tasks/{task_id}").status_code == 404


def test_unknown_task():
    assert client.get("/tasks/999").status_code == 404


def test_invalid_task():
    assert client.post("/tasks", json={"title": ""}).status_code == 422


def test_metrics():
    create_task()
    client.get("/tasks/999")
    body = client.get("/metrics/").text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds" in body
    assert 'http_errors_total{path="/tasks/{task_id}",status="404"}' in body


def test_security_headers():
    headers = client.get("/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["cross-origin-resource-policy"] == "same-origin"