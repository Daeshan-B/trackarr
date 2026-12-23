"""Importing song lists and exporting the library."""

import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import can_request
from app.db.session import get_db
from app.services import lists

router = APIRouter(tags=["import-export"])

CSV_FIELDS = [
    "artist",
    "title",
    "album",
    "year",
    "track_number",
    "status",
    "file_path",
    "mbid",
]


def _row_to_dict(row: lists.ImportRow) -> dict:
    return {
        "artist": row.artist,
        "title": row.title,
        "album": row.album,
        "year": row.year,
    }


def _read_upload(file: UploadFile) -> list:
    content = file.file.read()
    try:
        return lists.parse_upload(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/import/preview", dependencies=[can_request])
def preview_import(file: UploadFile = File(...)) -> dict:
    raw = _read_upload(file)
    result = lists.convert(raw)
    return {
        "rows": [_row_to_dict(row) for row in result.rows],
        "total": result.total,
        "valid": len(result.rows),
        "invalid": result.invalid,
        "duplicates": result.duplicates,
        "errors": result.errors,
    }


# Not ``async``: looking songs up takes seconds each, which would block the whole
# app on the event loop. FastAPI runs plain functions on a worker thread.
@router.post("/import", dependencies=[can_request])
def run_import(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    raw = _read_upload(file)
    result = lists.convert(raw)
    stats = lists.import_rows(db, result.rows)
    return {
        "converted": len(result.rows),
        "total": result.total,
        "invalid": result.invalid,
        "duplicates": result.duplicates,
        "conversion_errors": result.errors,
        **stats,
    }


@router.get("/export/tracks.json")
def export_json(db: Session = Depends(get_db)) -> list:
    return lists.export_tracks(db)


@router.get("/export/tracks.csv")
def export_csv(db: Session = Depends(get_db)) -> StreamingResponse:
    rows = lists.export_tracks(db)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return StreamingResponse(
        io.BytesIO(buffer.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=trackarr-tracks.csv"},
    )
