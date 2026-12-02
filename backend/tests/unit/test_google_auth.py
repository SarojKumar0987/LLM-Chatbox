"""Google ID-token verification and the Redis-backed checks (nonce, replay), without a
database. Tokens are real RS256 JWTs signed by tests.fakes.FakeGoogle and checked by the
real google-auth library."""

import time

import httpx
import pytest
import requests

from app.api.dependencies import get_rate_limiter
from app.core.config import Settings, settings
from app.core.redis import set_redis
from app.main import create_app
from app.responses.exceptions import (
    ForbiddenException,
    GatewayTimeoutException,
    ServiceUnavailableException,
    UnauthorizedException,
)
from app.services.google_auth_service import GoogleAuthService, fetch_google_certs
from app.services.rate_limit_service import RateLimitService
from tests.fakes import BrokenRedis, FakeGoogle, FakeRedis


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", FakeGoogle.CLIENT_ID)
    monkeypatch.setattr(settings, "GOOGLE_REQUIRE_NONCE", False)


def service(verifier, redis=None) -> GoogleAuthService:
    return GoogleAuthService(
        None, None, None, None, None, verifier, redis or FakeRedis()
    )  # type: ignore[arg-type]


async def test_valid_token_returns_verified_claims(google):
    identity = await google.verifier().verify(google.token(email="Alice@Gmail.com"))
    assert identity.subject == "google-sub-1"
    assert identity.email == "alice@gmail.com"
    assert identity.email_verified is True
    assert identity.name == "Alice Example"
    assert identity.picture == "https://lh3.googleusercontent.com/a/photo"


async def test_expired_token(google):
    past = int(time.time()) - 7200
    token = google.token(iat=past, exp=past + 3600)
    with pytest.raises(UnauthorizedException) as error:
        await google.verifier().verify(token)
    assert error.value.reason == "GOOGLE_TOKEN_EXPIRED"


async def test_clock_skew_is_tolerated(google):
    almost = int(time.time()) - 5
    await google.verifier(clock_skew=10).verify(
        google.token(iat=almost - 60, exp=almost)
    )


async def test_signature_from_another_key_is_rejected(google):
    forged = google.token(signing_pem=FakeGoogle().private_pem)
    with pytest.raises(UnauthorizedException) as error:
        await google.verifier().verify(forged)
    assert error.value.reason == "GOOGLE_TOKEN_INVALID"


async def test_tampered_payload_is_rejected(google):
    header, _payload, signature = google.token().split(".")
    other_payload = google.token(email="mallory@gmail.com").split(".")[1]
    with pytest.raises(UnauthorizedException):
        await google.verifier().verify(f"{header}.{other_payload}.{signature}")


@pytest.mark.parametrize("issuer", ["https://evil.example.com", None])
async def test_wrong_issuer(google, issuer):
    with pytest.raises(UnauthorizedException) as error:
        await google.verifier().verify(google.token(iss=issuer))
    assert error.value.reason == "GOOGLE_TOKEN_INVALID"


async def test_wrong_audience(google):
    token = google.token(aud="another-app.apps.googleusercontent.com")
    with pytest.raises(UnauthorizedException) as error:
        await google.verifier().verify(token)
    assert error.value.reason == "GOOGLE_AUDIENCE_INVALID"


@pytest.mark.parametrize(
    "overrides", [{"sub": None}, {"sub": ""}, {"email": None}, {"email": "no-at-sign"}]
)
async def test_missing_subject_or_email(google, overrides):
    with pytest.raises(UnauthorizedException):
        await google.verifier().verify(google.token(**overrides))


@pytest.mark.parametrize("token", ["not-a-jwt", "a.b.c", "x" * 40])
async def test_malformed_tokens(google, token):
    with pytest.raises(UnauthorizedException) as error:
        await google.verifier().verify(token)
    assert error.value.reason == "GOOGLE_TOKEN_INVALID"


async def test_certificates_are_cached(google):
    verifier = google.verifier()
    await verifier.verify(google.token())
    await verifier.verify(google.token())
    assert google.cert_fetches == 1


async def test_unknown_key_id_refetches_once(google):
    verifier = google.verifier()
    await verifier.verify(google.token())
    with pytest.raises(UnauthorizedException):
        await verifier.verify(google.token(key_id="rotated-key"))
    with pytest.raises(UnauthorizedException):
        await verifier.verify(google.token(key_id="rotated-key"))
    assert google.cert_fetches == 2


