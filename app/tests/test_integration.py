"""Integration tests verifying end-to-end persistence and HTTP API workflows."""

import os

import pytest

os.environ.setdefault("SKIP_APP_AUTOCREATE", "1")

from app.main import create_app


@pytest.fixture
def live_client(tmp_path):
    db_url = os.getenv("TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'integration.db'}")
    application = create_app(db_url=db_url, fault_rate=0.0)
    application.config["TESTING"] = True
    return application.test_client()


def test_end_to_end_task_lifecycle(live_client):
    create_resp = live_client.post(
        "/api/tasks",
        json={"title": "Verify PostgreSQL restore", "priority": "high"},
    )
    assert create_resp.status_code == 201
    task_id = create_resp.json["id"]

    fetch_resp = live_client.get(f"/api/tasks/{task_id}")
    assert fetch_resp.status_code == 200
    assert fetch_resp.json["title"] == "Verify PostgreSQL restore"

    patch_resp = live_client.patch(f"/api/tasks/{task_id}", json={"status": "done"})
    assert patch_resp.status_code == 200
    assert patch_resp.json["status"] == "done"

    del_resp = live_client.delete(f"/api/tasks/{task_id}")
    assert del_resp.status_code == 200


def test_readiness_and_liveness_under_db_load(live_client):
    for idx in range(5):
        resp = live_client.post("/api/tasks", json={"title": f"Task #{idx}", "priority": "medium"})
        assert resp.status_code == 201

    assert live_client.get("/readyz").status_code == 200
    assert live_client.get("/api/tasks").json["count"] >= 5


def test_priority_filtering_with_persisted_records(live_client):
    live_client.post("/api/tasks", json={"title": "P1 task", "priority": "high"})
    live_client.post("/api/tasks", json={"title": "P3 task", "priority": "low"})
    high_tasks = live_client.get("/api/tasks?priority=high").json["tasks"]
    assert any(t["title"] == "P1 task" for t in high_tasks)
    assert all(t["priority"] == "high" for t in high_tasks)
