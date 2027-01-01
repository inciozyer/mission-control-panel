from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.auth import Admin
from app.core.deps import get_sessionmaker
from app.schemas.auth import UserCreate, UserOut, UserUpdate
from app.services import users
from app.services.demo import forbid_in_demo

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
async def create_user(_: Admin, db: Db, data: UserCreate) -> UserOut:
    try:
        return await users.create_user(db, data)
    except users.UserExistsError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken") from exc


@router.patch("/{user_id}", response_model=UserOut, dependencies=[Depends(forbid_in_demo)])
async def update_user(admin: Admin, db: Db, user_id: str, data: UserUpdate) -> UserOut:
    if user_id == admin.user_id and (data.role is not None or data.is_active is False):
        # Prevents an admin from locking everyone (including themselves) out by accident.
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role or access")
    user = await users.update_user(db, user_id, data)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user
