from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Permission
from app.seeders import upsert

PERMISSIONS: list[tuple[str, str]] = [
    ("users:read", "View all users"),
    ("users:write", "Create, edit, deactivate users"),
    ("roles:manage", "Manage roles and their permissions"),
    ("llm:manage", "Manage LLM providers and models"),
    ("plans:manage", "Create and edit plans, features and allowed models"),
    ("subscriptions:read", "View all subscriptions"),
    ("subscriptions:write", "Change or cancel any subscription"),
    ("payments:read", "View payments and invoices"),
    ("payments:refund", "Refund payments"),
    ("usage:read", "View usage of all users"),
    ("feedback:read", "View message feedback"),
    ("logs:read", "View API and audit logs"),
    ("cache:manage", "View cache statistics and clear cached data"),
    ("dashboard:read", "View the admin dashboard and analytics"),
    ("notifications:send", "Send notifications to users"),
]


async def seed_permissions(session: AsyncSession) -> None:
    await upsert(
        session,
        Permission,
        [
            {"name": name, "description": description}
            for name, description in PERMISSIONS
        ],
        conflict_columns=["name"],
    )
