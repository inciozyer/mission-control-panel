from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.auth import Admin
from app.core.deps import get_session_guard, get_sessionmaker
from app.schemas.auth import UserCreate, UserOut, UserUpdate
from app.services import users
from app.services.audit import request_actor
from app.services.demo import forbid_in_demo
from app.services.session_guard import SessionGuard

router = APIRouter(prefix="/users", tags=["users (admin)"])

Db = Annotated[async_sessionmaker, Depends(get_sessionmaker)]


@router.get("", response_model=list[UserOut])
async def list_users(_: Admin, db: Db) -> list[UserOut]:
    return await users.list_users(db)


@router.post(
    "",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(forbid_in_demo)],
)
async def create_user(request: Request, admin: Admin, db: Db, data: UserCreate) -> UserOut:
    try:
        return await users.create_user(db, data, request_actor(request, admin.username))
    except users.UserExistsError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken") from exc


@router.patch("/{user_id}", response_model=UserOut, dependencies=[Depends(forbid_in_demo)])
async def update_user(
    request: Request,
    admin: Admin,
    db: Db,
    guard: Annotated[SessionGuard, Depends(get_session_guard)],
    user_id: str,
    data: UserUpdate,
) -> UserOut:
    """Changing the role, access or password signs the user out everywhere, at once."""
    if user_id == admin.user_id and (data.role is not None or data.is_active is False):
        # Prevents an admin from locking everyone (including themselves) out by accident.
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role or access")
    actor = request_actor(request, admin.username)
    result = await users.update_user(db, user_id, data, actor)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    await guard.revoke(result.revoked_sessions)
    return result.user
