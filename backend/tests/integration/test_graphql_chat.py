"""GraphQL: conversations, branching, streamed replies over graphql-transport-ws (authenticated
WebSocket), idempotency, stop, context trimming, usage reconciliation, models and RAG sources."""

import json

import pytest
from sqlalchemy import func, select, update

from app.core.config import settings
from app.models import LLMModel, Message, TokenUsage, UsageReservation
from app.models.enums import DocumentStatus, MessageRole, MessageStatus
from app.responses.exceptions import BadGatewayException
from app.services.generation_control import stop_key
from tests.integration.conftest import auth, gql, register_and_login
from tests.integration.helpers import process_document, subscribe
from tests.integration.ws_client import GraphQLWebSocket, WebSocketClosed

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"

EVENT_FIELDS = """__typename
  ... on MessageStartEvent { conversationId userMessageId assistantMessageId model context { droppedMessages } }
  ... on SourcesEvent { sources { index chunkId documentId fileName score } }
  ... on DeltaEvent { text }
  ... on DoneEvent { assistantMessageId status finishReason durationMs usage { inputTokens outputTokens } }
  ... on ErrorEvent { code message assistantMessageId }
  ... on TitleEvent { conversationId title }"""
SEND = f"""subscription($c: UUID!, $i: SendMessageInput!) {{
  sendMessage(conversationId: $c, input: $i) {{ {EVENT_FIELDS} }} }}"""
EDIT = f"""subscription($c: UUID!, $m: UUID!, $i: EditMessageInput!) {{
  editMessage(conversationId: $c, messageId: $m, input: $i) {{ {EVENT_FIELDS} }} }}"""
REGENERATE = f"""subscription($c: UUID!, $m: UUID!) {{
  regenerateReply(conversationId: $c, messageId: $m) {{ {EVENT_FIELDS} }} }}"""
CONV_FIELDS = "id title modelId isArchived isPinned pinnedAt activeMessageId"
CREATE = f"mutation($i: CreateConversationInput) {{ createConversation(input: $i) {{ {CONV_FIELDS} }} }}"
CONVERSATIONS = """query($q: String, $archived: Boolean, $offset: Int, $limit: Int) {
  conversations(q: $q, archived: $archived, offset: $offset, limit: $limit) { total hasMore items { id } } }"""
MESSAGES = """query($c: UUID!, $leaf: UUID) { messages(conversationId: $c, leafId: $leaf) {
  total items { id parentId role status content errorMessage siblingIds sources { rank } } } }"""


class Stream:
    def __init__(self, data: list[dict], errors: list[dict]):
        self.events = [next(iter(d.values())) for d in data]
        self.errors = errors

    @property
    def names(self) -> list[str]:
        return [e["__typename"] for e in self.events]

    def first(self, name: str) -> dict:
        return next(e for e in self.events if e["__typename"] == name)

    @property
    def text(self) -> str:
        return "".join(
            e["text"] for e in self.events if e["__typename"] == "DeltaEvent"
        )

    @property
    def code(self) -> str | None:
        return self.errors[0]["extensions"]["code"] if self.errors else None

    def ok(self) -> Stream:
        assert not self.errors, self.errors
        return self


async def stream(ctx, headers, query: str, variables: dict) -> Stream:
    async with GraphQLWebSocket(ctx.app) as ws:
        assert (await ws.init({"Authorization": headers["Authorization"]}))[
            "type"
        ] == "connection_ack"
        data, errors = await ws.results(await ws.subscribe(query, variables))
    for error in errors:
        assert "stacktrace" not in json.dumps(error).lower()
    return Stream(data, errors)


async def send(ctx, headers, conversation_id: str, content: str, **options) -> Stream:
    return await stream(
        ctx, headers, SEND, {"c": conversation_id, "i": {"content": content, **options}}
    )


async def new_conversation(client, headers, **values) -> dict:
    return (await gql(client, CREATE, {"i": values or None}, headers)).ok()[
        "createConversation"
    ]


