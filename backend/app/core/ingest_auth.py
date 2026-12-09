"""API keys for machine clients (trackers). People use JWT; sensors use a static key."""

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, status
from starlette.requests import HTTPConnection


def key_is_valid(conn: HTTPConnection, key: str | None) -> bool:
    if not key:
        return False
    # compare_digest: constant-time, so the key cannot be guessed byte by byte from timing.
    return any(
        hmac.compare_digest(key.encode(), allowed.encode())
        for allowed in conn.app.state.settings.ingest_api_keys
    )


def require_ingest_key(
    conn: HTTPConnection,
    x_api_key: Annotated[str | None, Header()] = None,
    key: Annotated[str | None, Query(include_in_schema=False)] = None,
) -> None:
    if not key_is_valid(conn, x_api_key or key):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key")


IngestKey = Annotated[None, Depends(require_ingest_key)]
