"""notificationReceived: the signed-in user's new notifications, pushed as they are created.

Notifications are written by request handlers and by background workers in other
processes, so the stream polls the database (one indexed query per interval, each in its
own short-lived session) instead of relying on in-process events. Each poll looks back
NOTIFICATION_LOOKBACK_SECONDS so rows committed late are still delivered; ids already sent
are excluded, so nothing is sent twice.

The stream ends (completes) when the access token used to open the WebSocket expires: the
client reconnects with a fresh token and passes `since` (its newest notification's
createdAt) to resume without gaps. A deactivated account gets UNAUTHENTICATED.
"""

import asyncio
import time
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta

import strawberry

from app.core.config import settings
from app.core.security import decode_access_token
from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated
from app.graphql.types.notification_type import NotificationType
from app.responses import messages as msg
from app.responses.exceptions import UnauthorizedException
from app.schemas.chat_schema import NotificationOut
from app.utils.datetime_utils import utcnow

BATCH = 50
MAX_REPLAY = timedelta(days=7)


@strawberry.type
class NotificationSubscription:
    @strawberry.subscription(
        extensions=[authenticated()],
        description=(
            "Your new notifications as they arrive. Pass `since` (the newest createdAt you "
            "have) after a reconnect to receive the ones you missed. Completes when the "
            "connection's access token expires; reconnect with a fresh token."
        ),
    )
    async def notification_received(
        self, info: GQLInfo, since: datetime | None = None
    ) -> AsyncGenerator[NotificationType]:
        user = await info.context.require_user()
        token = info.context.token
        expires_at = float(decode_access_token(token)["exp"]) if token else time.time()

        started = utcnow()
        floor = started if since is None else max(since, started - MAX_REPLAY)
        cursor = floor
        lookback = timedelta(seconds=settings.NOTIFICATION_LOOKBACK_SECONDS)
        sent: dict[uuid.UUID, datetime] = {}

        while time.time() < expires_at:
            async with info.context.isolated_services() as services:
                account = await services.auth.users.get(user.id)
                if account is None or not account.is_active:
                    raise UnauthorizedException(msg.ACCOUNT_UNAVAILABLE)
                rows = await services.notifications.notifications.created_since(
                    user.id, max(floor, cursor - lookback), sent.keys(), BATCH
                )
                items = [NotificationOut.model_validate(row) for row in rows]

            for item in items:
                sent[item.id] = item.created_at
                cursor = max(cursor, item.created_at)
                yield NotificationType.from_pydantic(item)

            horizon = cursor - lookback
            for key in [k for k, created in sent.items() if created < horizon]:
                del sent[key]

            if len(items) < BATCH:
                remaining = expires_at - time.time()
                await asyncio.sleep(
                    max(0.0, min(settings.NOTIFICATION_POLL_SECONDS, remaining))
                )
