"""Transport-level rate limits for every HTTP request (pure ASGI, so streaming and
WebSockets pass through untouched).

Each request counts once per client IP (rule "ip") and, with a valid access token, once
per user (rule "api"). Over a limit: HTTP 429 with Retry-After and the standard
{"error": ...} body, before the request reaches GraphQL. Not counted: health probes,
payment webhooks (signature-verified; gateways retry), CORS preflights and WebSockets
(subscriptions are limited per operation).

The limiter comes from the get_rate_limiter provider, so tests can override it like any
dependency (app.dependency_overrides).
"""

import json

from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.dependencies import (
    bearer_token,
    client_ip,
    get_rate_limiter,
    resolve,
    token_user_id,
)
from app.core.config import settings
from app.core.constants.rate_limits import (
    EXEMPT_PATH_PREFIXES,
    EXEMPT_PATH_SUFFIXES,
    api_rule,
    ip_rule,
)
from app.core.logger import get_logger, safe_request_path
from app.responses.exceptions import RateLimitException
from app.responses.handlers import error_body
from app.schemas.rate_limit import RateLimitRule
from app.services.rate_limit_service import RateLimitService

logger = get_logger(__name__)


def is_exempt(path: str, method: str) -> bool:
    return (
        method == "OPTIONS"
        or path.startswith(EXEMPT_PATH_PREFIXES)
        or path.rstrip("/").endswith(EXEMPT_PATH_SUFFIXES)
    )


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def _limiter(self, scope: Scope) -> RateLimitService:
        return await resolve(scope.get("app"), get_rate_limiter)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or is_exempt(scope["path"], scope["method"]):
            await self.app(scope, receive, send)
            return
        connection = HTTPConnection(scope)
        checks: list[tuple[RateLimitRule, str]] = [
            (ip_rule(), f"ip:{client_ip(connection)}")
        ]
        user_id = token_user_id(bearer_token(connection))
        if user_id:
            checks.append((api_rule(), f"user:{user_id}"))
        limiter = await self._limiter(scope)
        for rule, identifier in checks:
            result = await limiter.check(
                rule.scope, identifier, rule.limit, rule.window_seconds
            )
            if not result.allowed:
                logger.warning(
                    "rate_limited",
                    extra={
                        "scope": rule.scope,
                        "path": safe_request_path(scope["path"], settings.API_PREFIX),
                    },
                )
                await self._reject(scope, send, result.retry_after)
                return
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(scope: Scope, send: Send, retry_after: int) -> None:
        exc = RateLimitException(retry_after=retry_after)
        body = (
            b""
            if scope["method"] == "HEAD"
            else json.dumps(
                error_body(exc.code, exc.message, exc.details, exc.reason)
            ).encode()
        )
        await send(
            {
                "type": "http.response.start",
                "status": exc.status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"retry-after", str(retry_after).encode()),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
