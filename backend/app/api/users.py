"""User management for admins."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.models import User
from app.db.session import get_db
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services import users as service

router = APIRouter(prefix="/users", tags=["users"])


def _user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)) -> list[User]:
    return db.query(User).order_by(User.username).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(payload: UserCreate, db: Session = Depends(get_db)) -> User:
    try:
        return service.create_user(db, **payload.model_dump())
    except service.UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/{user_id}", response_model=UserOut)
def update_user(user_id: int, payload: UserUpdate, db: Session = Depends(get_db)) -> User:
    try:
        return service.update_user(db, _user(db, user_id), **payload.model_dump())
    except service.UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{user_id}", status_code=204)
def delete_user(
    user_id: int, acting: User = Depends(require_admin), db: Session = Depends(get_db)
) -> None:
    try:
        service.delete_user(db, _user(db, user_id), acting)
    except service.UserError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
