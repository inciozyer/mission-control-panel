"""Password hashing (Argon2) and stateless JWT access tokens."""

from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.schemas.auth import Principal, Role

ALGORITHM = "HS256"
DEV_JWT_SECRET = "dev-only-secret-change-me-in-production-0123456789"
DEV_INGEST_KEY = "dev-ingest-key"

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)


class InvalidTokenError(Exception):
    pass


def create_access_token(
    principal: Principal, secret: str, expires_in: timedelta, now: datetime | None = None
) -> tuple[str, datetime]:
    issued = now or datetime.now(UTC)
    expires_at = issued + expires_in
    claims = {
        "sub": principal.user_id,
        "username": principal.username,
        "name": principal.display_name,
        "role": principal.role.value,
        "iat": issued,
        "exp": expires_at,
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM), expires_at


def decode_access_token(token: str, secret: str) -> Principal:
    """Verify signature and expiry. No database lookup, so it also works for WebSockets."""
    try:
        claims = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
        )
        return Principal(
            user_id=claims["sub"],
            username=claims["username"],
            display_name=claims["name"],
            role=Role(claims["role"]),
        )
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidTokenError("Invalid or expired token") from exc
