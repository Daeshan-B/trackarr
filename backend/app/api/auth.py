"""Signing in and out, and changing your own account."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, session_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.user import Login, LoginChange, ProfileChange, UserOut
from app.services import users

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(
    payload: Login, request: Request, response: Response, db: Session = Depends(get_db)
) -> User:
    address = request.client.host if request.client else ""
    try:
        result = users.sign_in(db, payload.username, payload.password, address)
    except users.TooManyAttempts as exc:
        raise HTTPException(
            status_code=429, detail="Too many attempts. Try again in a few minutes."
        ) from exc
    if result is None:
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    user, token = result
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(users.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        users.sign_out(db, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(session_user)) -> User:
    return user


@router.put("/me", response_model=UserOut)
def change_login(
    payload: LoginChange,
    request: Request,
    user: User = Depends(session_user),
    db: Session = Depends(get_db),
) -> User:
    try:
        return users.change_login(
            db,
            user,
            payload.current_password,
            payload.username,
            payload.password,
            request.cookies.get(SESSION_COOKIE, ""),
            payload.display_name,
        )
    except users.UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/me/profile", response_model=UserOut)
def change_profile(
    payload: ProfileChange, user: User = Depends(session_user), db: Session = Depends(get_db)
) -> User:
    """Change the display name, which does not need the password."""
    try:
        return users.change_display_name(db, user, payload.display_name)
    except users.UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
