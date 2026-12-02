"""Admin statistics: the dashboard, cache health and contents, and usage across all
users."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from redis.exceptions import RedisError

from app.core.constants import cache_keys
from app.core.logger import get_logger
from app.core.redis import check_redis
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.daily_usage_repository import (
    DailyUsageRepository,
    UsageTotals,
    UserUsage,
)
from app.repositories.token_usage_repository import ModelUsage, TokenUsageRepository
from app.responses.exceptions import BadRequestException
from app.schemas.admin_schema import DashboardStats
from app.services.cache_service import CacheService, counters
from app.utils.datetime_utils import usage_day

logger = get_logger(__name__)

MAX_DASHBOARD_DAYS = 366

KEY_GROUPS: tuple[tuple[str, str, str], ...] = (
    ("plans", "cache", "plan*"),
    ("models", "cache", "models:*"),
    ("permissions", "cache", "perms:*"),
    ("subscriptions", "cache", "user:*:subscription"),
    ("rate_limits", "ratelimit", "*"),
    ("usage_meters", "usage", "*"),
)


@dataclass(frozen=True)
class CacheStats:
    redis_ok: bool
    latency_ms: float | None
    error: str | None
    used_memory: str | None
    connected_clients: int | None
    keyspace_hits: int | None
    keyspace_misses: int | None
    process_hits: int
    process_misses: int
    process_errors: int
    keys: dict[str, int]

    @property
    def hit_rate(self) -> float | None:
        total = self.process_hits + self.process_misses
        return round(self.process_hits / total, 4) if total else None


@dataclass(frozen=True)
class UsageStats:
    since: datetime
    totals: UsageTotals
    by_model: list[ModelUsage]
    top_users: list[UserUsage]

    @property
    def average_cost_per_message(self) -> Decimal | None:
        if not self.totals.messages:
            return None
        return (self.totals.cost / self.totals.messages).quantize(Decimal("0.000001"))


class StatsService:
    def __init__(
        self,
        cache: CacheService,
        tokens: TokenUsageRepository,
        daily: DailyUsageRepository,
        analytics: AnalyticsRepository | None = None,
    ):
        self.cache = cache
        self.tokens = tokens
        self.daily = daily
        self.analytics = analytics

    async def dashboard(
        self, since: datetime | None = None, until: datetime | None = None
    ) -> DashboardStats:
        """Platform figures for [since, until) (default: the last 30 days), cached
        briefly so a busy admin panel doesn't rerun the aggregates on every refresh."""
        assert self.analytics is not None
        now = datetime.now(UTC)
        until = (until or now).astimezone(UTC)
        until = min(until, now)
        until = until.replace(second=0, microsecond=0) + timedelta(minutes=1)
        since = (since or until - timedelta(days=30)).astimezone(UTC)
        if since >= until:
            raise BadRequestException("'since' must be before 'until'")
        if until - since > timedelta(days=MAX_DASHBOARD_DAYS):
            raise BadRequestException(
                f"The period can be at most {MAX_DASHBOARD_DAYS} days"
            )
        analytics = self.analytics

        async def load() -> dict:
            usage, providers = await analytics.usage(since, until)
            return DashboardStats(
                since=since,
                until=until,
                users=await analytics.users(since, until),
                subscriptions=await analytics.subscriptions(since, until),
                revenue=await analytics.revenue(since, until),
                chat=await analytics.chat(since, until),
                usage=usage,
                providers=providers,
                api=await analytics.api(since, until),
                generated_at=datetime.now(UTC),
            ).model_dump(mode="json")

        return DashboardStats.model_validate(
            await self.cache.get_or_set(
                cache_keys.dashboard(since, until),
                load,
                cache_keys.DASHBOARD_TTL_SECONDS,
            )
        )

    async def cache_stats(self) -> CacheStats:
        redis = self.cache.redis
        health = await check_redis(redis)
        info: dict = {}
        if health.ok:
            try:
                for section in ("memory", "clients", "stats"):
                    info.update(await redis.info(section))
            except RedisError, NotImplementedError, KeyError:
                logger.warning("redis_info_unavailable")
        keys = {}
        for label, namespace, pattern in KEY_GROUPS:
            keys[label] = (
                await CacheService(redis, namespace).count(pattern) if health.ok else 0
            )
        return CacheStats(
            redis_ok=health.ok,
            latency_ms=health.latency_ms,
            error=health.error,
            used_memory=info.get("used_memory_human"),
            connected_clients=info.get("connected_clients"),
            keyspace_hits=info.get("keyspace_hits"),
            keyspace_misses=info.get("keyspace_misses"),
            process_hits=counters.hits,
            process_misses=counters.misses,
            process_errors=counters.errors,
            keys=keys,
        )

    async def clear_cache(self, namespace: str) -> int:
        pattern = cache_keys.NAMESPACES.get(namespace)
        if pattern is None:
            raise BadRequestException(f"Unknown cache namespace '{namespace}'")
        deleted = await self.cache.delete_by_pattern(pattern)
        logger.info("cache_cleared", extra={"namespace": namespace, "deleted": deleted})
        return deleted

    async def usage_stats(self, days: int, top: int) -> UsageStats:
        now = datetime.now(UTC)
        start_day = usage_day(now) - timedelta(days=days - 1)
        since = now - timedelta(days=days)
        return UsageStats(
            since=since,
            totals=await self.daily.totals(start_day),
            by_model=await self.tokens.by_model(since),
            top_users=await self.daily.top_users(start_day, top),
        )
