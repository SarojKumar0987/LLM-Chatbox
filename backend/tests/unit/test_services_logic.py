from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.integrations.llm.base import ChatMessage
from app.integrations.llm.factory import LLMProviderFactory
from app.models.enums import BillingInterval
from app.responses.exceptions import (
    ServiceUnavailableException,
)
from app.services.chat_context import merge_consecutive
from app.services.subscription_service import add_interval
from app.utils.token_utils import compute_cost
from tests.fakes import FakeProvider


@pytest.mark.parametrize(
    ("start", "interval", "expected"),
    [
        (
            datetime(2026, 1, 15, tzinfo=UTC),
            BillingInterval.MONTH,
            datetime(2026, 2, 15, tzinfo=UTC),
        ),
        (
            datetime(2026, 1, 31, tzinfo=UTC),
            BillingInterval.MONTH,
            datetime(2026, 2, 28, tzinfo=UTC),
        ),
        (
            datetime(2028, 1, 31, tzinfo=UTC),
            BillingInterval.MONTH,
            datetime(2028, 2, 29, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 10, tzinfo=UTC),
            BillingInterval.MONTH,
            datetime(2027, 1, 10, tzinfo=UTC),
        ),
        (
            datetime(2028, 2, 29, tzinfo=UTC),
            BillingInterval.YEAR,
            datetime(2029, 2, 28, tzinfo=UTC),
        ),
        (
            datetime(2026, 6, 1, tzinfo=UTC),
            BillingInterval.YEAR,
            datetime(2027, 6, 1, tzinfo=UTC),
        ),
    ],
)
def test_add_interval(start, interval, expected):
    assert add_interval(start, interval) == expected


def test_compute_cost_uses_per_million_prices():
    model = SimpleNamespace(
        input_price_per_million=Decimal(4), output_price_per_million=Decimal(20)
    )
    assert compute_cost(model, 1_000_000, 500_000) == Decimal(14)
    assert compute_cost(model, 0, 0) == 0


def test_llm_factory_rejects_unknown_and_unconfigured_providers():
    factory = LLMProviderFactory(
        Settings(
            _env_file=None,
            DATABASE_URL="x",
            OPENAI_API_KEY="",
            ANTHROPIC_API_KEY="",
        )
    )
    with pytest.raises(ServiceUnavailableException, match="Unknown"):
        factory.get("nope")
    with pytest.raises(ServiceUnavailableException, match="not configured"):
        factory.get("openai")
    assert not factory.is_configured("anthropic")


def test_llm_factory_builds_each_configured_provider():
    factory = LLMProviderFactory(
        Settings(
            _env_file=None,
            DATABASE_URL="x",
            OPENAI_API_KEY="sk-test",
            ANTHROPIC_API_KEY="sk-ant-test",
            GEMINI_API_KEY="g-test",
        )
    )
    assert factory.get("anthropic").name == "anthropic"
    assert factory.get("openai").name == "openai"
    assert factory.get("gemini").name == "gemini"
    assert factory.get("openai") is factory.get("openai")


def test_llm_factory_registered_client_wins():
    factory = LLMProviderFactory()
    fake = FakeProvider()
    factory.register("anthropic", fake)
    assert factory.get("anthropic") is fake


def test_merge_consecutive_turns():
    merged = merge_consecutive(
        [
            ChatMessage("user", "a"),
            ChatMessage("user", "b"),
            ChatMessage("assistant", "c"),
        ]
    )
    assert merged == [ChatMessage("user", "a\n\nb"), ChatMessage("assistant", "c")]
