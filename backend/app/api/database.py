"""Raw database access for admins."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import database as service

router = APIRouter(prefix="/database", tags=["database"])


class RowUpdate(BaseModel):
    values: dict[str, Any]


def _entry(db: Session, table: str, row_id: int):
    entry = service.get_entry(db, table, row_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Row not found")
    return entry


@router.get("")
def list_tables(db: Session = Depends(get_db)) -> list[dict]:
    return service.list_tables(db)


@router.post("/backup")
def create_backup() -> dict:
    try:
        return {"file": service.backup()}
    except service.DatabaseEditError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{table}")
def list_rows(
    table: str,
    search: str = "",
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    if table not in service.MODELS:
        raise HTTPException(status_code=404, detail="Table not found")
    return service.list_rows(db, table, search, offset, limit)


@router.put("/{table}/{row_id}")
def update_row(table: str, row_id: int, payload: RowUpdate, db: Session = Depends(get_db)) -> dict:
    try:
        return service.update_row(db, _entry(db, table, row_id), payload.values)
    except service.DatabaseEditError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{table}/{row_id}/impact")
def delete_impact(table: str, row_id: int, db: Session = Depends(get_db)) -> dict[str, int]:
    return service.delete_impact(_entry(db, table, row_id))


@router.delete("/{table}/{row_id}", status_code=204)
def delete_row(table: str, row_id: int, db: Session = Depends(get_db)) -> None:
    try:
        service.delete_row(db, _entry(db, table, row_id))
    except service.DatabaseEditError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
