"""Puts all routes together and decides who may use them."""

from fastapi import APIRouter, Depends

from app.api import (
    albums,
    artists,
    auth,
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
    users,
)
from app.api.deps import admin_only, can_change_settings, can_request, current_user

api_router = APIRouter()
# Only the health check and signing in work without an account.
api_router.include_router(system.public_router)
api_router.include_router(auth.router)

# Everything else needs one. Routes that change things ask for more themselves.
private = APIRouter(dependencies=[Depends(current_user)])
private.include_router(system.router)
private.include_router(tracks.router)
private.include_router(albums.router)
private.include_router(artists.router)
private.include_router(downloads.router)
private.include_router(history.router)
private.include_router(import_export.router)
private.include_router(musicbrainz.router, dependencies=[can_request])
private.include_router(indexers.router, dependencies=[can_change_settings])
private.include_router(clients.router, dependencies=[can_change_settings])
private.include_router(settings.router, dependencies=[can_change_settings])
private.include_router(prowlarr.router, dependencies=[can_change_settings])
private.include_router(database.router, dependencies=[admin_only])
private.include_router(users.router, dependencies=[admin_only])
api_router.include_router(private)
