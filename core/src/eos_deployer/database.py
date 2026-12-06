"""PostgreSQL por app: un rol y una base propios, creados por eos-deployer.

La contraseña se deriva con HMAC del secreto del deployer y el slug: no se guarda
en ningún sitio ni viaja en manifiestos, auditoría o eventos. La base se conserva
al retirar la app (los datos nunca se borran automáticamente).
"""

import asyncio
import hashlib
import hmac
import re
from typing import Protocol

import asyncpg  # type: ignore[import-untyped]

_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}[a-z0-9]$")
_HEX = re.compile(r"^[0-9a-f]{48}$")


class AppDatabases(Protocol):
    def ensure(self, slug: str) -> str:
        """Garantiza rol y base de la app y devuelve su DATABASE_URL."""
        ...


def db_identifier(slug: str) -> str:
    if not _SLUG.match(slug):
        raise ValueError("invalid slug")
    return "app_" + slug.replace("-", "_")


def derive_password(secret: str, slug: str) -> str:
    return hmac.new(
        secret.encode(), f"app-db:{slug}".encode(), hashlib.sha256
    ).hexdigest()[:48]


class PostgresAppDatabases:
    def __init__(
        self, admin_dsn: str, secret: str, *, host: str = "apps-postgres"
    ) -> None:
        if len(secret) < 32:
            raise ValueError("database secret must have at least 32 characters")
        self._admin_dsn = admin_dsn
        self._secret = secret
        self._host = host

    def ensure(self, slug: str) -> str:
        name = db_identifier(slug)
        password = derive_password(self._secret, slug)
        asyncio.run(self._ensure(name, password))
        return f"postgresql://{name}:{password}@{self._host}:5432/{name}"

    async def _ensure(self, name: str, password: str) -> None:
        if not _HEX.match(password):
            raise ValueError("invalid derived password")
        conn = await asyncpg.connect(self._admin_dsn, timeout=10)
        try:
            exists = await conn.fetchval(
                "SELECT 1 FROM pg_roles WHERE rolname = $1", name
            )
            verb = "ALTER" if exists else "CREATE"
            await conn.execute(f"{verb} ROLE \"{name}\" LOGIN PASSWORD '{password}'")
            if not await conn.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1", name
            ):
                await conn.execute(f'CREATE DATABASE "{name}" OWNER "{name}"')
            await conn.execute(f'REVOKE ALL ON DATABASE "{name}" FROM PUBLIC')
        finally:
            await conn.close()
