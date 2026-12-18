import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict

SENSITIVE_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"(api[_-]?key\s*[:=]\s*)['\"]?[A-Za-z0-9\-._]{8,}['\"]?", re.IGNORECASE),
    re.compile(r"([?&](?:api[-_]?key|token|access_token|secret)\s*=\s*)[^&\s'\"]+", re.IGNORECASE),
    re.compile(r"((?:password|refresh_token|access_token|preview_token|secret_key|token)\s*[:=]\s*)['\"]?[^'\"\s,}]+['\"]?", re.IGNORECASE),
    re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:/\s@]+:)([^@\s]+)(@)"),
]


def redact_secrets(text: str) -> str:
    masked = text
    for pattern in SENSITIVE_PATTERNS:
        if pattern.groups == 3:
            masked = pattern.sub(r"\1[REDACTED]\3", masked)
        elif pattern.groups >= 1:
            masked = pattern.sub(r"\1[REDACTED]", masked)
        else:
            masked = pattern.sub("[REDACTED_TOKEN]", masked)
    return masked


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = record.request_id
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            payload["context"] = record.extra_data
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> logging.Logger:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    else:
        for h in root.handlers:
            h.setFormatter(JsonFormatter())
    return logging.getLogger("prophecy_ai")


logger = configure_logging()
