import json

import pytest

from app.models.enums import DocumentStatus
from tests.integration.conftest import GQLResult, auth, gql, register_and_login
from tests.integration.helpers import process_document, subscribe

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"
UPLOAD = "mutation($file: Upload!) { uploadDocument(file: $file) { id fileName status contentType } }"
PREFLIGHT = {"GraphQL-Require-Preflight": "1"}


async def upload(
    client,
    headers,
    name: str,
    data: bytes,
    content_type: str = "text/plain",
    extra_headers: dict | None = None,
):
    operations = json.dumps({"query": UPLOAD, "variables": {"file": None}})
    return await client.post(
        "/graphql",
        data={"operations": operations, "map": json.dumps({"0": ["variables.file"]})},
        files={"0": (name, data, content_type)},
        headers=auth(headers) | (PREFLIGHT if extra_headers is None else extra_headers),
    )


async def test_uploads_need_the_plan_feature(client, ctx):
    headers = await register_and_login(client)
    result = GQLResult(await upload(client, headers, "a.txt", b"hello"))
    assert result.code == "FORBIDDEN" and result.reason == "FEATURE_UNAVAILABLE"


async def test_multipart_requires_csrf_header_and_size_limit(client, ctx, monkeypatch):
    headers = await register_and_login(client)
    await subscribe(ctx, EMAIL, "monthly")
    no_header = await upload(client, headers, "a.txt", b"hello", extra_headers={})
    assert no_header.status_code == 400
    assert no_header.json()["error"]["reason"] == "CSRF_PREFLIGHT_REQUIRED"

    from app.core.config import settings

    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    too_big = await upload(client, headers, "big.txt", b"x" * (3 * 1024 * 1024))
    assert (
        too_big.status_code == 413 and too_big.json()["error"]["code"] == "BAD_REQUEST"
    )


async def test_fake_pdf_is_rejected(client, ctx):
    headers = await register_and_login(client)
    await subscribe(ctx, EMAIL, "monthly")
    result = GQLResult(
        await upload(
            client, headers, "invoice.pdf", b"MZ not really a pdf", "application/pdf"
        )
    )
    assert result.code == "BAD_REQUEST" and result.reason == "UNSUPPORTED_MEDIA_TYPE"


async def test_upload_process_read_and_delete(client, ctx):
    headers = await register_and_login(client)
    await subscribe(ctx, EMAIL, "monthly")
    text = "Our refund policy: refunds are processed within 5 business days. " * 30
    created = GQLResult(
        await upload(client, headers, "policy.txt", text.encode())
    ).ok()["uploadDocument"]
    assert created["status"] == "PENDING" and created["fileName"] == "policy.txt"
    assert [str(q) for q in ctx.queued] == [created["id"]]

    await process_document(ctx, ctx.queued[0])
    doc = (
        await gql(
            client,
            "query($id: UUID!) { document(id: $id) { status chunkCount } }",
            {"id": created["id"]},
            headers,
        )
    ).ok()["document"]
    assert doc["status"] == DocumentStatus.READY.name and doc["chunkCount"] >= 1

    listed = (
        await gql(client, "{ documents { total items { id } } }", headers=headers)
    ).ok()["documents"]
    assert listed["total"] == 1

    other = await register_and_login(client, "other@example.com")
    hidden = await gql(
        client,
        "query($id: UUID!) { document(id: $id) { id } }",
        {"id": created["id"]},
        other,
    )
    assert hidden.code == "NOT_FOUND"

    again = (
        await gql(
            client,
            "mutation($id: UUID!) { retryDocumentProcessing(id: $id) { status } }",
            {"id": created["id"]},
            headers,
        )
    ).ok()["retryDocumentProcessing"]
    assert again["status"] == "PENDING"
    deleted = (
        await gql(
            client,
            "mutation($id: UUID!) { deleteDocument(id: $id) { success } }",
            {"id": created["id"]},
            headers,
        )
    ).ok()
    assert deleted["deleteDocument"]["success"] is True
    assert (await gql(client, "{ documents { total } }", headers=headers)).ok()[
        "documents"
    ]["total"] == 0


async def test_notifications(client, ctx):
    headers = await register_and_login(client)
    await subscribe(ctx, EMAIL, "monthly")
    notes = (
        await gql(
            client,
            "{ notifications { total items { id type readAt } } }",
            headers=headers,
        )
    ).ok()["notifications"]
    assert notes["total"] >= 1 and all(n["readAt"] is None for n in notes["items"])
    first = notes["items"][0]["id"]
    (
        await gql(
            client,
            "mutation($id: UUID!) { markNotificationRead(id: $id) { success } }",
            {"id": first},
            headers,
        )
    ).ok()
    unread = (
        await gql(
            client, "{ notifications(unreadOnly: true) { total } }", headers=headers
        )
    ).ok()["notifications"]["total"]
    assert unread == notes["total"] - 1
    (
        await gql(
            client, "mutation { markAllNotificationsRead { message } }", headers=headers
        )
    ).ok()
    assert (
        await gql(
            client, "{ notifications(unreadOnly: true) { total } }", headers=headers
        )
    ).ok()["notifications"]["total"] == 0
    assert (await gql(client, "{ notifications { total } }")).code == "UNAUTHENTICATED"