async def conversations(client, headers, **variables) -> dict:
    return (await gql(client, CONVERSATIONS, variables, headers)).ok()["conversations"]


async def branch(
    client, headers, conversation_id: str, leaf: str | None = None
) -> list[dict]:
    return (
        await gql(client, MESSAGES, {"c": conversation_id, "leaf": leaf}, headers)
    ).ok()["messages"]["items"]


async def usage(client, headers) -> dict:
    return (
        await gql(
            client, "{ usage { planCode messagesToday tokensToday } }", headers=headers
        )
    ).ok()["usage"]


async def model_id(client, headers, name: str) -> str:
    models = (await gql(client, "{ models { id name } }", headers=headers)).ok()[
        "models"
    ]
    return next(m["id"] for m in models if m["name"] == name)


async def test_websocket_requires_a_valid_token(client, ctx):
    for payload in ({}, {"Authorization": "Bearer not-a-jwt"}):
        async with GraphQLWebSocket(ctx.app) as ws:
            await ws.send({"type": "connection_init", "payload": payload})
            with pytest.raises(WebSocketClosed) as closed:
                await ws.receive()
        assert closed.value.code == 4403

    async with GraphQLWebSocket(ctx.app) as ws:
        await ws.subscribe("subscription { __typename }")
        with pytest.raises(WebSocketClosed) as closed:
            await ws.receive()
    assert closed.value.code == 4401


async def test_queries_and_mutations_are_not_served_over_the_websocket_session(
    client, ctx
):
    headers = await register_and_login(client)
    async with GraphQLWebSocket(ctx.app) as ws:
        await ws.init({"Authorization": headers["Authorization"]})
        data, errors = await ws.results(await ws.subscribe("{ me { email } }"))
    assert not data or data[0].get("me") is None
    assert errors and errors[0]["extensions"]["code"] == "BAD_REQUEST"


async def test_subscriptions_are_rejected_over_http(client, ctx):
    headers = await register_and_login(client)
    response = await client.post(
        "/graphql",
        json={
            "query": SEND,
            "variables": {
                "c": "00000000-0000-0000-0000-000000000000",
                "i": {"content": "hi"},
            },
        },
        headers=auth(headers),
    )
    body = response.json()
    assert body["data"] is None and body["errors"][0]["extensions"] == {
        "code": "BAD_REQUEST"
    }
    assert "WebSocket" in body["errors"][0]["message"] and not ctx.llm.calls


async def test_chat_streams_and_records_usage(client, ctx):
    headers = await register_and_login(client)
    haiku = await model_id(client, headers, "claude-haiku-5-5")
    conv = await new_conversation(client, headers, modelId=haiku)

    result = (
        await send(ctx, headers, conv["id"], "What is the capital of France?")
    ).ok()
    assert result.names[0] == "MessageStartEvent" and result.names[-2:] == [
        "DoneEvent",
        "TitleEvent",
    ]
    done = result.first("DoneEvent")
    assert done["status"] == "completed" and done["durationMs"] >= 0
    assert result.text.strip() == "Paris is the capital of France."

    messages = await branch(client, headers, conv["id"])
    assert [m["role"] for m in messages] == ["USER", "ASSISTANT"]
    assert (
        messages[1]["status"] == "COMPLETED"
        and messages[1]["parentId"] == messages[0]["id"]
    )
    summary = await usage(client, headers)
    assert summary["messagesToday"] == 1 and summary["planCode"] == "free"

    title = (
        await gql(
            client,
            "query($id: UUID!) { conversation(id: $id) { title model { name } } }",
            {"id": conv["id"]},
            headers,
        )
    ).ok()["conversation"]
    assert (
        title["title"]
        == result.first("TitleEvent")["title"]
        == "Paris is the capital of France"
    )
    assert title["model"]["name"] == "claude-haiku-5-5"


