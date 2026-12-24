"""The Activity page."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.db.models import History
from app.db.session import get_db
from app.schemas.library import HistoryOut

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=list[HistoryOut])
def list_history(
    limit: int = Query(default=50, ge=1, le=500),
    track_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[History]:
    query = db.query(History).options(joinedload(History.user))
    if track_id:
        query = query.filter(History.track_id == track_id)
    return query.order_by(History.created_at.desc(), History.id.desc()).limit(limit).all()
