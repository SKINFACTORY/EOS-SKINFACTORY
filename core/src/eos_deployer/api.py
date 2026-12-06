"""Servicio HTTP interno de eos-deployer.

Solo lo llama eos-core (token compartido, red interna). Recibe un manifiesto y el
hash que aprobó el humano; el código de la plantilla sale del directorio de
plantillas de la imagen, nunca de la petición.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from hmac import compare_digest
from pathlib import Path
from typing import Annotated, Protocol

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from eos_core.apps.manifest import (
    RESERVED_SLUGS,
    SLUG_PATTERN,
    DeploymentManifest,
)
from eos_core.apps.templates import load_template, source_hash
from eos_deployer.database import AppDatabases, PostgresAppDatabases
from eos_deployer.docker_runtime import DockerRuntime
from eos_deployer.service import Deployer, DeploymentResult, Runtime

logger = logging.getLogger("eos_deployer")


SLUG_RE = re.compile(SLUG_PATTERN)


class DeployerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EOS_DEPLOYER_", extra="ignore")

    token: SecretStr = SecretStr("")
    templates_dir: Path = Path("/opt/eos/templates")
    routes_dir: Path = Path("/etc/eos/app-routes")
    max_total_memory_mb: int = 1536
    health_timeout_s: int = 90
    drain_s: float = 5.0
    # Build con red limitada: red Docker dedicada y espejo interno de PyPI.
    apps_db_admin_url: SecretStr = SecretStr("")
    apps_db_secret: SecretStr = SecretStr("")
    apps_db_host: str = "apps-postgres"
    build_network: str = ""
    build_pip_index_url: str = ""
    build_pip_trusted_host: str = ""


class DeployRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest: DeploymentManifest
    approved_hash: str


class DeployResponse(BaseModel):
    state: str
    error_code: str | None = None
    container: str | None = None


class RetireResponse(BaseModel):
    removed: list[str]


class _AppRuntime(Runtime, Protocol):
    def retire(self, slug: str) -> list[str]: ...

    def running_container(
        self, slug: str, *, exclude: str | None = None
    ) -> str | None: ...


@dataclass
class _Parts:
    runtime: _AppRuntime
    deployer: Deployer


def _audit(event: str, details: dict[str, str]) -> None:
    # Solo slug, estados, hash y códigos: nunca contenido de la app.
    logger.info("%s %s", event, details)


def create_app(
    settings: DeployerSettings | None = None,
    runtime_factory: Callable[[DeployerSettings], _AppRuntime] | None = None,
) -> FastAPI:
    config = settings or DeployerSettings()
    if not config.token.get_secret_value():
        raise RuntimeError("EOS_DEPLOYER_TOKEN must be set")
    app = FastAPI(title="EOS Deployer", version="0.1.0", docs_url=None, redoc_url=None)
    parts: dict[str, _Parts] = {}

    def make_runtime(cfg: DeployerSettings) -> _AppRuntime:
        import docker  # noqa: PLC0415 - solo hace falta con daemon

        build_args = {
            k: v
            for k, v in (
                ("PIP_INDEX_URL", cfg.build_pip_index_url),
                ("PIP_TRUSTED_HOST", cfg.build_pip_trusted_host),
            )
            if v
        }
        return DockerRuntime(
            docker.from_env(),
            routes_dir=cfg.routes_dir,
            build_network=cfg.build_network,
            build_args=build_args,
        )

    def make_databases(cfg: DeployerSettings) -> AppDatabases | None:
        admin = cfg.apps_db_admin_url.get_secret_value()
        secret = cfg.apps_db_secret.get_secret_value()
        if not admin or not secret:
            return None
        return PostgresAppDatabases(admin, secret, host=cfg.apps_db_host)

    def get_parts() -> _Parts:
        if "p" not in parts:
            runtime = (runtime_factory or make_runtime)(config)
            parts["p"] = _Parts(
                runtime,
                Deployer(
                    runtime,
                    max_total_memory_mb=config.max_total_memory_mb,
                    audit=_audit,
                    health_timeout_s=config.health_timeout_s,
                    drain_s=config.drain_s,
                    databases=make_databases(config),
                ),
            )
        return parts["p"]

    def require_token(
        token: Annotated[str | None, Header(alias="X-EOS-Deployer-Token")] = None,
    ) -> None:
        if token is None or not compare_digest(token, config.token.get_secret_value()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    @app.get("/livez", include_in_schema=False)
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/deployments",
        response_model=DeployResponse,
        dependencies=[Depends(require_token)],
    )
    async def deploy(payload: DeployRequest, request: Request) -> DeployResponse:
        manifest = payload.manifest
        source = config.templates_dir / manifest.template
        try:
            spec = load_template(source)
        except (OSError, ValueError, ValidationError):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown template") from None
        if spec.version != manifest.template_version or (
            source_hash(source) != manifest.source_hash
        ):
            raise HTTPException(status.HTTP_409_CONFLICT, "source_changed")

        def run() -> tuple[DeploymentResult, str | None]:
            p = get_parts()
            previous = p.runtime.running_container(
                manifest.slug, exclude=f"eos-app-{manifest.slug}-v{manifest.version}"
            )
            result = p.deployer.deploy(
                manifest,
                approved_hash=payload.approved_hash,
                source_dir=source,
                previous_container=previous,
            )
            return result, previous

        result, _previous = await run_in_threadpool(run)
        container = (
            f"eos-app-{manifest.slug}-v{manifest.version}"
            if result.error_code is None
            else None
        )
        return DeployResponse(
            state=result.state.value, error_code=result.error_code, container=container
        )

    @app.delete(
        "/deployments/{slug}",
        response_model=RetireResponse,
        dependencies=[Depends(require_token)],
    )
    async def retire(slug: str) -> RetireResponse:
        if not SLUG_RE.fullmatch(slug) or slug in RESERVED_SLUGS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid slug")
        removed = await run_in_threadpool(get_parts().runtime.retire, slug)
        _audit("app.retired", {"slug": slug, "containers": str(len(removed))})
        return RetireResponse(removed=removed)

    return app
