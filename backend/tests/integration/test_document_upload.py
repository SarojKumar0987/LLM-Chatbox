"""Document management against PostgreSQL: direct and multipart uploads, validation,
duplicates, quarantine, plan limits, processing (DOCX, encrypted PDF, retries, concurrent
runs), ownership, secure deletion, cleanup jobs, listing/CSV and the progress
subscription."""

import asyncio
import json
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import Document, DocumentChunk, Plan, PlanFeature, TokenUsage
from app.models.enums import DocumentStatus
from app.models.token_usage import USAGE_EMBEDDING
from app.utils.file_hash import sha256_bytes
from app.utils.file_validator import EICAR
from tests.integration.conftest import GQLResult, auth, gql, register_and_login
from tests.integration.helpers import (
    process_document,
    process_queued,
    services,
    subscribe,
)
from tests.integration.test_graphql_documents import PREFLIGHT, upload
from tests.integration.ws_client import GraphQLWebSocket
from tests.unit.test_document_service import make_docx, make_pdf, para

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"
INIT = """mutation($i: InitializeDocumentUploadInput!) { initializeDocumentUpload(input: $i) {
  documentId method url fields headers maxBytes expiresAt } }"""
COMPLETE = """mutation($id: UUID!) { completeDocumentUpload(documentId: $id) {
  id status stage progress sha256 sizeBytes errorMessage } }"""
DOC = """query($id: UUID!) { document(id: $id) { id fileName status stage progress chunkCount
  pageCount errorMessage embeddingModel embeddingDimensions sha256 } }"""
TEXT = (
    "Our refund policy: refunds are processed within 5 business days. "
    "Shipping is free for orders above 999 rupees. "
) * 20


async def paid_user(client, ctx, email: str = EMAIL) -> dict:
    headers = await register_and_login(client, email)
    await subscribe(ctx, email, "monthly")
    return headers


async def direct_upload(
    client,
    headers,
    name: str,
    data: bytes,
    content_type="text/plain",
    sha: str | None = "auto",
    size: int | None = None,
):
    init = await gql(
        client,
        INIT,
        {
            "i": {
                "fileName": name,
                "contentType": content_type,
                "sizeBytes": size or len(data),
                "sha256": sha256_bytes(data) if sha == "auto" else sha,
            }
        },
        headers,
    )
    if init.errors:
        return init, None
    target = init.data["initializeDocumentUpload"]
    path = target["url"].split("://", 1)[1].split("/", 1)[1]
    put = await client.put(
        "/" + path, content=data, headers=auth(headers) | target["headers"]
    )
    return target, put


async def complete(client, headers, document_id) -> GQLResult:
    return await gql(client, COMPLETE, {"id": document_id}, headers)


async def test_direct_upload_flow(client, ctx):
    headers = await paid_user(client, ctx)
    target, put = await direct_upload(client, headers, "policy.txt", TEXT.encode())
    assert target["method"] == "PUT" and target["maxBytes"] == len(TEXT)
    assert put.status_code == 204
    assert "documents/" not in json.dumps(target)
    done = (await complete(client, headers, target["documentId"])).ok()[
        "completeDocumentUpload"
    ]
    assert done["status"] == "PENDING" and done["sha256"] == sha256_bytes(TEXT.encode())
    assert ctx.queued == [uuid.UUID(target["documentId"])]
    again = (await complete(client, headers, target["documentId"])).ok()
    assert again["completeDocumentUpload"]["status"] == "PENDING"
    assert len(ctx.queued) == 1

    await process_queued(ctx)
    doc = (await gql(client, DOC, {"id": target["documentId"]}, headers)).ok()[
        "document"
    ]
    assert (
        doc["status"] == "READY" and doc["progress"] == 100 and doc["chunkCount"] >= 1
    )
    assert doc["embeddingModel"] == "fake:fake-embedding:1536"
    assert doc["embeddingDimensions"] == 1536