async def test_certificate_timeout_without_cache(google):
    google.fetch_error = TimeoutError()
    with pytest.raises(GatewayTimeoutException) as error:
        await google.verifier().verify(google.token())
    assert error.value.reason == "GOOGLE_UNAVAILABLE"


async def test_certificate_outage_without_cache(google):
    google.fetch_error = requests.ConnectionError("down")
    with pytest.raises(ServiceUnavailableException):
        await google.verifier().verify(google.token())


async def test_stale_certificates_are_used_during_an_outage(google):
    now = [1000.0]
    verifier = google.verifier(clock=lambda: now[0])
    await verifier.verify(google.token())
    now[0] += 7200
    google.fetch_error = requests.Timeout()
    await verifier.verify(google.token())
    assert google.cert_fetches == 2


async def test_fetch_google_certs_times_out(monkeypatch):
    def slow_get(*args, **kwargs):
        time.sleep(1)

    monkeypatch.setattr(requests, "get", slow_get)
    with pytest.raises(TimeoutError):
        await fetch_google_certs(0.1)


async def test_disabled(google, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_AUTH_ENABLED", False)
    with pytest.raises(ForbiddenException) as error:
        await service(google.verifier())._verify(google.token())
    assert error.value.reason == "GOOGLE_AUTH_DISABLED"


async def test_unverified_email(google, enabled):
    with pytest.raises(ForbiddenException) as error:
        await service(google.verifier())._verify(google.token(email_verified=False))
    assert error.value.reason == "EMAIL_NOT_VERIFIED"


async def test_a_token_works_once(google, enabled):
    svc = service(google.verifier())
    token = google.token()
    await svc._verify(token)
    with pytest.raises(UnauthorizedException) as error:
        await svc._verify(token)
    assert error.value.reason == "GOOGLE_TOKEN_REPLAYED"


async def test_server_issued_nonce_is_single_use(google, enabled):
    svc = service(google.verifier())
    nonce = await svc.issue_nonce()
    await svc._verify(google.token(nonce=nonce))
    with pytest.raises(UnauthorizedException) as error:
        await svc._verify(google.token(nonce=nonce))
    assert error.value.reason == "GOOGLE_TOKEN_REPLAYED"


async def test_unknown_nonce_is_rejected(google, enabled):
    with pytest.raises(UnauthorizedException):
        await service(google.verifier())._verify(
            google.token(nonce="made-up-nonce-123")
        )


async def test_nonce_can_be_required(google, enabled, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_REQUIRE_NONCE", True)
    with pytest.raises(UnauthorizedException):
        await service(google.verifier())._verify(google.token())


async def test_redis_down_refuses_instead_of_skipping_replay_checks(google, enabled):
    with pytest.raises(ServiceUnavailableException) as error:
        await service(google.verifier(), BrokenRedis())._verify(google.token())
    assert error.value.reason == "GOOGLE_UNAVAILABLE"


def test_enabled_needs_a_client_id():
    with pytest.raises(ValueError, match="GOOGLE_CLIENT_ID"):
        Settings(_env_file=None, DATABASE_URL="x", GOOGLE_AUTH_ENABLED=True)
    with pytest.raises(ValueError, match="GOOGLE_CLIENT_ID"):
        Settings(
            _env_file=None,
            DATABASE_URL="x",
            GOOGLE_AUTH_ENABLED=True,
            GOOGLE_CLIENT_ID="not-a-client-id",
        )
    ok = Settings(
        _env_file=None,
        DATABASE_URL="x",
        GOOGLE_AUTH_ENABLED=True,
        GOOGLE_CLIENT_ID=FakeGoogle.CLIENT_ID,
    )
    assert ok.GOOGLE_AUTH_ENABLED
    assert Settings(_env_file=None, DATABASE_URL="x").GOOGLE_AUTH_ENABLED is False


@pytest.fixture
async def client():
    redis = FakeRedis()
    set_redis(redis)
    app = create_app()
    app.dependency_overrides[get_rate_limiter] = lambda: RateLimitService(redis)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    set_redis(None)


GOOGLE_LOGIN = "mutation($t: String!) { googleLogin(idToken: $t) { accessToken } }"


@pytest.mark.parametrize("token", ["QZ7tok", "QZ7" * 1366])
async def test_graphql_rejects_oversized_or_tiny_tokens(client, token):
    body = (
        await client.post(
            "/graphql", json={"query": GOOGLE_LOGIN, "variables": {"t": token}}
        )
    ).json()
    error = body["errors"][0]
    assert error["extensions"]["code"] == "VALIDATION_ERROR"
    assert token not in str(body)
