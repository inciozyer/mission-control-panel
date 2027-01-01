"""Password hashing (Argon2) and signed tokens (JWT): short access tokens and refresh tokens."""

from datetime import UTC, datetime, timedelta
from typing import NamedTuple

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
        "sid": principal.session_id,
        "typ": "access",
        "iat": issued,
        "exp": expires_at,
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM), expires_at


def _decode(token: str, secret: str, kind: str) -> dict:
    claims = jwt.decode(
        token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "sid", "typ"]}
    )
    if claims["typ"] != kind or not claims["sid"]:
        raise ValueError("Wrong kind of token")
    return claims


class AccessToken(NamedTuple):
    principal: Principal
    expires_at: datetime


def read_access_token(token: str, secret: str) -> AccessToken:
    """Verify signature and expiry. No database lookup, so it also works for WebSockets."""
    try:
        claims = _decode(token, secret, "access")
        principal = Principal(
            user_id=claims["sub"],
            username=claims["username"],
            display_name=claims["name"],
            role=Role(claims["role"]),
            session_id=claims["sid"],
        )
        return AccessToken(principal, datetime.fromtimestamp(claims["exp"], UTC))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidTokenError("Invalid or expired token") from exc


class RefreshToken(NamedTuple):
    session_id: str
    generation: int


def create_refresh_token(refresh: RefreshToken, secret: str, expires_at: datetime) -> str:
    claims = {
        "sid": refresh.session_id,
        "gen": refresh.generation,
        "typ": "refresh",
        "exp": expires_at,
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def read_refresh_token(token: str, secret: str) -> RefreshToken:
    try:
        claims = _decode(token, secret, "refresh")
        return RefreshToken(claims["sid"], int(claims["gen"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidTokenError("Invalid or expired session") from exc
