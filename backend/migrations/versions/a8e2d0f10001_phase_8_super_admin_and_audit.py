"""phase 8: super admin role, admin permissions, immutable audit trail

- roles: a super_admin role holding every permission. When no user has it yet, active
  users with the admin role are promoted so they keep full access (admins can no longer
  manage roles, LLM providers or other administrators).
- permissions: dashboard:read and notifications:send, granted to super_admin and admin.
- audit_logs: request_id, indexes on created_at and action, and a trigger that rejects
  DELETE and any UPDATE other than the user_id -> NULL done by ON DELETE SET NULL.

Revision ID: a8e2d0f10001
Revises: a7d1c0e10003
Create Date: 2026-12-01 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a8e2d0f10001"
down_revision: str | Sequence[str] | None = "a7d1c0e10003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_PERMISSIONS = {
    "dashboard:read": "View the admin dashboard and analytics",
    "notifications:send": "Send notifications to users",
}

IMMUTABLE_FUNCTION = """
CREATE OR REPLACE FUNCTION audit_logs_immutable() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND OLD.user_id IS NOT NULL AND NEW.user_id IS NULL
       AND (to_jsonb(NEW) - 'user_id') = (to_jsonb(OLD) - 'user_id') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'audit_logs rows are immutable' USING ERRCODE = 'P0001';
END
$$ LANGUAGE plpgsql
"""


def upgrade() -> None:
    conn = op.get_bind()
    for name, description in NEW_PERMISSIONS.items():
        conn.execute(
            sa.text(
                "INSERT INTO permissions (id, name, description) "
                "VALUES (gen_random_uuid(), CAST(:name AS varchar), :description) "
                "ON CONFLICT (name) DO NOTHING"
            ),
            {"name": name, "description": description},
        )
    op.execute(
        "INSERT INTO roles (id, name, description) VALUES (gen_random_uuid(), "
        "'super_admin', 'Everything, including roles, LLM providers and other admins') "
        "ON CONFLICT (name) DO NOTHING"
    )
    # super_admin: every permission; admin: the new ones (it already had the rest).
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE r.name = 'super_admin'
           OR (r.name = 'admin' AND p.name IN ('dashboard:read', 'notifications:send'))
        ON CONFLICT DO NOTHING
        """
    )
    op.execute(
        """
        UPDATE users SET role_id = (SELECT id FROM roles WHERE name = 'super_admin')
        WHERE is_active
          AND role_id = (SELECT id FROM roles WHERE name = 'admin')
          AND NOT EXISTS (
              SELECT 1 FROM users u JOIN roles r ON r.id = u.role_id
              WHERE r.name = 'super_admin'
          )
        """
    )

    op.add_column(
        "audit_logs", sa.Column("request_id", sa.String(length=64), nullable=True)
    )
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.execute(IMMUTABLE_FUNCTION)
    op.execute(
        "CREATE TRIGGER trg_audit_logs_immutable BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_immutable()")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_request_id", table_name="audit_logs")
    op.drop_column("audit_logs", "request_id")
    # Super Admins go back to admin; the role's permission links cascade. The two new
    # permissions are kept (custom roles may have been granted them).
    op.execute(
        """
        UPDATE users SET role_id = (SELECT id FROM roles WHERE name = 'admin')
        WHERE role_id = (SELECT id FROM roles WHERE name = 'super_admin')
        """
    )
    op.execute("DELETE FROM roles WHERE name = 'super_admin'")
