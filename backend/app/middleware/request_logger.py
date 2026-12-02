import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.logger import get_logger, request_id_var, safe_request_path, user_id_var
from app.core.metrics import observe_http

logger = get_logger("app.request")

GRAPHQL_PATH = "/graphql"


def is_logged(path: str) -> bool:
    return path.startswith(settings.API_PREFIX) or path.rstrip("/") == GRAPHQL_PATH


class RequestLoggerMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        user_token = user_id_var.set(None)
        start = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed = time.perf_counter() - start
            duration_ms = int(elapsed * 1000)
            path = safe_request_path(scope["path"], settings.API_PREFIX)
            observe_http(scope["method"], path, status_code, elapsed)
            client = scope.get("client")
            ip = client[0] if client else None
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                    "ip": ip,
                },
            )
            if settings.API_LOG_TO_DB and is_logged(scope["path"]):
                headers = dict(scope.get("headers") or [])
                await _write_api_log(scope, path, status_code, duration_ms, ip, headers)
            user_id_var.reset(user_token)


async def _write_api_log(
    scope: Scope,
    path: str,
    status_code: int,
    duration_ms: int,
    ip: str | None,
    headers: dict[bytes, bytes],
) -> None:
    from app.api.dependencies import get_session_factory, resolve
    from app.models import APILog

    session_factory = await resolve(scope.get("app"), get_session_factory)
    user_id = user_id_var.get()
    try:
        async with session_factory() as session:
            session.add(
                APILog(
                    user_id=uuid.UUID(user_id) if user_id else None,
                    request_id=request_id_var.get(),
                    method=scope["method"],
                    path=path[:500],
                    status_code=status_code,
                    duration_ms=duration_ms,
                    ip_address=ip,
                    user_agent=headers.get(b"user-agent", b"").decode()[:500] or None,
                )
            )
            await session.commit()
    except Exception:
        logger.warning("api_log_write_failed", exc_info=True)
