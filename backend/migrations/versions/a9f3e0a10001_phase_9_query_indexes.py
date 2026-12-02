"""phase 9: indexes for measured query patterns

Found with scripts/benchmark.py (EXPLAIN ANALYZE on synthetic data):
- messages, token_usage, api_logs: created_at, for the admin dashboard's period
  aggregates (whole-table scans before), newest-first API log listing and log retention.
- users: trigram (pg_trgm) GIN indexes on email and full_name for the admin search
  (ILIKE '%text%' can't use a B-tree index).

Indexes are built CONCURRENTLY (outside a transaction), so writes aren't blocked on large
tables. No data changes.

Revision ID: a9f3e0a10001
Revises: a8e2d0f10001
Create Date: 2026-12-01 16:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a9f3e0a10001"
down_revision: str | Sequence[str] | None = "a8e2d0f10001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEXES = (
    ("ix_messages_created_at", "messages", "created_at", None),
    ("ix_token_usage_created_at", "token_usage", "created_at", None),
    ("ix_api_logs_created_at", "api_logs", "created_at", None),
    ("ix_users_email_trgm", "users", "email gin_trgm_ops", "gin"),
    ("ix_users_full_name_trgm", "users", "full_name gin_trgm_ops", "gin"),
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    with op.get_context().autocommit_block():
        for name, table, columns, method in INDEXES:
            using = f" USING {method}" if method else ""
            op.execute(
                f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {table}{using} ({columns})"
            )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for name, _, _, _ in reversed(INDEXES):
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")
