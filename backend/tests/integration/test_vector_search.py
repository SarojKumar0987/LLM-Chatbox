"""pgvector search against PostgreSQL: cosine ranking, tenant isolation, filters
(documents, pages, types, metadata), thresholds, hybrid keyword search, model
compatibility, indexes and plan access."""

import uuid

import pytest
from sqlalchemy import select, text, update

from app.core.config import settings
from app.models import DocumentChunk, TokenUsage
from app.models.token_usage import USAGE_QUERY_EMBEDDING
from app.repositories.document_chunk_repository import SearchFilters
from tests.integration.conftest import GQLResult, gql, register_and_login
from tests.integration.helpers import process_queued, services, subscribe, user_by_email
from tests.integration.test_graphql_documents import upload
from tests.unit.test_document_service import make_pdf

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"
SEARCH = """query($i: DocumentSearchInput!) { searchDocuments(input: $i) {
  documentId fileName content score pageStart pageEnd heading } }"""
REFUNDS = "Refunds are processed within five business days after approval."
SHIPPING = "Shipping is free for orders above nine hundred rupees across India."
RECIPES = "Masala chai needs tea leaves, milk, ginger, cardamom and sugar."


async def setup_documents(
    client, ctx, email: str = EMAIL
) -> tuple[dict, dict[str, str]]:
    headers = await register_and_login(client, email)
    await subscribe(ctx, email, "monthly")
    ids = {}
    for name, body in (
        ("policy.md", f"# Refunds\n\n{REFUNDS}\n\n# Shipping\n\n{SHIPPING}"),
        ("recipes.txt", RECIPES),
    ):
        doc = GQLResult(await upload(client, headers, name, body.encode())).ok()
        ids[name] = doc["uploadDocument"]["id"]
    pdf = GQLResult(
        await upload(
            client,
            headers,
            "manual.pdf",
            make_pdf(
                ["Warranty covers two years.", "Returns need the original receipt."]
            ),
            "application/pdf",
        )
    ).ok()
    ids["manual.pdf"] = pdf["uploadDocument"]["id"]
    await process_queued(ctx)
    return headers, ids


async def search(client, headers, query: str, **options) -> list[dict]:
    return (
        await gql(client, SEARCH, {"i": {"query": query, **options}}, headers)
    ).ok()["searchDocuments"]


async def test_cosine_ranking_with_scores_and_pages(client, ctx):
    headers, _ids = await setup_documents(client, ctx)
    hits = await search(
        client,
        headers,
        "how many days until refunds are processed",
        hybrid=False,
        minScore=0.1,
    )
    assert hits[0]["fileName"] == "policy.md" and "Refunds" in hits[0]["content"]
    assert hits[0]["heading"] == "Refunds"
    assert all(hits[i]["score"] >= hits[i + 1]["score"] for i in range(len(hits) - 1))
    pdf_hits = await search(
        client, headers, "warranty two years", hybrid=False, minScore=0.1
    )
    assert pdf_hits[0]["fileName"] == "manual.pdf" and pdf_hits[0]["pageStart"] == 1


async def test_tenant_isolation(client, ctx):
    _owner, owner_ids = await setup_documents(client, ctx)
    other, _ = await setup_documents(client, ctx, "other@example.com")
    async with ctx.session_factory() as session:
        other_user = await user_by_email(session, "other@example.com")
        retrieval = services(session, ctx).retrieval()
        result = await retrieval.retrieve(
            other_user.id, REFUNDS, SearchFilters(), min_score=0
        )
    listed = (await gql(client, "{ documents { items { id } } }", headers=other)).ok()
    owned = {item["id"] for item in listed["documents"]["items"]}
    assert result.matches and {str(m.document_id) for m in result.matches} <= owned
    stolen = await gql(
        client,
        SEARCH,
        {"i": {"query": "refunds", "documentIds": [owner_ids["policy.md"]]}},
        other,
    )
    assert stolen.code == "NOT_FOUND"


async def test_filters_threshold_and_hybrid(client, ctx):
    headers, ids = await setup_documents(client, ctx)
    only = await search(
        client,
        headers,
        "refunds shipping chai",
        minScore=0,
        documentIds=[ids["recipes.txt"]],
    )
    assert {h["fileName"] for h in only} == {"recipes.txt"}
    pages = await search(
        client,
        headers,
        "receipt returns warranty",
        minScore=0,
        pageFrom=2,
        pageTo=2,
        contentTypes=["application/pdf"],
    )
    assert pages and all(h["pageStart"] <= 2 <= h["pageEnd"] for h in pages)
    assert await search(client, headers, "refunds", minScore=0.999, hybrid=False) == []
    hybrid = await search(client, headers, "cardamom", minScore=0.95, hybrid=True)
    assert [h["fileName"] for h in hybrid] == ["recipes.txt"]
    assert await search(client, headers, "cardamom", minScore=0.95, hybrid=False) == []


async def test_metadata_filter_and_model_compatibility(client, ctx):
    headers, _ids = await setup_documents(client, ctx)
    async with ctx.session_factory() as session:
        user = await user_by_email(session, EMAIL)
        retrieval = services(session, ctx).retrieval()
        shipping = await retrieval.retrieve(
            user.id,
            "free shipping",
            SearchFilters(metadata={"heading": "Shipping"}),
            min_score=0,
        )
        assert shipping.matches and all(
            m.metadata["heading"] == "Shipping" for m in shipping.matches
        )
        await session.execute(
            update(DocumentChunk).values(embedding_model="openai:other:1536")
        )
        await session.commit()
    assert await search(client, headers, "refunds", minScore=0) == []


async def test_indexes_plan_access_and_query_usage(client, ctx):
    async with ctx.session_factory() as session:
        indexes = dict(
            (
                await session.execute(
                    text(
                        "SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'document_chunks'"
                    )
                )
            ).all()
        )
    if settings.PGVECTOR_ENABLED:
        assert (
            "USING hnsw (embedding vector_cosine_ops)"
            in indexes["ix_document_chunks_embedding_hnsw"]
        )
    else:
        assert "ix_document_chunks_embedding_hnsw" not in indexes
    assert "USING gin (search_vector)" in indexes["ix_document_chunks_search_vector"]

    free = await register_and_login(client, "free@example.com")
    refused = await gql(client, SEARCH, {"i": {"query": "refunds"}}, free)
    assert refused.code == "FORBIDDEN"

    headers, _ = await setup_documents(client, ctx)
    await search(client, headers, "refunds")
    async with ctx.session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(TokenUsage).where(
                        TokenUsage.usage_type == USAGE_QUERY_EMBEDDING
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(rows) == 1 and rows[0].input_tokens > 0 and rows[0].cost >= 0
    assert (
        await gql(client, SEARCH, {"i": {"query": ""}}, headers)
    ).code == "VALIDATION_ERROR"
    assert uuid.UUID(str(rows[0].user_id))
