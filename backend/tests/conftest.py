import os
import tempfile

import pytest

# Configure an isolated environment before the application (and its settings
# singleton) is imported by any test module. Force these (rather than
# ``setdefault``) so a stray variable can never point the suite at the real
# ``config/trackarr.db``.
os.environ["TRACKARR_CONFIG_DIR"] = tempfile.mkdtemp(prefix="trackarr-test-")
os.environ["TRACKARR_LIBRARY_DIR"] = tempfile.mkdtemp(prefix="trackarr-music-")
os.environ["TRACKARR_DOWNLOAD_DIR"] = tempfile.mkdtemp(prefix="trackarr-dl-")
os.environ["TRACKARR_LOG_LEVEL"] = "warning"


@pytest.fixture(autouse=True)
def _fresh_library(tmp_path, monkeypatch):
    """Give each test its own library directory so imports never collide."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "library_dir", tmp_path / "music")
    yield


@pytest.fixture(autouse=True)
def _no_album_lookup(monkeypatch):
    """Searches look up studio albums; keep tests off the real MusicBrainz."""
    from app.services import library

    monkeypatch.setattr(library, "find_studio_albums", lambda artist, title: [])
    monkeypatch.setattr(library, "complete_album", lambda db, album: None)


@pytest.fixture(autouse=True)
def _clean_database():
    """Empty every table before each test so tests stay independent."""
    import app.db.models  # noqa: F401  (ensure tables are registered)
    from app.db.base import Base
    from app.db.session import SessionLocal, engine

    # Release any session/transaction a previous test left open so SQLite is
    # not locked when we truncate.
    SessionLocal.remove()
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    yield


@pytest.fixture(autouse=True)
def _signed_in():
    """Act as an admin; test_users.py removes this to test the real thing."""
    from app.api.deps import session_user
    from app.db.models import User
    from app.db.session import SessionLocal
    from app.main import app
    from app.services import users

    db = SessionLocal()
    admin = User(
        username="tester",
        password_hash=users.hash_password("test-password"),
        is_admin=True,
        permissions=[],
        must_change=False,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    db.expunge(admin)
    app.dependency_overrides[session_user] = lambda: admin
    users._failures.clear()
    yield
    app.dependency_overrides.clear()
