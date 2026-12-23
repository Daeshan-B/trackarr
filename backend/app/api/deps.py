"""Who is signed in, and what they may do."""

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_db
from app.services import users

SESSION_COOKIE = "trackarr_session"


def session_user(request: Request, db: Session = Depends(get_db)) -> User:
    """The signed-in user, even if they still have to choose their own login."""
    token = request.cookies.get(SESSION_COOKIE)
    user = users.user_for_token(db, token) if token else None
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return user


def current_user(user: User = Depends(session_user)) -> User:
    if user.must_change:
        raise HTTPException(status_code=403, detail="Choose your own username and password first.")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Only admins can do this.")
    return user


def require(permission: str) -> Callable[..., User]:
    def check(user: User = Depends(current_user)) -> User:
        if not user.is_admin and permission not in user.permissions:
            raise HTTPException(status_code=403, detail="Your account is not allowed to do this.")
        return user

    return check


can_request = Depends(require("request"))
can_delete = Depends(require("delete"))
can_change_settings = Depends(require("settings"))
admin_only = Depends(require_admin)
