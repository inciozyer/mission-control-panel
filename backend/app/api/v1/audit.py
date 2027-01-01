from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.auth import Admin
from app.core.deps import get_sessionmaker
from app.schemas.audit import AuditEntry, AuditType
from app.services.audit import list_entries

router = APIRouter(prefix="/audit", tags=["security audit (admin)"])


@router.get("", response_model=list[AuditEntry])
async def list_audit_entries(
    _: Admin,
    db: Annotated[async_sessionmaker, Depends(get_sessionmaker)],
    type: Annotated[list[AuditType], Query()] = [],  # noqa: B006 - FastAPI copies defaults
    before: Annotated[int | None, Query(description="Only entries older than this id")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditEntry]:
    """Sign-ins, failed attempts and account changes, newest first."""
    return await list_entries(db, type, before, limit)
