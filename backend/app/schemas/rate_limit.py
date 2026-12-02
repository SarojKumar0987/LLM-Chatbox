from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class KeyBy(StrEnum):
    IP = "ip"
    USER = "user"
    CLIENT = "client"
    ACCOUNT = "account"


class RateLimitRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    scope: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    limit: int = Field(ge=1)
    window_seconds: int = Field(ge=1, le=86_400)
    key_by: KeyBy = KeyBy.CLIENT


class RateLimitResult(BaseModel):
    allowed: bool
    limit: int
    remaining: int
    retry_after: int = 0
    degraded: bool = False
