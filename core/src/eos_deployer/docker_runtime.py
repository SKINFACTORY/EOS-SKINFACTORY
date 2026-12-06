"""Adaptador de ``Runtime`` contra el daemon de Docker (o su proxy de socket).

Solo toca recursos con la etiqueta ``eos.app``. Nunca borra volúmenes con
nombre: los datos de las apps sobreviven a despliegues y rollbacks.
"""

import time
from pathlib import Path
from typing import Any

from eos_core.apps.manifest import DeploymentManifest
from eos_deployer.routes import remove_route, write_route
from eos_deployer.spec import APP_LABEL, ContainerSpec

APPS_NETWORK = "apps_net"
_MIB = 1024 * 1024


class ForeignResourceError(Exception):
    """Se intentó actuar sobre un recurso que no gestiona eos-deployer."""


class DockerRuntime:
    def __init__(
        self,
        client: Any,
        *,
        routes_dir: Path,
        poll_interval_s: float = 1.0,
        build_network: str = "",
        build_args: dict[str, str] | None = None,
    ) -> None:
        self._client = client
        self._routes_dir = routes_dir
        self._poll_interval_s = poll_interval_s
        self._build_network = build_network
        self._build_args = dict(build_args or {})
        self.last_failure = ""

    def ensure_network(self) -> None:
        """Red de las apps: interna, sin salida a internet."""
        if self._client.networks.list(names=[APPS_NETWORK]):
            return
        self._client.networks.create(
            APPS_NETWORK, driver="bridge", internal=True, labels={APP_LABEL: "network"}
        )

    def running_memory_mb(self) -> int:
        total = 0
        for container in self._client.containers.list(filters={"label": APP_LABEL}):
            inspected = self._client.api.inspect_container(container.id)
            total += int(inspected["HostConfig"]["Memory"]) // _MIB
        return total

    def build_image(self, context: Path, tag: str) -> None:
        if not context.is_dir():
            raise FileNotFoundError(f"build context not found: {context}")
        slug = tag.rsplit("/", 1)[-1].split(":", 1)[0]
        extra: dict[str, Any] = {}
        if self._build_network:
            # Red dedicada de la build (p. ej. interna, solo con el espejo de PyPI).
            extra["network_mode"] = self._build_network
        if self._build_args:
            extra["buildargs"] = self._build_args
        self._client.images.build(
            path=str(context),
            tag=tag,
            rm=True,
            forcerm=True,
            labels={APP_LABEL: slug},
            **extra,
        )

    def start(self, spec: ContainerSpec) -> None:
        slug = spec.labels[APP_LABEL]
        self.ensure_network()
        for volume in spec.volumes:
            self._client.volumes.create(name=volume, labels={APP_LABEL: slug})
        kwargs = spec.to_docker_kwargs()
        kwargs.pop("detach")
        container = self._client.containers.create(**kwargs)
        container.start()

    def wait_healthy(self, name: str, timeout_s: int) -> bool:
        self.last_failure = ""
        state: dict[str, Any] = {}
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            state = self._client.api.inspect_container(name)["State"]
            if not state.get("Running"):
                self.last_failure = self._diagnostics(name, state)
                return False
            status = state.get("Health", {}).get("Status")
            if status == "healthy":
                return True
            if status == "unhealthy":
                self.last_failure = self._diagnostics(name, state)
                return False
            time.sleep(self._poll_interval_s)
        self.last_failure = self._diagnostics(name, state)
        return False

    def _diagnostics(self, name: str, state: dict[str, Any]) -> str:
        """Estado, log de salud y cola de logs del contenedor (solo para depurar)."""
        health = state.get("Health", {}).get("Log", [])[-2:]
        try:
            logs = self._client.api.logs(name, tail=20).decode(errors="replace")
        except Exception as error:  # noqa: BLE001
            logs = f"<sin logs: {error}>"
        summary = {
            k: state.get(k) for k in ("Status", "ExitCode", "Error", "OOMKilled")
        }
        return f"state={summary} health={health} logs={logs!r}"

    def switch_route(self, manifest: DeploymentManifest, container: str) -> None:
        write_route(self._routes_dir, manifest, container)

    def running_container(self, slug: str, *, exclude: str | None = None) -> str | None:
        """Contenedor en marcha de la app (release anterior), si existe."""
        for container in self._client.containers.list(
            filters={"label": f"{APP_LABEL}={slug}"}
        ):
            if container.name != exclude:
                return str(container.name)
        return None

    def stop_and_remove(self, name: str) -> None:
        container = self._client.containers.get(name)
        if APP_LABEL not in (container.labels or {}):
            raise ForeignResourceError(name)
        container.stop(timeout=10)
        # v=False: no se eliminan volúmenes asociados al contenedor.
        container.remove(v=False)

    def retire(self, slug: str) -> list[str]:
        """Quita contenedores y ruta de la app; conserva los volúmenes."""
        removed: list[str] = []
        for container in self._client.containers.list(
            all=True, filters={"label": f"{APP_LABEL}={slug}"}
        ):
            name = str(container.name)
            self.stop_and_remove(name)
            removed.append(name)
        remove_route(self._routes_dir, slug)
        return removed
