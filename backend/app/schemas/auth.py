from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Role(StrEnum):
    """Operational roles. Each role includes the permissions of the roles below it."""

    OPERATOR = "operator"
    COMMANDER = "commander"
    ADMIN = "admin"

    @property
    def rank(self) -> int:
        return list(Role).index(self)

    def at_least(self, other: "Role") -> bool:
        return self.rank >= other.rank


class Principal(BaseModel):
    """Who is making the request, as read from a verified access token."""

    user_id: str
    username: str
    display_name: str
    role: Role
    # The sign-in this token belongs to; empty only for work the system does itself.
    session_id: str = ""


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    role: Role
    is_active: bool
    created_at: datetime


Username = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9_.-]+$")


class UserCreate(BaseModel):
    username: str = Username
    display_name: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    role: Role = Role.OPERATOR


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    # Seconds. Clients should prefer this: their clock may differ from the server's.
    expires_in: int
    user: UserOut


class SessionsRevoked(BaseModel):
    """Bus message: every backend process drops these sessions at once."""

    session_ids: list[str]
