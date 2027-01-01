from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.auth import CurrentUser
from app.core.deps import get_session_guard, get_sessionmaker
from app.core.rate_limit import limit_login
from app.core.security import InvalidTokenError, RefreshToken, read_refresh_token
from app.schemas.auth import TokenResponse, UserOut
from app.services import sessions, users
from app.services.audit import record_failed_login, request_actor
from app.services.session_guard import SessionGuard

router = APIRouter(prefix="/auth", tags=["auth"])

Db = Annotated[async_sessionmaker, Depends(get_sessionmaker)]
Guard = Annotated[SessionGuard, Depends(get_session_guard)]

REFRESH_COOKIE = "mcp_refresh"
# The browser sends the cookie only to these routes, never with other API calls.
COOKIE_PATH = "/api/v1/auth"


def _cookie_options(request: Request) -> dict:
    return {
        "path": COOKIE_PATH,
        "httponly": True,  # scripts on the page cannot read it
        "samesite": "strict",  # other sites cannot make the browser send it
        "secure": request.url.scheme == "https",
    }


def _answer(request: Request, response: Response, issued: sessions.IssuedTokens) -> TokenResponse:
    response.set_cookie(
        REFRESH_COOKIE,
        issued.refresh_token,
        expires=issued.refresh_expires_at,
        **_cookie_options(request),
    )
    response.headers["Cache-Control"] = "no-store"
    return issued.response


def _read_cookie(request: Request) -> RefreshToken | None:
    try:
        return read_refresh_token(
            request.cookies.get(REFRESH_COOKIE, ""), request.app.state.settings.jwt_secret
        )
    except InvalidTokenError:
        return None


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(limit_login)])
async def login(
    request: Request,
    response: Response,
    db: Db,
    guard: Guard,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> TokenResponse:
    """Exchange username and password for a short-lived bearer token (also used by Swagger's
    Authorize). A cookie that only ``/auth`` routes receive keeps the session."""
    result = await users.authenticate(db, form.username, form.password)
    issued = None
    if result.user is not None:
        actor = request_actor(request, result.user.username)
        issued = await sessions.start(db, result.user.id, request.app.state.settings, actor)
    if issued is None:
        await record_failed_login(db, request_actor(request, None), result.account)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # One session per browser: the new cookie replaces the old one, so end what it stood for.
    if old := _read_cookie(request):
        actor = request_actor(request, None)
        detail = "replaced by a new sign-in"
        await guard.revoke(await sessions.end(db, old.session_id, actor, detail))
    return _answer(request, response, issued)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request, response: Response, db: Db, guard: Guard
) -> TokenResponse | JSONResponse:
    """Renew the access token with the session cookie. The cookie is replaced every time."""
    token = _read_cookie(request)
    try:
        if token is None:
            raise sessions.SessionEndedError
        issued = await sessions.renew(
            db, token, request.app.state.settings, request_actor(request, None)
        )
    except sessions.SessionEndedError as exc:
        if exc.revoked:
            await guard.revoke([exc.revoked])
        # Not an HTTPException: those drop the headers that delete the cookie.
        ended = JSONResponse({"detail": str(exc)}, status.HTTP_401_UNAUTHORIZED)
        ended.delete_cookie(REFRESH_COOKIE, **_cookie_options(request))
        return ended
    return _answer(request, response, issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, db: Db, guard: Guard) -> None:
    """End this browser's session: its access tokens and live connections stop at once."""
    if token := _read_cookie(request):
        ended = await sessions.end(db, token.session_id, request_actor(request, None))
        await guard.revoke(ended)
    response.delete_cookie(REFRESH_COOKIE, **_cookie_options(request))


@router.get("/me", response_model=UserOut)
async def me(principal: CurrentUser, db: Db) -> UserOut:
    user = await users.get_user(db, principal.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer active")
    return user
