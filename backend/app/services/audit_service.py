import uuid
from datetime import datetime
from typing import Any

from app.core.logger import is_sensitive_key, request_id_var
from app.exceptions.errors import BadRequestException
from app.models import AuditLog
from app.repositories.audit_log_repository import APILogRepository, AuditLogRepository


class AuditService:
    def __init__(self, audit_logs: AuditLogRepository):
        self.audit_logs = audit_logs

    async def log(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Records who did what to which resource. Values under sensitive keys
        (passwords, tokens, secrets, keys, card data...) are masked; the request id
        ties the record to the request's logs and api_logs row."""
        await self.audit_logs.add(
            AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                old_values=_masked(old_values),
                new_values=_masked(new_values),
                ip_address=ip_address,
                request_id=request_id_var.get(),
            )
        )


MASK = "[redacted]"


def _audit_sensitive(key: str) -> bool:
    lowered = key.lower()
    if lowered.endswith("tokens") or "token_limit" in lowered:
        return False
    return is_sensitive_key(lowered) or lowered.endswith(("_key", "_hash"))


def mask_values(value: Any) -> Any:
    """Recursively masks values under sensitive keys (passwords, tokens, secrets, keys,
    signatures, card and bank details)."""
    if isinstance(value, dict):
        return {
            k: MASK if isinstance(k, str) and _audit_sensitive(k) else mask_values(v)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [mask_values(v) for v in value]
    return value


def _masked(values: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if values is None else mask_values(values)


class LogService:
    """Read-only access to the audit trail and API request logs (they can't be edited
    or deleted through the application; the audit table is also protected by a trigger)."""

    def __init__(self, audit_logs: AuditLogRepository, api_logs: APILogRepository):
        self.audit_logs = audit_logs
        self.api_logs = api_logs

    @staticmethod
    def _check_period(since: datetime | None, until: datetime | None) -> None:
        if since is not None and until is not None and until <= since:
            raise BadRequestException("'until' must be after 'since'")

    async def audit(self, **filters: Any) -> tuple[list[AuditLog], int]:
        self._check_period(filters.get("since"), filters.get("until"))
        return await self.audit_logs.search(**filters)

    async def api(self, **filters: Any):
        self._check_period(filters.get("since"), filters.get("until"))
        return await self.api_logs.search(**filters)
