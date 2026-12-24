"""The Activity page."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.models import History, User
from app.db.session import get_db
from app.schemas.library import HistoryOut, HistoryUserOut

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=list[HistoryOut])
def list_history(
    limit: int = Query(default=50, ge=1, le=500),
    track_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[History]:
    query = db.query(History)
    if track_id:
        query = query.filter(History.track_id == track_id)
    entries = query.order_by(History.created_at.desc(), History.id.desc()).limit(limit).all()
    user_ids = {entry.user_id for entry in entries if entry.user_id is not None}
    users = (
        {user.id: user for user in db.query(User).filter(User.id.in_(user_ids)).all()}
        if user_ids
        else {}
    )
    return [
        HistoryOut(
            id=entry.id,
            track_id=entry.track_id,
            event=entry.event,
            message=entry.message,
            added_at=entry.created_at,
            user=HistoryUserOut.model_validate(users[entry.user_id])
            if entry.user_id in users
            else None,
        )
        for entry in entries
    ]
