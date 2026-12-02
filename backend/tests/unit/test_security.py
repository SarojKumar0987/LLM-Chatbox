from datetime import timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    create_token,
    hash_password,
    hash_token,
    load_private_key,
    verify_and_update_password,
    verify_password,
    verify_token,
)
from app.responses.exceptions import UnauthorizedException


def test_password_hash_is_argon2_and_verifies():
    hashed = hash_password("correct horse battery")
    assert hashed.startswith("$argon2")
    assert verify_password("correct horse battery", hashed)
    assert not verify_password("wrong", hashed)


def test_verify_and_update_returns_no_new_hash_for_current_params():
    valid, new_hash = verify_and_update_password(
        "secret-pass", hash_password("secret-pass")
    )
    assert valid and new_hash is None


def test_access_token_round_trip():
    token, _ = create_access_token("6f0c1b9a-0000-4000-8000-000000000001")
    payload = verify_token(token, "access")
    assert payload["sub"] == "6f0c1b9a-0000-4000-8000-000000000001"
    assert payload["token_type"] == "access"


def test_refresh_token_rejected_as_access_token():
    token, _ = create_refresh_token("user-1")
    with pytest.raises(UnauthorizedException, match="type"):
        verify_token(token, "access")


def test_expired_token_rejected():
    token, _ = create_token("user-1", "access", timedelta(seconds=-1))
    with pytest.raises(UnauthorizedException, match="expired"):
        verify_token(token, "access")


def test_token_signed_with_other_key_rejected():
    forged = jwt.encode(
        {"sub": "x", "type": "access", "exp": 9999999999}, "x" * 40, algorithm="HS256"
    )
    with pytest.raises(UnauthorizedException):
        verify_token(forged, "access")


def test_tokens_are_unique_even_when_issued_together():
    assert create_refresh_token("u")[0] != create_refresh_token("u")[0]


def test_hash_token_is_stable_sha256():
    assert hash_token("abc") == hash_token("abc")
    assert len(hash_token("abc")) == 64


def test_generator_refuses_to_replace_existing_keys(tmp_path):
    from scripts.generate_jwt_keys import generate_key_pair

    generate_key_pair(tmp_path)
    public = tmp_path / "public_key.pem"
    before = public.read_bytes()
    with pytest.raises(FileExistsError):
        generate_key_pair(tmp_path)
    assert public.read_bytes() == before


@pytest.mark.parametrize("content", [None, b"invalid PEM"])
def test_lifespan_rejects_missing_or_invalid_private_key(
    tmp_path, monkeypatch, content
):
    import asyncio

    from app.core.lifespan import lifespan
    from app.main import app

    path = tmp_path / "private.pem"
    if content is not None:
        path.write_bytes(content)
    monkeypatch.setattr(settings, "JWT_PRIVATE_KEY_PATH", path)

    async def start():
        async with lifespan(app):
            pytest.fail("Startup accepted an invalid JWT key")

    with pytest.raises(RuntimeError, match="private key"):
        asyncio.run(start())


@pytest.mark.parametrize("claim", ["iss", "aud"])
def test_token_for_other_issuer_or_audience_rejected(claim):
    token, _ = create_access_token("user")
    payload = jwt.decode(token, options={"verify_signature": False})
    payload[claim] = "other"
    forged = jwt.encode(payload, load_private_key(), algorithm="RS256")
    with pytest.raises(UnauthorizedException):
        verify_token(forged, "access")


def test_invalid_rsa_signature_and_unsigned_token_rejected():
    from cryptography.hazmat.primitives.asymmetric import rsa

    token, _ = create_access_token("user")
    payload = jwt.decode(token, options={"verify_signature": False})
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    for forged in (
        jwt.encode(payload, other, algorithm="RS256"),
        jwt.encode(payload, "", algorithm="none"),
    ):
        with pytest.raises(UnauthorizedException):
            verify_token(forged, "access")


async def test_refresh_rotates_and_replay_revokes_all_sessions():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.core.security import decode_refresh_token
    from app.services.auth_service import AuthService

    user = SimpleNamespace(id=uuid4(), is_active=True)
    token, expires_at = create_refresh_token(user.id)
    stored = SimpleNamespace(user_id=user.id, revoked_at=None, expires_at=expires_at)
    session = AsyncMock()
    users = SimpleNamespace(get=AsyncMock(return_value=user))
    tokens = SimpleNamespace(
        lock_user=AsyncMock(),
        get_by_hash=AsyncMock(return_value=stored),
        revoke_all_for_user=AsyncMock(),
        add=AsyncMock(),
    )
    service = AuthService(session, users, None, tokens, None, None, None)

    rotated = await service.refresh(token, None, None)
    tokens.lock_user.assert_awaited_once_with(user.id)
    tokens.get_by_hash.assert_awaited_once_with(hash_token(token))
    assert stored.revoked_at is not None
    assert rotated.refresh_token != token
    assert decode_refresh_token(rotated.refresh_token)["sub"] == str(user.id)
    assert tokens.add.await_args.args[0].token_hash == hash_token(rotated.refresh_token)

    with pytest.raises(UnauthorizedException, match="already used"):
        await service.refresh(token, None, None)
    tokens.revoke_all_for_user.assert_awaited_once_with(user.id)
    assert session.commit.await_count == 2


@pytest.mark.parametrize(
    "claim", ["sub", "exp", "iat", "nbf", "jti", "iss", "aud", "token_type"]
)
def test_all_jwt_claims_are_required(claim):
    token, _ = create_access_token("user")
    payload = jwt.decode(token, options={"verify_signature": False})
    del payload[claim]
    token = jwt.encode(payload, load_private_key(), algorithm="RS256")
    with pytest.raises(UnauthorizedException):
        verify_token(token, "access")


def test_mismatched_rsa_key_pair_rejected(tmp_path, monkeypatch):
    from app.core.security import validate_jwt_keys
    from scripts.generate_jwt_keys import generate_key_pair

    generate_key_pair(tmp_path)
    monkeypatch.setattr(settings, "JWT_PUBLIC_KEY_PATH", tmp_path / "public_key.pem")
    with pytest.raises(RuntimeError, match="do not match"):
        validate_jwt_keys()
