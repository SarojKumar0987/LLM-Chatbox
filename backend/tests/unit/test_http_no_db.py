"""The HTTP surface without a database: health, request IDs, the GraphQL endpoint's auth,
validation and rate limiting, and the remaining plain HTTP endpoints' error format."""

import httpx
import pytest

from app.api.dependencies import get_rate_limiter
from app.core.redis import set_redis
from app.main import create_app
from app.services.rate_limit_service import RateLimitService
from tests.fakes import FakeRedis

LOGIN = "mutation($i: LoginInput!) { login(input: $i) { accessToken } }"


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


async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200 and response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]


async def test_request_id_is_echoed(client):
    response = await client.post(
        "/graphql", json={"query": "{ __typename }"}, headers={"X-Request-ID": "abc123"}
    )
    assert response.headers["x-request-id"] == "abc123" and response.json() == {
        "data": {"__typename": "Query"}
    }


async def test_graphql_private_field_without_token(client):
    body = (await client.post("/graphql", json={"query": "{ me { id } }"})).json()
    assert body["data"] is None
    assert body["errors"][0]["extensions"] == {"code": "UNAUTHENTICATED"}
    assert body["errors"][0]["path"] == ["me"]


async def test_graphql_invalid_token(client):
    body = (
        await client.post(
            "/graphql",
            json={"query": "{ me { id } }"},
            headers={"Authorization": "Bearer not-a-jwt"},
        )
    ).json()
    assert body["errors"][0]["extensions"]["code"] == "UNAUTHENTICATED"
    assert body["errors"][0]["message"] == "Invalid token"


async def test_graphql_validation_error_lists_fields(client):
    body = (
        await client.post(
            "/graphql",
            json={
                "query": LOGIN,
                "variables": {"i": {"email": "not-an-email", "password": "x" * 200}},
            },
        )
    ).json()
    error = body["errors"][0]
    assert error["extensions"]["code"] == "VALIDATION_ERROR"
    assert {d["field"] for d in error["extensions"]["details"]} == {"email", "password"}
    assert "not-an-email" not in str(body)


async def test_graphql_get_queries_are_not_allowed(client):
    response = await client.get(
        "/graphql",
        params={"query": "{ __typename }"},
        headers={"Accept": "application/json"},
    )
    assert response.status_code in (400, 405)


async def test_auth_mutations_are_rate_limited(client):
    codes = []
    for _ in range(12):
        body = (
            await client.post(
                "/graphql",
                json={
                    "query": LOGIN,
                    "variables": {"i": {"email": "bad", "password": "x"}},
                },
            )
        ).json()
        codes.append(body["errors"][0]["extensions"]["code"])
    assert codes[:10] == ["VALIDATION_ERROR"] * 10
    assert codes[10:] == ["RATE_LIMITED", "RATE_LIMITED"]


async def test_remaining_http_endpoints_use_the_error_format(client):
    unknown = await client.get("/api/nope")
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "NOT_FOUND"
    assert unknown.json()["error"]["request_id"]
    wrong_method = await client.get("/api/webhooks/razorpay")
    assert wrong_method.status_code == 405 and "POST" in wrong_method.headers["allow"]
    no_token = await client.get(
        "/api/invoices/00000000-0000-0000-0000-000000000000/pdf"
    )
    assert (
        no_token.status_code == 401 and no_token.headers["www-authenticate"] == "Bearer"
    )
    head = await client.head("/api/invoices/00000000-0000-0000-0000-000000000000/pdf")
    assert head.status_code in (401, 405) and head.content == b""


async def test_old_rest_routes_are_gone(client):
    for path in (
        "/api/auth/login",
        "/api/users/me",
        "/api/conversations",
        "/api/plans",
        "/docs",
        "/openapi.json",
    ):
        response = await client.request(
            "GET" if path in ("/docs", "/openapi.json", "/api/users/me") else "POST",
            path,
            json={},
        )
        assert response.status_code in (404, 405), path


@pytest.mark.parametrize("method", ["PUT", "POST"])
async def test_cors_allows_browser_upload_methods(client, method):
    from app.core.config import settings

    response = await client.options(
        f"{settings.API_PREFIX}/uploads/placeholder",
        headers={
            "Origin": settings.cors_origins[0],
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert method in response.headers["access-control-allow-methods"]


async def test_upload_path_is_redacted_from_request_logs(client, caplog):
    from app.core.config import settings

    with caplog.at_level("INFO", logger="app.request"):
        await client.put(f"{settings.API_PREFIX}/uploads/signed-placeholder")
    logged_paths = [
        record.path for record in caplog.records if record.name == "app.request"
    ]
    assert logged_paths == [f"{settings.API_PREFIX}/uploads/{{token}}"]


async def test_smtp_disabled_does_not_log_reset_email(caplog, monkeypatch):
    from app.core.config import settings
    from app.services.email_service import EmailService

    monkeypatch.setattr(settings, "SMTP_HOST", "")
    recipient = "private-recipient@example.test"
    link = "https://example.test/reset?token=private-reset-token"
    with caplog.at_level("INFO", logger="app.services.email_service"):
        assert not await EmailService().send_password_reset(recipient, link)
    for record in caplog.records:
        assert recipient not in repr(vars(record))
        assert link not in repr(vars(record))
