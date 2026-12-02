"""Phase 8 logic without a database: audit masking, credential-free model settings,
permission coverage, search patterns and API-log paths."""

import pytest
from pydantic import ValidationError

from app.core.constants.roles import ALL_PERMISSIONS, BUILT_IN_ROLES, LOCKED_ROLES
from app.middleware.request_logger_middleware import is_logged
from app.repositories.base_repository import like_pattern
from app.schemas.admin_schema import (
    BulkAudience,
    LLMModelCreate,
    LLMModelUpdate,
    LLMProviderCreate,
    NotificationSend,
)
from app.services.misc_service import mask_values
from app.services.permission_service import PermissionService


def test_audit_masking_is_recursive_and_keeps_figures():
    masked = mask_values(
        {
            "password": "p",
            "new_password_hash": "h",
            "access_token": "a",
            "Authorization": "Bearer x",
            "api_key": "k",
            "webhook_secret": "s",
            "razorpay_signature": "sig",
            "card": {"number": "4111"},
            "items": [{"refresh_token": "r"}, {"name": "ok"}],
            "daily_token_limit": 100,
            "monthly_embedding_tokens": 5,
            "input_tokens": 3,
            "email": "user@example.com",
        }
    )
    for key in (
        "password",
        "new_password_hash",
        "access_token",
        "Authorization",
        "api_key",
        "webhook_secret",
        "razorpay_signature",
        "card",
    ):
        assert masked[key] == "[redacted]", key
    assert masked["items"] == [{"refresh_token": "[redacted]"}, {"name": "ok"}]
    assert masked["daily_token_limit"] == 100
    assert masked["monthly_embedding_tokens"] == 5
    assert masked["input_tokens"] == 3
    assert masked["email"] == "user@example.com"


@pytest.mark.parametrize(
    "settings",
    [
        {"api_key": "sk"},
        {"apiKey": "sk"},
        {"openai_key": "sk"},
        {"nested": {"secret": "x"}},
        {"headers": [{"Authorization": "Bearer x"}]},
        {"token": "t"},
    ],
)
def test_model_settings_reject_credentials(settings):
    base = {"provider_id": "00000000-0000-0000-0000-000000000001", "name": "m"}
    with pytest.raises(ValidationError):
        LLMModelCreate(**base, display_name="M", settings=settings)
    with pytest.raises(ValidationError):
        LLMModelUpdate(settings=settings)


def test_model_and_provider_validation():
    ok = LLMModelCreate(
        provider_id="00000000-0000-0000-0000-000000000001",
        name="claude-sonnet-5-5",
        display_name="Sonnet",
        input_price_per_million="3",
        settings={"effort": "low", "fallbacks": "default"},
    )
    assert ok.settings == {"effort": "low", "fallbacks": "default"}
    with pytest.raises(ValidationError):
        LLMModelUpdate(input_price_per_million="-1")
    with pytest.raises(ValidationError):
        LLMModelUpdate(default_temperature="2.5")
    with pytest.raises(ValidationError):
        LLMModelUpdate(max_output_tokens=0)
    for bad in ("Bad Name", "x", "1abc", "a" * 51):
        with pytest.raises(ValidationError):
            LLMProviderCreate(name=bad, display_name="X")


def test_notification_inputs():
    assert NotificationSend(title="Hi").type == "announcement"
    with pytest.raises(ValidationError):
        NotificationSend(title="")
    with pytest.raises(ValidationError):
        NotificationSend(title="Hi", type="Bad Type")
    with pytest.raises(ValidationError):
        NotificationSend(title="Hi", data={"x": "y" * 6000})
    with pytest.raises(ValidationError):
        BulkAudience(user_ids=["00000000-0000-0000-0000-000000000001"] * 1001)


def test_permission_coverage():
    covers = PermissionService.covers
    assert covers({ALL_PERMISSIONS}, {"roles:manage", "anything:new"})
    assert covers({"users:read", "users:write"}, {"users:read"})
    assert covers({"users:read"}, set())
    assert not covers({"users:read"}, {"users:read", "users:write"})
    assert not covers(set(), {"users:read"})
    assert LOCKED_ROLES <= BUILT_IN_ROLES


def test_like_pattern_escapes_wildcards():
    assert like_pattern(" a%b_c\\ ") == "%a\\%b\\_c\\\\%"


def test_api_log_paths():
    assert is_logged("/graphql") and is_logged("/graphql/")
    assert is_logged("/api/invoices/1/pdf")
    assert not is_logged("/health") and not is_logged("/graphqlx")
