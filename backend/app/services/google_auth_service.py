"""Google Sign-In (Google Identity Services, ID-token flow).

The browser gets an ID token (a JWT signed by Google) and sends it to the googleLogin
mutation. GoogleTokenVerifier checks it with Google's official library (google-auth):
RS256 signature against Google's published certificates (fetched without blocking the
event loop and cached per Cache-Control), issuer, audience (GOOGLE_CLIENT_ID), iat/exp,
subject and verified email. Nothing the client sends besides the token is trusted.

GoogleAuthService then signs the user in with the app's own RS256 access/refresh tokens
(AuthService), so refresh rotation, logout and session revocation work as for passwords.
A Google ID token is never accepted as an application token and is never stored.

- A Google account is found by its stable subject ("sub") in user_identities, never by
  email alone.
- New users get the default role and the free plan; administrator rights are never granted.
- An existing password account with the same email is not taken over: the user signs in
  with the password and links Google (linkGoogleAccount).
- Each ID token works once (its jti is remembered in Redis until it expires); a token
  carrying a nonce must carry one this server issued (googleNonce), and it's consumed.
"""

import hashlib
import re
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Any

import anyio
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import get_logger
from app.models import User, UserIdentity
from app.repositories.user_repository import UserIdentityRepository, UserRepository
from app.responses import messages as msg
from app.responses.exceptions import (
    AppException,
    ConflictException,
    ForbiddenException,
    GatewayTimeoutException,
    ServiceUnavailableException,
    UnauthorizedException,
)
from app.schemas.auth_schema import GoogleLoginRequest, TokenPair
from app.services.auth_service import AuthService
from app.services.misc_service import AuditService
from app.utils.redis_utils import redis_key

logger = get_logger(__name__)

GOOGLE = "google"
GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
CERTS_MIN_TTL = 60
CERTS_MAX_TTL = 24 * 3600
CERTS_DEFAULT_TTL = 300
CERTS_FORCED_REFRESH_INTERVAL = 60

REASON_DISABLED = "GOOGLE_AUTH_DISABLED"
REASON_INVALID = "GOOGLE_TOKEN_INVALID"
REASON_EXPIRED = "GOOGLE_TOKEN_EXPIRED"
REASON_AUDIENCE = "GOOGLE_AUDIENCE_INVALID"
REASON_REPLAYED = "GOOGLE_TOKEN_REPLAYED"
REASON_EMAIL_NOT_VERIFIED = "EMAIL_NOT_VERIFIED"
REASON_LINKING_REQUIRED = "ACCOUNT_LINKING_REQUIRED"
REASON_ACCOUNT_DISABLED = "ACCOUNT_DISABLED"
REASON_UNAVAILABLE = "GOOGLE_UNAVAILABLE"


def invalid_token(reason: str = REASON_INVALID) -> UnauthorizedException:
    return UnauthorizedException(msg.GOOGLE_TOKEN_INVALID, reason=reason)


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str
    email_verified: bool
    name: str | None
    picture: str | None
    nonce: str | None
    jti: str | None
    expires_at: int


CertFetcher = Callable[[float], Awaitable[tuple[dict[str, str], int]]]


def _max_age(cache_control: str) -> int:
    match = re.search(r"max-age=(\d+)", cache_control or "")
    age = int(match.group(1)) if match else CERTS_DEFAULT_TTL
    return max(CERTS_MIN_TTL, min(age, CERTS_MAX_TTL))


async def fetch_google_certs(timeout_seconds: float) -> tuple[dict[str, str], int]:
    """Google's current ID-token signing certificates. The blocking HTTP call runs in a
    worker thread; an overall deadline covers slow responses as well as slow connects."""

    def get() -> tuple[dict[str, str], int]:
        import requests

        response = requests.get(GOOGLE_CERTS_URL, timeout=timeout_seconds)
        response.raise_for_status()
        certs = response.json()
        if not isinstance(certs, dict) or not certs:
            raise ValueError("Unexpected certificate response")
        return certs, _max_age(response.headers.get("Cache-Control", ""))

    with anyio.fail_after(timeout_seconds * 2):
        return await anyio.to_thread.run_sync(get, abandon_on_cancel=True)


