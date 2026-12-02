"""Time helpers. Usage days and daily limits follow USAGE_TIMEZONE (midnight there resets
daily limits); everything stored is timezone-aware UTC."""

from datetime import UTC, date, datetime, time, timedelta

from app.core.config import settings


def utcnow() -> datetime:
    return datetime.now(UTC)


def usage_day(now: datetime) -> date:
    return now.astimezone(settings.usage_tz).date()


def day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=settings.usage_tz)


def seconds_until_next_day(now: datetime) -> int:
    local = now.astimezone(settings.usage_tz)
    midnight = datetime.combine(
        local.date() + timedelta(days=1), time.min, tzinfo=settings.usage_tz
    )
    return max(int((midnight - local).total_seconds()), 1)


def seconds_until_next_month(now: datetime) -> int:
    local = now.astimezone(settings.usage_tz)
    first = local.date().replace(day=1)
    next_month = (first + timedelta(days=32)).replace(day=1)
    midnight = datetime.combine(next_month, time.min, tzinfo=settings.usage_tz)
    return max(int((midnight - local).total_seconds()), 1)


def to_iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def from_iso(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None
