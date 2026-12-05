"""Plantilla «web con login»: FastAPI, argon2, sesión por cookie y SQLite."""

import hashlib
import html
import os
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

STATIC_DIR = Path(__file__).parent / "static"
SESSION_COOKIE = "session"
SESSION_TTL_S = 7 * 24 * 3600
MAX_FAILURES = 5
FAILURE_WINDOW_S = 900
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (
    username TEXT NOT NULL,
    at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS login_failures_username ON login_failures (username);
"""


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterBody(_Body):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=128)


class LoginBody(_Body):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_app(
    *,
    db_path: str | None = None,
    cookie_secure: bool | None = None,
    title: str | None = None,
    clock: Callable[[], float] = time.time,
) -> FastAPI:
    path = db_path or os.environ.get("APP_DB_PATH", "/data/app.db")
    secure = (
        cookie_secure
        if cookie_secure is not None
        else os.environ.get("APP_COOKIE_SECURE", "true").lower() != "false"
    )
    page = (
        (STATIC_DIR / "index.html")
        .read_text(encoding="utf-8")
        .replace(
            "{{TITLE}}", html.escape(title or os.environ.get("APP_TITLE", "Mi app"))
        )
    )

    # Parámetros de argon2id del mínimo OWASP: la app corre con poca memoria
    # y el semáforo limita cuántos hashes se calculan a la vez.
    hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
    hashing = threading.BoundedSemaphore(2)
    dummy_hash = hasher.hash("dummy-password-for-timing")

    def connect() -> sqlite3.Connection:
        db = sqlite3.connect(path, timeout=5)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    with closing(connect()) as db, db:
        db.executescript(SCHEMA)

    def hash_password(password: str) -> str:
        with hashing:
            return hasher.hash(password)

    def verify_password(stored: str, password: str) -> bool:
        with hashing:
            try:
                return hasher.verify(stored, password)
            except (VerificationError, InvalidHashError):
                return False

    def current_user(
        session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    ) -> str:
        if session:
            with closing(connect()) as db:
                row = db.execute(
                    "SELECT users.username FROM sessions "
                    "JOIN users ON users.id = sessions.user_id "
                    "WHERE sessions.token_hash = ? AND sessions.expires_at > ?",
                    (_token_hash(session), int(clock())),
                ).fetchone()
            if row:
                return str(row[0])
        raise HTTPException(status_code=401, detail="Not authenticated")

    app = FastAPI(title="web-login", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return page

    @app.get("/app.js")
    def script() -> FileResponse:
        return FileResponse(STATIC_DIR / "app.js", media_type="text/javascript")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        try:
            with closing(connect()) as db:
                db.execute("SELECT 1").fetchone()
        except sqlite3.Error as exc:
            raise HTTPException(status_code=503, detail="Database unavailable") from exc
        return {"status": "ok"}

    @app.post("/api/register", status_code=201)
    def register(body: RegisterBody) -> dict[str, str]:
        username = body.username.lower()
        password_hash = hash_password(body.password)
        try:
            with closing(connect()) as db, db:
                db.execute(
                    "INSERT INTO users (username, password_hash, created_at) "
                    "VALUES (?, ?, ?)",
                    (username, password_hash, int(clock())),
                )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Username taken") from exc
        return {"username": username}

    @app.post("/api/login")
    def login(body: LoginBody, response: Response) -> dict[str, str]:
        username = body.username.lower()
        now = int(clock())
        with closing(connect()) as db:
            failures = db.execute(
                "SELECT COUNT(*) FROM login_failures WHERE username = ? AND at > ?",
                (username, now - FAILURE_WINDOW_S),
            ).fetchone()[0]
            if failures >= MAX_FAILURES:
                raise HTTPException(status_code=429, detail="Too many attempts")
            row = db.execute(
                "SELECT id, password_hash FROM users WHERE username = ?", (username,)
            ).fetchone()
            valid = verify_password(row[1] if row else dummy_hash, body.password)
            if row is None or not valid:
                with db:
                    db.execute(
                        "DELETE FROM login_failures WHERE at <= ?",
                        (now - FAILURE_WINDOW_S,),
                    )
                    db.execute(
                        "INSERT INTO login_failures (username, at) VALUES (?, ?)",
                        (username, now),
                    )
                raise HTTPException(status_code=401, detail="Invalid credentials")
            token = secrets.token_urlsafe(32)
            with db:
                db.execute("DELETE FROM login_failures WHERE username = ?", (username,))
                db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
                db.execute(
                    "INSERT INTO sessions (token_hash, user_id, expires_at) "
                    "VALUES (?, ?, ?)",
                    (_token_hash(token), row[0], now + SESSION_TTL_S),
                )
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=SESSION_TTL_S,
            httponly=True,
            samesite="lax",
            secure=secure,
            path="/",
        )
        return {"username": username}

    @app.get("/api/me")
    def me(username: Annotated[str, Depends(current_user)]) -> dict[str, str]:
        return {"username": username}

    @app.post("/api/logout", status_code=204)
    def logout(
        response: Response,
        session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    ) -> None:
        if session:
            with closing(connect()) as db, db:
                db.execute(
                    "DELETE FROM sessions WHERE token_hash = ?", (_token_hash(session),)
                )
        response.delete_cookie(
            SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=secure
        )

    return app
