from fastapi import APIRouter

from app.api import (
    albums,
    artists,
    clients,
    database,
    downloads,
    history,
    import_export,
    indexers,
    musicbrainz,
    prowlarr,
    settings,
    system,
    tracks,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(tracks.router)
api_router.include_router(albums.router)
api_router.include_router(artists.router)
api_router.include_router(indexers.router)
api_router.include_router(clients.router)
api_router.include_router(downloads.router)
api_router.include_router(database.router)
api_router.include_router(musicbrainz.router)
api_router.include_router(history.router)
api_router.include_router(settings.router)
api_router.include_router(prowlarr.router)
api_router.include_router(import_export.router)
