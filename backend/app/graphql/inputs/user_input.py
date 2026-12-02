"""Inputs for auth, users, roles and permissions. Each one converts to the existing Pydantic
schema (to_pydantic), which validates it; failures become VALIDATION_ERROR."""

from enum import Enum
from typing import TYPE_CHECKING

import strawberry
from strawberry.experimental import pydantic as sp

from app.graphql.types.common import SortDirection
from app.schemas.auth_schema import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.schemas.permission_schema import PermissionCreate, PermissionUpdate
from app.schemas.role_schema import RoleCreate, RoleUpdate
from app.schemas.user_schema import AdminUserCreate, AdminUserUpdate, UserUpdate


@sp.input(model=RegisterRequest, all_fields=True, name="RegisterInput")
class RegisterInput:
    pass


@sp.input(model=LoginRequest, all_fields=True, name="LoginInput")
class LoginInput:
    pass


@sp.input(model=RefreshRequest, all_fields=True, name="RefreshTokenInput")
class RefreshTokenInput:
    if TYPE_CHECKING:
        refresh_token: str


@sp.input(model=ForgotPasswordRequest, all_fields=True, name="ForgotPasswordInput")
class ForgotPasswordInput:
    pass


@sp.input(model=ResetPasswordRequest, all_fields=True, name="ResetPasswordInput")
class ResetPasswordInput:
    pass


@sp.input(model=ChangePasswordRequest, all_fields=True, name="ChangePasswordInput")
class ChangePasswordInput:
    pass


@sp.input(model=UserUpdate, all_fields=True, name="UpdateProfileInput")
class UpdateProfileInput:
    pass


@sp.input(model=AdminUserCreate, all_fields=True, name="CreateUserInput")
class CreateUserInput:
    pass


@sp.input(model=AdminUserUpdate, all_fields=True, name="UpdateUserInput")
class UpdateUserInput:
    pass


@strawberry.enum
class UserSortField(Enum):
    CREATED_AT = "created_at"
    EMAIL = "email"
    FULL_NAME = "full_name"
    LAST_LOGIN_AT = "last_login_at"


@strawberry.input
class UserFilter:
    search: str | None = strawberry.field(
        default=None, description="Matches email or name"
    )
    is_active: bool | None = None
    is_verified: bool | None = None
    role: str | None = None


@strawberry.input
class UserSort:
    field: UserSortField = UserSortField.CREATED_AT
    direction: SortDirection = SortDirection.DESC


@sp.input(model=RoleCreate, all_fields=True, name="CreateRoleInput")
class CreateRoleInput:
    pass


@sp.input(model=RoleUpdate, all_fields=True, name="UpdateRoleInput")
class UpdateRoleInput:
    pass


@sp.input(model=PermissionCreate, all_fields=True, name="CreatePermissionInput")
class CreatePermissionInput:
    pass


@sp.input(model=PermissionUpdate, all_fields=True, name="UpdatePermissionInput")
class UpdatePermissionInput:
    pass