async def test_direct_upload_rejections(client, ctx):
    headers = await paid_user(client, ctx)
    target, _ = await direct_upload(client, headers, "a.txt", b"hello", sha="0" * 64)
    result = await complete(client, headers, target["documentId"])
    assert result.code == "BAD_REQUEST" and "SHA-256" in result.errors[0]["message"]
    init = (
        await gql(client, INIT, {"i": {"fileName": "b.txt", "sizeBytes": 5}}, headers)
    ).ok()
    early = await complete(
        client, headers, init["initializeDocumentUpload"]["documentId"]
    )
    assert early.code == "BAD_REQUEST"
    target, put = await direct_upload(client, headers, "c.txt", b"x" * 100, size=10)
    assert put.status_code in (400, 413)
    other = await paid_user(client, ctx, "other@example.com")
    target, _ = await direct_upload(client, headers, "d.txt", b"mine")
    path = target["url"].split("://", 1)[1].split("/", 1)[1]
    stolen = await client.put("/" + path, content=b"mine", headers=auth(other))
    assert stolen.status_code == 403
    assert (await complete(client, other, target["documentId"])).code == "NOT_FOUND"
    assert (await client.put("/" + path, content=b"mine")).status_code == 401


async def test_duplicates_are_refused(client, ctx):
    headers = await paid_user(client, ctx)
    first = GQLResult(await upload(client, headers, "a.txt", b"same bytes"))
    first.ok()
    second = GQLResult(await upload(client, headers, "copy.txt", b"same bytes"))
    assert second.code == "CONFLICT" and second.reason == "DUPLICATE_RECORD"
    assert second.errors[0]["extensions"]["details"]["document_id"]
    init = await gql(
        client,
        INIT,
        {
            "i": {
                "fileName": "x.txt",
                "sizeBytes": 10,
                "sha256": sha256_bytes(b"same bytes"),
            }
        },
        headers,
    )
    assert init.code == "CONFLICT"
    other = await paid_user(client, ctx, "other@example.com")
    GQLResult(await upload(client, other, "a.txt", b"same bytes")).ok()


async def test_multiple_uploads(client, ctx):
    headers = await paid_user(client, ctx)
    query = (
        "mutation($f: [Upload!]!) { uploadDocuments(files: $f) { fileName status } }"
    )
    operations = json.dumps({"query": query, "variables": {"f": [None, None]}})
    response = await client.post(
        "/graphql",
        data={
            "operations": operations,
            "map": json.dumps({"0": ["variables.f.0"], "1": ["variables.f.1"]}),
        },
        files={
            "0": ("a.md", b"# Title\n\nAlpha", "text/markdown"),
            "1": ("b.csv", b"name,city\nAsha,Pune", "text/csv"),
        },
        headers=auth(headers) | PREFLIGHT,
    )
    docs = GQLResult(response).ok()["uploadDocuments"]
    assert [(d["fileName"], d["status"]) for d in docs] == [
        ("a.md", "PENDING"),
        ("b.csv", "PENDING"),
    ]
    assert len(ctx.queued) == 2


async def test_malicious_files_are_quarantined_or_refused(client, ctx):
    headers = await paid_user(client, ctx)
    eicar = GQLResult(await upload(client, headers, "notes.txt", b"hi " + EICAR)).ok()
    assert eicar["uploadDocument"]["status"] == "QUARANTINED"
    assert ctx.queued == []
    async with ctx.session_factory() as session:
        doc = (await session.execute(select(Document))).scalar_one()
    assert doc.storage_key.startswith("quarantine/") and doc.error_code == "quarantined"
    retry = await gql(
        client,
        "mutation($id: UUID!) { retryDocumentProcessing(id: $id) { status } }",
        {"id": str(doc.id)},
        headers,
    )
    assert retry.code == "BAD_REQUEST"
    js = make_pdf(["x"]).replace(b"%%EOF", b"/JavaScript (app.alert(1))\n%%EOF")
    pdf = GQLResult(
        await upload(client, headers, "invoice.pdf", js, "application/pdf")
    ).ok()
    assert pdf["uploadDocument"]["status"] == "QUARANTINED"
    fake = GQLResult(
        await upload(client, headers, "x.pdf", b"<html>", "application/pdf")
    )
    assert (
        fake.code == "BAD_REQUEST" and fake.reason == "UNSUPPORTED_MEDIA_TYPE"
    ) or fake.errors
    exe = GQLResult(
        await upload(client, headers, "run.exe", b"MZ", "application/octet-stream")
    )
    assert exe.errors
    assert ctx.queued == []


