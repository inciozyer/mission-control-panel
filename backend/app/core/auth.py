"""FastAPI dependencies for authentication and role checks."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from starlette.requests import HTTPConnection

from app.core.security import InvalidTokenError, read_access_token
from app.schemas.auth import Principal, Role

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def principal_from_token(conn: HTTPConnection, token: str | None) -> Principal:
    if not token:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        principal = read_access_token(token, conn.app.state.settings.jwt_secret).principal
        if conn.app.state.session_guard.is_revoked(principal.session_id):
            raise InvalidTokenError("Session has ended")
        return principal
    except InvalidTokenError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, str(exc), headers={"WWW-Authenticate": "Bearer"}
        ) from exc


def get_principal(
    conn: HTTPConnection, token: Annotated[str | None, Depends(oauth2_scheme)]
) -> Principal:
    return principal_from_token(conn, token)


CurrentUser = Annotated[Principal, Depends(get_principal)]


def require_role(minimum: Role) -> Callable[[Principal], Principal]:
    def check(principal: CurrentUser) -> Principal:
        if not principal.role.at_least(minimum):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires {minimum} role or higher")
        return principal

    return check


Commander = Annotated[Principal, Depends(require_role(Role.COMMANDER))]
Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]
