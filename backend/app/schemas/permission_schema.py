import uuid

from pydantic import BaseModel, Field

from app.schemas.response_schema import ORMModel

PERMISSION_NAME_PATTERN = r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_]*$"


class PermissionOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None


class PermissionCreate(BaseModel):
    name: str = Field(min_length=3, max_length=100, pattern=PERMISSION_NAME_PATTERN)
    description: str | None = Field(None, max_length=1000)


class PermissionUpdate(BaseModel):
    name: str | None = Field(
        None, min_length=3, max_length=100, pattern=PERMISSION_NAME_PATTERN
    )
    description: str | None = Field(None, max_length=1000)