async def test_plan_limits(client, ctx):
    free = await register_and_login(client, "free@example.com")
    result = GQLResult(await upload(client, free, "a.txt", b"hello"))
    assert result.code == "FORBIDDEN" and result.reason == "FEATURE_UNAVAILABLE"
    assert (
        await gql(client, INIT, {"i": {"fileName": "a.txt", "sizeBytes": 5}}, free)
    ).code == "FORBIDDEN"

    headers = await paid_user(client, ctx)
    async with ctx.session_factory() as session:
        monthly = (
            await session.execute(select(Plan).where(Plan.code == "monthly"))
        ).scalar_one()
        features = {
            f.key: f
            for f in (
                await session.execute(
                    select(PlanFeature).where(PlanFeature.plan_id == monthly.id)
                )
            ).scalars()
        }
        features["max_documents"].value = "2"
        if "max_storage_mb" in features:
            features["max_storage_mb"].value = "1"
        else:
            session.add(
                PlanFeature(plan_id=monthly.id, key="max_storage_mb", value="1")
            )
        await session.commit()
    GQLResult(await upload(client, headers, "a.txt", b"x" * 700_000)).ok()
    quota = GQLResult(await upload(client, headers, "b.txt", b"y" * 700_000))
    assert quota.code == "FORBIDDEN" and "storage" in quota.errors[0]["message"]
    GQLResult(await upload(client, headers, "c.txt", b"small")).ok()
    count = GQLResult(await upload(client, headers, "d.txt", b"tiny"))
    assert count.code == "FORBIDDEN" and "2 documents" in count.errors[0]["message"]
    big = await gql(
        client,
        INIT,
        {"i": {"fileName": "e.pdf", "sizeBytes": 30 * 1024 * 1024}},
        headers,
    )
    assert big.code == "FORBIDDEN"


async def test_docx_processing_keeps_pages_and_headings(client, ctx):
    headers = await paid_user(client, ctx)
    body = [
        para("Leave policy", "Heading 1"),
        para("You get 20 days of paid leave.", page_break=True),
        para("Expenses", "Heading 1"),
        para("Meals are refunded up to 500 rupees."),
    ]
    data = make_docx(body)
    doc = GQLResult(
        await upload(
            client,
            headers,
            "handbook.docx",
            data,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    ).ok()["uploadDocument"]
    await process_queued(ctx)
    async with ctx.session_factory() as session:
        chunks = (
            (
                await session.execute(
                    select(DocumentChunk).order_by(DocumentChunk.chunk_index)
                )
            )
            .scalars()
            .all()
        )
        stored = await session.get(Document, uuid.UUID(doc["id"]))
    assert stored.status == DocumentStatus.READY and stored.page_count == 2
    assert [(c.page_start, c.chunk_metadata["heading"]) for c in chunks] == [
        (1, "Leave policy"),
        (2, "Expenses"),
    ]
    assert all(c.content_hash and c.embedding_model for c in chunks)


async def test_encrypted_pdf_fails_permanently(client, ctx):
    headers = await paid_user(client, ctx)
    data = make_pdf(["secret"], password="pw")
    doc = GQLResult(
        await upload(client, headers, "locked.pdf", data, "application/pdf")
    ).ok()
    await process_queued(ctx)
    result = (await gql(client, DOC, {"id": doc["uploadDocument"]["id"]}, headers)).ok()
    assert result["document"]["status"] == "FAILED"
    assert "Password-protected" in result["document"]["errorMessage"]
    async with ctx.session_factory() as session:
        assert (
            await session.execute(select(Document.error_code))
        ).scalar_one() == "encrypted"
        retries = await services(session, ctx).document_maintenance.retry_failed()
    assert retries == []


async def test_temporary_failures_are_retried(client, ctx):
    headers = await paid_user(client, ctx)
    ctx.embedder.fail_times = 99
    doc_id = GQLResult(await upload(client, headers, "a.txt", TEXT.encode())).ok()[
        "uploadDocument"
    ]["id"]
    await process_queued(ctx)
    failed = (await gql(client, DOC, {"id": doc_id}, headers)).ok()["document"]
    assert failed["status"] == "FAILED"
    async with ctx.session_factory() as session:
        assert (
            await session.execute(select(Document.error_code))
        ).scalar_one() == "temporary"
        queued = await services(session, ctx).document_maintenance.retry_failed()
    assert queued == [uuid.UUID(doc_id)]
    ctx.embedder.fail_times = 0
    await process_document(ctx, uuid.UUID(doc_id))
    ready = (await gql(client, DOC, {"id": doc_id}, headers)).ok()["document"]
    assert ready["status"] == "READY"
    retry = await gql(
        client,
        "mutation($id: UUID!) { retryDocumentProcessing(id: $id) { status } }",
        {"id": doc_id},
        headers,
    )
    assert retry.ok()["retryDocumentProcessing"]["status"] == "PENDING"


async def test_concurrent_processing_of_one_document_is_consistent(client, ctx):
    headers = await paid_user(client, ctx)
    doc_id = uuid.UUID(
        GQLResult(await upload(client, headers, "a.txt", TEXT.encode())).ok()[
            "uploadDocument"
        ]["id"]
    )
    await asyncio.gather(*(process_document(ctx, doc_id) for _ in range(3)))
    async with ctx.session_factory() as session:
        doc = await session.get(Document, doc_id)
        rows = await session.scalar(select(func.count()).select_from(DocumentChunk))
        missing = await session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.embedding.is_(None))
        )
    assert (
        doc.status == DocumentStatus.READY and rows == doc.chunk_count and missing == 0
    )


