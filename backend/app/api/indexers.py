"""Indexer settings."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.indexer import (
    IndexerCreate,
    IndexerOut,
    IndexerTestResult,
    IndexerUpdate,
)
from app.services import indexers as service
from app.services.torznab import TorznabError

router = APIRouter(prefix="/indexers", tags=["indexers"])


@router.get("", response_model=list[IndexerOut])
def list_indexers(db: Session = Depends(get_db)) -> list[IndexerOut]:
    return service.list_indexers(db)


@router.post("", response_model=IndexerOut, status_code=201)
def create_indexer(payload: IndexerCreate, db: Session = Depends(get_db)) -> IndexerOut:
    return service.create_indexer(db, payload.model_dump())


@router.put("/{indexer_id}", response_model=IndexerOut)
def update_indexer(
    indexer_id: int, payload: IndexerUpdate, db: Session = Depends(get_db)
) -> IndexerOut:
    indexer = service.get_indexer(db, indexer_id)
    if indexer is None:
        raise HTTPException(status_code=404, detail="Indexer not found")
    return service.update_indexer(db, indexer, payload.model_dump(exclude_unset=True))


@router.delete("/{indexer_id}", status_code=204)
def delete_indexer(indexer_id: int, db: Session = Depends(get_db)) -> None:
    indexer = service.get_indexer(db, indexer_id)
    if indexer is None:
        raise HTTPException(status_code=404, detail="Indexer not found")
    service.delete_indexer(db, indexer)


@router.post("/test", response_model=IndexerTestResult)
def test_indexer_config(payload: IndexerCreate) -> IndexerTestResult:
    """Test an indexer configuration without saving it."""
    try:
        return service.test_indexer_config(payload.model_dump())
    except TorznabError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/test-all")
def test_all_indexers(db: Session = Depends(get_db)) -> dict:
    """Test every enabled indexer and record the results."""
    return service.test_all_indexers(db)


@router.post("/{indexer_id}/test", response_model=IndexerTestResult)
def test_indexer(indexer_id: int, db: Session = Depends(get_db)) -> IndexerTestResult:
    indexer = service.get_indexer(db, indexer_id)
    if indexer is None:
        raise HTTPException(status_code=404, detail="Indexer not found")
    try:
        result = service.test_indexer(indexer)
    except TorznabError as exc:
        service.record_indexer_result(indexer, str(exc))
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    service.record_indexer_result(indexer, None)
    db.commit()
    return result
