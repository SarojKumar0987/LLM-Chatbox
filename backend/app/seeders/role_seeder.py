from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Permission, Role, RolePermission
from app.seeders import upsert

ROLES: list[tuple[str, str]] = [
    ("super_admin", "Everything, including roles, LLM providers and other admins"),
    ("admin", "Full access to the admin panel"),
    ("support", "Read-only access to help users"),
    ("user", "Regular chatbot user"),
]

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "super_admin": ["*"],
    "admin": ["*"],
    "support": [
        "users:read",
        "subscriptions:read",
        "payments:read",
        "usage:read",
        "feedback:read",
    ],
    "user": [],
}


async def seed_roles(session: AsyncSession) -> None:
    await upsert(
        session,
        Role,
        [{"name": name, "description": description} for name, description in ROLES],
        conflict_columns=["name"],
    )

    role_ids = dict((await session.execute(select(Role.name, Role.id))).all())
    permission_ids = dict(
        (await session.execute(select(Permission.name, Permission.id))).all()
    )

    links = []
    for role_name, names in ROLE_PERMISSIONS.items():
        wanted = permission_ids.keys() if names == ["*"] else names
        for permission_name in wanted:
            if permission_name not in permission_ids:
                raise ValueError(
                    f"Unknown permission '{permission_name}' for role '{role_name}'"
                )
            links.append(
                {
                    "role_id": role_ids[role_name],
                    "permission_id": permission_ids[permission_name],
                }
            )

    if links:
        await session.execute(
            insert(RolePermission).values(links).on_conflict_do_nothing()
        )
