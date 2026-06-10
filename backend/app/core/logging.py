from __future__ import annotations

import logging as stdlib_logging
import sys

try:
    import structlog
except ImportError:  # pragma: no cover
    structlog = None

from .config import settings


_configured = False


def _add_service_name(
    logger: stdlib_logging.Logger,
    method_name: str,
    event_dict: dict,
) -> dict:
    event_dict.setdefault("service", "idisha-api")
    return event_dict


def _configure_logging() -> None:
    global _configured

    if _configured:
        return

    if structlog is None:
        handler = stdlib_logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            stdlib_logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        root_logger = stdlib_logging.getLogger()
        root_logger.handlers.clear()
        root_logger.addHandler(handler)
        root_logger.setLevel(stdlib_logging.DEBUG if settings.DEBUG else stdlib_logging.INFO)
        _configured = True
        return

    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        _add_service_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    renderer = (
        structlog.dev.ConsoleRenderer(colors=True)
        if settings.DEBUG
        else structlog.processors.JSONRenderer()
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = stdlib_logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = stdlib_logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(stdlib_logging.DEBUG if settings.DEBUG else stdlib_logging.INFO)

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    _configured = True


def get_logger(name: str):
    _configure_logging()
    if structlog is None:
        return stdlib_logging.getLogger(name)
    return structlog.get_logger(name)
