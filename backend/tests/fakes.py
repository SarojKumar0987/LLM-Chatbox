import asyncio
import hashlib
import math
from collections.abc import AsyncIterator

import fakeredis
from redis.exceptions import ConnectionError as RedisConnectionError

from app.integrations.llm.base import (
    BaseProvider,
    ChatRequest,
    StreamEnd,
    StreamEvent,
    TextDelta,
)
from app.responses.exceptions import AppException, BadGatewayException
from app.services.embeddings.base_embedding import (
    EmbeddingKind,
    EmbeddingProvider,
    EmbeddingResult,
)


class FakeRedis(fakeredis.FakeAsyncRedis):
    """An in-memory Redis (fakeredis) with Lua scripting (via lupa), so the rate limiter's
    and the usage meter's scripts run exactly as on a real server. Each instance is its
    own empty server; decode_responses like the app's client."""

    def __init__(self, **kwargs):
        kwargs.setdefault("decode_responses", True)
        super().__init__(**kwargs)


class BrokenRedis(fakeredis.FakeAsyncRedis):
    def __init__(self, **kwargs):
        kwargs.setdefault("decode_responses", True)
        super().__init__(**kwargs)
        self.connected = False

    async def execute_command(self, *args, **options):
        raise RedisConnectionError("Redis is down (test)")

    def pipeline(self, transaction=True, shard_hint=None):
        raise RedisConnectionError("Redis is down (test)")


class FakeProvider(BaseProvider):
    name = "fake"

    def __init__(
        self,
        reply: str = "Hello from the fake model.",
        error: AppException | None = None,
        delay: float = 0.0,
    ):
        self.reply = reply
        self.error = error
        self.delay = delay
        self.calls: list[dict] = []

    async def stream(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        self.calls.append(
            {
                "model": request.model,
                "messages": request.messages,
                "system": request.system,
                "max_tokens": request.max_tokens,
                "temperature": request.temperature,
                "settings": request.settings,
            }
        )
        for word in self.reply.split(" "):
            if self.delay:
                await asyncio.sleep(self.delay)
            yield TextDelta(word + " ")
        if self.error:
            raise self.error
        yield StreamEnd(
            input_tokens=12,
            output_tokens=len(self.reply.split()),
            finish_reason="stop",
            served_model=request.model,
        )


class FakeEmbeddingProvider(EmbeddingProvider):
    """Deterministic bag-of-words vectors (similar text -> similar vectors). Can fail the
    next `fail_times` calls with a provider error, to test retries."""

    name = "fake"
    model = "fake-embedding"

    def __init__(
        self, dimensions: int = 1536, fail_times: int = 0, timeout: bool = False
    ):
        self.dimensions = dimensions
        self.fail_times = fail_times
        self.timeout = timeout
        self.calls: list[tuple[str, int]] = []

    async def embed(
        self, texts: list[str], kind: EmbeddingKind = EmbeddingKind.DOCUMENT
    ) -> EmbeddingResult:
        self.calls.append((kind.value, len(texts)))
        if self.timeout:
            await asyncio.sleep(10)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise BadGatewayException("Embedding provider is down (test)")
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for word in text.lower().split():
                word = word.strip(".,!?\"'()")
                if word:
                    vector[
                        int(hashlib.md5(word.encode()).hexdigest(), 16)
                        % self.dimensions
                    ] += 1.0
            norm = math.sqrt(sum(v * v for v in vector)) or 1.0
            vectors.append([v / norm for v in vector])
        return EmbeddingResult(vectors, sum(max(len(t) // 4, 1) for t in texts))

    @property
    def texts_embedded(self) -> int:
        return sum(n for kind, n in self.calls if kind == "document")


class FakeGoogle:
    """Issues Google-style ID tokens signed with a local RSA key, and serves the matching
    X.509 certificate the way https://www.googleapis.com/oauth2/v1/certs does, so tests run
    the real google-auth signature/claim checks without network access or credentials."""

    CLIENT_ID = "test-client.apps.googleusercontent.com"

    def __init__(self, key_id: str = "test-key-1"):
        self.key_id = key_id
        self.private_pem, self.cert_pem = _rsa_key_and_cert()
        self.cert_fetches = 0
        self.fetch_error: Exception | None = None

    async def fetch_certs(self, timeout: float) -> tuple[dict[str, str], int]:
        self.cert_fetches += 1
        if self.fetch_error is not None:
            raise self.fetch_error
        return {self.key_id: self.cert_pem}, 3600

    def verifier(self, **kwargs):
        from app.services.google_auth_service import GoogleTokenVerifier

        return GoogleTokenVerifier(
            self.CLIENT_ID, fetch_certs=self.fetch_certs, **kwargs
        )

    def token(
        self,
        sub: str = "google-sub-1",
        email: str = "alice@gmail.com",
        *,
        signing_pem: bytes | None = None,
        key_id: str | None = None,
        **overrides,
    ) -> str:
        import time
        import uuid

        from google.auth import crypt
        from google.auth import jwt as google_jwt

        now = int(time.time())
        claims = {
            "iss": "https://accounts.google.com",
            "aud": self.CLIENT_ID,
            "azp": self.CLIENT_ID,
            "sub": sub,
            "email": email,
            "email_verified": True,
            "name": "Alice Example",
            "picture": "https://lh3.googleusercontent.com/a/photo",
            "iat": now,
            "exp": now + 3600,
            "jti": uuid.uuid4().hex,
        }
        claims.update(overrides)
        claims = {k: v for k, v in claims.items() if v is not None}
        signer = crypt.RSASigner.from_string(
            signing_pem or self.private_pem, key_id or self.key_id
        )
        return google_jwt.encode(signer, claims).decode()


def _rsa_key_and_cert() -> tuple[bytes, str]:
    import datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fake-google")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return private_pem, cert.public_bytes(serialization.Encoding.PEM).decode()
