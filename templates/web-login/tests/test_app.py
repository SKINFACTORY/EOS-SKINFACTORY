import os
import sqlite3
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import FAILURE_WINDOW_S, MAX_FAILURES, SESSION_TTL_S, create_app

CREDS = {"username": "Ana", "password": "correct-horse-battery"}


class Clock:
    def __init__(self) -> None:
        self.now = 1_700_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def db_path(tmp_path: Path) -> str:
    return str(tmp_path / "app.db")


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(db_path: str, clock: Clock) -> TestClient:
    app = create_app(db_path=db_path, cookie_secure=True, clock=clock)
    return TestClient(app, base_url="https://testserver")


def register_and_login(client: TestClient) -> None:
    assert client.post("/api/register", json=CREDS).status_code == 201
    assert client.post("/api/login", json=CREDS).status_code == 200


def test_healthz(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_register_login_me_logout(client: TestClient) -> None:
    register_and_login(client)
    assert client.get("/api/me").json() == {"username": "ana"}
    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_me_requires_a_session(client: TestClient) -> None:
    assert client.get("/api/me").status_code == 401
    client.cookies.set("session", "not-a-real-token")
    assert client.get("/api/me").status_code == 401


def test_duplicate_username_is_rejected_case_insensitively(client: TestClient) -> None:
    assert client.post("/api/register", json=CREDS).status_code == 201
    other = {"username": "ANA", "password": "another-long-password"}
    assert client.post("/api/register", json=other).status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"username": "ab", "password": "correct-horse-battery"},
        {"username": "a" * 33, "password": "correct-horse-battery"},
        {"username": "bad name", "password": "correct-horse-battery"},
        {"username": "ana", "password": "short"},
        {"username": "ana", "password": "x" * 129},
        {"username": "ana", "password": "correct-horse-battery", "admin": True},
    ],
)
def test_register_validates_input(client: TestClient, body: dict[str, object]) -> None:
    assert client.post("/api/register", json=body).status_code == 422


def test_wrong_password_and_unknown_user_look_the_same(client: TestClient) -> None:
    client.post("/api/register", json=CREDS)
    wrong = client.post("/api/login", json={**CREDS, "password": "nope-nope-nope"})
    unknown = client.post("/api/login", json={**CREDS, "username": "nobody"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_session_cookie_flags(client: TestClient) -> None:
    client.post("/api/register", json=CREDS)
    header = client.post("/api/login", json=CREDS).headers["set-cookie"].lower()
    assert "httponly" in header
    assert "samesite=lax" in header
    assert "secure" in header
    assert f"max-age={SESSION_TTL_S}" in header


def test_cookie_secure_can_be_disabled_for_plain_http(
    db_path: str, clock: Clock
) -> None:
    app = create_app(db_path=db_path, cookie_secure=False, clock=clock)
    plain = TestClient(app, base_url="http://testserver")
    plain.post("/api/register", json=CREDS)
    header = plain.post("/api/login", json=CREDS).headers["set-cookie"].lower()
    assert "secure" not in header
    assert "httponly" in header
    assert plain.get("/api/me").status_code == 200


def test_session_expires(client: TestClient, clock: Clock) -> None:
    register_and_login(client)
    clock.now += SESSION_TTL_S - 1
    assert client.get("/api/me").status_code == 200
    clock.now += 2
    assert client.get("/api/me").status_code == 401


def test_logout_invalidates_the_token_server_side(client: TestClient) -> None:
    register_and_login(client)
    token = client.cookies["session"]
    client.post("/api/logout")
    client.cookies.set("session", token)
    assert client.get("/api/me").status_code == 401


def test_login_is_throttled_after_repeated_failures(
    client: TestClient, clock: Clock
) -> None:
    client.post("/api/register", json=CREDS)
    bad = {**CREDS, "password": "wrong-password-1"}
    for _ in range(MAX_FAILURES):
        assert client.post("/api/login", json=bad).status_code == 401
    assert client.post("/api/login", json=CREDS).status_code == 429
    clock.now += FAILURE_WINDOW_S + 1
    assert client.post("/api/login", json=CREDS).status_code == 200


def test_successful_login_resets_failures(client: TestClient) -> None:
    client.post("/api/register", json=CREDS)
    bad = {**CREDS, "password": "wrong-password-1"}
    for _ in range(MAX_FAILURES - 1):
        client.post("/api/login", json=bad)
    assert client.post("/api/login", json=CREDS).status_code == 200
    for _ in range(MAX_FAILURES - 1):
        assert client.post("/api/login", json=bad).status_code == 401


def test_password_and_token_are_not_stored_in_clear(
    client: TestClient, db_path: str
) -> None:
    register_and_login(client)
    token = client.cookies["session"]
    with sqlite3.connect(db_path) as db:
        (stored,) = db.execute("SELECT password_hash FROM users").fetchone()
        hashes = [row[0] for row in db.execute("SELECT token_hash FROM sessions")]
        dump = "\n".join(db.iterdump())
    assert stored.startswith("$argon2id$")
    assert CREDS["password"] not in dump
    assert token not in dump
    assert len(hashes) == 1


def test_data_persists_across_restarts(db_path: str, clock: Clock) -> None:
    first = TestClient(create_app(db_path=db_path, clock=clock), "https://testserver")
    register_and_login(first)
    second = TestClient(create_app(db_path=db_path, clock=clock), "https://testserver")
    assert second.post("/api/login", json=CREDS).status_code == 200
    assert second.get("/api/me").json() == {"username": "ana"}


def test_security_headers_and_no_store(client: TestClient) -> None:
    page = client.get("/")
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert "no-store" in client.get("/api/me").headers["cache-control"]


def test_title_is_html_escaped(db_path: str, clock: Clock) -> None:
    app = create_app(db_path=db_path, title="<script>alert(1)</script>", clock=clock)
    body = TestClient(app).get("/").text
    assert "<script>alert(1)" not in body
    assert "&lt;script&gt;" in body


def test_page_and_script_are_served_without_inline_code(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "{{TITLE}}" not in page.text
    assert page.text.count("<script") == 1
    assert '<script src="/app.js">' in page.text
    script = client.get("/app.js")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
    assert "innerHTML" not in script.text


def test_api_docs_are_not_exposed(client: TestClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_healthz_reports_unavailable_database(db_path: str, clock: Clock) -> None:
    app = create_app(db_path=db_path, clock=clock)
    Path(db_path).unlink()
    Path(db_path).mkdir()
    response = TestClient(app).get("/healthz")
    assert response.status_code == 503


POSTGRES_URL = os.environ.get("APP_TEST_DATABASE_URL")


@pytest.mark.skipif(not POSTGRES_URL, reason="APP_TEST_DATABASE_URL no definida")
def test_full_flow_on_postgres(
    monkeypatch: pytest.MonkeyPatch, clock: Clock, db_path: str
) -> None:
    monkeypatch.setenv("DATABASE_URL", POSTGRES_URL or "")
    client = TestClient(
        create_app(db_path=db_path, cookie_secure=True, clock=clock),
        base_url="https://testserver",
    )
    creds = {
        "username": f"pg{uuid.uuid4().hex[:12]}",
        "password": "correct-horse-battery",
    }
    assert client.post("/api/register", json=creds).status_code == 201
    assert client.post("/api/register", json=creds).status_code == 409
    assert client.post("/api/login", json=creds).status_code == 200
    assert client.get("/api/me").json() == {"username": creds["username"]}
    assert client.get("/healthz").status_code == 200
    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/me").status_code == 401
    assert not Path(db_path).exists()  # no usó SQLite
