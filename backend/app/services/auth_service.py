import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import get_logger, user_id_var
from app.core.security import (
    create_access_token,
    create_email_verification_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    generate_url_token,
    hash_password_async,
    hash_token,
    verify_and_update_password_async,
    verify_password_async,
    verify_token,
)
from app.models import PasswordResetToken, RefreshToken, User
from app.repositories.plan_repository import PlanRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.repositories.token_repository import (
    PasswordResetTokenRepository,
    RefreshTokenRepository,
)
from app.repositories.user_repository import UserRepository
from app.responses import messages as msg
from app.responses.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    UnauthorizedException,
)
from app.schemas.auth_schema import RegisterRequest, TokenPair
from app.services.misc_service import AuditService
from app.services.subscription_service import assign_free_plan

logger = get_logger(__name__)

_dummy_hash: str | None = None


async def _dummy_hash_value() -> str:
    """A real Argon2 hash to verify against when the email is unknown, so failed logins
    take as long either way (built on first use, not at import)."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = await hash_password_async("dummy-password-for-timing")
    return _dummy_hash


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        roles: RoleRepository,
        refresh_tokens: RefreshTokenRepository,
        reset_tokens: PasswordResetTokenRepository,
        plans: PlanRepository,
        subscriptions: SubscriptionRepository,
    ):
        self.session = session
        self.users = users
        self.roles = roles
        self.refresh_tokens = refresh_tokens
        self.reset_tokens = reset_tokens
        self.plans = plans
        self.subscriptions = subscriptions

    async def user_from_access_token(self, token: str) -> User:
        payload = decode_access_token(token)
        try:
            user_id = uuid.UUID(payload["sub"])
        except (KeyError, ValueError) as exc:
            raise UnauthorizedException(msg.INVALID_TOKEN) from exc
        user = await self.users.get(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedException(msg.ACCOUNT_UNAVAILABLE)
        user_id_var.set(str(user.id))
        return user

    async def register(self, data: RegisterRequest) -> User:
        user = await self._create(
            data.email, data.password, data.full_name, settings.DEFAULT_USER_ROLE
        )
        await self.session.commit()
        logger.info("user_registered", extra={"user_id": str(user.id)})
        return user

    async def create_user(
        self,
        actor: User,
        data: RegisterRequest,
        role_name: str | None,
        is_active: bool,
        audit: AuditService,
    ) -> User:
        user = await self._create(
            data.email,
            data.password,
            data.full_name,
            role_name or settings.DEFAULT_USER_ROLE,
        )
        user.is_active = is_active
        await audit.log(
            actor.id,
            "create",
            "user",
            str(user.id),
            None,
            {
                "email": user.email,
                "role": role_name or settings.DEFAULT_USER_ROLE,
                "is_active": is_active,
            },
        )
        await self.session.commit()
        return user

    async def create_external_user(self, email: str, full_name: str | None) -> User:
        """An account created by an external sign-in (Google). It gets the default role and
        the free plan, and an unusable random password: the user can set a real one with
        "forgot password". Not committed (the caller adds the identity first)."""
        return await self._create(
            email, secrets.token_urlsafe(48), full_name, settings.DEFAULT_USER_ROLE
        )

    async def issue_tokens(
        self, user: User, user_agent: str | None, ip: str | None
    ) -> TokenPair:
        """A new access/refresh pair (a new session) for a user who signed in some other
        way than a password. Not committed."""
        return await self._issue_tokens(user, user_agent, ip)

    async def _create(
        self, email: str, password: str, full_name: str | None, role_name: str
    ) -> User:
        if await self.users.get_by_email(email):
            raise ConflictException(msg.EMAIL_ALREADY_REGISTERED)
        role = await self.roles.get_by_name(role_name)
        if role is None and role_name != settings.DEFAULT_USER_ROLE:
            raise BadRequestException(f"Unknown role '{role_name}'")
        user = await self.users.add(
            User(
                email=email.lower(),
                password_hash=await hash_password_async(password),
                full_name=full_name,
                role_id=role.id if role else None,
            )
        )
        await assign_free_plan(
            self.plans, self.subscriptions, user.id, datetime.now(UTC)
        )
        return user

    async def login(
        self, email: str, password: str, user_agent: str | None, ip: str | None
    ) -> TokenPair:
        user = await self.users.get_by_email(email)
        if user is None:
            await verify_password_async(password, await _dummy_hash_value())
            raise UnauthorizedException("Invalid email or password")
        valid, new_hash = await verify_and_update_password_async(
            password, user.password_hash
        )
        if not valid:
            raise UnauthorizedException("Invalid email or password")
        if not user.is_active:
            raise ForbiddenException("This account is disabled")
        if new_hash:
            user.password_hash = new_hash
        user.last_login_at = datetime.now(UTC)
        tokens = await self._issue_tokens(user, user_agent, ip)
        await self.session.commit()
        return tokens

    async def refresh(
        self, refresh_token: str, user_agent: str | None, ip: str | None
    ) -> TokenPair:
        payload = decode_refresh_token(refresh_token)
        try:
            user_id = uuid.UUID(payload["sub"])
        except ValueError as exc:
            raise UnauthorizedException("Invalid refresh token") from exc
        await self.refresh_tokens.lock_user(user_id)
        stored = await self.refresh_tokens.get_by_hash(hash_token(refresh_token))
        if (
            stored is None
            or stored.user_id != user_id
            or stored.expires_at <= datetime.now(UTC)
        ):
            raise UnauthorizedException("Invalid refresh token")
        if stored.revoked_at is not None:
            await self.refresh_tokens.revoke_all_for_user(stored.user_id)
            await self.session.commit()
            logger.warning(
                "refresh_token_reuse", extra={"user_id": str(stored.user_id)}
            )
            raise UnauthorizedException("Refresh token was already used")
        user = await self.users.get(stored.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedException("Account not available")

        stored.revoked_at = datetime.now(UTC)
        tokens = await self._issue_tokens(user, user_agent, ip)
        await self.session.commit()
        return tokens

    async def logout(self, refresh_token: str) -> None:
        stored = await self.refresh_tokens.get_by_hash(hash_token(refresh_token))
        if stored and stored.revoked_at is None:
            stored.revoked_at = datetime.now(UTC)
            await self.session.commit()

    async def logout_all(self, user: User) -> None:
        await self.refresh_tokens.revoke_all_for_user(user.id)
        await self.session.commit()

    async def forgot_password(self, email: str) -> str | None:
        user = await self.users.get_by_email(email)
        if user is None or not user.is_active:
            return None
        token = generate_url_token()
        await self.reset_tokens.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=datetime.now(UTC)
                + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
            )
        )
        await self.session.commit()
        return token

    def email_verification_token(self, user: User) -> str | None:
        if user.is_verified:
            return None
        return create_email_verification_token(user.id, user.email)[0]

    async def verify_email(self, token: str) -> User:
        try:
            payload = verify_token(token, "email_verify")
            user_id = uuid.UUID(payload["sub"])
        except (UnauthorizedException, KeyError, ValueError) as exc:
            raise BadRequestException(msg.VERIFICATION_LINK_INVALID) from exc
        user = await self.users.get(user_id)
        if (
            user is None
            or not user.is_active
            or user.email.lower() != str(payload.get("email", "")).lower()
        ):
            raise BadRequestException(msg.VERIFICATION_LINK_INVALID)
        if not user.is_verified:
            user.is_verified = True
            await self.session.commit()
            logger.info("email_verified", extra={"user_id": str(user.id)})
        return user

    async def reset_password(self, token: str, new_password: str) -> None:
        user_id = await self.reset_tokens.consume(hash_token(token))
        user = await self.users.get(user_id) if user_id is not None else None
        if user is None:
            await self.session.rollback()
            raise UnauthorizedException("Reset link is invalid or has expired")
        user.password_hash = await hash_password_async(new_password)
        await self.reset_tokens.invalidate_for_user(user.id)
        await self.refresh_tokens.revoke_all_for_user(user.id)
        await self.session.commit()

    async def change_password(
        self, user: User, current_password: str, new_password: str
    ) -> None:
        if not await verify_password_async(current_password, user.password_hash):
            raise UnauthorizedException("Current password is incorrect")
        user.password_hash = await hash_password_async(new_password)
        await self.reset_tokens.invalidate_for_user(user.id)
        await self.refresh_tokens.revoke_all_for_user(user.id)
        await self.session.commit()

    async def _issue_tokens(
        self, user: User, user_agent: str | None, ip: str | None
    ) -> TokenPair:
        access_token, _ = create_access_token(user.id)
        refresh_token, refresh_expires = create_refresh_token(user.id)
        await self.refresh_tokens.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(refresh_token),
                expires_at=refresh_expires,
                user_agent=(user_agent or "")[:500] or None,
                ip_address=ip,
            )
        )
        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
