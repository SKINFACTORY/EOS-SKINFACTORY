"""Flujo de despliegue blue-green contra una interfaz de runtime.

El adaptador real contra el proxy de socket Docker queda pendiente del ADR-0003;
aquí solo hay lógica verificable sin Docker.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from eos_core.apps.manifest import DeploymentManifest
from eos_deployer.context import build_context
from eos_deployer.database import AppDatabases
from eos_deployer.policy import (
    DeploymentState,
    PolicyError,
    check_approval,
    check_memory_budget,
    check_transition,
)
from eos_deployer.spec import ContainerSpec, build_spec

AuditSink = Callable[[str, dict[str, str]], None]


class Runtime(Protocol):
    def running_memory_mb(self) -> int: ...

    def build_image(self, context: Path, tag: str) -> None: ...

    def start(self, spec: ContainerSpec) -> None: ...

    def wait_healthy(self, name: str, timeout_s: int) -> bool: ...

    def switch_route(self, manifest: DeploymentManifest, container: str) -> None: ...

    def stop_and_remove(self, name: str) -> None: ...


@dataclass(frozen=True)
class DeploymentResult:
    state: DeploymentState
    error_code: str | None = None


class Deployer:
    def __init__(
        self,
        runtime: Runtime,
        *,
        max_total_memory_mb: int,
        audit: AuditSink,
        health_timeout_s: int = 60,
        drain_s: float = 0.0,
        databases: AppDatabases | None = None,
    ) -> None:
        self._runtime = runtime
        self._max_total_memory_mb = max_total_memory_mb
        self._audit = audit
        self._health_timeout_s = health_timeout_s
        # Traefik recarga las rutas de forma asíncrona: se espera antes de parar la
        # release anterior para no devolver 502 a peticiones en vuelo.
        self._drain_s = drain_s
        self._databases = databases

    def deploy(
        self,
        manifest: DeploymentManifest,
        *,
        approved_hash: str | None,
        source_dir: Path,
        previous_container: str | None = None,
    ) -> DeploymentResult:
        """Despliega una release aprobada; nunca actúa sin aprobación válida."""
        manifest_hash = manifest.manifest_hash()
        state = DeploymentState.PENDING_APPROVAL
        try:
            check_approval(manifest, approved_hash)
            if manifest.secrets:
                raise ValueError("secrets are not supported yet")
            check_memory_budget(
                manifest, self._runtime.running_memory_mb(), self._max_total_memory_mb
            )
            database_url = self._provision_database(manifest)
            spec = build_spec(manifest, database_url=database_url)
        except PolicyError as exc:
            return self._fail(manifest, state, exc.code)
        except ValueError:
            return self._fail(manifest, state, "invalid_manifest")

        state = self._move(manifest, state, DeploymentState.APPROVED)
        state = self._move(manifest, state, DeploymentState.BUILDING)
        try:
            with build_context(source_dir, manifest) as context:
                self._runtime.build_image(context, manifest.image)
        except Exception:
            return self._fail(manifest, state, "build_failed")

        state = self._move(manifest, state, DeploymentState.STARTING)
        try:
            self._runtime.start(spec)
            healthy = self._runtime.wait_healthy(spec.name, self._health_timeout_s)
        except Exception:
            self._cleanup(spec.name)
            return self._fail(manifest, state, "start_failed")
        if not healthy:
            self._cleanup(spec.name)
            return self._fail(manifest, state, "healthcheck_failed")

        try:
            self._runtime.switch_route(manifest, spec.name)
        except Exception:
            self._cleanup(spec.name)
            return self._fail(manifest, state, "route_failed")
        state = self._move(manifest, state, DeploymentState.LIVE)
        # Solo ahora se para la release anterior: ante fallo antes de este punto
        # la anterior sigue sirviendo. Los volúmenes de datos no se tocan.
        if previous_container and previous_container != spec.name:
            if self._drain_s > 0:
                time.sleep(self._drain_s)
            self._cleanup(previous_container)
        self._audit("deployment.live", {"slug": manifest.slug, "hash": manifest_hash})
        return DeploymentResult(DeploymentState.LIVE)

    def _move(
        self,
        manifest: DeploymentManifest,
        current: DeploymentState,
        new: DeploymentState,
    ) -> DeploymentState:
        check_transition(current, new)
        self._audit(
            "deployment.transition",
            {
                "slug": manifest.slug,
                "from": current.value,
                "to": new.value,
                "hash": manifest.manifest_hash(),
            },
        )
        return new

    def _provision_database(self, manifest: DeploymentManifest) -> str | None:
        if manifest.database == "none":
            return None
        if self._databases is None:
            raise PolicyError("database_unavailable")
        try:
            return self._databases.ensure(manifest.slug)
        except Exception as exc:
            raise PolicyError("database_unavailable") from exc

    def _fail(
        self, manifest: DeploymentManifest, state: DeploymentState, code: str
    ) -> DeploymentResult:
        self._audit(
            "deployment.failed",
            {
                "slug": manifest.slug,
                "from": state.value,
                "error": code,
                "hash": manifest.manifest_hash(),
            },
        )
        return DeploymentResult(DeploymentState.FAILED, code)

    def _cleanup(self, name: str) -> None:
        try:
            self._runtime.stop_and_remove(name)
        except Exception:  # noqa: BLE001
            self._audit("deployment.cleanup_failed", {"container": name})
