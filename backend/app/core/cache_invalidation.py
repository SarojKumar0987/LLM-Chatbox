"""CacheService invalidation driven by the ORM: whatever code changes a subscription, plan, model or
role, the related cache entries are dropped right after the transaction commits.

- after_flush records the keys for every new, changed or deleted object of a cached type
  (in session.info, so it follows the transaction).
- AppSession.commit() deletes them once the commit succeeded; a rollback forgets them.

Bulk statements (insert()/update()/delete() on a table) aren't seen by the ORM; code that
uses them for cached tables invalidates explicitly (e.g. PlanService._invalidate).
"""

from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session

from app.core.constants import cache_keys
from app.core.logger import get_logger

logger = get_logger(__name__)

_KEYS = "cache_invalidate_keys"
_PATTERNS = "cache_invalidate_patterns"


def _keys_for(obj: Any) -> tuple[set[str], set[str]]:
    from app.models import (
        LLMModel,
        LLMProvider,
        Permission,
        Plan,
        PlanFeature,
        PlanModel,
        Role,
        RolePermission,
        Subscription,
    )

    if isinstance(obj, Subscription):
        return {cache_keys.user_subscription(obj.user_id)}, set()
    if isinstance(obj, Plan):
        return {cache_keys.ACTIVE_PLANS, cache_keys.plan_config(obj.id)}, set()
    if isinstance(obj, PlanFeature | PlanModel):
        return {cache_keys.ACTIVE_PLANS, cache_keys.plan_config(obj.plan_id)}, set()
    if isinstance(obj, LLMModel | LLMProvider):
        return {cache_keys.ACTIVE_MODELS, cache_keys.ACTIVE_PLANS}, {
            cache_keys.PLAN_CONFIG_PATTERN
        }
    if isinstance(obj, Role):
        return {cache_keys.role_permissions(obj.id)}, set()
    if isinstance(obj, RolePermission):
        return {cache_keys.role_permissions(obj.role_id)}, set()
    if isinstance(obj, Permission):
        return set(), {cache_keys.ROLE_PERMISSIONS_PATTERN}
    return set(), set()


@event.listens_for(Session, "after_flush")
def _collect(session: Session, _flush_context: Any) -> None:
    for obj in (*session.new, *session.dirty, *session.deleted):
        keys, patterns = _keys_for(obj)
        if keys:
            session.info.setdefault(_KEYS, set()).update(keys)
        if patterns:
            session.info.setdefault(_PATTERNS, set()).update(patterns)


@event.listens_for(Session, "after_rollback")
def _forget(session: Session) -> None:
    session.info.pop(_KEYS, None)
    session.info.pop(_PATTERNS, None)


def mark_stale(session: AsyncSession, *keys: str) -> None:
    session.sync_session.info.setdefault(_KEYS, set()).update(keys)


class AppSession(AsyncSession):
    async def commit(self) -> None:
        await super().commit()
        info = self.sync_session.info
        keys, patterns = info.pop(_KEYS, set()), info.pop(_PATTERNS, set())
        if keys or patterns:
            await invalidate(keys, patterns)


async def invalidate(
    keys: set[str], patterns: set[str] | frozenset[str] = frozenset()
) -> None:
    from app.core.redis import get_redis
    from app.services.cache_service import CacheService

    cache = CacheService(get_redis())
    if keys:
        await cache.delete(*sorted(keys))
    for pattern in patterns:
        await cache.delete_by_pattern(pattern)
    logger.debug(
        "cache_invalidated", extra={"keys": len(keys), "patterns": sorted(patterns)}
    )


def session_factory(engine: AsyncEngine) -> async_sessionmaker[AppSession]:
    return async_sessionmaker(engine, class_=AppSession, expire_on_commit=False)
