"""Google sign-in through GraphQL against PostgreSQL: registration, login, account linking,
the app's own JWTs (refresh rotation, logout), concurrency, RBAC, rate limits, auditing.
Google is replaced by tests.fakes.FakeGoogle (real RS256 tokens, no network)."""

import asyncio

import pytest
from sqlalchemy import func, select, update

from app.api.dependencies import get_google_verifier
from app.core.config import settings
from app.core.security import decode_access_token
from app.models import AuditLog, User, UserIdentity
from tests.fakes import FakeGoogle
from tests.integration.conftest import LOGIN, gql, register_and_login

GOOGLE_LOGIN = """
mutation GoogleLogin($idToken: String!) {
  googleLogin(idToken: $idToken) {
    accessToken refreshToken tokenType expiresIn isNewUser message
    user { id email fullName isVerified avatarUrl role { name } }
  }
}"""
LINK = "mutation($t: String!) { linkGoogleAccount(idToken: $t) { id isVerified } }"
NONCE = "mutation { googleNonce }"
ME = "{ me { id email role permissions } }"
REFRESH = (
    "mutation($i: RefreshTokenInput!) { refreshToken(input: $i) { refreshToken } }"
)
LOGOUT = "mutation($i: RefreshTokenInput!) { logout(input: $i) { success } }"


@pytest.fixture
def google(client, ctx, monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(settings, "GOOGLE_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", FakeGoogle.CLIENT_ID)
    monkeypatch.setattr(settings, "GOOGLE_REQUIRE_NONCE", False)
    verifier = fake.verifier()
    ctx.app.dependency_overrides[get_google_verifier] = lambda: verifier
    return fake


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def google_login(client, token: str):
    return await gql(client, GOOGLE_LOGIN, {"idToken": token})


async def test_new_google_user_is_registered(client, ctx, google):
    result = (await google_login(client, google.token())).ok()["googleLogin"]
    assert result["isNewUser"] is True
    assert result["message"] == "Account created with Google"
    assert result["tokenType"] == "bearer"
    user = result["user"]
    assert user["email"] == "alice@gmail.com"
    assert user["fullName"] == "Alice Example"
    assert user["isVerified"] is True
    assert user["avatarUrl"] == "https://lh3.googleusercontent.com/a/photo"
    assert user["role"]["name"] == settings.DEFAULT_USER_ROLE

    claims = decode_access_token(result["accessToken"])
    assert claims["sub"] == user["id"] and claims["iss"] == settings.JWT_ISSUER
    me = (await gql(client, ME, headers=bearer(result["accessToken"]))).ok()["me"]
    assert me["role"] == "user" and "*" not in me["permissions"]

    async with ctx.session_factory() as s:
        identity = await s.scalar(select(UserIdentity))
        assert (
            identity.provider == "google"
            and identity.provider_user_id == "google-sub-1"
        )
        actions = (await s.scalars(select(AuditLog.action))).all()
        assert "register" in actions


async def test_returning_google_user_logs_in(client, ctx, google):
    first = (await google_login(client, google.token())).ok()["googleLogin"]
    second = (
        await google_login(client, google.token(email="alice.new@gmail.com", name="A"))
    ).ok()["googleLogin"]
    assert second["isNewUser"] is False
    assert second["message"] == "Signed in with Google"
    assert second["user"]["id"] == first["user"]["id"]
    assert second["user"]["fullName"] == "Alice Example"
    async with ctx.session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(User)) == 1
        identity = await s.scalar(select(UserIdentity))
        assert identity.email == "alice.new@gmail.com" and identity.last_login_at


async def test_refresh_rotation_and_logout_with_google_sessions(client, google):
    tokens = (await google_login(client, google.token())).ok()["googleLogin"]
    rotated = (
        await gql(client, REFRESH, {"i": {"refreshToken": tokens["refreshToken"]}})
    ).ok()["refreshToken"]["refreshToken"]
    reused = await gql(client, REFRESH, {"i": {"refreshToken": tokens["refreshToken"]}})
    assert reused.code == "UNAUTHENTICATED"
    assert (await gql(client, REFRESH, {"i": {"refreshToken": rotated}})).code == (
        "UNAUTHENTICATED"
    )

    fresh = (await google_login(client, google.token())).ok()["googleLogin"]
    (await gql(client, LOGOUT, {"i": {"refreshToken": fresh["refreshToken"]}})).ok()
    after = await gql(client, REFRESH, {"i": {"refreshToken": fresh["refreshToken"]}})
    assert after.code == "UNAUTHENTICATED"


