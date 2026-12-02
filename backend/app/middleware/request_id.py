"""Request ids: a valid incoming X-Request-ID (a proxy's) is reused, anything else is
replaced, so log lines and api_logs rows can't be forged or broken by the header."""

import re
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logger import request_id_var

VALID_REQUEST_ID = re.compile(rb"^[A-Za-z0-9._-]{1,64}$")


def request_id_from(scope: Scope) -> str:
    for name, value in scope.get("headers") or []:
        if name == b"x-request-id" and VALID_REQUEST_ID.match(value):
            return value.decode("ascii")
    return uuid.uuid4().hex


class RequestIDMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        request_id = request_id_from(scope)
        token = request_id_var.set(request_id)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                message["headers"].append((b"x-request-id", request_id.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            request_id_var.reset(token)
