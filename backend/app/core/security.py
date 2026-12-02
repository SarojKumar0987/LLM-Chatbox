import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import anyio
import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import BACKEND_DIR, settings
from app.responses.exceptions import UnauthorizedException

TokenType = Literal["access", "refresh", "upload", "email_verify"]

_password_hash = PasswordHash((Argon2Hasher(),))


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)


def verify_and_update_password(
    password: str, password_hash: str
) -> tuple[bool, str | None]:
    return _password_hash.verify_and_update(password, password_hash)


# Argon2 takes ~100 ms of CPU per call. Request handlers use these async versions, which
# run it in worker threads (argon2 releases the GIL) so the event loop keeps serving other
# requests; the limiter caps how many hashes run at once, so a login flood can't take
# every core.
_hash_limiter = anyio.CapacityLimiter(settings.PASSWORD_HASH_CONCURRENCY)


async def hash_password_async(password: str) -> str:
    return await anyio.to_thread.run_sync(
        hash_password, password, limiter=_hash_limiter
    )


async def verify_password_async(password: str, password_hash: str) -> bool:
    return await anyio.to_thread.run_sync(
        verify_password, password, password_hash, limiter=_hash_limiter
    )


async def verify_and_update_password_async(
    password: str, password_hash: str
) -> tuple[bool, str | None]:
    return await anyio.to_thread.run_sync(
        verify_and_update_password, password, password_hash, limiter=_hash_limiter
    )


REQUIRED_CLAIMS = ("sub", "exp", "iat", "nbf", "jti", "iss", "aud", "token_type")


@lru_cache(maxsize=4)
def _load_private_key(path: Path) -> RSAPrivateKey:
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise RuntimeError("JWT private key is missing or invalid") from exc
    if not isinstance(key, RSAPrivateKey) or key.key_size < 2048:
        raise RuntimeError("JWT private key must be RSA with at least 2048 bits")
    return key


@lru_cache(maxsize=4)
def _load_public_key(path: Path) -> RSAPublicKey:
    try:
        key = serialization.load_pem_public_key(path.read_bytes())
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise RuntimeError("JWT public key is missing or invalid") from exc
    if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
        raise RuntimeError("JWT public key must be RSA with at least 2048 bits")
    return key


def load_private_key() -> RSAPrivateKey:
    return _load_private_key(BACKEND_DIR / settings.JWT_PRIVATE_KEY_PATH)


def load_public_key() -> RSAPublicKey:
    return _load_public_key(BACKEND_DIR / settings.JWT_PUBLIC_KEY_PATH)


def validate_jwt_keys() -> None:
    if (
        load_private_key().public_key().public_numbers()
        != load_public_key().public_numbers()
    ):
        raise RuntimeError("JWT private and public keys do not match")


def create_token(
    subject: uuid.UUID | str,
    token_type: TokenType,
    expires_delta: timedelta,
    extra: dict[str, Any] | None = None,
) -> tuple[str, datetime]:
    now = datetime.now(UTC)
    expires_at = now + expires_delta
    payload = {
        **(extra or {}),
        "sub": str(subject),
        "token_type": token_type,
        "iat": now,
        "nbf": now,
        "exp": expires_at,
        "jti": uuid.uuid4().hex,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }
    return jwt.encode(
        payload, load_private_key(), algorithm=settings.JWT_ALGORITHM
    ), expires_at


def create_access_token(user_id: uuid.UUID | str) -> tuple[str, datetime]:
    return create_token(
        user_id, "access", timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    )


def create_refresh_token(user_id: uuid.UUID | str) -> tuple[str, datetime]:
    return create_token(
        user_id, "refresh", timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    )


def create_email_verification_token(
    user_id: uuid.UUID | str, email: str
) -> tuple[str, datetime]:
    """Signed and expiring, so no table is needed; it names the email it verifies, so a
    link sent before an email change can't verify the new address."""
    return create_token(
        user_id,
        "email_verify",
        timedelta(hours=settings.EMAIL_VERIFY_EXPIRE_HOURS),
        {"email": email.lower()},
    )


def verify_token(token: str, expected_type: TokenType) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            load_public_key(),
            algorithms=["RS256"],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": REQUIRED_CLAIMS, "strict_aud": True},  # type: ignore[arg-type]
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedException("Token expired") from exc
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError) as exc:
        raise UnauthorizedException("Invalid token") from exc
    if not payload["sub"] or not payload["jti"]:
        raise UnauthorizedException("Invalid token")
    if any(type(payload[claim]) is not int for claim in ("iat", "nbf", "exp")):
        raise UnauthorizedException("Invalid token")
    if payload["token_type"] != expected_type:
        raise UnauthorizedException("Invalid token type")
    return payload


def decode_access_token(token: str) -> dict[str, Any]:
    return verify_token(token, "access")


def decode_refresh_token(token: str) -> dict[str, Any]:
    return verify_token(token, "refresh")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_url_token() -> str:
    return secrets.token_urlsafe(32)
