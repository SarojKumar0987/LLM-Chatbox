import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants.roles import ALL_PERMISSIONS, SUPER_ADMIN
from app.models import Role, User
from app.repositories.role_repository import RoleRepository
from app.repositories.token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.responses import messages as msg
from app.responses.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.schemas.user_schema import AdminUserUpdate, UserMe, UserOut, UserUpdate
from app.services.misc_service import AuditService
from app.services.permission_service import PermissionService


class UserService:
    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        roles: RoleRepository,
        permissions: PermissionService,
        audit: AuditService,
        tokens: RefreshTokenRepository | None = None,
    ):
        self.session = session
        self.users = users
        self.roles = roles
        self.permissions = permissions
        self.audit = audit
        self.tokens = tokens or RefreshTokenRepository(session)

    async def me(self, user: User) -> UserMe:
        with_role = await self.users.get_with_role(user.id) or user
        return UserMe(
            **UserOut.model_validate(with_role).model_dump(),
            role=with_role.role.name if with_role.role else None,
            permissions=sorted(await self.permissions.permissions_for(with_role)),
        )

    async def get_user(self, user_id: uuid.UUID) -> User:
        user = await self.users.get(user_id)
        if user is None:
            raise NotFoundException(msg.not_found("User"))
        return user

    async def search(
        self,
        *,
        query: str | None,
        is_active: bool | None,
        role_name: str | None,
        sort_by: str,
        descending: bool,
        offset: int,
        limit: int,
        is_verified: bool | None = None,
    ) -> tuple[list[User], int]:
        return await self.users.search(
            query=query,
            is_active=is_active,
            role_name=role_name,
            is_verified=is_verified,
            sort_by=sort_by,
            descending=descending,
            offset=offset,
            limit=limit,
        )

    async def update_me(self, user: User, data: UserUpdate) -> UserMe:
        await self.users.update(user, data.model_dump(exclude_unset=True))
        await self.session.commit()
        return await self.me(user)

    async def list_users(self, offset: int, limit: int) -> tuple[list[User], int]:
        items = await self.users.list(
            order_by=(User.created_at.desc(),), offset=offset, limit=limit
        )
        return items, await self.users.count()

    # Rules (service layer, whatever the caller):
    # - only a Super Admin may change a Super Admin, or give anyone the super_admin role;
    # - nobody grants a role carrying permissions they don't hold themselves;
    # - nobody changes their own role or deactivates themselves;
    # - the last active Super Admin can't be demoted or deactivated (checked under a lock,
    #   so two concurrent demotions can't both pass).
    async def check_role_grant(self, actor: User, role_name: str) -> Role:
        role = await self.roles.get_by_name(role_name)
        if role is None:
            raise BadRequestException(f"Unknown role '{role_name}'")
        granted = await self.permissions.permissions_for(actor)
        name, required = await self.permissions.role_permissions(role.id)
        if name == SUPER_ADMIN and ALL_PERMISSIONS not in granted:
            raise ForbiddenException(msg.SUPER_ADMIN_REQUIRED)
        if not PermissionService.covers(granted, required):
            raise ForbiddenException(
                msg.PRIVILEGE_ESCALATION,
                {"missing": sorted(required - granted)},
            )
        return role

    async def _is_super_admin(self, user: User) -> bool:
        return (
            user.role_id is not None
            and (await self.permissions.role_permissions(user.role_id))[0]
            == SUPER_ADMIN
        )

    async def _guard_target(self, actor: User, target: User) -> bool:
        target_is_super = await self._is_super_admin(target)
        if target_is_super and not await self.permissions.is_super_admin(actor):
            raise ForbiddenException(msg.SUPER_ADMIN_REQUIRED)
        return target_is_super

    async def _keep_a_super_admin(self, target: User) -> None:
        assert target.role_id is not None
        active = await self.users.lock_active_with_role(target.role_id)
        if not [i for i in active if i != target.id]:
            raise ConflictException(msg.LAST_SUPER_ADMIN)

    async def admin_update(
        self, actor: User, user_id: uuid.UUID, data: AdminUserUpdate
    ) -> User:
        user = await self.get_user(user_id)
        target_is_super = await self._guard_target(actor, user)
        old = self._snapshot(user)
        new_role: Role | None = None
        if data.role is not None:
            if user.id == actor.id:
                raise BadRequestException(msg.CANNOT_CHANGE_OWN_ROLE)
            new_role = await self.check_role_grant(actor, data.role)
        deactivating = data.is_active is False and user.is_active
        if deactivating and user.id == actor.id:
            raise BadRequestException(msg.CANNOT_DEACTIVATE_SELF)
        demoting = new_role is not None and new_role.id != user.role_id
        if target_is_super and (deactivating or demoting):
            await self._keep_a_super_admin(user)

        if data.full_name is not None:
            user.full_name = data.full_name
        if new_role is not None:
            user.role_id = new_role.id
        if data.is_active is not None:
            user.is_active = data.is_active
        if data.is_verified is not None:
            user.is_verified = data.is_verified
        new = self._snapshot(user)
        changed = {k for k in new if new[k] != old[k]}
        if changed:
            await self.audit.log(
                actor.id,
                self._action(changed, user),
                "user",
                str(user.id),
                {k: old[k] for k in sorted(changed)},
                {k: new[k] for k in sorted(changed)},
            )
        await self.session.commit()
        return user

    async def remove_role(self, actor: User, user_id: uuid.UUID) -> User:
        return await self.admin_update(
            actor, user_id, AdminUserUpdate(role=settings.DEFAULT_USER_ROLE)
        )

    async def revoke_sessions(self, actor: User, user_id: uuid.UUID) -> User:
        """Signs the user out everywhere (refresh tokens revoked; access tokens expire
        within JWT_ACCESS_TOKEN_EXPIRE_MINUTES, or at once if the account is deactivated)."""
        user = await self.get_user(user_id)
        await self._guard_target(actor, user)
        revoked = await self.tokens.revoke_all_for_user(user.id)
        await self.audit.log(
            actor.id,
            "revoke_sessions",
            "user",
            str(user.id),
            None,
            {"revoked": revoked},
        )
        await self.session.commit()
        return user

    @staticmethod
    def _snapshot(user: User) -> dict[str, object]:
        return {
            "role_id": str(user.role_id) if user.role_id else None,
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "full_name": user.full_name,
        }

    @staticmethod
    def _action(changed: set[str], user: User) -> str:
        if changed == {"is_active"}:
            return "activate" if user.is_active else "deactivate"
        if changed == {"is_verified"}:
            return "verify" if user.is_verified else "unverify"
        if changed == {"role_id"}:
            return "change_role"
        return "update"
