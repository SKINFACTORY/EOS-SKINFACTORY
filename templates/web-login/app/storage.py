"""Almacenamiento: SQLite en volumen (por defecto) o PostgreSQL con DATABASE_URL."""

import sqlite3
from contextlib import closing
from typing import Any, Protocol
from urllib.parse import unquote, urlparse

import pg8000.dbapi
import pg8000.exceptions


class StorageError(Exception):
    """Fallo del almacenamiento."""


class IntegrityError(StorageError):
    """Violación de una restricción (p. ej. usuario duplicado)."""


class Rows(Protocol):
    def fetchone(self) -> Any: ...


class Connection(Protocol):
    def __enter__(self) -> "Connection": ...
    def __exit__(self, *exc: object) -> None: ...
    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Rows: ...
    def close(self) -> None: ...


SQLITE_SCHEMA = """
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

POSTGRES_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at BIGINT NOT NULL
)""",
    """CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at BIGINT NOT NULL
)""",
    "CREATE TABLE IF NOT EXISTS login_failures "
    "(username TEXT NOT NULL, at BIGINT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS login_failures_username ON login_failures (username)",
]


class SqliteConnection:
    def __init__(self, path: str) -> None:
        try:
            self._db = sqlite3.connect(path, timeout=5)
            self._db.execute("PRAGMA foreign_keys = ON")
        except sqlite3.Error as exc:
            raise StorageError(str(exc)) from exc

    def __enter__(self) -> "SqliteConnection":
        self._db.__enter__()
        return self

    def __exit__(self, *exc: object) -> None:
        self._db.__exit__(*exc)  # type: ignore[arg-type]

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Rows:
        try:
            return self._db.execute(sql, params)
        except sqlite3.IntegrityError as exc:
            raise IntegrityError(str(exc)) from exc
        except sqlite3.Error as exc:
            raise StorageError(str(exc)) from exc

    def close(self) -> None:
        self._db.close()


class PostgresConnection:
    def __init__(self, url: str) -> None:
        parts = urlparse(url)
        if parts.scheme not in {"postgresql", "postgres"} or not parts.hostname:
            raise StorageError("invalid DATABASE_URL")
        try:
            self._db = pg8000.dbapi.connect(
                user=unquote(parts.username or ""),
                password=unquote(parts.password or ""),
                host=parts.hostname,
                port=parts.port or 5432,
                database=parts.path.lstrip("/"),
                timeout=5,
            )
        except Exception as exc:
            raise StorageError("database unavailable") from exc

    def __enter__(self) -> "PostgresConnection":
        return self

    def __exit__(self, exc_type: object, *_: object) -> None:
        if exc_type is None:
            self._db.commit()
        else:
            self._db.rollback()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Rows:
        cursor = self._db.cursor()
        try:
            cursor.execute(sql.replace("?", "%s"), params)
        except pg8000.exceptions.DatabaseError as exc:
            code = (
                exc.args[0].get("C", "")
                if exc.args and isinstance(exc.args[0], dict)
                else ""
            )
            if str(code).startswith("23"):
                raise IntegrityError(str(code)) from exc
            raise StorageError(str(code)) from exc
        except pg8000.exceptions.InterfaceError as exc:
            raise StorageError("database unavailable") from exc
        return cursor

    def close(self) -> None:
        self._db.close()


def open_connection(db_path: str, database_url: str | None) -> Connection:
    if database_url:
        return PostgresConnection(database_url)
    return SqliteConnection(db_path)


def init_schema(database_url: str | None, db_path: str) -> None:
    with closing(open_connection(db_path, database_url)) as db, db:
        if database_url:
            for statement in POSTGRES_SCHEMA:
                db.execute(statement)
        else:
            for statement in SQLITE_SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
