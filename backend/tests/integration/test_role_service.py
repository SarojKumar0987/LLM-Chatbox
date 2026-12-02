"""RoleService rules called directly: protected/locked roles, privilege escalation,
conflicts, unknown permissions and custom permission management."""

import uuid

import pytest
from sqlalchemy import select

from app.models import Role
from app.responses.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.schemas.role_schema import RoleCreate, RoleUpdate
from tests.integration.helpers import (
    make_admin,
    make_super_admin,
    services,
    user_by_email,
)

pytestmark = pytest.mark.integration


async def _role(session, name: str) -> Role:
    return (await session.execute(select(Role).where(Role.name == name))).scalar_one()


@pytest.fixture
async def root(client, ctx):
    await make_super_admin(client, ctx)
    return "root@example.com"


async def test_role_lookup_and_creation_rules(client, ctx, root):
    await make_admin(client, ctx, "support@example.com", role="support")
    async with ctx.session_factory() as session:
        roles = services(session, ctx).roles
        actor = await user_by_email(session, root)
        support = await user_by_email(session, "support@example.com")

        with pytest.raises(NotFoundException):
            await roles.get_role(uuid.uuid4())
        with pytest.raises(ConflictException):
            await roles.create_role(actor, RoleCreate(name="support"))
        with pytest.raises(BadRequestException) as unknown:
            await roles.create_role(
                actor, RoleCreate(name="auditor", permissions=["logs:read", "nope:x"])
            )
        assert unknown.value.details == {"unknown": ["nope:x"]}

        with pytest.raises(ForbiddenException) as escalation:
            await roles.create_role(
                support,
                RoleCreate(name="sneaky", permissions=["users:read", "logs:read"]),
            )
        assert escalation.value.details == {"missing": ["logs:read"]}

        created = await roles.create_role(
            actor,
            RoleCreate(
                name="auditor",
                description="Reads logs",
                permissions=["logs:read", "logs:read"],
            ),
        )
        assert created.name == "auditor"
        assert [p.name for p in created.permissions] == ["logs:read"]
        assert "auditor" in {r.name for r in await roles.list_roles()}


async def test_update_role_rules(client, ctx, root):
    async with ctx.session_factory() as session:
        roles = services(session, ctx).roles
        actor = await user_by_email(session, root)
        support = await _role(session, "support")
        with pytest.raises(BadRequestException):
            await roles.update_role(actor, support.id, RoleUpdate(name="helpdesk"))

        custom = await roles.create_role(actor, RoleCreate(name="auditor"))
        other = await roles.create_role(actor, RoleCreate(name="reviewer"))
        with pytest.raises(ConflictException):
            await roles.update_role(actor, custom.id, RoleUpdate(name="reviewer"))

        renamed = await roles.update_role(
            actor, custom.id, RoleUpdate(name="log_auditor", description="Logs")
        )
        assert (renamed.name, renamed.description) == ("log_auditor", "Logs")
        same = await roles.update_role(
            actor, other.id, RoleUpdate(name=None, description="Reviews")
        )
        assert (same.name, same.description) == ("reviewer", "Reviews")
        kept = await roles.update_role(actor, support.id, RoleUpdate(name="support"))
        assert kept.name == "support"


async def test_permissions_of_locked_roles_cannot_change(client, ctx, root):
    async with ctx.session_factory() as session:
        roles = services(session, ctx).roles
        actor = await user_by_email(session, root)
        for name in ("super_admin", "admin"):
            role = await _role(session, name)
            with pytest.raises(BadRequestException):
                await roles.set_permissions(actor, role.id, ["logs:read"])


async def test_grant_and_revoke_permissions(client, ctx, root):
    async with ctx.session_factory() as session:
        roles = services(session, ctx).roles
        actor = await user_by_email(session, root)
        role = await roles.create_role(
            actor, RoleCreate(name="auditor", permissions=["logs:read"])
        )
        granted = await roles.grant_permissions(
            actor, role.id, ["usage:read", "logs:read"]
        )
        assert sorted(p.name for p in granted.permissions) == [
            "logs:read",
            "usage:read",
        ]
        revoked = await roles.revoke_permissions(actor, role.id, ["logs:read"])
        assert [p.name for p in revoked.permissions] == ["usage:read"]


async def test_delete_role_rules(client, ctx, root):
    await make_admin(client, ctx, "aud@example.com", role="support")
    async with ctx.session_factory() as session:
        roles = services(session, ctx).roles
        actor = await user_by_email(session, root)
        for name in ("super_admin", "admin", "support", "user"):
            with pytest.raises(BadRequestException):
                await roles.delete_role(actor, (await _role(session, name)).id)

        in_use = await roles.create_role(actor, RoleCreate(name="auditor"))
        member = await user_by_email(session, "aud@example.com")
        member.role_id = in_use.id
        await session.commit()
        with pytest.raises(ConflictException) as conflict:
            await roles.delete_role(actor, in_use.id)
        assert conflict.value.details == {"users": 1}

        unused = await roles.create_role(actor, RoleCreate(name="reviewer"))
        await roles.delete_role(actor, unused.id)
        with pytest.raises(NotFoundException):
            await roles.get_role(unused.id)


async def test_custom_permission_lifecycle(client, ctx, root):
    async with ctx.session_factory() as session:
        roles = services(session, ctx).roles
        actor = await user_by_email(session, root)
        with pytest.raises(NotFoundException):
            await roles.get_permission(uuid.uuid4())
        with pytest.raises(ConflictException):
            await roles.create_permission(actor, "logs:read", None)

        permission = await roles.create_permission(actor, "reports:read", "Reports")
        await roles.create_permission(actor, "reports:write", None)
        with pytest.raises(ConflictException):
            await roles.update_permission(actor, permission.id, "reports:write", None)

        role = await roles.create_role(
            actor, RoleCreate(name="analyst", permissions=["reports:read"])
        )
        updated = await roles.update_permission(
            actor, permission.id, "reports:view", "View reports"
        )
        assert (updated.name, updated.description) == ("reports:view", "View reports")
        unchanged = await roles.update_permission(actor, permission.id, None, None)
        assert unchanged.name == "reports:view"
        assert [p.name for p in (await roles.get_role(role.id)).permissions] == [
            "reports:view"
        ]

        await roles.delete_permission(actor, permission.id)
        with pytest.raises(NotFoundException):
            await roles.get_permission(permission.id)
        assert (await roles.get_role(role.id)).permissions == []


async def test_built_in_permissions_cannot_be_renamed_or_deleted(client, ctx, root):
    async with ctx.session_factory() as session:
        roles = services(session, ctx).roles
        actor = await user_by_email(session, root)
        builtin = next(
            p
            for p in await roles.permission_service.list_permissions()
            if p.name == "logs:read"
        )
        with pytest.raises(BadRequestException):
            await roles.update_permission(actor, builtin.id, "logs:view", None)
        with pytest.raises(BadRequestException):
            await roles.delete_permission(actor, builtin.id)
        described = await roles.update_permission(
            actor, builtin.id, "logs:read", "Read logs"
        )
        assert described.description == "Read logs"
