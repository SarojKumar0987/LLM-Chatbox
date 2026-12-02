import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.permission_schema import PermissionOut
from app.schemas.response_schema import ORMModel

ROLE_NAME_PATTERN = r"^[a-z0-9_-]+$"


class RoleOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    permissions: list[PermissionOut]


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=50, pattern=ROLE_NAME_PATTERN)
    description: str | None = Field(None, max_length=1000)
    permissions: list[str] = Field(default_factory=list, description="Permission names")


class RoleUpdate(BaseModel):
    name: str | None = Field(
        None, min_length=2, max_length=50, pattern=ROLE_NAME_PATTERN
    )
    description: str | None = Field(None, max_length=1000)


class RolePermissionsUpdate(BaseModel):
    permissions: list[str] = Field(description="Permission names")


class RoleSummary(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
