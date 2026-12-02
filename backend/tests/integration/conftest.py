import uuid

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.api.dependencies import (
    get_db,
    get_embedder,
    get_enqueue_document,
    get_file_storage,
    get_llm_factory,
    get_payment_factory,
    get_rate_limiter,
    get_session_factory,
)
from app.api.routes import health_routes
from app.core.cache_invalidation import session_factory as make_session_factory
from app.core.config import BACKEND_DIR, settings
from app.core.redis import set_redis
from app.integrations.llm.factory import LLMProviderFactory
from app.integrations.payments.factory import PaymentGatewayFactory
from app.main import create_app
from app.models import Base
from app.seeders.run import SEEDERS
from app.services.rate_limit_service import RateLimitService
from app.services.storage.local_storage import LocalFileStorage
from tests.fakes import FakeEmbeddingProvider, FakeProvider, FakeRedis
from tests.payment_fakes import FakeRazorpay, FakeStripe

pytestmark = pytest.mark.integration


def pytest_collection_modifyitems(config, items):
    if not settings.TEST_DATABASE_URL:
        skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set")
        for item in items:
            if "integration" in item.keywords:
                item.add_marker(skip)


@pytest.fixture(scope="session")
async def engine():
    control_url = make_url(settings.TEST_DATABASE_URL)
    app_url = make_url(settings.DATABASE_URL)
    if (
        control_url.drivername != "postgresql+asyncpg"
        or control_url.host not in {"localhost", "127.0.0.1", "::1"}
        or not control_url.database
        or control_url.database == app_url.database
    ):
        pytest.fail("TEST_DATABASE_URL must name a separate local PostgreSQL database")

    name = f"llm_chatbox_pytest_{uuid.uuid4().hex}"
    control = create_async_engine(
        control_url, poolclass=NullPool, isolation_level="AUTOCOMMIT"
    )
    test_engine = create_async_engine(
        control_url.set(database=name), pool_size=5, max_overflow=10
    )
    created = False
    try:
        try:
            async with control.connect() as conn:
                await conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
                created = True
        except OSError, SQLAlchemyError:
            pytest.fail(
                "Cannot create a disposable test database. Check the local server, "
                "TEST_DATABASE_URL credentials and the test role's CREATEDB privilege.",
                pytrace=False,
            )
        async with test_engine.connect() as conn:
            await conn.run_sync(_upgrade_test_database)
        yield test_engine
    finally:
        await test_engine.dispose()
        try:
            if created:
                async with control.connect() as conn:
                    await conn.exec_driver_sql(f'DROP DATABASE "{name}"')
        finally:
            await control.dispose()


def _upgrade_test_database(connection):
    config = Config(BACKEND_DIR / "alembic.ini")
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


@pytest.fixture
async def session_factory(engine):
    async with engine.begin() as conn:
        quote = conn.dialect.identifier_preparer.quote
        tables = ", ".join(quote(t.name) for t in Base.metadata.sorted_tables)
        await conn.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
    factory = make_session_factory(engine)
    async with factory() as session, session.begin():
        for _, seeder in SEEDERS:
            await seeder(session)
    return factory


class Context:
    def __init__(self, session_factory, tmp_path):
        self.session_factory = session_factory
        self.llm = FakeProvider("Paris is the capital of France.")
        self.embedder = FakeEmbeddingProvider()
        self.storage = LocalFileStorage(str(tmp_path / "uploads"))
        self.queued: list = []
        self.app: FastAPI | None = None
        self.llm_factory = LLMProviderFactory()
        for provider in ("anthropic", "openai", "gemini"):
            self.llm_factory.register(provider, self.llm)
        self.payments = PaymentGatewayFactory()
        self.razorpay = FakeRazorpay()
        self.stripe = FakeStripe()
        self.payments.register(self.razorpay.gateway())
        self.payments.register(self.stripe.gateway())


@pytest.fixture
async def ctx(session_factory, tmp_path):
    return Context(session_factory, tmp_path)


@pytest.fixture
async def client(ctx, engine, monkeypatch):
    monkeypatch.setattr(health_routes, "engine", engine)
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "EMAIL_DELIVERY", "background")
    redis = FakeRedis()
    set_redis(redis)
    app = create_app()
    ctx.app = app

    async def db():
        async with ctx.session_factory() as session:
            yield session

    app.dependency_overrides.update(
        {
            get_db: db,
            get_session_factory: lambda: ctx.session_factory,
            get_llm_factory: lambda: ctx.llm_factory,
            get_payment_factory: lambda: ctx.payments,
            get_embedder: lambda: lambda: ctx.embedder,
            get_file_storage: lambda: ctx.storage,
            get_enqueue_document: lambda: ctx.queued.append,
            get_rate_limiter: lambda: RateLimitService(FakeRedis()),
        }
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    set_redis(None)


class GQLResult:
    def __init__(self, response: httpx.Response):
        self.response = response
        body = response.json()
        assert set(body) <= {"data", "errors", "extensions"}, body
        self.data = body.get("data")
        self.errors = body.get("errors") or []
        for error in self.errors:
            assert "stacktrace" not in str(error.get("extensions", {})).lower()
            assert "exception" not in (error.get("extensions") or {})

    @property
    def code(self) -> str | None:
        return self.errors[0]["extensions"]["code"] if self.errors else None

    @property
    def reason(self) -> str | None:
        return self.errors[0]["extensions"].get("reason") if self.errors else None

    def ok(self) -> dict:
        assert not self.errors, self.errors
        return self.data


async def gql(
    client, query: str, variables: dict | None = None, headers: dict | None = None
) -> GQLResult:
    response = await client.post(
        "/graphql",
        json={"query": query, "variables": variables or {}},
        headers=auth(headers or {}),
    )
    assert response.status_code in (200, 400), response.text
    return GQLResult(response)


REGISTER = "mutation($input: RegisterInput!) { register(input: $input) { id email } }"
LOGIN = "mutation($input: LoginInput!) { login(input: $input) { accessToken refreshToken expiresIn } }"


async def register_and_login(
    client, email="user@example.com", password="password123"
) -> dict:
    (
        await gql(client, REGISTER, {"input": {"email": email, "password": password}})
    ).ok()
    tokens = (
        await gql(client, LOGIN, {"input": {"email": email, "password": password}})
    ).ok()["login"]
    return {
        "Authorization": f"Bearer {tokens['accessToken']}",
        "_refresh": tokens["refreshToken"],
    }


def auth(headers: dict) -> dict:
    return {k: v for k, v in headers.items() if not k.startswith("_")}


@pytest.fixture
def shared_limiter(ctx):
    """One rate limiter for the whole test. The default client gets a fresh limiter per
    request, so other tests never hit limits; rate-limit tests use this instead."""
    limiter = RateLimitService(FakeRedis())
    ctx.app.dependency_overrides[get_rate_limiter] = lambda: limiter
    return limiter
