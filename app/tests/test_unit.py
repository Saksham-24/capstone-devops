"""Unit tests for the Task Manager API (12 tests)."""

import os
from unittest.mock import patch

import pytest

os.environ.setdefault("SKIP_APP_AUTOCREATE", "1")

from app.db import TaskStore
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    db_file = tmp_path / "unit_tasks.db"
    application = create_app(db_url=f"sqlite:///{db_file}", fault_rate=0.0)
    application.config["TESTING"] = True
    return application.test_client()


def test_root_metadata(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json["service"] == "taskapi"


def test_health_and_healthz(client):
    assert client.get("/health").json["status"] == "UP"
    assert client.get("/healthz").json["status"] == "UP"


def test_readyz(client):
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json["database"] == "ok"


def test_create_and_list_tasks(client):
    created = client.post("/api/tasks", json={"title": "Configure Prometheus", "priority": "high"})
    assert created.status_code == 201
    assert created.json["priority"] == "high"
    listed = client.get("/api/tasks")
    assert listed.status_code == 200
    assert listed.json["count"] == 1


def test_priority_filter(client):
    client.post("/api/tasks", json={"title": "Low item", "priority": "low"})
    client.post("/api/tasks", json={"title": "High item", "priority": "high"})
    filtered = client.get("/api/tasks?priority=high")
    assert filtered.status_code == 200
    assert filtered.json["count"] == 1
    assert filtered.json["tasks"][0]["title"] == "High item"


def test_invalid_priority_filter_rejected(client):
    resp = client.get("/api/tasks?priority=urgent")
    assert resp.status_code == 400


def test_create_task_requires_title(client):
    resp = client.post("/api/tasks", json={"priority": "high"})
    assert resp.status_code == 400


def test_create_task_rejects_bad_priority(client):
    resp = client.post("/api/tasks", json={"title": "Bad priority", "priority": "critical"})
    assert resp.status_code == 400


def test_get_update_delete_task(client):
    created = client.post("/api/tasks", json={"title": "Deploy Canary"}).json
    tid = created["id"]
    assert client.get(f"/api/tasks/{tid}").status_code == 200
    patched = client.patch(f"/api/tasks/{tid}", json={"status": "done"})
    assert patched.status_code == 200
    assert patched.json["status"] == "done"
    assert client.delete(f"/api/tasks/{tid}").status_code == 200
    assert client.get(f"/api/tasks/{tid}").status_code == 404


def test_metrics_endpoint_exposes_prometheus_counters(client):
    client.get("/healthz")
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert b"http_requests_total" in metrics.data
    assert b"http_request_duration_seconds" in metrics.data


def test_fault_injection_returns_500(tmp_path):
    db_file = tmp_path / "fault.db"
    faulty_app = create_app(db_url=f"sqlite:///{db_file}", fault_rate=1.0)
    faulty_app.config["TESTING"] = True
    resp = faulty_app.test_client().get("/api/tasks")
    assert resp.status_code == 500


def test_db_wait_retries_transient_errors(tmp_path):
    store = TaskStore(db_url=f"sqlite:///{tmp_path / 'retry.db'}")
    calls = {"count": 0}
    orig_init = store.init_schema

    def flaky_init():
        calls["count"] += 1
        if calls["count"] < 2:
            raise RuntimeError("NetworkPolicy transient refusal")
        orig_init()

    with patch.object(store, "init_schema", side_effect=flaky_init):
        store.wait_for_db(retries=3, base_delay=0.01)
    assert calls["count"] == 2
