import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.auth_schema import Password
from app.schemas.response_schema import ORMModel


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    is_active: bool
    is_verified: bool
    role_id: uuid.UUID | None
    last_login_at: datetime | None
    created_at: datetime
    avatar_url: str | None = None


class UserMe(UserOut):
    role: str | None
    permissions: list[str]


class UserUpdate(BaseModel):
    full_name: str | None = Field(None, max_length=255)


class AdminUserCreate(BaseModel):
    email: EmailStr
    password: str = Password
    full_name: str | None = Field(None, max_length=255)
    role: str | None = Field(None, max_length=50)
    is_active: bool = True


class AdminUserUpdate(BaseModel):
    full_name: str | None = Field(None, max_length=255)
    role: str | None = Field(None, max_length=50)
    is_active: bool | None = None
    is_verified: bool | None = None
