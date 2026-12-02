import contextlib
import time
import uuid

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.logger import get_logger
from app.utils.redis_utils import redis_key

logger = get_logger(__name__)

STOP_KEY_TTL_SECONDS = 3600
CHECK_INTERVAL_SECONDS = 0.25


def stop_key(message_id: uuid.UUID) -> str:
    return redis_key("chat", "stop", message_id)


class GenerationControl:
    def __init__(self, redis: Redis):
        self.redis = redis

    async def request_stop(self, message_id: uuid.UUID) -> None:
        await self.redis.set(stop_key(message_id), "1", ex=STOP_KEY_TTL_SECONDS)

    async def is_stopped(self, message_id: uuid.UUID) -> bool:
        try:
            return await self.redis.get(stop_key(message_id)) is not None
        except RedisError:
            logger.warning("stop_check_failed", exc_info=True)
            return False

    async def clear(self, message_id: uuid.UUID) -> None:
        with contextlib.suppress(RedisError):
            await self.redis.delete(stop_key(message_id))


class StopWatcher:
    def __init__(self, control: GenerationControl | None, message_id: uuid.UUID):
        self.control = control
        self.message_id = message_id
        self._next_check = 0.0

    async def should_stop(self) -> bool:
        if self.control is None:
            return False
        now = time.monotonic()
        if now < self._next_check:
            return False
        self._next_check = now + CHECK_INTERVAL_SECONDS
        return await self.control.is_stopped(self.message_id)