async def test_free_plan_cannot_use_premium_model(client, ctx):
    headers = await register_and_login(client)
    opus = await model_id(client, headers, "claude-opus-5-5")
    conv = await new_conversation(client, headers)
    result = await send(ctx, headers, conv["id"], "hi", modelId=opus)
    assert (
        result.code == "FORBIDDEN"
        and result.errors[0]["extensions"]["reason"] == "FEATURE_UNAVAILABLE"
    )
    assert not result.events
    assert await branch(client, headers, conv["id"]) == []


async def test_invalid_input_is_a_validation_error(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    result = await send(ctx, headers, conv["id"], "")
    assert result.code == "VALIDATION_ERROR" and not result.events


async def test_conversation_management(client, ctx):
    headers = await register_and_login(client)
    a = await new_conversation(client, headers, title="Trip to Goa")
    b = await new_conversation(client, headers, title="Python help")
    c = await new_conversation(client, headers)
    (await send(ctx, headers, c["id"], "Recipe for masala chai?")).ok()

    rename = "mutation($id: UUID!, $i: UpdateConversationInput!) { updateConversation(id: $id, input: $i) { title } }"
    renamed = (
        await gql(
            client, rename, {"id": b["id"], "i": {"title": "Python tips"}}, headers
        )
    ).ok()
    assert renamed["updateConversation"]["title"] == "Python tips"

    pin = "mutation($id: UUID!) { pinConversation(id: $id) { isPinned pinnedAt } }"
    pinned = (await gql(client, pin, {"id": a["id"]}, headers)).ok()["pinConversation"]
    assert pinned["isPinned"] is True and pinned["pinnedAt"]
    listed = await conversations(client, headers)
    assert listed["total"] == 3 and listed["items"][0]["id"] == a["id"]

    assert [
        i["id"] for i in (await conversations(client, headers, q="python"))["items"]
    ] == [b["id"]]
    assert [
        i["id"] for i in (await conversations(client, headers, q="chai"))["items"]
    ] == [c["id"]]
    assert (await conversations(client, headers, q="50%_"))["total"] == 0

    (
        await gql(
            client,
            "mutation($id: UUID!) { archiveConversation(id: $id) { isArchived } }",
            {"id": b["id"]},
            headers,
        )
    ).ok()
    assert {i["id"] for i in (await conversations(client, headers))["items"]} == {
        a["id"],
        c["id"],
    }
    assert [
        i["id"] for i in (await conversations(client, headers, archived=True))["items"]
    ] == [b["id"]]
    (
        await gql(
            client,
            "mutation($id: UUID!) { unarchiveConversation(id: $id) { isArchived } }",
            {"id": b["id"]},
            headers,
        )
    ).ok()
    (
        await gql(
            client,
            "mutation($id: UUID!) { unpinConversation(id: $id) { isPinned } }",
            {"id": a["id"]},
            headers,
        )
    ).ok()

    page = await conversations(client, headers, limit=2, offset=2)
    assert page["total"] == 3 and len(page["items"]) == 1 and page["hasMore"] is False
    assert (
        await gql(client, CONVERSATIONS, {"limit": 1000}, headers)
    ).code == "VALIDATION_ERROR"

    deleted = (
        await gql(
            client,
            "mutation($id: UUID!) { deleteConversation(id: $id) { success } }",
            {"id": c["id"]},
            headers,
        )
    ).ok()
    assert deleted["deleteConversation"]["success"] is True
    assert (
        await gql(
            client,
            "query($id: UUID!) { conversation(id: $id) { id } }",
            {"id": c["id"]},
            headers,
        )
    ).code == "NOT_FOUND"
    assert (await conversations(client, headers))["total"] == 2


async def test_conversations_belong_to_their_owner(client, ctx):
    owner = await register_and_login(client)
    other = await register_and_login(client, "other@example.com")
    conv = await new_conversation(client, owner)
    (await send(ctx, owner, conv["id"], "secret")).ok()
    cid = {"id": conv["id"]}
    for query, variables in [
        ("query($id: UUID!) { conversation(id: $id) { id } }", cid),
        ("query($id: UUID!) { messages(conversationId: $id) { total } }", cid),
        (
            'mutation($id: UUID!) { updateConversation(id: $id, input: {title: "mine"}) { id } }',
            cid,
        ),
        ("mutation($id: UUID!) { pinConversation(id: $id) { id } }", cid),
        ("mutation($id: UUID!) { deleteConversation(id: $id) { success } }", cid),
    ]:
        assert (await gql(client, query, variables, other)).code == "NOT_FOUND", query
    assert (await send(ctx, other, conv["id"], "hi")).code == "NOT_FOUND"
    assert (await conversations(client, other, q="secret"))["total"] == 0


async def test_regenerate_edit_and_switch_branches(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    (await send(ctx, headers, conv["id"], "First question")).ok()
    (await send(ctx, headers, conv["id"], "Second question")).ok()
    path = await branch(client, headers, conv["id"])
    assert [m["role"] for m in path] == ["USER", "ASSISTANT", "USER", "ASSISTANT"]
    first_reply = path[1]

    regen = (
        await stream(
            ctx, headers, REGENERATE, {"c": conv["id"], "m": first_reply["id"]}
        )
    ).ok()
    new_reply_id = regen.first("MessageStartEvent")["assistantMessageId"]
    path = await branch(client, headers, conv["id"])
    assert [m["id"] for m in path] == [path[0]["id"], new_reply_id]
    assert path[1]["siblingIds"] == [first_reply["id"], new_reply_id]
    assert ctx.llm.calls[-1]["messages"][-1].content == "First question"

    (
        await stream(
            ctx,
            headers,
            EDIT,
            {
                "c": conv["id"],
                "m": path[0]["id"],
                "i": {"content": "First question, rephrased"},
            },
        )
    ).ok()
    path = await branch(client, headers, conv["id"])
    assert path[0]["content"] == "First question, rephrased"
    assert len(path[0]["siblingIds"]) == 2 and len(path) == 2
    assert [m.content for m in ctx.llm.calls[-1]["messages"]] == [
        "First question, rephrased"
    ]

    switch = "mutation($c: UUID!, $m: UUID!) { setActiveMessage(conversationId: $c, messageId: $m) { id } }"
    (await gql(client, switch, {"c": conv["id"], "m": first_reply["id"]}, headers)).ok()
    path = await branch(client, headers, conv["id"])
    assert [m["content"] for m in path if m["role"] == "USER"] == [
        "First question",
        "Second question",
    ]

    assert len(await branch(client, headers, conv["id"], leaf=new_reply_id)) == 2
    bad = await stream(
        ctx,
        headers,
        EDIT,
        {"c": conv["id"], "m": first_reply["id"], "i": {"content": "x"}},
    )
    assert bad.code == "BAD_REQUEST"


async def test_follow_up_uses_the_branch_history(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    (await send(ctx, headers, conv["id"], "My name is Asha")).ok()
    (await send(ctx, headers, conv["id"], "What is my name?")).ok()
    sent = [(m.role, m.content.strip()) for m in ctx.llm.calls[-1]["messages"]]
    assert sent == [
        ("user", "My name is Asha"),
        ("assistant", "Paris is the capital of France."),
        ("user", "What is my name?"),
    ]


async def test_client_request_id_prevents_duplicates(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    (await send(ctx, headers, conv["id"], "hello", clientRequestId="req-123")).ok()
    again = await send(ctx, headers, conv["id"], "hello", clientRequestId="req-123")
    assert (
        again.code == "CONFLICT"
        and again.errors[0]["extensions"]["details"]["role"] == "user"
    )
    assert len(await branch(client, headers, conv["id"])) == 2
    other_conv = await new_conversation(client, headers)
    (
        await send(ctx, headers, other_conv["id"], "hello", clientRequestId="req-123")
    ).ok()
    assert (await usage(client, headers))["messagesToday"] == 2


async def test_usage_is_reconciled_after_the_reply(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    done = (await send(ctx, headers, conv["id"], "hello")).ok().first("DoneEvent")
    assert done["usage"] == {"inputTokens": 12, "outputTokens": 6}
    async with ctx.session_factory() as session:
        assert (
            await session.scalar(select(func.count()).select_from(UsageReservation))
            == 0
        )
        rows = (
            (await session.execute(select(TokenUsage).order_by(TokenUsage.created_at)))
            .scalars()
            .all()
        )
        reply = (
            await session.execute(
                select(Message).where(Message.role == MessageRole.ASSISTANT)
            )
        ).scalar_one()
    assert (
        rows[0].message_id == reply.id
        and rows[0].total_tokens == 18
        and rows[0].cost > 0
    )
    assert reply.status == MessageStatus.COMPLETED and reply.duration_ms is not None
    assert reply.input_tokens == 12 and reply.output_tokens == 6
    summary = await usage(client, headers)
    assert summary["messagesToday"] == 1
    assert summary["tokensToday"] == sum(r.total_tokens for r in rows)


async def test_failed_generation_is_saved_and_reservation_released(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    ctx.llm.error = BadGatewayException("Claude API error (500)")
    ctx.llm.reply = "Partial"
    result = (await send(ctx, headers, conv["id"], "hello")).ok()
    error = result.events[-1]
    assert error["__typename"] == "ErrorEvent" and error["code"] == "BAD_GATEWAY"
    reply = (await branch(client, headers, conv["id"]))[-1]
    assert reply["status"] == "FAILED" and reply["content"].strip() == "Partial"
    assert reply["errorMessage"] == "Claude API error (500)"
    async with ctx.session_factory() as session:
        assert (
            await session.scalar(select(func.count()).select_from(UsageReservation))
            == 0
        )


async def test_stop_generation(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    (await send(ctx, headers, conv["id"], "hello")).ok()
    reply = (await branch(client, headers, conv["id"]))[-1]
    stop = "mutation($c: UUID!, $m: UUID!) { stopGeneration(conversationId: $c, messageId: $m) { success message } }"
    done = (await gql(client, stop, {"c": conv["id"], "m": reply["id"]}, headers)).ok()[
        "stopGeneration"
    ]
    assert done == {"success": False, "message": "Reply already completed"}

    async with ctx.session_factory() as session:
        await session.execute(
            update(Message)
            .where(Message.id == reply["id"])
            .values(status=MessageStatus.STREAMING)
        )
        await session.commit()
    stopping = (
        await gql(client, stop, {"c": conv["id"], "m": reply["id"]}, headers)
    ).ok()["stopGeneration"]
    assert stopping == {"success": True, "message": "Stopping"}
    from app.core.redis import get_redis

    assert await get_redis().get(stop_key(reply["id"])) == "1"
    regen = await stream(ctx, headers, REGENERATE, {"c": conv["id"], "m": reply["id"]})
    assert regen.code == "CONFLICT"


async def test_rate_message(client, ctx):
    headers = await register_and_login(client)
    conv = await new_conversation(client, headers)
    (await send(ctx, headers, conv["id"], "hello")).ok()
    reply = (await branch(client, headers, conv["id"]))[-1]
    rate = "mutation($m: UUID!, $i: FeedbackInput!) { rateMessage(messageId: $m, input: $i) { success } }"
    assert (
        await gql(
            client,
            rate,
            {"m": reply["id"], "i": {"rating": 1, "comment": "Nice"}},
            headers,
        )
    ).ok()
    assert (
        await gql(client, rate, {"m": reply["id"], "i": {"rating": 5}}, headers)
    ).code == "VALIDATION_ERROR"
    other = await register_and_login(client, "other@example.com")
    assert (
        await gql(client, rate, {"m": reply["id"], "i": {"rating": 1}}, other)
    ).code == "NOT_FOUND"


async def test_long_history_is_trimmed_to_the_context_window(client, ctx):
    headers = await register_and_login(client)
    async with ctx.session_factory() as session:
        await session.execute(
            update(LLMModel).values(context_window=3000, max_output_tokens=500)
        )
        await session.commit()
    conv = await new_conversation(client, headers)
    for i in range(8):
        (await send(ctx, headers, conv["id"], f"Message {i}: " + "words " * 150)).ok()
    start = (
        (await send(ctx, headers, conv["id"], "Last question"))
        .ok()
        .first("MessageStartEvent")
    )
    assert start["context"]["droppedMessages"] > 0
    sent = ctx.llm.calls[-1]["messages"]
    assert sent[0].role == "user" and sent[-1].content == "Last question"
    assert (await send(ctx, headers, conv["id"], "x" * 20_000)).code == "BAD_REQUEST"


async def test_models_and_temperature(client, ctx):
    headers = await register_and_login(client)
    models = {
        m["name"]: m
        for m in (
            await gql(
                client,
                "{ models { id name isDefault available supportsTemperature } }",
                headers=headers,
            )
        ).ok()["models"]
    }
    assert models["claude-opus-5-5"]["isDefault"] is True
    assert (
        models["claude-haiku-5-5"]["available"] is True
        and models["claude-opus-5-5"]["available"] is False
    )
    assert all(m["supportsTemperature"] is False for m in models.values())

    conv = await new_conversation(client, headers)
    assert (
        await send(ctx, headers, conv["id"], "hi", temperature=0.5)
    ).code == "BAD_REQUEST"

    async with ctx.session_factory() as session:
        await session.execute(
            update(LLMModel)
            .where(LLMModel.name == "claude-haiku-5-5")
            .values(
                supports_temperature=True,
                default_temperature=0.3,
                settings={"effort": "low"},
            )
        )
        await session.commit()
    (await send(ctx, headers, conv["id"], "hi")).ok()
    call = ctx.llm.calls[0]
    assert (call["model"], call["temperature"], call["settings"]) == (
        "claude-haiku-5-5",
        0.3,
        {"effort": "low"},
    )
    (await send(ctx, headers, conv["id"], "hi", temperature=1.1)).ok()
    assert ctx.llm.calls[-1]["temperature"] == 1.1


async def test_document_chat_with_sources(client, ctx, monkeypatch):
    monkeypatch.setattr(settings, "RAG_MIN_SCORE", 0.1)
    from tests.integration.test_graphql_documents import upload

    headers = await register_and_login(client)
    await subscribe(ctx, EMAIL, "monthly")
    text = (
        "Our refund policy: refunds are processed within 5 business days. "
        "Shipping is free for orders above 999 rupees. "
    ) * 20
    uploaded = await upload(client, headers, "policy.txt", text.encode())
    assert uploaded.status_code == 200, uploaded.text
    document_id = uploaded.json()["data"]["uploadDocument"]["id"]
    await process_document(ctx, ctx.queued[0])
    document = (
        await gql(
            client,
            "query($id: UUID!) { document(id: $id) { status chunkCount } }",
            {"id": document_id},
            headers,
        )
    ).ok()["document"]
    assert (
        document["status"] == DocumentStatus.READY.name and document["chunkCount"] >= 1
    )

    conv = await new_conversation(client, headers)
    result = (
        await send(
            ctx,
            headers,
            conv["id"],
            "How many days do refunds take?",
            useDocuments=True,
        )
    ).ok()
    sources = result.first("SourcesEvent")["sources"]
    assert (
        sources
        and sources[0]["fileName"] == "policy.txt"
        and sources[0]["documentId"] == document_id
    )
    reply_call = next(c for c in ctx.llm.calls if c["system"])
    assert "<documents>" in reply_call["system"]
    reply = (await branch(client, headers, conv["id"]))[-1]
    assert reply["sources"]
