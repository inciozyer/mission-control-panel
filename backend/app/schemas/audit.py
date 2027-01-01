from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class AuditType(StrEnum):
    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    SESSION_REUSE = "session_reuse"
    USER_CREATED = "user_created"
    USER_RENAMED = "user_renamed"
    USER_ACTIVATED = "user_activated"
    USER_DEACTIVATED = "user_deactivated"
    ROLE_CHANGED = "role_changed"
    PASSWORD_CHANGED = "password_changed"


class AuditEntry(BaseModel):
    id: int
    ts: datetime
    type: AuditType
    actor: str | None
    target: str | None
    address: str | None
    detail: str | None
