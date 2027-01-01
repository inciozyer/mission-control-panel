from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.auth import CurrentUser
from app.core.deps import get_sessionmaker
from app.core.rate_limit import limit_login
from app.core.security import create_access_token
from app.schemas.auth import TokenResponse, UserOut
from app.services import users

router = APIRouter(prefix="/auth", tags=["auth"])

Db = Annotated[async_sessionmaker, Depends(get_sessionmaker)]


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(limit_login)])
async def login(
    request: Request, db: Db, form: Annotated[OAuth2PasswordRequestForm, Depends()]
) -> TokenResponse:
    """Exchange username and password for a bearer token (also used by Swagger's Authorize)."""
    user = await users.authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    settings = request.app.state.settings
    token, expires_at = create_access_token(
        users.to_principal(user),
        settings.jwt_secret,
        timedelta(minutes=settings.jwt_expire_minutes),
    )
    return TokenResponse(access_token=token, expires_at=expires_at, user=user)


@router.get("/me", response_model=UserOut)
async def me(principal: CurrentUser, db: Db) -> UserOut:
    user = await users.get_user(db, principal.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer active")
    return user