async def test_embedding_usage_is_tracked_once_per_run(client, ctx):
    headers = await paid_user(client, ctx)
    doc_id = uuid.UUID(
        GQLResult(await upload(client, headers, "a.txt", TEXT.encode())).ok()[
            "uploadDocument"
        ]["id"]
    )
    await process_queued(ctx)
    calls = ctx.embedder.texts_embedded
    await gql(
        client,
        "mutation($id: UUID!) { retryDocumentProcessing(id: $id) { status } }",
        {"id": str(doc_id)},
        headers,
    )
    await process_queued(ctx)
    assert ctx.embedder.texts_embedded == calls
    async with ctx.session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(TokenUsage).where(TokenUsage.usage_type == USAGE_EMBEDDING)
                )
            )
            .scalars()
            .all()
        )
        doc = await session.get(Document, doc_id)
    assert len(rows) == 1 and rows[0].document_id == doc_id and rows[0].cost > 0
    assert rows[0].idempotency_key == f"embedding:{doc_id}:1"
    assert doc.embedding_tokens == rows[0].total_tokens


async def test_embedding_token_limit(client, ctx):
    headers = await paid_user(client, ctx)
    async with ctx.session_factory() as session:
        feature = (
            await session.execute(
                select(PlanFeature)
                .join(Plan)
                .where(
                    Plan.code == "monthly",
                    PlanFeature.key == "monthly_embedding_tokens",
                )
            )
        ).scalar_one()
        feature.value = "10"
        await session.commit()
    doc_id = GQLResult(await upload(client, headers, "a.txt", TEXT.encode())).ok()[
        "uploadDocument"
    ]["id"]
    await process_queued(ctx)
    doc = (await gql(client, DOC, {"id": doc_id}, headers)).ok()["document"]
    assert doc["status"] == "FAILED" and "embedding limit" in doc["errorMessage"]


async def test_processing_checks_the_plan_again(client, ctx):
    headers = await paid_user(client, ctx)
    doc_id = GQLResult(await upload(client, headers, "a.txt", TEXT.encode())).ok()[
        "uploadDocument"
    ]["id"]
    (
        await gql(
            client,
            "mutation { cancelSubscription(immediately: true) { status } }",
            headers=headers,
        )
    ).ok()
    await process_queued(ctx)
    doc = (await gql(client, DOC, {"id": doc_id}, headers)).ok()["document"]
    assert (
        doc["status"] == "FAILED"
        and "no longer includes documents" in doc["errorMessage"]
    )


async def test_documents_are_private(client, ctx):
    owner = await paid_user(client, ctx)
    doc_id = GQLResult(await upload(client, owner, "a.txt", b"secret")).ok()[
        "uploadDocument"
    ]["id"]
    other = await paid_user(client, ctx, "other@example.com")
    for query in (
        DOC,
        "query($id: UUID!) { documentStatus(id: $id) { status } }",
        "mutation($id: UUID!) { deleteDocument(id: $id) { success } }",
        "mutation($id: UUID!) { retryDocumentProcessing(id: $id) { status } }",
    ):
        assert (await gql(client, query, {"id": doc_id}, other)).code == "NOT_FOUND", (
            query
        )
    listed = (await gql(client, "{ documents { total } }", headers=other)).ok()
    assert listed["documents"]["total"] == 0


