"""Task Manager REST API with Prometheus metrics, structured JSON logging, and health probes."""

import json
import logging
import os
import random
import sys
import time
from datetime import datetime, timezone

from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.db import TaskStore

VALID_PRIORITIES = {"low", "medium", "high"}
VALID_STATUSES = {"pending", "in_progress", "done"}

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests served by taskapi",
    ["version", "method", "path", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["version", "method", "path"],
)


def _setup_logger() -> logging.Logger:
    logger = logging.getLogger("taskapi")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def create_app(db_url: str | None = None, fault_rate: float | None = None) -> Flask:
    flask_app = Flask(__name__)
    logger = _setup_logger()
    store = TaskStore(db_url=db_url)
    store.wait_for_db()

    app_version = os.getenv("APP_VERSION", "1.1.0")
    configured_fault = (
        fault_rate if fault_rate is not None else float(os.getenv("FAULT_RATE", "0.0"))
    )
    flask_app.config["STORE"] = store
    flask_app.config["APP_VERSION"] = app_version
    flask_app.config["FAULT_RATE"] = configured_fault

    @flask_app.before_request
    def _before_request():
        g.start_time = time.perf_counter()

    @flask_app.after_request
    def _after_request(response):
        elapsed_s = time.perf_counter() - getattr(g, "start_time", time.perf_counter())
        if request.path != "/metrics":
            HTTP_REQUESTS_TOTAL.labels(
                app_version, request.method, request.path, str(response.status_code)
            ).inc()
            HTTP_REQUEST_DURATION.labels(app_version, request.method, request.path).observe(
                elapsed_s
            )
            log_record = {
                "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
                "level": "ERROR" if response.status_code >= 500 else "INFO",
                "event": "request",
                "version": app_version,
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "duration_ms": round(elapsed_s * 1000, 2),
            }
            logger.info(json.dumps(log_record))
        return response

    @flask_app.get("/")
    def root():
        return jsonify(
            {
                "service": "taskapi",
                "version": app_version,
                "status": "running",
                "endpoints": ["/health", "/healthz", "/readyz", "/metrics", "/api/tasks"],
            }
        ), 200

    @flask_app.get("/health")
    @flask_app.get("/healthz")
    def healthz():
        return jsonify({"status": "UP", "version": app_version}), 200

    @flask_app.get("/ready")
    @flask_app.get("/readyz")
    def readyz():
        try:
            store.ping()
            return jsonify({"status": "ready", "database": "ok", "version": app_version}), 200
        except Exception as err:
            return jsonify({"status": "not_ready", "database": str(err)}), 503

    @flask_app.get("/metrics")
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    @flask_app.get("/api/tasks")
    def list_tasks():
        if configured_fault > 0 and random.random() < configured_fault:
            return jsonify({"error": "injected canary fault"}), 500

        priority = request.args.get("priority")
        if priority and priority not in VALID_PRIORITIES:
            return jsonify({"error": f"invalid priority: {priority}"}), 400
        tasks = store.list_tasks(priority=priority)
        return jsonify({"tasks": tasks, "count": len(tasks), "version": app_version}), 200

    @flask_app.post("/api/tasks")
    def create_task():
        payload = request.get_json(silent=True) or {}
        title = str(payload.get("title", "")).strip()
        priority = str(payload.get("priority", "medium")).strip().lower()
        status = str(payload.get("status", "pending")).strip().lower()

        if not title:
            return jsonify({"error": "title is required"}), 400
        if priority not in VALID_PRIORITIES:
            return jsonify({"error": f"priority must be one of {sorted(VALID_PRIORITIES)}"}), 400
        if status not in VALID_STATUSES:
            return jsonify({"error": f"status must be one of {sorted(VALID_STATUSES)}"}), 400

        created_at = datetime.now(timezone.utc).isoformat()
        task = store.create_task(title=title, priority=priority, status=status, created_at=created_at)
        return jsonify(task), 201

    @flask_app.get("/api/tasks/<int:task_id>")
    def get_task(task_id: int):
        task = store.get_task(task_id)
        if not task:
            return jsonify({"error": "task not found"}), 404
        return jsonify(task), 200

    @flask_app.patch("/api/tasks/<int:task_id>")
    def update_task(task_id: int):
        payload = request.get_json(silent=True) or {}
        status = payload.get("status")
        priority = payload.get("priority")
        if status is not None and status not in VALID_STATUSES:
            return jsonify({"error": f"status must be one of {sorted(VALID_STATUSES)}"}), 400
        if priority is not None and priority not in VALID_PRIORITIES:
            return jsonify({"error": f"priority must be one of {sorted(VALID_PRIORITIES)}"}), 400

        updated = store.update_task(task_id, status=status, priority=priority)
        if not updated:
            return jsonify({"error": "task not found"}), 404
        return jsonify(updated), 200

    @flask_app.delete("/api/tasks/<int:task_id>")
    def delete_task(task_id: int):
        if not store.delete_task(task_id):
            return jsonify({"error": "task not found"}), 404
        return jsonify({"deleted": task_id}), 200

    return flask_app


app = create_app() if os.getenv("SKIP_APP_AUTOCREATE") != "1" else None


if __name__ == "__main__":
    application = app or create_app()
    application.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
