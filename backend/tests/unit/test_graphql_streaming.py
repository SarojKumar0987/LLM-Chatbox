import uuid
from decimal import Decimal

from app.graphql.subscriptions.chat_subscriptions import to_chat_event
from app.graphql.types.chat_types import (
    DeltaEvent,
    DoneEvent,
    ErrorEvent,
    MessageStartEvent,
)
from app.integrations.llm.base import ChatMessage, ChatRequest
from app.integrations.llm.factory import LLMProviderFactory
from app.responses.exceptions import BadGatewayException
from app.services.chat_service import (
    ModelInfo,
    PreparedReply,
    ReplyEvent,
    abandon_reply,
    stream_reply,
)
from app.services.generation_control import GenerationControl, stop_key
from tests.fakes import FakeProvider, FakeRedis


def _prepared() -> PreparedReply:
    model = ModelInfo(
        id=uuid.uuid4(),
        name="fake-model",
        display_name="Fake",
        provider="anthropic",
        input_price_per_million=Decimal(1),
        output_price_per_million=Decimal(1),
        settings={},
    )
    return PreparedReply(
        user_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        user_message_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        model=model,
        request=ChatRequest(
            model="fake-model", messages=[ChatMessage("user", "hi")], max_tokens=1000
        ),
        reservation_id=None,
        estimated_input_tokens=5,
    )


class _NoDatabase:
    def __call__(self):
        raise RuntimeError("no database in unit tests")


def _factory(provider: FakeProvider) -> LLMProviderFactory:
    factory = LLMProviderFactory()
    factory.register("anthropic", provider)
    return factory


async def _collect(
    prepared: PreparedReply, factory: LLMProviderFactory, control=None
) -> list[ReplyEvent]:
    return [e async for e in stream_reply(prepared, factory, _NoDatabase(), control)]


async def test_stream_reply_event_sequence_and_graphql_mapping():
    prepared = _prepared()
    events = await _collect(prepared, _factory(FakeProvider("one two three")))
    kinds = [e.kind for e in events]
    assert kinds[0] == "message_start" and kinds[-1] == "done"
    assert (
        "".join(e.data["text"] for e in events if e.kind == "delta") == "one two three "
    )
    assert events[-1].data["usage"] == {"input_tokens": 12, "output_tokens": 3}

    mapped = [to_chat_event(e) for e in events]
    assert isinstance(mapped[0], MessageStartEvent)
    assert mapped[0].assistant_message_id == prepared.assistant_message_id
    assert all(isinstance(m, DeltaEvent) for m in mapped[1:-1])
    done = mapped[-1]
    assert (
        isinstance(done, DoneEvent)
        and done.status == "completed"
        and done.usage.output_tokens == 3
    )


async def test_stream_reply_reports_provider_errors_as_event():
    provider = FakeProvider(
        "partial", error=BadGatewayException("Claude API error (500)")
    )
    events = await _collect(_prepared(), _factory(provider))
    assert events[-1].kind == "error" and events[-1].data["code"] == "BAD_GATEWAY"
    error = to_chat_event(events[-1])
    assert isinstance(error, ErrorEvent) and error.message == "Claude API error (500)"


async def test_stream_reply_stops_when_asked():
    redis = FakeRedis()
    control = GenerationControl(redis)
    prepared = _prepared()
    events: list[ReplyEvent] = []
    async for event in stream_reply(
        prepared,
        _factory(FakeProvider("a b c d e f g h", delay=0.1)),
        _NoDatabase(),
        control,
    ):
        events.append(event)
        if len(events) == 3:
            await control.request_stop(prepared.assistant_message_id)
    assert events[-1].kind == "done"
    assert (
        events[-1].data["status"] == "cancelled"
        and events[-1].data["finish_reason"] == "stopped"
    )
    assert len([1 for e in events if e.kind == "delta"]) < 8
    assert await redis.get(stop_key(prepared.assistant_message_id)) is None


async def test_closing_the_stream_early_still_saves_the_partial_reply():
    saved: list[str] = []

    class RecordingSessions:
        def __call__(self):
            saved.append("save attempted")
            raise RuntimeError("no database in unit tests")

    stream = stream_reply(
        _prepared(),
        _factory(FakeProvider("a b c d e", delay=0.01)),
        RecordingSessions(),
    )
    async for event in stream:
        if event.kind == "delta":
            break
    await stream.aclose()
    assert saved == ["save attempted"]


class _RecordingSessions:
    def __init__(self) -> None:
        self.saves = 0

    def __call__(self):
        self.saves += 1
        raise RuntimeError("no database in unit tests")


async def test_closing_the_stream_at_message_start_still_saves_the_reply():
    sessions = _RecordingSessions()
    stream = stream_reply(_prepared(), _factory(FakeProvider("a b c")), sessions)
    first = await anext(stream)
    assert first.kind == "message_start"
    await stream.aclose()
    assert sessions.saves == 1


async def test_abandoned_reply_is_saved_and_stop_flag_cleared():
    redis = FakeRedis()
    control = GenerationControl(redis)
    prepared = _prepared()
    await control.request_stop(prepared.assistant_message_id)
    sessions = _RecordingSessions()
    await abandon_reply(prepared, sessions, control)
    assert sessions.saves == 1
    assert await redis.get(stop_key(prepared.assistant_message_id)) is None
