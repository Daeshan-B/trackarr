from fastapi.testclient import TestClient

from app.db.models import Album, Artist, Track
from app.db.session import SessionLocal
from app.main import app


def test_albums_list_and_detail() -> None:
    db = SessionLocal()
    artist = Artist(name="Test Artist")
    db.add(artist)
    db.flush()
    album = Album(artist_id=artist.id, title="Test Album", album_type="Album", year=2020)
    db.add(album)
    db.flush()
    db.add(
        Track(artist_id=artist.id, album_id=album.id, title="Wanted Song", status="wanted")
    )
    db.add(
        Track(
            artist_id=artist.id,
            album_id=album.id,
            title="Imported Song",
            status="imported",
        )
    )
    db.commit()
    db.close()

    with TestClient(app) as client:
        listing = client.get("/api/v1/albums")
        assert listing.status_code == 200
        body = listing.json()
        assert len(body) == 1
        assert body[0]["title"] == "Test Album"
        assert body[0]["artist"]["name"] == "Test Artist"
        assert body[0]["track_count"] == 2
        assert body[0]["wanted_count"] == 1
        assert body[0]["imported_count"] == 1

        detail = client.get(f"/api/v1/albums/{body[0]['id']}")
        assert detail.status_code == 200
        assert len(detail.json()["tracks"]) == 2