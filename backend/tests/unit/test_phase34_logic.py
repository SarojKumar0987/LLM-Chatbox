import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.config import settings
from app.integrations.llm.anthropic_client import build_params
from app.integrations.llm.base import ChatMessage, ChatRequest
from app.models.enums import SubscriptionStatus as S
from app.responses.exceptions import (
    BadRequestException,
    InvalidStatusTransitionException,
)
from app.schemas.billing_schema import PlanCreate, SubscriptionOut
from app.services.chat_context import estimate_tokens, fit_context
from app.services.chat_service import clean_title, fallback_title
from app.services.subscription_service import can_transition, transition
from app.utils.datetime_utils import seconds_until_next_day, usage_day


def _history(n: int, size: int = 300) -> list[ChatMessage]:
    return [
        ChatMessage("user" if i % 2 == 0 else "assistant", f"m{i} " + "x" * size)
        for i in range(n)
    ]


def test_fit_context_keeps_everything_when_it_fits():
    history = _history(5)
    fitted = fit_context(
        history, "sys", context_window=100_000, max_tokens=4000, margin=100
    )
    assert fitted.dropped == 0
    assert fitted.messages == history
    assert fitted.max_tokens == 4000


def test_fit_context_drops_oldest_and_starts_with_user():
    history = _history(41)
    fitted = fit_context(
        history, None, context_window=4000, max_tokens=1000, margin=100
    )
    assert fitted.dropped > 0
    assert fitted.messages[-1] == history[-1]
    assert fitted.messages[0].role == "user"
    assert fitted.input_tokens + fitted.max_tokens <= 4000


def test_fit_context_clamps_output_to_the_window():
    fitted = fit_context(
        _history(1, size=3000),
        None,
        context_window=5000,
        max_tokens=128_000,
        margin=100,
    )
    assert fitted.input_tokens + fitted.max_tokens <= 5000


def test_fit_context_rejects_a_message_bigger_than_the_window():
    with pytest.raises(BadRequestException, match="too long"):
        fit_context(
            [ChatMessage("user", "x" * 30_000)],
            None,
            context_window=4000,
            max_tokens=1000,
            margin=100,
        )


def test_estimate_tokens_is_conservative():
    assert estimate_tokens("") == 0
    assert estimate_tokens("a" * 300) >= 75


def test_anthropic_params_come_from_model_settings():
    request = ChatRequest(
        model="claude-x",
        messages=[ChatMessage("user", "hi")],
        max_tokens=100,
        system="s",
        settings={"fallbacks": "default", "effort": "low"},
    )
    params = build_params(request)
    assert params["fallbacks"] == "default" and params["betas"]
    assert params["output_config"] == {"effort": "low"}
    assert "temperature" not in params
    plain = build_params(
        ChatRequest(
            model="m",
            messages=[ChatMessage("user", "hi")],
            max_tokens=5,
            temperature=0.2,
        )
    )
    assert (
        plain["temperature"] == 0.2 and "betas" not in plain and "system" not in plain
    )


def test_titles():
    assert fallback_title("\n\n  How do refunds work?\nmore") == "How do refunds work?"
    assert clean_title('"Refund Policy Questions."\n') == "Refund Policy Questions"
    assert clean_title("   ") is None


@pytest.mark.parametrize(
    ("old", "new", "allowed"),
    [
        (S.PENDING, S.ACTIVE, True),
        (S.PENDING, S.CANCELLED, True),
        (S.PENDING, S.EXPIRED, True),
        (S.PENDING, S.PAST_DUE, False),
        (S.ACTIVE, S.PAST_DUE, True),
        (S.ACTIVE, S.EXPIRED, True),
        (S.ACTIVE, S.CANCELLED, True),
        (S.ACTIVE, S.PENDING, False),
        (S.PAST_DUE, S.ACTIVE, True),
        (S.PAST_DUE, S.EXPIRED, True),
        (S.EXPIRED, S.ACTIVE, False),
        (S.CANCELLED, S.ACTIVE, False),
    ],
)
def test_status_transitions(old, new, allowed):
    assert can_transition(old, new) is allowed


def test_transition_sets_end_fields_and_rejects_invalid():
    now = datetime.now(UTC)
    sub = SimpleNamespace(
        id=uuid.uuid4(),
        status=S.ACTIVE,
        ended_at=None,
        end_reason=None,
        auto_renew=True,
        canceled_at=None,
    )
    transition(sub, S.CANCELLED, now, "cancelled_by_user")
    assert (
        sub.status,
        sub.ended_at,
        sub.end_reason,
        sub.auto_renew,
        sub.canceled_at,
    ) == (S.CANCELLED, now, "cancelled_by_user", False, now)
    with pytest.raises(InvalidStatusTransitionException):
        transition(sub, S.ACTIVE, now)


def test_usage_day_follows_configured_timezone(monkeypatch):
    monkeypatch.setattr(settings, "USAGE_TIMEZONE", "Asia/Kolkata")
    late = datetime(2026, 1, 1, 20, 0, tzinfo=UTC)
    assert usage_day(late).isoformat() == "2026-01-02"
    assert seconds_until_next_day(late) == int(
        timedelta(hours=22, minutes=30).total_seconds()
    )
    monkeypatch.setattr(settings, "USAGE_TIMEZONE", "UTC")
    assert usage_day(late).isoformat() == "2026-01-01"


def test_plan_feature_validation():
    plan = PlanCreate(
        code="team",
        name="Team",
        price=Decimal(99),
        features={"rag": True, "max_file_size_mb": 30, "custom_badge": "gold"},
    )
    assert plan.features == {
        "rag": "true",
        "max_file_size_mb": "30",
        "custom_badge": "gold",
    }
    with pytest.raises(ValidationError):
        PlanCreate(code="bad", name="Bad", price=Decimal(1), features={"rag": "maybe"})
    with pytest.raises(ValidationError):
        PlanCreate(
            code="bad", name="Bad", price=Decimal(1), features={"max_documents": -1}
        )


def test_remaining_validity():
    plan = {
        "id": uuid.uuid4(),
        "code": "monthly",
        "name": "Monthly",
        "billing_interval": "month",
    }
    base = {
        "id": uuid.uuid4(),
        "plan": plan,
        "provider": None,
        "price": Decimal(499),
        "currency": "INR",
        "billing_interval": "month",
        "current_period_start": datetime.now(UTC),
        "auto_renew": True,
        "cancel_at_period_end": False,
        "canceled_at": None,
        "ended_at": None,
        "end_reason": None,
        "scheduled_plan_id": None,
        "renews_subscription_id": None,
        "created_at": datetime.now(UTC),
    }
    paid = SubscriptionOut(
        status=S.ACTIVE,
        current_period_end=datetime.now(UTC) + timedelta(days=10, hours=1),
        **base,
    )
    assert paid.remaining_days == 10 and paid.is_unlimited is False
    free = SubscriptionOut(status=S.ACTIVE, current_period_end=None, **base)
    assert free.remaining_days is None and free.is_unlimited is True
    ended = SubscriptionOut(
        status=S.EXPIRED,
        current_period_end=datetime.now(UTC) - timedelta(days=1),
        **base,
    )
    assert ended.remaining_days is None
