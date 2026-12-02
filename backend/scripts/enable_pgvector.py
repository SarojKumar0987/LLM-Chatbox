"""Switch a database created with PGVECTOR_ENABLED=false over to pgvector.

Install the pgvector extension in PostgreSQL first, then run:

    python scripts/enable_pgvector.py

and set PGVECTOR_ENABLED=true in backend/.env. Existing embeddings are kept.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.core.database import engine
from app.models.document_chunk import EMBEDDING_DIMENSIONS

STEPS = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    "ALTER TABLE document_chunks ALTER COLUMN embedding "
    f"TYPE vector({EMBEDDING_DIMENSIONS}) USING embedding::vector({EMBEDDING_DIMENSIONS})",
    "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw ON document_chunks "
    "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)",
    "DROP FUNCTION IF EXISTS array_cosine_distance(double precision[], double precision[])",
]


async def main() -> None:
    async with engine.begin() as conn:
        column_type = await conn.scalar(
            text(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = to_regclass('document_chunks') AND attname = 'embedding'"
            )
        )
        if column_type is None:
            sys.exit("document_chunks.embedding not found: run the migrations first.")
        if column_type.startswith("vector"):
            print("The embedding column already uses pgvector; nothing to do.")
            return
        for step in STEPS:
            await conn.execute(text(step))
    await engine.dispose()
    print(
        "Done. Now set PGVECTOR_ENABLED=true in backend/.env and restart the backend."
    )


asyncio.run(main())
