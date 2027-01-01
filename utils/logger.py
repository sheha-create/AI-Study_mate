"""Logging setup for AI StudyMate.

Logs are written to storage/logs/app.log (storage/ is excluded from Git)
as well as to stdout so that `streamlit run` shows them in the terminal.
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import get_settings

_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_configured = False


def _configure() -> None:
    global _configured
    if _configured:
        return
    settings = get_settings()
    root = logging.getLogger("studymate")
    root.setLevel(getattr(logging, settings.log_level, logging.INFO))
    root.propagate = False

    formatter = logging.Formatter(_FORMAT)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)

    try:
        log_dir: Path = settings.logs_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError:  # pragma: no cover - logging must never break the app
        pass

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger under the ``studymate`` root logger."""
    _configure()
    return logging.getLogger(f"studymate.{name}")
