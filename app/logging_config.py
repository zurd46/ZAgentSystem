"""Zentrale Logging-Konfiguration (loguru).

Setzt das in ``settings.log_format`` gewählte Format tatsächlich um – zuvor war
``LOG_FORMAT=json`` reine Deko, da loguru nie konfiguriert wurde. Ergänzt zudem
eine **Correlation-/Request-ID** pro HTTP-Request (via ContextVar), damit sich
zusammengehörige Logzeilen in Produktion zuordnen lassen.
"""

from __future__ import annotations

import contextvars
import logging
import sys

from loguru import logger

from app.config import settings

# Pro Request gesetzte Correlation-ID (siehe RequestContextMiddleware in main.py).
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)

_configured = False


def _inject_request_id(record: dict) -> None:
    """loguru-Patcher: hängt die aktuelle Request-ID an jeden Log-Record."""
    record["extra"].setdefault("request_id", request_id_var.get())


class _InterceptHandler(logging.Handler):
    """Leitet stdlib-Logging (uvicorn, sqlalchemy, ...) durch loguru."""

    def emit(self, record: logging.LogRecord) -> None:  # pragma: no cover - dünn
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1
        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def configure_logging() -> None:
    """Richtet loguru einmalig gemäß Konfiguration ein (idempotent)."""
    global _configured
    if _configured:
        return
    _configured = True

    logger.remove()
    logger.configure(patcher=_inject_request_id)

    level = (settings.log_level or "INFO").upper()

    if (settings.log_format or "").lower() == "json":
        # Maschinen-lesbar für Log-Aggregation (Loki/ELK/CloudWatch).
        logger.add(
            sys.stderr,
            level=level,
            serialize=True,
            backtrace=False,
            diagnose=False,
            enqueue=True,
        )
    else:
        logger.add(
            sys.stderr,
            level=level,
            colorize=True,
            format=(
                "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
                "<level>{level: <8}</level> | "
                "<cyan>req={extra[request_id]}</cyan> | "
                "<level>{message}</level>"
            ),
            backtrace=False,
            diagnose=False,
            enqueue=True,
        )

    # stdlib-Logger (uvicorn/gunicorn/sqlalchemy) durch loguru leiten.
    logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "gunicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers = [_InterceptHandler()]
        lg.propagate = False

    logger.info(f"Logging konfiguriert (format={settings.log_format}, level={level})")
