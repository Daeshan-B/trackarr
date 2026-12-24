from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.deps import session_user
from app.db.models import User, UserSession, utcnow
from app.db.session import SessionLocal
from app.main import app
from app.services import users

ME = "/api/v1/auth/me"
LOGIN = "/api/v1/auth/login"
USERS = "/api/v1/users"

PUBLIC = {
    ("GET", "/api/v1/system/status"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/logout"),
}


@pytest.fixture(autouse=True)
def _real_sign_in(_signed_in):
    app.dependency_overrides.pop(session_user)
    # The shared fixture created a fake admin; the real flow starts from none.
    from app.db.models import User
    from app.db.session import SessionLocal

    db = SessionLocal()
    db.query(User).delete()
    db.commit()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def _login(client, username, password):
    return client.post(LOGIN, json={"username": username, "password": password})


def _setup_admin(client) -> None:
    assert _login(client, "admin", "trackarr").status_code == 200
    body = {"current_password": "trackarr", "username": "boss", "password": "my-new-pass"}
    body["display_name"] = "Boss"
    assert client.put(ME, json=body).status_code == 200


def _new_user(client, permissions=(), **extra) -> dict:
    body = {"username": "kid", "password": "temporary1", "permissions": list(permissions)}
    response = client.post(USERS, json={**body, **extra})
    assert response.status_code == 201
    return response.json()


def _as_user(username="kid") -> TestClient:
    """Sign in on another browser and finish first-time setup."""
    other = TestClient(app)
    assert _login(other, username, "temporary1").status_code == 200
    body = {"current_password": "temporary1", "username": username, "password": "their-own-1"}
    body["display_name"] = "Kid"
    assert other.put(ME, json=body).status_code == 200
    return other


def _api_routes():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


def test_every_route_needs_an_account(client) -> None:
    checked = 0
    for method, path in _api_routes():
        if (method, path) in PUBLIC:
            continue
        url = path.replace("{table}", "tracks")
        for name in ("track_id", "album_id", "artist_id", "torrent_id", "row_id", "user_id"):
            url = url.replace(f"{{{name}}}", "1")
        url = url.replace("{indexer_id}", "1").replace("{client_id}", "1").replace("{item_id}", "x")
        assert client.request(method, url).status_code == 401, (method, path)
        checked += 1
    assert checked > 45


def test_first_sign_in_must_choose_a_login(client) -> None:
    response = _login(client, "Admin", "trackarr")
    assert response.json()["must_change"] is True
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert client.get("/api/v1/tracks").status_code == 403

    def change(current, password, username="boss", name="Daeshan"):
        body = {"current_password": current, "username": username, "password": password}
        body["display_name"] = name
        return client.put(ME, json=body).status_code

    assert change("wrong", "my-new-pass") == 422
    assert change("trackarr", "") == 422
    assert change("trackarr", "short") == 422
    assert change("trackarr", "trackarr") == 422
    assert change("trackarr", "my-new-pass", username="  ") == 422
    assert change("trackarr", "my-new-pass", name="  ") == 422
    assert change("trackarr", "my-new-pass", name=None) == 422
    assert client.get("/api/v1/tracks").status_code == 403

    assert change("trackarr", "my-new-pass") == 200
    assert client.get("/api/v1/tracks").status_code == 200
    assert _login(TestClient(app), "admin", "trackarr").status_code == 401
    assert _login(TestClient(app), "boss", "my-new-pass").status_code == 200


def test_default_admin_is_only_created_once(client) -> None:
    _setup_admin(client)
    users.ensure_admin(SessionLocal())
    assert SessionLocal().query(User).count() == 1


def test_passwords_and_tokens_are_not_stored_or_returned(client) -> None:
    _setup_admin(client)
    db = SessionLocal()
    assert "my-new-pass" not in db.query(User).one().password_hash
    token = client.cookies["trackarr_session"]
    assert token != db.query(UserSession).one().token_hash
    assert "password" not in client.get(USERS).text
    assert client.get("/api/v1/database/users").status_code == 404
    assert client.get("/api/v1/database/user_sessions").status_code == 404


def test_viewer_can_only_look(client) -> None:
    _setup_admin(client)
    _new_user(client)
    viewer = _as_user()
    for path in ("tracks", "albums", "artists", "downloads", "history", "system/dashboard"):
        assert viewer.get(f"/api/v1/{path}").status_code == 200, path
    for method, path in _api_routes():
        if method == "GET" or "/auth/" in path:
            continue
        url = path.replace("{table}", "tracks")
        while "{" in url:
            url = url[: url.index("{")] + "1" + url[url.index("}") + 1 :]
        assert viewer.request(method, url).status_code == 403, (method, path)
    for path in ("settings", "indexers", "download-clients", "prowlarr", "database", "users"):
        assert viewer.get(f"/api/v1/{path}").status_code == 403, path


@pytest.mark.parametrize(
    ("permission", "method", "path", "status"),
    [
        ("request", "POST", "tracks/1/search", 404),
        ("delete", "DELETE", "tracks/1", 404),
        ("settings", "GET", "settings", 200),
    ],
)
def test_each_permission_opens_only_its_part(client, permission, method, path, status) -> None:
    _setup_admin(client)
    _new_user(client, [permission])
    other = _as_user()
    assert other.request(method, f"/api/v1/{path}").status_code == status
    assert other.get(USERS).status_code == 403
    assert other.get("/api/v1/database").status_code == 403
    probes = {
        "request": ("POST", "/api/v1/tracks/1/search"),
        "delete": ("DELETE", "/api/v1/tracks/1"),
        "settings": ("GET", "/api/v1/settings"),
    }
    for name, probe in probes.items():
        if name != permission:
            assert other.request(*probe).status_code == 403, name


def test_user_validation(client) -> None:
    _setup_admin(client)
    _new_user(client)

    def create(**extra):
        body = {"username": "new", "password": "temporary1", **extra}
        return client.post(USERS, json=body).status_code

    assert create(username="KID") == 422
    assert create(password="short") == 422
    assert create(permissions=["fly"]) == 422


def test_password_reset_and_delete_sign_the_user_out(client) -> None:
    _setup_admin(client)
    kid = _new_user(client)
    other = _as_user()
    body = {"username": "kid", "is_admin": False, "permissions": ["request"]}
    assert client.put(f"{USERS}/{kid['id']}", json=body).json()["permissions"] == ["request"]
    assert other.get(ME).status_code == 200

    body["password"] = "temporary1"
    assert client.put(f"{USERS}/{kid['id']}", json=body).json()["must_change"] is True
    assert other.get(ME).status_code == 401

    other = _as_user()
    assert client.delete(f"{USERS}/{kid['id']}").status_code == 204
    assert other.get(ME).status_code == 401
    assert client.delete(f"{USERS}/{kid['id']}").status_code == 404


def test_the_last_admin_is_protected(client) -> None:
    _setup_admin(client)
    me = client.get(ME).json()
    assert client.delete(f"{USERS}/{me['id']}").status_code == 409
    body = {"username": "boss", "is_admin": False, "permissions": []}
    assert client.put(f"{USERS}/{me['id']}", json=body).status_code == 422
    _new_user(client, is_admin=True)
    assert client.put(f"{USERS}/{me['id']}", json=body).status_code == 200
    assert client.get(USERS).status_code == 403


def test_changing_the_password_signs_out_other_browsers(client) -> None:
    _setup_admin(client)
    other = TestClient(app)
    _login(other, "boss", "my-new-pass")
    body = {"current_password": "my-new-pass", "username": "chief"}
    assert client.put(ME, json=body).json()["username"] == "chief"
    assert other.get(ME).status_code == 200
    assert client.put(ME, json={**body, "password": "another-pass"}).status_code == 200
    assert client.get(ME).status_code == 200
    assert other.get(ME).status_code == 401


def test_logout_and_expiry(client) -> None:
    _setup_admin(client)
    token = client.cookies["trackarr_session"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set("trackarr_session", token)
    assert client.get(ME).status_code == 401

    client.cookies.clear()
    _login(client, "boss", "my-new-pass")
    db = SessionLocal()
    db.query(UserSession).update({"expires_at": utcnow() - timedelta(seconds=1)})
    db.commit()
    assert client.get(ME).status_code == 401


def test_repeated_failures_pause_sign_in(client) -> None:
    for _ in range(users.MAX_FAILURES):
        assert _login(client, "admin", "guess").status_code == 401
    assert _login(client, "admin", "trackarr").status_code == 429
    # Someone else on the same network is not affected.
    assert _login(client, "nobody", "guess").status_code == 401


def test_reset_admin(client) -> None:
    _setup_admin(client)
    assert users.reset_admin(SessionLocal()) == "boss"
    assert client.get(ME).status_code == 401
    assert _login(client, "boss", "trackarr").json()["must_change"] is True


def test_display_name(client) -> None:
    _setup_admin(client)
    assert client.get(ME).json()["display_name"] == "Boss"
    profile = f"{ME}/profile"
    assert client.put(profile, json={"display_name": "  Mary   Ann "}).status_code == 200
    me = client.get(ME).json()
    assert (me["username"], me["display_name"]) == ("boss", "Mary Ann")
    assert client.put(profile, json={"display_name": " "}).status_code == 422
    assert client.put(profile, json={"display_name": "x" * 65}).status_code == 422

    # Changing the login leaves the name alone, and it is not a way to sign in.
    body = {"current_password": "my-new-pass", "username": "chief"}
    assert client.put(ME, json=body).json()["display_name"] == "Mary Ann"
    assert _login(TestClient(app), "Mary Ann", "my-new-pass").status_code == 401

    kid = _new_user(client, display_name="Sam")
    assert kid["display_name"] == "Sam"
    body = {"username": "kid", "display_name": "Alex", "is_admin": False, "permissions": []}
    assert client.put(f"{USERS}/{kid['id']}", json=body).json()["display_name"] == "Alex"
