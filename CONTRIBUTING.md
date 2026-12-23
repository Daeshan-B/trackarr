# Contributing

Bug reports, fixes and ideas are welcome. For anything big, open an issue first so we can
agree on it before you put the work in.

## How it fits together

Trackarr is one Python app (FastAPI + SQLite) that also serves a React page.

| Folder | What's in it |
|--------|--------------|
| `backend/app/api` | Web routes. They check input and permissions, then call a service. |
| `backend/app/services` | Where the work happens. Start here. |
| `backend/app/services/download_clients` | qBittorrent and SABnzbd |
| `backend/app/core` | Settings, and reading titles, qualities and file names |
| `backend/app/db` | Database tables |
| `backend/app/tasks` | Background jobs and when they run |
| `backend/alembic/versions` | Database migrations |
| `frontend/src/views` | One file per page |
| `frontend/src/components` | Popups, panels and other shared parts |

**What happens to a song:**

1. `library.py` adds it from MusicBrainz as **wanted**.
2. `indexers.py` searches for releases and `automation.py` picks the best one.
3. `downloads.py` sends it to the download client and selects just that song's file.
4. `stalled.py` switches to another release if the download gets stuck.
5. `importer.py` names, tags and files the finished song. It is now **imported**.

`album_torrents.py` remembers album torrents, so more songs can be requested later.

## Run it

You need Python 3.12+ and Node 22+. In one terminal:

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export TRACKARR_CONFIG_DIR=./data TRACKARR_DOWNLOAD_DIR=./data/downloads TRACKARR_LIBRARY_DIR=./data/music
alembic upgrade head
uvicorn app.main:app --reload --port 8686
```

In another:

```bash
cd frontend
npm install
npm run dev
```

Open the address `npm run dev` prints.

## Before you open a pull request

```bash
cd backend && ruff check app tests && ruff format --check app tests && pytest
cd frontend && npm run check && npm run build
```

`ruff format app tests` and `npm run format` fix the layout for you.

## Keep secrets out

Your `config/`, `music/` and `downloads/` folders and any `.env` file are already ignored,
so they never get committed. A pre-push hook double-checks this and refuses to push if a
database, private key or API token is about to be published:

```bash
./scripts/install-hooks.sh
```

The same check runs in CI on every push and pull request.

## Good to know

- **Add a test** for every bug you fix. Tests never touch the internet or real files.
- **Changed a table?** Add a migration: `alembic revision --autogenerate -m "what changed"`.
- **Added a route?** It needs an account by default. Routes that change something also need
  a permission from `api/deps.py`; `test_users.py` checks both.
- **Never change a file that is being seeded.** Other people download it from the user.
- **Comments explain why**, not what the next line does.
- **Text in the app** should make sense to someone who has never used Sonarr.
