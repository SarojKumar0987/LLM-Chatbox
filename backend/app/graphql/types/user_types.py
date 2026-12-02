import uuid
from typing import TYPE_CHECKING

import strawberry
from strawberry.experimental import pydantic as sp

from app.graphql.context import GQLInfo
from app.schemas.auth_schema import TokenPair
from app.schemas.permission_schema import PermissionOut
from app.schemas.role_schema import RoleOut, RoleSummary
from app.schemas.user_schema import UserMe, UserOut
from app.services.role_service import BUILT_IN_PERMISSIONS


@sp.type(model=PermissionOut, all_fields=True, name="Permission")
class PermissionType:
    if TYPE_CHECKING:
        name: str

    @strawberry.field(
        description="Built-in permissions are checked by the code and can't be renamed or deleted"
    )
    def is_built_in(self) -> bool:
        return self.name in BUILT_IN_PERMISSIONS


@sp.type(model=RoleOut, all_fields=True, name="Role")
class RoleType:
    pass


@sp.type(model=RoleSummary, all_fields=True, name="RoleSummary")
class RoleSummaryType:
    pass


@sp.type(model=UserOut, all_fields=True, name="User")
class UserType:
    if TYPE_CHECKING:
        role_id: uuid.UUID | None

    @strawberry.field
    async def role(self, info: GQLInfo) -> RoleSummaryType | None:
        if self.role_id is None:
            return None
        role = await info.context.loaders.role.load(self.role_id)
        return (
            RoleSummaryType.from_pydantic(RoleSummary.model_validate(role))
            if role
            else None
        )


@sp.type(model=UserMe, all_fields=True, name="Me")
class MeType:
    pass


@sp.type(model=TokenPair, all_fields=True, name="TokenPair")
class TokenPairType:
    pass


@strawberry.type(
    name="GoogleAuthPayload",
    description="The app's own tokens (never Google's) plus the signed-in account",
)
class GoogleAuthPayloadType:
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int
    is_new_user: bool = strawberry.field(
        description="True when this sign-in created the account"
    )
    message: str
    user: UserType
