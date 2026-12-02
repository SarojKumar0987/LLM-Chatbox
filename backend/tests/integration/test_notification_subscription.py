"""notificationReceived: live delivery, replay with `since`, no duplicates, per-user
isolation, completion at token expiry, and rejection of deactivated accounts."""

import asyncio
from datetime import timedelta

from app.core.config import settings
from app.utils.datetime_utils import utcnow
from tests.integration.conftest import register_and_login
from tests.integration.helpers import services, user_by_email
from tests.integration.ws_client import GraphQLWebSocket

SUBSCRIPTION = """subscription($since: DateTime) {
  notificationReceived(since: $since) { id type title createdAt } }"""


async def notify(ctx, email: str, title: str) -> None:
    async with ctx.session_factory() as session:
        user = await user_by_email(session, email)
        await services(session, ctx).notifications.notify(user.id, "system", title)
        await session.commit()


async def next_data(ws: GraphQLWebSocket, op_id: str, timeout: float = 5) -> dict:
    while True:
        message = await asyncio.wait_for(ws.receive(), timeout)
        if message.get("id") == op_id:
            assert message["type"] == "next", message
            assert not message["payload"].get("errors"), message
            return message["payload"]["data"]["notificationReceived"]


async def test_live_delivery_and_isolation(client, ctx, monkeypatch):
    monkeypatch.setattr(settings, "NOTIFICATION_POLL_SECONDS", 0.05)
    headers = await register_and_login(client)
    await register_and_login(client, "other@example.com")
    await notify(ctx, "user@example.com", "before subscribing")

    async with GraphQLWebSocket(ctx.app) as ws:
        await ws.init({"Authorization": headers["Authorization"]})
        op_id = await ws.subscribe(SUBSCRIPTION)
        await asyncio.sleep(0.2)
        await notify(ctx, "other@example.com", "someone else's")
        await notify(ctx, "user@example.com", "first")
        await notify(ctx, "user@example.com", "second")
        received = [await next_data(ws, op_id), await next_data(ws, op_id)]
        assert [n["title"] for n in received] == ["first", "second"]
        await asyncio.sleep(0.3)
        await notify(ctx, "user@example.com", "third")
        assert (await next_data(ws, op_id))["title"] == "third"


async def test_since_replays_missed_notifications(client, ctx, monkeypatch):
    monkeypatch.setattr(settings, "NOTIFICATION_POLL_SECONDS", 0.05)
    headers = await register_and_login(client)
    since = (utcnow() - timedelta(seconds=1)).isoformat()
    await notify(ctx, "user@example.com", "missed while offline")

    async with GraphQLWebSocket(ctx.app) as ws:
        await ws.init({"Authorization": headers["Authorization"]})
        op_id = await ws.subscribe(SUBSCRIPTION, {"since": since})
        assert (await next_data(ws, op_id))["title"] == "missed while offline"


async def test_completes_when_token_expires(client, ctx, monkeypatch):
    monkeypatch.setattr(settings, "NOTIFICATION_POLL_SECONDS", 0.05)
    headers = await register_and_login(client)
    monkeypatch.setattr(
        "app.graphql.subscriptions.notification_subscriptions.decode_access_token",
        lambda token: {"exp": 0},
    )
    async with GraphQLWebSocket(ctx.app) as ws:
        await ws.init({"Authorization": headers["Authorization"]})
        data, errors = await ws.results(await ws.subscribe(SUBSCRIPTION))
    assert data == [] and errors == []


async def test_deactivated_account_is_rejected(client, ctx, monkeypatch):
    monkeypatch.setattr(settings, "NOTIFICATION_POLL_SECONDS", 0.05)
    headers = await register_and_login(client)
    async with GraphQLWebSocket(ctx.app) as ws:
        await ws.init({"Authorization": headers["Authorization"]})
        op_id = await ws.subscribe(SUBSCRIPTION)
        await asyncio.sleep(0.2)
        async with ctx.session_factory() as session:
            (await user_by_email(session, "user@example.com")).is_active = False
            await session.commit()
        _, errors = await ws.results(op_id)
    assert errors and errors[0]["extensions"]["code"] == "UNAUTHENTICATED"
