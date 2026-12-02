"""A minimal in-process graphql-transport-ws client: drives the ASGI app's WebSocket directly,
on the test's event loop (no network, no extra dependency)."""

import asyncio
import json
from typing import Any, Self

PROTOCOL = "graphql-transport-ws"
TIMEOUT = 10


class WebSocketClosed(Exception):
    def __init__(self, code: int, reason: str = ""):
        super().__init__(f"WebSocket closed: {code} {reason}")
        self.code = code
        self.reason = reason


class GraphQLWebSocket:
    def __init__(
        self, app, path: str = "/graphql", headers: dict[str, str] | None = None
    ):
        self.app = app
        self.path = path
        self.headers = headers or {}
        self._to_app: asyncio.Queue = asyncio.Queue()
        self._from_app: asyncio.Queue = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._next_id = 0

    async def __aenter__(self) -> Self:
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "ws",
            "path": self.path,
            "raw_path": self.path.encode(),
            "root_path": "",
            "query_string": b"",
            "headers": [
                (b"host", b"test"),
                (b"sec-websocket-protocol", PROTOCOL.encode()),
            ]
            + [(k.lower().encode(), v.encode()) for k, v in self.headers.items()],
            "subprotocols": [PROTOCOL],
            "client": ("127.0.0.1", 50000),
            "server": ("test", 80),
            "state": {},
        }
        self._task = asyncio.create_task(
            self.app(scope, self._to_app.get, self._from_app.put)
        )
        await self._to_app.put({"type": "websocket.connect"})
        message = await self._raw()
        if message["type"] == "websocket.close":
            raise WebSocketClosed(
                message.get("code", 1000), message.get("reason") or ""
            )
        assert (
            message["type"] == "websocket.accept"
            and message.get("subprotocol") == PROTOCOL
        ), message
        return self

    async def __aexit__(self, *exc) -> None:
        await self._to_app.put({"type": "websocket.disconnect", "code": 1000})
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, TIMEOUT)
            except TimeoutError, asyncio.CancelledError:
                self._task.cancel()

    async def _raw(self) -> dict:
        get = asyncio.ensure_future(self._from_app.get())
        done, _ = await asyncio.wait(
            {get, self._task}, timeout=TIMEOUT, return_when=asyncio.FIRST_COMPLETED
        )
        if get in done:
            return get.result()
        get.cancel()
        if self._task in done:
            self._task.result()
            raise WebSocketClosed(1006, "app finished without closing")
        raise TimeoutError("no WebSocket message from the app")

    async def send(self, message: dict) -> None:
        await self._to_app.put(
            {"type": "websocket.receive", "text": json.dumps(message)}
        )

    async def receive(self) -> dict:
        message = await self._raw()
        if message["type"] == "websocket.close":
            raise WebSocketClosed(
                message.get("code", 1000), message.get("reason") or ""
            )
        return json.loads(message["text"])

    async def init(self, payload: dict | None = None) -> dict:
        await self.send({"type": "connection_init", "payload": payload or {}})
        return await self.receive()

    async def subscribe(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> str:
        self._next_id += 1
        op_id = str(self._next_id)
        await self.send(
            {
                "id": op_id,
                "type": "subscribe",
                "payload": {"query": query, "variables": variables or {}},
            }
        )
        return op_id

    async def results(self, op_id: str) -> tuple[list[dict], list[dict]]:
        data, errors = [], []
        while True:
            message = await self.receive()
            if message.get("id") != op_id:
                continue
            if message["type"] == "next":
                if message["payload"].get("data") is not None:
                    data.append(message["payload"]["data"])
                errors.extend(message["payload"].get("errors") or [])
            elif message["type"] == "error":
                errors.extend(message["payload"])
                return data, errors
            elif message["type"] == "complete":
                return data, errors