async def test_secure_deletion_and_cleanup_jobs(client, ctx):
    headers = await paid_user(client, ctx)
    doc_id = GQLResult(await upload(client, headers, "a.txt", TEXT.encode())).ok()[
        "uploadDocument"
    ]["id"]
    await process_queued(ctx)
    async with ctx.session_factory() as session:
        key = (await session.get(Document, uuid.UUID(doc_id))).storage_key
    assert await ctx.storage.stat(key) is not None
    (
        await gql(
            client,
            "mutation($id: UUID!) { deleteDocument(id: $id) { success } }",
            {"id": doc_id},
            headers,
        )
    ).ok()
    async with ctx.session_factory() as session:
        assert await session.get(Document, uuid.UUID(doc_id)) is None
        assert (
            await session.scalar(select(func.count()).select_from(DocumentChunk)) == 0
        )
    assert await ctx.storage.stat(key) is None
    assert (await gql(client, DOC, {"id": doc_id}, headers)).code == "NOT_FOUND"

    orphan = f"documents/{uuid.uuid4()}/{uuid.uuid4()}/x.txt"
    await ctx.storage.save(orphan, b"x", "text/plain")
    init = (
        await gql(
            client, INIT, {"i": {"fileName": "late.txt", "sizeBytes": 3}}, headers
        )
    ).ok()
    async with ctx.session_factory() as session:
        maintenance = services(session, ctx).document_maintenance
        assert await maintenance.remove_orphans(min_age=timedelta(0)) == 1
        stale = await session.get(
            Document, uuid.UUID(init["initializeDocumentUpload"]["documentId"])
        )
        stale.created_at = stale.created_at - timedelta(days=2)
        await session.commit()
        assert await maintenance.remove_abandoned_uploads() == 1
    assert await ctx.storage.stat(orphan) is None


async def test_storage_reconciliation(client, ctx):
    headers = await paid_user(client, ctx)
    doc_id = GQLResult(await upload(client, headers, "a.txt", b"hello world")).ok()[
        "uploadDocument"
    ]["id"]
    async with ctx.session_factory() as session:
        doc = await session.get(Document, uuid.UUID(doc_id))
        doc.size_bytes = 1
        await session.commit()
        counts = await services(session, ctx).document_maintenance.reconcile_storage()
    assert counts == {"checked": 1, "resized": 1, "missing": 0}


async def test_listing_search_and_csv_export(client, ctx):
    headers = await paid_user(client, ctx)
    for name in ("alpha report.txt", "beta.txt", "=HYPERLINK(evil).txt"):
        GQLResult(await upload(client, headers, name, name.encode() * 3)).ok()
    query = """query($s: String, $st: [DocumentStatus!], $o: Int, $l: Int) {
      documents(search: $s, status: $st, sortBy: FILE_NAME, descending: false, offset: $o, limit: $l) {
        total hasMore items { fileName } } }"""
    found = (await gql(client, query, {"s": "report"}, headers)).ok()["documents"]
    assert found["total"] == 1 and found["items"][0]["fileName"] == "alpha report.txt"
    paged = (await gql(client, query, {"o": 0, "l": 2}, headers)).ok()["documents"]
    assert paged["total"] == 3 and paged["hasMore"] is True
    assert (await gql(client, query, {"st": ["READY"]}, headers)).ok()["documents"][
        "total"
    ] == 0
    csv_text = (await gql(client, "{ documentsCsv }", headers=headers)).ok()[
        "documentsCsv"
    ]
    assert "'=HYPERLINK(evil).txt" in csv_text and "\n=HYPERLINK" not in csv_text


async def test_progress_subscription(client, ctx):
    headers = await paid_user(client, ctx)
    doc_id = GQLResult(await upload(client, headers, "a.txt", TEXT.encode())).ok()[
        "uploadDocument"
    ]["id"]
    subscription = """subscription($id: UUID!) { documentProgress(documentId: $id) {
      status stage progress } }"""

    async def watch():
        async with GraphQLWebSocket(ctx.app) as ws:
            await ws.init({"Authorization": headers["Authorization"]})
            return await ws.results(await ws.subscribe(subscription, {"id": doc_id}))

    watcher = asyncio.create_task(watch())
    await asyncio.sleep(0.3)
    await process_queued(ctx)
    data, errors = await asyncio.wait_for(watcher, 30)
    assert not errors
    states = [d["documentProgress"] for d in data]
    assert states[0]["status"] == "PENDING" and states[-1] == {
        "status": "READY",
        "stage": "DONE",
        "progress": 100,
    }

    other = await paid_user(client, ctx, "other@example.com")
    async with GraphQLWebSocket(ctx.app) as ws:
        await ws.init({"Authorization": other["Authorization"]})
        _, errors = await ws.results(await ws.subscribe(subscription, {"id": doc_id}))
    assert errors[0]["extensions"]["code"] == "NOT_FOUND"
