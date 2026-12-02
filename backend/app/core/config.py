from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    APP_NAME: str = "LLM Chatbox"
    APP_ENV: Literal["development", "testing"] = "development"
    API_PREFIX: str = "/api"
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    ALLOWED_HOSTS: str = "*"
    METRICS_ENABLED: bool = True
    METRICS_TOKEN: str = ""

    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False  # True: one JSON object per line, for log shippers
    API_LOG_TO_DB: bool = False
    API_LOG_RETENTION_DAYS: int = 30

    DATABASE_URL: str
    TEST_DATABASE_URL: str = ""
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT_SECONDS: float = 10.0
    DB_POOL_RECYCLE_SECONDS: int = 1800
    DB_POOL_PRE_PING: bool = True
    DB_CONNECT_TIMEOUT_SECONDS: float = 10.0
    DB_STATEMENT_TIMEOUT_MS: int = 30_000
    DB_WORKER_STATEMENT_TIMEOUT_MS: int = 300_000
    DB_IDLE_IN_TRANSACTION_TIMEOUT_MS: int = 60_000
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    REDIS_KEY_PREFIX: str = ""
    REDIS_MAX_CONNECTIONS: int = 50
    REDIS_SOCKET_TIMEOUT_SECONDS: float = 2.0
    REDIS_CONNECT_TIMEOUT_SECONDS: float = 2.0
    REDIS_RETRY_ATTEMPTS: int = 2
    REDIS_HEALTH_CHECK_INTERVAL_SECONDS: int = 30
    CACHE_TTL_SECONDS: int = 300
    CACHE_TTL_PLANS_SECONDS: int = 600
    CACHE_TTL_MODELS_SECONDS: int = 600
    CACHE_TTL_PERMISSIONS_SECONDS: int = 300
    CACHE_TTL_SUBSCRIPTION_SECONDS: int = 120

    RATE_LIMIT_DEFAULT_PER_MINUTE: int = 120
    RATE_LIMIT_IP_PER_MINUTE: int = 300
    RATE_LIMIT_AUTH_PER_MINUTE: int = 10
    RATE_LIMIT_LOGIN_PER_MINUTE: int = 10
    RATE_LIMIT_LOGIN_PER_ACCOUNT_PER_HOUR: int = (
        20  # per email, against password guessing
    )
    RATE_LIMIT_REGISTER_PER_HOUR: int = 10
    RATE_LIMIT_PASSWORD_RESET_PER_HOUR: int = 5
    RATE_LIMIT_CHAT_PER_MINUTE: int = 30

    JWT_ALGORITHM: Literal["RS256"] = "RS256"
    JWT_PRIVATE_KEY_PATH: Path = Path("keys/private_key.pem")
    JWT_PUBLIC_KEY_PATH: Path = Path("keys/public_key.pem")
    JWT_ISSUER: str = Field(default="llm-chatbox", min_length=1)
    JWT_AUDIENCE: str = Field(default="llm-chatbox-api", min_length=1)
    PASSWORD_HASH_CONCURRENCY: int = 4
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    EMAIL_VERIFY_EXPIRE_HOURS: int = 24
    DEFAULT_USER_ROLE: str = "user"

    # Google Sign-In (Google Identity Services, ID-token flow). Only the public client ID
    # is needed: no client secret, API key or callback URL.
    GOOGLE_AUTH_ENABLED: bool = False
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_HTTP_TIMEOUT_SECONDS: float = 5.0
    GOOGLE_CLOCK_SKEW_SECONDS: int = 10
    # Require a server-issued nonce (googleNonce mutation) in every Google ID token.
    GOOGLE_REQUIRE_NONCE: bool = False
    GOOGLE_NONCE_TTL_SECONDS: int = 1800

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    EMAIL_FROM: str = "LLM Chatbox <no-reply@example.com>"
    EMAIL_DELIVERY: str = "background"

    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    DEFAULT_LLM_PROVIDER: str = ""
    DEFAULT_LLM_MODEL: str = ""
    LLM_MAX_OUTPUT_TOKENS: int = 16000
    LLM_TIMEOUT_SECONDS: float = 120.0
    LLM_MAX_RETRIES: int = 2
    CHAT_HISTORY_LIMIT: int = 100
    CHAT_CONTEXT_MARGIN_TOKENS: int = 1000
    DEFAULT_CONTEXT_WINDOW: int = 128_000
    TITLE_GENERATION_ENABLED: bool = True
    GENERATION_STALE_MINUTES: int = 30

    USAGE_TIMEZONE: str = "Asia/Kolkata"
    USAGE_MIN_OUTPUT_TOKENS: int = 256
    USAGE_RESERVATION_TTL_SECONDS: int = 900
    USAGE_REDIS_METER: bool = True

    EMBEDDING_PROVIDER: str = "openai"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSIONS: int = 1536
    EMBEDDING_BATCH_SIZE: int = 64
    EMBEDDING_TIMEOUT_SECONDS: float = 60.0
    EMBEDDING_MAX_RETRIES: int = 3
    EMBEDDING_PRICE_PER_MILLION: Decimal = Decimal("0.02")
    PGVECTOR_ENABLED: bool = True

    RAG_CHUNK_SIZE: int = 800
    RAG_CHUNK_OVERLAP: int = 150
    RAG_TOP_K: int = 5
    RAG_MIN_SCORE: float = 0.3
    RAG_HYBRID_SEARCH: bool = True
    RAG_CANDIDATES: int = 40
    RAG_HNSW_EF_SEARCH: int = 100
    RAG_MAX_CONTEXT_TOKENS: int = 6000
    RAG_SUMMARY_MAX_CHUNKS: int = 24
    RAG_MAX_PAGES: int = 2000
    RAG_MAX_EXTRACTED_CHARS: int = 5_000_000
    RAG_TOKENIZER: str = "cl100k_base"

    MAX_UPLOAD_MB: int = 50
    DOCUMENT_UPLOAD_URL_TTL_SECONDS: int = 900
    DOCUMENT_UPLOAD_TTL_HOURS: int = 24
    DOCUMENT_MAX_PROCESSING_ATTEMPTS: int = 3
    DOCUMENT_PROGRESS_POLL_SECONDS: float = 1.0
    NOTIFICATION_POLL_SECONDS: float = 3.0
    NOTIFICATION_LOOKBACK_SECONDS: float = 60.0
    QUARANTINE_RETENTION_DAYS: int = 30
    PUBLIC_API_URL: str = "http://127.0.0.1:8000"
    CLAMAV_HOST: str = ""
    CLAMAV_PORT: int = 3310
    CLAMAV_TIMEOUT_SECONDS: float = 30.0
    DOCUMENT_SCAN_REQUIRED: bool = False

    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")

    FREE_PLAN_CODE: str = "free"
    RENEWAL_REMINDER_DAYS: str = "7,3,1"
    SUBSCRIPTION_GRACE_DAYS: int = 3
    PENDING_SUBSCRIPTION_TTL_HOURS: int = 24

    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    GRAPHQL_MAX_DEPTH: int = 10
    GRAPHQL_MAX_ALIASES: int = 15
    GRAPHQL_MAX_TOKENS: int = 2000
    GRAPHQL_MAX_COST: int = 5000
    GRAPHQL_MAX_SUBSCRIPTIONS_PER_CONNECTION: int = 5
    GRAPHQL_INTROSPECTION: bool = True
    GRAPHQL_IDE: bool = True

    PAYMENT_ENVIRONMENT: str = "test"
    PAYMENT_METHODS: str = "upi,card,netbanking"
    PAYMENT_TIMEOUT_SECONDS: float = 20.0
    PAYMENT_ORDER_TTL_MINUTES: int = 30
    PAYMENT_RECONCILE_AFTER_MINUTES: int = 5
    WEBHOOK_MAX_ATTEMPTS: int = 8
    GST_RATE_PERCENT: Decimal = Decimal(18)
    PRICES_INCLUDE_TAX: bool = True
    REFUND_FULL_REVOKES_ACCESS: bool = True
    REFUND_PARTIAL_REVOKES_ACCESS: bool = False
    INVOICE_PREFIX: str = "INV"
    CREDIT_NOTE_PREFIX: str = "CN"
    SELLER_NAME: str = "LLM Chatbox"
    SELLER_ADDRESS: str = ""
    SELLER_GSTIN: str = ""
    SELLER_EMAIL: str = ""

    CELERY_TASK_TIME_LIMIT_SECONDS: int = 600
    CELERY_TASK_SOFT_TIME_LIMIT_SECONDS: int = 540
    CELERY_TASK_MAX_RETRIES: int = 5
    CELERY_RETRY_BACKOFF_MAX_SECONDS: int = 600
    TOKEN_RETENTION_DAYS: int = 30
    TEMP_FILE_MAX_AGE_HOURS: int = 24
    NOTIFICATION_RETENTION_DAYS: int = 90

    @property
    def redis_prefix(self) -> str:
        if self.REDIS_KEY_PREFIX:
            return self.REDIS_KEY_PREFIX.rstrip(":") + ":"
        app = "".join(c if c.isalnum() else "_" for c in self.APP_NAME.lower()).strip(
            "_"
        )
        return f"{app or 'app'}:{self.APP_ENV}:"

    @property
    def temp_dir(self) -> Path:
        return Path(self.UPLOAD_DIR) / "tmp"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_hosts(self) -> list[str]:
        return [h.strip() for h in self.ALLOWED_HOSTS.split(",") if h.strip()]

    @property
    def usage_tz(self) -> ZoneInfo:
        return ZoneInfo(self.USAGE_TIMEZONE)

    @property
    def renewal_reminder_days(self) -> list[int]:
        return sorted(
            {int(d) for d in self.RENEWAL_REMINDER_DAYS.split(",") if d.strip()},
            reverse=True,
        )

    @model_validator(mode="after")
    def _check_secrets(self) -> Settings:
        try:
            ZoneInfo(self.USAGE_TIMEZONE)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(
                f"USAGE_TIMEZONE '{self.USAGE_TIMEZONE}' is not a valid timezone"
            ) from exc
        self._check_payments()
        self._check_google()
        return self

    def _check_google(self) -> None:
        if not self.GOOGLE_AUTH_ENABLED:
            return
        client_id = self.GOOGLE_CLIENT_ID.strip()
        if not client_id.endswith(".apps.googleusercontent.com") or " " in client_id:
            raise ValueError(
                "GOOGLE_AUTH_ENABLED needs GOOGLE_CLIENT_ID "
                "(an OAuth Web client ID ending in .apps.googleusercontent.com)"
            )
        if self.GOOGLE_HTTP_TIMEOUT_SECONDS <= 0 or self.GOOGLE_CLOCK_SKEW_SECONDS < 0:
            raise ValueError(
                "GOOGLE_HTTP_TIMEOUT_SECONDS must be positive and "
                "GOOGLE_CLOCK_SKEW_SECONDS zero or more"
            )

    def _check_payments(self) -> None:
        if self.PAYMENT_ENVIRONMENT not in ("test", "live"):
            raise ValueError("PAYMENT_ENVIRONMENT must be 'test' or 'live'")
        live = self.PAYMENT_ENVIRONMENT == "live"
        if (
            self.RAZORPAY_KEY_ID
            and self.RAZORPAY_KEY_ID.startswith("rzp_live_") != live
        ):
            raise ValueError(
                f"RAZORPAY_KEY_ID doesn't match PAYMENT_ENVIRONMENT={self.PAYMENT_ENVIRONMENT}"
            )
        if (
            self.STRIPE_SECRET_KEY
            and self.STRIPE_SECRET_KEY.startswith(("sk_live_", "rk_live_")) != live
        ):
            raise ValueError(
                f"STRIPE_SECRET_KEY doesn't match PAYMENT_ENVIRONMENT={self.PAYMENT_ENVIRONMENT}"
            )
        if not Decimal(0) <= self.GST_RATE_PERCENT < Decimal(100):
            raise ValueError("GST_RATE_PERCENT must be between 0 and 100")

    @property
    def payment_methods(self) -> list[str]:
        return [m.strip() for m in self.PAYMENT_METHODS.split(",") if m.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