async def test_password_account_needs_explicit_linking(client, ctx, google):
    headers = await register_and_login(client, email="alice@gmail.com")
    blocked = await google_login(client, google.token())
    assert blocked.code == "CONFLICT" and blocked.reason == "ACCOUNT_LINKING_REQUIRED"
    async with ctx.session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(UserIdentity)) == 0

    linked = (await gql(client, LINK, {"t": google.token()}, headers)).ok()
    assert linked["linkGoogleAccount"]["isVerified"] is True
    result = (await google_login(client, google.token())).ok()["googleLogin"]
    me = (await gql(client, ME, headers=headers)).ok()["me"]
    assert result["isNewUser"] is False and result["user"]["id"] == me["id"]


async def test_linking_needs_sign_in_and_a_free_identity(client, google):
    anonymous = await gql(client, LINK, {"t": google.token()})
    assert anonymous.code == "UNAUTHENTICATED"
    (await google_login(client, google.token())).ok()
    other = await register_and_login(client, email="bob@example.com")
    taken = await gql(client, LINK, {"t": google.token()}, other)
    assert taken.code == "CONFLICT" and taken.reason == "IDENTITY_IN_USE"


async def test_inactive_user_cannot_sign_in(client, ctx, google):
    (await google_login(client, google.token())).ok()
    async with ctx.session_factory() as s, s.begin():
        await s.execute(update(User).values(is_active=False))
    result = await google_login(client, google.token())
    assert result.code == "FORBIDDEN" and result.reason == "ACCOUNT_DISABLED"
    assert result.data is None


async def test_concurrent_first_sign_ins_create_one_user(client, ctx, google):
    results = await asyncio.gather(
        *(google_login(client, google.token()) for _ in range(3))
    )
    ids = {r.ok()["googleLogin"]["user"]["id"] for r in results}
    assert len(ids) == 1
    async with ctx.session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(User)) == 1
        assert await s.scalar(select(func.count()).select_from(UserIdentity)) == 1


async def test_same_token_cannot_be_replayed(client, google):
    token = google.token()
    (await google_login(client, token)).ok()
    replay = await google_login(client, token)
    assert replay.code == "UNAUTHENTICATED" and replay.reason == "GOOGLE_TOKEN_REPLAYED"


async def test_server_nonce_flow(client, google, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_REQUIRE_NONCE", True)
    without = await google_login(client, google.token())
    assert without.code == "UNAUTHENTICATED"
    nonce = (await gql(client, NONCE)).ok()["googleNonce"]
    (await google_login(client, google.token(nonce=nonce))).ok()


async def test_google_errors_are_safe_and_audited(client, ctx, google):
    expired = google.token(iat=1_600_000_000, exp=1_600_003_600)
    cases = [
        (expired, "UNAUTHENTICATED", "GOOGLE_TOKEN_EXPIRED"),
        (
            google.token(aud="x.apps.googleusercontent.com"),
            "UNAUTHENTICATED",
            "GOOGLE_AUDIENCE_INVALID",
        ),
        (google.token(email_verified=False), "FORBIDDEN", "EMAIL_NOT_VERIFIED"),
        (
            google.token(signing_pem=FakeGoogle().private_pem),
            "UNAUTHENTICATED",
            "GOOGLE_TOKEN_INVALID",
        ),
    ]
    for token, code, reason in cases:
        result = await google_login(client, token)
        assert (result.code, result.reason) == (code, reason)
        body = result.response.text
        assert token not in body and "alice@gmail.com" not in body
        assert "Traceback" not in body
    async with ctx.session_factory() as s:
        failures = (
            await s.scalars(select(AuditLog).where(AuditLog.action == "login_failed"))
        ).all()
        assert {f.new_values["reason"] for f in failures} == {r for *_, r in cases}
        assert all(set(f.new_values) == {"method", "reason"} for f in failures)
        assert all(f.user_id is None for f in failures)
        assert await s.scalar(select(func.count()).select_from(User)) == 0


async def test_disabled_google_sign_in(client, google, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_AUTH_ENABLED", False)
    result = await google_login(client, google.token())
    assert result.code == "FORBIDDEN" and result.reason == "GOOGLE_AUTH_DISABLED"


async def test_google_sign_in_is_rate_limited(
    client, google, shared_limiter, monkeypatch
):
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_PER_MINUTE", 2)
    for _ in range(2):
        (await google_login(client, google.token())).ok()
    limited = await google_login(client, google.token())
    assert limited.code == "RATE_LIMITED"


async def test_google_only_account_has_no_usable_password(client, google):
    (await google_login(client, google.token())).ok()
    for password in ("", "password123", "dummy-password-for-timing"):
        result = await gql(
            client, LOGIN, {"input": {"email": "alice@gmail.com", "password": password}}
        )
        assert result.code in {"UNAUTHENTICATED", "VALIDATION_ERROR"}
