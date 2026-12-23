from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.library import HistoryOut

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=list[HistoryOut])
def list_history(
    limit: int = 50, track_id: int | None = None, db: Session = Depends(get_db)
) -> list:
    from app.db.models import History

    query = db.query(History)
    if track_id:
        query = query.filter(History.track_id == track_id)
    return query.order_by(History.created_at.desc(), History.id.desc()).limit(limit).all()
