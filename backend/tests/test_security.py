from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from app.core.security import (
    InvalidTokenError,
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)
from app.schemas.auth import Principal, Role

SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"
USER = Principal(
    user_id="u1", username="ayse", display_name="Ayse", role=Role.COMMANDER, session_id="s1"
)


def test_passwords_are_hashed_and_verified() -> None:
    hashed = hash_password("correct horse")

    assert hashed != "correct horse"
    assert hashed.startswith("$argon2")
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong", hashed)


def test_token_round_trip() -> None:
    token, expires_at = create_access_token(USER, SECRET, timedelta(minutes=5))

    assert read_access_token(token, SECRET) == (USER, expires_at.replace(microsecond=0))
    assert expires_at > datetime.now(UTC)


@pytest.mark.parametrize(
    "token_factory",
    [
        lambda: create_access_token(
            USER, "another-secret-also-long-enough-0123456789", timedelta(1)
        )[0],
        lambda: create_access_token(
            USER, SECRET, timedelta(minutes=5), now=datetime.now(UTC) - timedelta(hours=1)
        )[0],
        lambda: "not.a.jwt",
    ],
    ids=["wrong-signature", "expired", "garbage"],
)
def test_invalid_tokens_are_rejected(token_factory: Callable[[], str]) -> None:
    with pytest.raises(InvalidTokenError):
        read_access_token(token_factory(), SECRET)


def test_roles_are_ordered() -> None:
    assert Role.ADMIN.at_least(Role.COMMANDER)
    assert Role.COMMANDER.at_least(Role.OPERATOR)
    assert not Role.OPERATOR.at_least(Role.COMMANDER)
