"""Every rate limit in one place. Values come from settings (RATE_LIMIT_*), read when the
rule is used, so they can be changed per environment (and in tests).

| Rule              | Per          | Window | Where                                   |
|-------------------|--------------|--------|-----------------------------------------|
| ip                | client IP    | 1 min  | every HTTP request (middleware, 429)    |
| api               | user         | 1 min  | every signed-in HTTP request (429)      |
| login             | client IP    | 1 min  | login mutation                          |
| login_account     | account      | 1 hour | login mutation (hashed email)           |
| register          | client IP    | 1 hour | register mutation                       |
| password_reset    | client IP    | 1 hour | forgotPassword / resetPassword          |
| password_reset_account | account | 1 hour | forgotPassword (hashed email)           |
| email_verification | account | 1 hour | requestEmailVerification                |
| auth              | user or IP   | 1 min  | refreshToken / logout                   |
| chat              | user         | 1 min  | chat subscriptions; the plan's          |
|                   |              |        | requests_per_minute feature wins        |
"""

from app.core.config import settings
from app.schemas.rate_limit_schema import KeyBy, RateLimitRule

MINUTE = 60
HOUR = 3600


def ip_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="ip",
        limit=settings.RATE_LIMIT_IP_PER_MINUTE,
        window_seconds=MINUTE,
        key_by=KeyBy.IP,
    )


def api_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="api",
        limit=settings.RATE_LIMIT_DEFAULT_PER_MINUTE,
        window_seconds=MINUTE,
        key_by=KeyBy.USER,
    )


def login_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="login",
        limit=settings.RATE_LIMIT_LOGIN_PER_MINUTE,
        window_seconds=MINUTE,
        key_by=KeyBy.IP,
    )


def login_account_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="login_account",
        limit=settings.RATE_LIMIT_LOGIN_PER_ACCOUNT_PER_HOUR,
        window_seconds=HOUR,
        key_by=KeyBy.ACCOUNT,
    )


def register_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="register",
        limit=settings.RATE_LIMIT_REGISTER_PER_HOUR,
        window_seconds=HOUR,
        key_by=KeyBy.IP,
    )


def password_reset_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="password_reset",
        limit=settings.RATE_LIMIT_PASSWORD_RESET_PER_HOUR,
        window_seconds=HOUR,
        key_by=KeyBy.IP,
    )


def password_reset_account_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="password_reset_account",
        limit=settings.RATE_LIMIT_PASSWORD_RESET_PER_HOUR,
        window_seconds=HOUR,
        key_by=KeyBy.ACCOUNT,
    )


def email_verification_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="email_verification",
        limit=settings.RATE_LIMIT_PASSWORD_RESET_PER_HOUR,
        window_seconds=HOUR,
        key_by=KeyBy.ACCOUNT,
    )


def auth_rule() -> RateLimitRule:
    return RateLimitRule(
        scope="auth",
        limit=settings.RATE_LIMIT_AUTH_PER_MINUTE,
        window_seconds=MINUTE,
        key_by=KeyBy.CLIENT,
    )


def chat_rule(plan_per_minute: int | None = None) -> RateLimitRule:
    return RateLimitRule(
        scope="chat",
        limit=plan_per_minute or settings.RATE_LIMIT_CHAT_PER_MINUTE,
        window_seconds=MINUTE,
        key_by=KeyBy.USER,
    )


EXEMPT_PATH_PREFIXES: tuple[str, ...] = ("/health",)
EXEMPT_PATH_SUFFIXES: tuple[str, ...] = ("/webhooks/razorpay", "/webhooks/stripe")
