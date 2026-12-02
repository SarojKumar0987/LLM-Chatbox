"""Seeds reference data (insert-only). Usage:

    python -m app.seeders.run                          # permissions, roles, providers, plans
    python -m app.seeders.run --super-admin EMAIL      # also make a registered user Super Admin

--super-admin is how a new installation gets its first Super Admin (who can then manage
roles and other administrators through GraphQL). The change is audit-logged.
"""

import argparse
import asyncio

from sqlalchemy import func, select

from app.core.constants.roles import SUPER_ADMIN
from app.core.database import SessionLocal, engine
from app.models import AuditLog, Role, User
from app.seeders.permission_seeder import seed_permissions
from app.seeders.plan_seeder import seed_plans
from app.seeders.provider_seeder import seed_providers
from app.seeders.role_seeder import seed_roles

SEEDERS = [
    ("permissions", seed_permissions),
    ("roles", seed_roles),
    ("providers and models", seed_providers),
    ("plans", seed_plans),
]


async def promote_super_admin(session, email: str) -> None:
    user = (
        await session.execute(
            select(User).where(func.lower(User.email) == email.lower())
        )
    ).scalar_one_or_none()
    if user is None:
        raise SystemExit(f"No user with that email; register first ({email})")
    role = (
        await session.execute(select(Role).where(Role.name == SUPER_ADMIN))
    ).scalar_one()
    if user.role_id == role.id and user.is_active:
        print("Already an active Super Admin")
        return
    old = {
        "role_id": str(user.role_id) if user.role_id else None,
        "is_active": user.is_active,
    }
    user.role_id, user.is_active = role.id, True
    session.add(
        AuditLog(
            user_id=None,
            action="change_role",
            entity_type="user",
            entity_id=str(user.id),
            old_values=old,
            new_values={"role_id": str(role.id), "is_active": True, "via": "seeder"},
        )
    )
    print("Promoted to Super Admin")


async def main(super_admin: str | None = None) -> None:
    try:
        async with SessionLocal() as session, session.begin():
            for label, seeder in SEEDERS:
                await seeder(session)
                print(f"Seeded {label}")
            if super_admin:
                await promote_super_admin(session, super_admin)
        print("Done.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed reference data")
    parser.add_argument(
        "--super-admin", metavar="EMAIL", help="make this registered user Super Admin"
    )
    asyncio.run(main(parser.parse_args().super_admin))
