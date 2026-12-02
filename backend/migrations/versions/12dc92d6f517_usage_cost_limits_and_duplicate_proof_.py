"""usage cost limits and duplicate-proof token usage

- plans.monthly_cost_limit: optional LLM API cost cap per billing period.
- token_usage.subscription_id: the subscription the usage counted against (NULL for rows
  recorded before this migration).
- token_usage.usage_type ('reply' | 'title') with a unique index on (message_id, usage_type),
  so a reply can't be billed twice. Existing rows without a message are title generations.
  If a reply was ever recorded twice, the later rows are relabelled 'reply_duplicate'
  (kept, not deleted) so the index can be created.
- usage_reservations.cost: worst-case cost held by a reservation.

No existing data is deleted.

Revision ID: 12dc92d6f517
Revises: 47e60fb796e6
Create Date: 2026-12-01 07:14:06.476716

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "12dc92d6f517"
down_revision: str | Sequence[str] | None = "47e60fb796e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plans",
        sa.Column(
            "monthly_cost_limit", sa.Numeric(precision=12, scale=2), nullable=True
        ),
    )
    op.add_column("token_usage", sa.Column("subscription_id", sa.Uuid(), nullable=True))
    op.add_column(
        "token_usage",
        sa.Column(
            "usage_type", sa.String(length=20), server_default="reply", nullable=False
        ),
    )
    op.execute("UPDATE token_usage SET usage_type = 'title' WHERE message_id IS NULL")
    op.execute(
        """
        UPDATE token_usage SET usage_type = 'reply_duplicate'
        WHERE id IN (
            SELECT id FROM (
                SELECT id, row_number() OVER (
                    PARTITION BY message_id ORDER BY created_at, id
                ) AS n
                FROM token_usage
                WHERE message_id IS NOT NULL AND usage_type = 'reply'
            ) ranked
            WHERE ranked.n > 1
        )
        """
    )
    op.create_index(
        "ix_token_usage_subscription_id",
        "token_usage",
        ["subscription_id"],
        unique=False,
    )
    op.create_index(
        "uq_token_usage_message_id_usage_type",
        "token_usage",
        ["message_id", "usage_type"],
        unique=True,
        postgresql_where=sa.text("message_id IS NOT NULL"),
    )
    op.create_foreign_key(
        op.f("fk_token_usage_subscription_id_subscriptions"),
        "token_usage",
        "subscriptions",
        ["subscription_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "usage_reservations",
        sa.Column(
            "cost",
            sa.Numeric(precision=12, scale=6),
            server_default="0",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("usage_reservations", "cost")
    op.drop_constraint(
        op.f("fk_token_usage_subscription_id_subscriptions"),
        "token_usage",
        type_="foreignkey",
    )
    op.drop_index(
        "uq_token_usage_message_id_usage_type",
        table_name="token_usage",
        postgresql_where=sa.text("message_id IS NOT NULL"),
    )
    op.drop_index("ix_token_usage_subscription_id", table_name="token_usage")
    op.drop_column("token_usage", "usage_type")
    op.drop_column("token_usage", "subscription_id")
    op.drop_column("plans", "monthly_cost_limit")