class GoogleTokenVerifier:
    """Verifies Google ID tokens for one OAuth client ID. One instance per process, so the
    certificate cache is shared."""

    def __init__(
        self,
        client_id: str,
        *,
        fetch_certs: CertFetcher = fetch_google_certs,
        timeout: float = 5.0,
        clock_skew: int = 10,
        clock: Callable[[], float] = time.time,
    ):
        self.client_id = client_id
        self._fetch = fetch_certs
        self._timeout = timeout
        self._skew = clock_skew
        self._clock = clock
        self._certs: dict[str, str] = {}
        self._certs_until = 0.0
        self._last_forced = 0.0
        self._lock = anyio.Lock()

    async def _get_certs(self, *, force: bool = False) -> dict[str, str]:
        import requests

        async with self._lock:
            now = self._clock()
            if self._certs and now < self._certs_until and not force:
                return self._certs
            if force and now - self._last_forced < CERTS_FORCED_REFRESH_INTERVAL:
                return self._certs
            if force:
                self._last_forced = now
            try:
                certs, ttl = await self._fetch(self._timeout)
            except TimeoutError as exc:
                return self._stale_or_raise(
                    GatewayTimeoutException(
                        msg.GOOGLE_UNAVAILABLE, reason=REASON_UNAVAILABLE
                    ),
                    exc,
                )
            except (requests.RequestException, ValueError) as exc:
                return self._stale_or_raise(
                    ServiceUnavailableException(
                        msg.GOOGLE_UNAVAILABLE, reason=REASON_UNAVAILABLE
                    ),
                    exc,
                )
            self._certs, self._certs_until = certs, now + ttl
            return certs

    def _stale_or_raise(self, error: AppException, cause: Exception) -> dict[str, str]:
        """Google briefly unreachable: keep using the last certificates (they're valid for
        days in practice); with none fetched yet, sign-in is unavailable."""
        logger.warning(
            "google_certs_fetch_failed",
            extra={"error_type": type(cause).__name__, "stale": bool(self._certs)},
        )
        if self._certs:
            return self._certs
        raise error from cause

    async def verify(self, token: str) -> GoogleIdentity:
        from google.auth import exceptions as google_exceptions
        from google.auth import jwt as google_jwt

        try:
            header = google_jwt.decode_header(token)
        except (google_exceptions.GoogleAuthError, ValueError, TypeError) as exc:
            raise invalid_token() from exc
        certs = await self._get_certs()
        key_id = header.get("kid") if isinstance(header, dict) else None
        if key_id and key_id not in certs:
            certs = await self._get_certs(force=True)
        try:
            payload: dict[str, Any] = await anyio.to_thread.run_sync(
                partial(
                    google_jwt.decode,
                    token,
                    certs=certs,
                    audience=None,
                    clock_skew_in_seconds=self._skew,
                )
            )
        except (google_exceptions.GoogleAuthError, ValueError, TypeError) as exc:
            if "expired" in str(exc).lower():
                raise UnauthorizedException(
                    msg.GOOGLE_TOKEN_EXPIRED, reason=REASON_EXPIRED
                ) from exc
            raise invalid_token() from exc
        return self._claims(payload)

    def _claims(self, payload: dict[str, Any]) -> GoogleIdentity:
        if payload.get("iss") not in GOOGLE_ISSUERS:
            raise invalid_token()
        if payload.get("aud") != self.client_id:
            raise UnauthorizedException(
                msg.GOOGLE_AUDIENCE_INVALID, reason=REASON_AUDIENCE
            )
        subject = payload.get("sub")
        email = payload.get("email")
        expires_at = payload.get("exp")
        if (
            not isinstance(subject, str)
            or not subject
            or len(subject) > 255
            or not isinstance(email, str)
            or "@" not in email
            or len(email) > 255
            or not isinstance(expires_at, int)
        ):
            raise invalid_token()
        verified = payload.get("email_verified")
        name = payload.get("name")
        picture = payload.get("picture")
        nonce = payload.get("nonce")
        jti = payload.get("jti")
        return GoogleIdentity(
            subject=subject,
            email=email.strip().lower(),
            email_verified=verified is True or verified == "true",
            name=(name.strip()[:255] or None) if isinstance(name, str) else None,
            picture=picture
            if isinstance(picture, str)
            and picture.startswith("https://")
            and len(picture) <= 1024
            else None,
            nonce=nonce if isinstance(nonce, str) and nonce else None,
            jti=jti if isinstance(jti, str) and jti else None,
            expires_at=expires_at,
        )


