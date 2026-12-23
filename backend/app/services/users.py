"""User accounts, passwords and signed-in sessions."""

import hashlib
import hmac
import logging
import secrets
import threading
import time
from datetime import timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import User, UserSession, utcnow

logger = logging.getLogger(__name__)

DEFAULT_USERNAME = "admin"
DEFAULT_PASSWORD = "trackarr"

# Everyone who can sign in can look around; these allow more.
PERMISSIONS = ("request", "delete", "settings")

SESSION_LIFETIME = timedelta(days=30)
MIN_PASSWORD_LENGTH = 8

MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 300

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}

_failures: dict[tuple[str, str], list[float]] = {}
_failures_lock = threading.Lock()


class UserError(Exception):
    """Raised when an account change is not allowed."""


class TooManyAttempts(Exception):
    """Raised when sign-in is paused after repeated failures."""


# ---------------------------------------------------------------- passwords


def hash_password(password: str) -> str:
    """Hash with a random salt, stored as ``scrypt$salt$digest``."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        expected = bytes.fromhex(digest)
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT)
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


# Checked when the name is unknown, so response time does not reveal which exist.
_UNKNOWN_USER_HASH = hash_password(secrets.token_hex())


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise UserError(f"Use a password of at least {MIN_PASSWORD_LENGTH} characters.")
    if password == DEFAULT_PASSWORD:
        raise UserError("Choose a password other than the default one.")


# ----------------------------------------------------------------- accounts


def find_user(db: Session, username: str) -> User | None:
    name = username.strip().lower()
    return db.query(User).filter(func.lower(User.username) == name).first()


def _check_username(db: Session, username: str, user: User | None = None) -> str:
    name = username.strip()
    if not name or len(name) > 64:
        raise UserError("Enter a username of up to 64 characters.")
    existing = find_user(db, name)
    if existing is not None and existing is not user:
        raise UserError("That username is already taken.")
    return name


def _check_display_name(display_name: str) -> str:
    name = " ".join(display_name.split())
    if not name or len(name) > 64:
        raise UserError("Enter a display name of up to 64 characters.")
    return name


def _check_permissions(permissions: list[str]) -> list[str]:
    unknown = set(permissions) - set(PERMISSIONS)
    if unknown:
        raise UserError(f"Unknown permission: {', '.join(sorted(unknown))}")
    return [name for name in PERMISSIONS if name in permissions]


def ensure_admin(db: Session) -> None:
    """Create the default admin on first start."""
    if db.query(User).first() is None:
        db.add(
            User(
                username=DEFAULT_USERNAME,
                password_hash=hash_password(DEFAULT_PASSWORD),
                is_admin=True,
                permissions=[],
            )
        )
        db.commit()
        logger.warning("Created the default admin account; sign in to change its password")


def reset_admin(db: Session) -> str:
    """Give the first admin the default password again and return their name."""
    user = db.query(User).filter(User.is_admin.is_(True)).order_by(User.id).first()
    if user is None:
        user = find_user(db, DEFAULT_USERNAME) or User(username=DEFAULT_USERNAME, permissions=[])
        db.add(user)
    user.is_admin = True
    user.must_change = True
    user.password_hash = hash_password(DEFAULT_PASSWORD)
    user.sessions.clear()
    db.commit()
    return user.username


def create_user(
    db: Session,
    username: str,
    password: str,
    is_admin: bool,
    permissions: list[str],
    display_name: str | None = None,
) -> User:
    """Add an account with a temporary password."""
    _check_password(password)
    user = User(
        username=_check_username(db, username),
        display_name=_check_display_name(display_name) if display_name else None,
        password_hash=hash_password(password),
        is_admin=is_admin,
        permissions=_check_permissions(permissions),
    )
    db.add(user)
    db.commit()
    logger.info("Created user %s", user.username)
    return user


def _is_last_admin(db: Session, user: User) -> bool:
    return user.is_admin and (
        db.query(User).filter(User.is_admin.is_(True), User.id != user.id).first() is None
    )


def update_user(
    db: Session,
    user: User,
    username: str,
    is_admin: bool,
    permissions: list[str],
    password: str | None = None,
    display_name: str | None = None,
) -> User:
    """Change an account as an admin. A new password is temporary."""
    name = _check_username(db, username, user)
    allowed = _check_permissions(permissions)
    if not is_admin and _is_last_admin(db, user):
        raise UserError("Trackarr needs at least one admin.")
    if display_name:
        user.display_name = _check_display_name(display_name)
    if password:
        _check_password(password)
        user.password_hash = hash_password(password)
        user.must_change = True
        user.sessions.clear()
    user.username = name
    user.is_admin = is_admin
    user.permissions = allowed
    db.commit()
    return user


def delete_user(db: Session, user: User, acting: User) -> None:
    if user.id == acting.id:
        raise UserError("You can't delete the account you are signed in with.")
    if _is_last_admin(db, user):
        raise UserError("Trackarr needs at least one admin.")
    logger.info("Deleted user %s", user.username)
    db.delete(user)
    db.commit()


def change_display_name(db: Session, user: User, display_name: str) -> User:
    user.display_name = _check_display_name(display_name)
    db.commit()
    return user


def change_login(
    db: Session,
    user: User,
    current_password: str,
    username: str,
    password: str,
    token: str,
    display_name: str | None = None,
) -> User:
    """Let users pick their own names and password; signs out their other browsers.

    ``token`` is the session making the change, which stays signed in.
    """
    if not verify_password(current_password, user.password_hash):
        raise UserError("Your current password is not right.")
    name = _check_username(db, username, user)
    if display_name is not None or (user.must_change and not user.display_name):
        display_name = _check_display_name(display_name or "")
    if password:
        _check_password(password)
        if password == current_password:
            raise UserError("Choose a password you are not using now.")
        user.password_hash = hash_password(password)
        user.must_change = False
        keep = _token_hash(token)
        user.sessions = [item for item in user.sessions if item.token_hash == keep]
    elif user.must_change:
        raise UserError("Choose a new password.")
    user.username = name
    user.display_name = display_name or user.display_name
    db.commit()
    return user


# ----------------------------------------------------------------- sessions


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _recent_failures(key: tuple[str, str]) -> list[float]:
    cutoff = time.monotonic() - FAILURE_WINDOW_SECONDS
    for other in list(_failures):
        _failures[other] = [moment for moment in _failures[other] if moment > cutoff]
        if not _failures[other]:
            del _failures[other]
    return _failures.get(key, [])


def sign_in(db: Session, username: str, password: str, address: str) -> tuple[User, str] | None:
    """Return the user and a session token, or ``None`` for a wrong login."""
    key = (address, username.strip().lower())
    with _failures_lock:
        if len(_recent_failures(key)) >= MAX_FAILURES:
            raise TooManyAttempts
        # Counted up front so parallel guesses cannot slip past the limit.
        _failures.setdefault(key, []).append(time.monotonic())

    user = find_user(db, username)
    valid = verify_password(password, user.password_hash if user else _UNKNOWN_USER_HASH)
    if user is None or not valid:
        logger.warning("Failed sign-in from %s", address)
        return None

    with _failures_lock:
        _failures.pop(key, None)
    db.query(UserSession).filter(UserSession.expires_at < utcnow()).delete()
    token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=utcnow() + SESSION_LIFETIME,
        )
    )
    user.last_login_at = utcnow()
    db.commit()
    return user, token


def user_for_token(db: Session, token: str) -> User | None:
    """The user a session cookie belongs to, unless it has expired."""
    session = (
        db.query(UserSession)
        .filter(UserSession.token_hash == _token_hash(token), UserSession.expires_at > utcnow())
        .first()
    )
    return session.user if session else None


def sign_out(db: Session, token: str) -> None:
    db.query(UserSession).filter(UserSession.token_hash == _token_hash(token)).delete()
    db.commit()
