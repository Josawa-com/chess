"""Structured JSON logging with no credentials on disk."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chess_ai.core.config import LoggingSettings

_HANDLER_MARKER = "_nexus_chess_ai_handler"
_LOGGER_NAME = "chess_ai"

# Library loggers must stay silent until configure_logging() installs a real
# handler. Without this, Python's last-resort handler prints warnings to stderr
# and pollutes CLI output.
_package_logger = logging.getLogger(_LOGGER_NAME)
_package_logger.addHandler(logging.NullHandler())
_package_logger.propagate = False


class JsonFormatter(logging.Formatter):
    """One JSON object per line, including selected structured fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        event = getattr(record, "event", None)
        if event is not None:
            payload["event"] = event
        data = getattr(record, "data", None)
        if data is not None:
            payload["data"] = data
        return json.dumps(payload, ensure_ascii=False, default=str)


class HumanFormatter(logging.Formatter):
    """Readable file/console format for diagnostics."""

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        event = getattr(record, "event", None)
        return f"{base} event={event}" if event else base


def configure_logging(settings: LoggingSettings, data_dir: Path) -> Path | None:
    """Install a single file handler (and optional console handler).

    Returns the log path, or None if file logging is not configured.
    """
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(settings.level)
    logger.propagate = False
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_MARKER, False):
            logger.removeHandler(handler)
            handler.close()

    fmt: logging.Formatter
    if settings.json_logs:
        fmt = JsonFormatter()
    else:
        fmt = HumanFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")

    log_path: Path | None = None
    if settings.file_name:
        logs_dir = data_dir / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = logs_dir / settings.file_name
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        setattr(file_handler, _HANDLER_MARKER, True)
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)

    if settings.console:
        console_handler = logging.StreamHandler(sys.stderr)
        setattr(console_handler, _HANDLER_MARKER, True)
        console_handler.setFormatter(fmt)
        logger.addHandler(console_handler)

    return log_path


def get_logger(name: str = "app") -> logging.Logger:
    return logging.getLogger(f"{_LOGGER_NAME}.{name}")