_verifier: GoogleTokenVerifier | None = None


def google_verifier() -> GoogleTokenVerifier | None:
    global _verifier
    if not settings.GOOGLE_AUTH_ENABLED:
        return None
    client_id = settings.GOOGLE_CLIENT_ID.strip()
    if _verifier is None or _verifier.client_id != client_id:
        _verifier = GoogleTokenVerifier(
            client_id,
            timeout=settings.GOOGLE_HTTP_TIMEOUT_SECONDS,
            clock_skew=settings.GOOGLE_CLOCK_SKEW_SECONDS,
        )
    return _verifier


@dataclass(frozen=True)
class GoogleLoginResult:
    tokens: TokenPair
    user: User
    is_new_user: bool

    @property
    def message(self) -> str:
        return (
            msg.GOOGLE_REGISTRATION_SUCCESS
            if self.is_new_user
            else msg.GOOGLE_LOGIN_SUCCESS
        )


class GoogleAuthService:
    def __init__(
        self,
        session: AsyncSession,
        auth: AuthService,
        users: UserRepository,
        identities: UserIdentityRepository,
        audit: AuditService,
        verifier: GoogleTokenVerifier | None,
        redis: Redis,
    ):
        self.session = session
        self.auth = auth
        self.users = users
        self.identities = identities
        self.audit = audit
        self.verifier = verifier
        self.redis = redis

    async def issue_nonce(self) -> str:
        self._enabled_verifier()
        nonce = secrets.token_urlsafe(32)
        try:
            await self.redis.set(
                self._nonce_key(nonce), "1", ex=settings.GOOGLE_NONCE_TTL_SECONDS
            )
        except RedisError as exc:
            raise ServiceUnavailableException(
                msg.GOOGLE_UNAVAILABLE, reason=REASON_UNAVAILABLE
            ) from exc
        return nonce

    async def login(
        self, data: GoogleLoginRequest, user_agent: str | None, ip: str | None
    ) -> GoogleLoginResult:
        try:
            identity = await self._verify(data.id_token)
            result = await self._login_or_register(identity, user_agent, ip)
        except AppException as exc:
            await self._record_failure(exc, ip)
            raise
        logger.info(
            "google_login",
            extra={"user_id": str(result.user.id), "new_user": result.is_new_user},
        )
        return result

    async def link(self, user: User, data: GoogleLoginRequest, ip: str | None) -> User:
        identity = await self._verify(data.id_token)
        existing = await self.identities.get_by_subject(GOOGLE, identity.subject)
        if existing is not None:
            if existing.user_id == user.id:
                return user
            raise ConflictException(msg.GOOGLE_ALREADY_LINKED, reason="IDENTITY_IN_USE")
        if await self.identities.get_for_user(user.id, GOOGLE) is not None:
            raise ConflictException(
                msg.GOOGLE_OTHER_ACCOUNT_LINKED, reason="PROVIDER_ALREADY_LINKED"
            )
        await self.identities.add(
            UserIdentity(
                user_id=user.id,
                provider=GOOGLE,
                provider_user_id=identity.subject,
                email=identity.email,
            )
        )
        if identity.email == user.email.lower():
            user.is_verified = True
        if not user.avatar_url and identity.picture:
            user.avatar_url = identity.picture
        await self.audit.log(
            user.id,
            "link_identity",
            "user",
            str(user.id),
            None,
            {"provider": GOOGLE},
            ip,
        )
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictException(
                msg.GOOGLE_ALREADY_LINKED, reason="IDENTITY_IN_USE"
            ) from exc
        return user

    def _enabled_verifier(self) -> GoogleTokenVerifier:
        if not settings.GOOGLE_AUTH_ENABLED or self.verifier is None:
            raise ForbiddenException(msg.GOOGLE_AUTH_DISABLED, reason=REASON_DISABLED)
        return self.verifier

    async def _verify(self, id_token: str) -> GoogleIdentity:
        identity = await self._enabled_verifier().verify(id_token)
        if not identity.email_verified:
            raise ForbiddenException(
                msg.GOOGLE_EMAIL_NOT_VERIFIED, reason=REASON_EMAIL_NOT_VERIFIED
            )
        try:
            await self._check_nonce(identity)
            await self._mark_used(identity, id_token)
        except RedisError as exc:
            # Without Redis, replay protection can't be enforced: refuse rather than guess.
            raise ServiceUnavailableException(
                msg.GOOGLE_UNAVAILABLE, reason=REASON_UNAVAILABLE
            ) from exc
        return identity

    def _nonce_key(self, nonce: str) -> str:
        return redis_key(GOOGLE, "nonce", hashlib.sha256(nonce.encode()).hexdigest())

    async def _check_nonce(self, identity: GoogleIdentity) -> None:
        if identity.nonce is None:
            if settings.GOOGLE_REQUIRE_NONCE:
                raise invalid_token()
            return
        if await self.redis.getdel(self._nonce_key(identity.nonce)) is None:
            raise invalid_token(REASON_REPLAYED)

    async def _mark_used(self, identity: GoogleIdentity, id_token: str) -> None:
        marker = identity.jti or id_token
        key = redis_key(GOOGLE, "used", hashlib.sha256(marker.encode()).hexdigest())
        ttl = max(identity.expires_at - int(time.time()), 0)
        ttl += settings.GOOGLE_CLOCK_SKEW_SECONDS + 1
        if not await self.redis.set(key, "1", ex=ttl, nx=True):
            raise invalid_token(REASON_REPLAYED)

    async def _login_or_register(
        self, identity: GoogleIdentity, user_agent: str | None, ip: str | None
    ) -> GoogleLoginResult:
        # Concurrent first sign-ins for one Google account (or one email) race on the
        # unique constraints; the loser retries once and finds the winner's rows.
        for attempt in range(2):
            try:
                return await self._login_once(identity, user_agent, ip)
            except IntegrityError as exc:
                await self.session.rollback()
                if attempt == 1:
                    raise ConflictException(msg.DUPLICATE_RECORD) from exc
        raise AssertionError("unreachable")

    async def _login_once(
        self, identity: GoogleIdentity, user_agent: str | None, ip: str | None
    ) -> GoogleLoginResult:
        now = datetime.now(UTC)
        link = await self.identities.get_by_subject(GOOGLE, identity.subject)
        if link is not None:
            user = await self.users.get(link.user_id)
            if user is None or not user.is_active:
                raise ForbiddenException(
                    msg.ACCOUNT_DISABLED, reason=REASON_ACCOUNT_DISABLED
                )
            link.email = identity.email
            link.last_login_at = now
            if not user.avatar_url and identity.picture:
                user.avatar_url = identity.picture
            if not user.full_name and identity.name:
                user.full_name = identity.name
            is_new = False
        else:
            if await self.users.get_by_email(identity.email) is not None:
                raise ConflictException(
                    msg.GOOGLE_LINKING_REQUIRED, reason=REASON_LINKING_REQUIRED
                )
            user = await self.auth.create_external_user(identity.email, identity.name)
            user.is_verified = True
            user.avatar_url = identity.picture
            await self.identities.add(
                UserIdentity(
                    user_id=user.id,
                    provider=GOOGLE,
                    provider_user_id=identity.subject,
                    email=identity.email,
                    last_login_at=now,
                )
            )
            is_new = True
        user.last_login_at = now
        tokens = await self.auth.issue_tokens(user, user_agent, ip)
        await self.audit.log(
            user.id,
            "register" if is_new else "login",
            "user",
            str(user.id),
            None,
            {"method": GOOGLE},
            ip,
        )
        await self.session.commit()
        return GoogleLoginResult(tokens, user, is_new)

    async def _record_failure(self, exc: AppException, ip: str | None) -> None:
        """A failed attempt goes to the logs and the audit trail (reason only: never the
        token, email or name)."""
        reason = exc.reason or exc.code
        logger.warning("google_login_failed", extra={"reason": reason})
        try:
            await self.session.rollback()
            await self.audit.log(
                None,
                "login_failed",
                "user",
                None,
                None,
                {"method": GOOGLE, "reason": reason},
                ip,
            )
            await self.session.commit()
        except SQLAlchemyError, OSError:
            await self.session.rollback()
            logger.warning("google_login_failure_not_audited")
