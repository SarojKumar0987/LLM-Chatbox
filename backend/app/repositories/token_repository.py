import uuid
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, delete, or_, select, update

from app.models import PasswordResetToken, RefreshToken, User
from app.repositories.base_repository import BaseRepository


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    model = RefreshToken

    async def lock_user(self, user_id: uuid.UUID) -> None:
        # Serialize rotation and user-wide revocations before touching token rows.
        await self.session.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        return await self.get_by(RefreshToken.token_hash == token_hash)

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> int:
        await self.lock_user(user_id)
        result = await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        return cast("CursorResult[Any]", result).rowcount or 0

    async def delete_expired(self, before: datetime) -> int:
        """Deletes tokens that expired before `before`. Revoked tokens are kept until then,
        so reuse of a revoked refresh token is still detected while it could be valid."""
        result = await self.session.execute(
            delete(RefreshToken).where(RefreshToken.expires_at < before)
        )
        return cast("CursorResult[Any]", result).rowcount or 0


class PasswordResetTokenRepository(BaseRepository[PasswordResetToken]):
    model = PasswordResetToken

    async def consume(self, token_hash: str) -> uuid.UUID | None:
        """Mark a valid token used and return its user. A single UPDATE, so of two
        concurrent requests with the same token only one gets a user back."""
        now = datetime.now(UTC)
        result = await self.session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
            .values(used_at=now)
            .returning(PasswordResetToken.user_id)
        )
        return result.scalar_one_or_none()

    async def invalidate_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=datetime.now(UTC))
        )

    async def delete_finished(self, before: datetime) -> int:
        result = await self.session.execute(
            delete(PasswordResetToken).where(
                or_(
                    PasswordResetToken.expires_at < before,
                    PasswordResetToken.used_at < before,
                )
            )
        )
        return cast("CursorResult[Any]", result).rowcount or 0
