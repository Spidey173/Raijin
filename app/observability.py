import json
import logging
import re
import sys
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import datetime, timezone
from logging import LogRecord
from uuid import uuid4

from fastapi import Request, Response

job_id_context: ContextVar[str | None] = ContextVar("job_id", default=None)
request_id_context: ContextVar[str | None] = ContextVar("request_id", default="system")
request_logger = logging.getLogger("raijin.http")
_UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$"
)


class JsonLogFormatter(logging.Formatter):
    def format(self, record: LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "job_id": job_id_context.get(),
            "request_id": request_id_context.get(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_logging() -> None:
    root_logger = logging.getLogger()
    if any(isinstance(handler.formatter, JsonLogFormatter) for handler in root_logger.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    root_logger.handlers = [handler]
    root_logger.setLevel(logging.INFO)
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        server_logger = logging.getLogger(logger_name)
        server_logger.handlers = []
        server_logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True


async def bind_request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    supplied_request_id = request.headers.get("X-Request-ID", "").strip()
    request_id = supplied_request_id[:128] if supplied_request_id else str(uuid4())
    request_token = request_id_context.set(request_id)
    path_parts = request.url.path.strip("/").split("/")
    candidate_job_id = path_parts[1] if len(path_parts) > 1 and path_parts[0] == "jobs" else ""
    job_id = candidate_job_id if _UUID_PATTERN.fullmatch(candidate_job_id) else None
    job_token = job_id_context.set(job_id)
    try:
        request_logger.info("request_started method=%s path=%s", request.method, request.url.path)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        request_logger.info("request_completed status_code=%s", response.status_code)
        return response
    except Exception:
        request_logger.exception("request_failed method=%s path=%s", request.method, request.url.path)
        raise
    finally:
        job_id_context.reset(job_token)
        request_id_context.reset(request_token)
