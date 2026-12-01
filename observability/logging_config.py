"""Structured JSON logging helper for microservices shipped via Promtail -> Loki."""

import json
import logging
import sys
from datetime import datetime, timezone


class JsonLogFormatter(logging.Formatter):
    """Emits single-line JSON records suitable for Promtail/Filebeat pipelines."""

    def __init__(self, service: str = "taskapi", version: str = "1.1.0"):
        super().__init__()
        self.service = service
        self.version = version

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "service": self.service,
            "version": self.version,
            "event": getattr(record, "event", "log"),
            "message": record.getMessage(),
        }
        return json.dumps(payload)


def configure_json_logger(service: str = "taskapi", version: str = "1.1.0") -> logging.Logger:
    logger = logging.getLogger(service)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter(service=service, version=version))
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger
