"""Configuración del contenedor de una app, derivada solo del manifiesto.

Es la única vía hacia ``containers/create`` (ADR-0003). El proxy de socket no
inspecciona el cuerpo de las peticiones, así que aquí se garantiza que nunca
hay bind mounts, ``privileged`` ni puertos publicados.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict

from eos_core.apps.manifest import DeploymentManifest

APP_LABEL = "eos.app"


class ContainerSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    image: str
    user: str
    read_only: bool
    cap_drop: list[str]
    security_opt: list[str]
    network: str
    mem_limit: str
    memswap_limit: str
    nano_cpus: int
    pids_limit: int
    tmpfs: dict[str, str]
    volumes: dict[str, dict[str, str]]
    environment: dict[str, str]
    labels: dict[str, str]
    healthcheck: dict[str, Any]
    restart_policy: dict[str, str]

    def to_docker_kwargs(self) -> dict[str, Any]:
        """Argumentos para ``containers.create``; nunca incluye ports ni privileged."""
        return {
            "name": self.name,
            "image": self.image,
            "user": self.user,
            "read_only": self.read_only,
            "cap_drop": self.cap_drop,
            "security_opt": self.security_opt,
            "network": self.network,
            "mem_limit": self.mem_limit,
            "memswap_limit": self.memswap_limit,
            "nano_cpus": self.nano_cpus,
            "pids_limit": self.pids_limit,
            "tmpfs": self.tmpfs,
            "volumes": self.volumes,
            "environment": self.environment,
            "labels": self.labels,
            "healthcheck": self.healthcheck,
            "restart_policy": self.restart_policy,
            "privileged": False,
            "detach": True,
        }


def container_name(manifest: DeploymentManifest) -> str:
    return f"eos-app-{manifest.slug}-v{manifest.version}"


def build_spec(
    manifest: DeploymentManifest, *, database_url: str | None = None
) -> ContainerSpec:
    if manifest.secrets:
        raise ValueError("secrets are not supported yet")
    if (manifest.database == "postgres") != (database_url is not None):
        raise ValueError("database_url must match manifest.database")
    resources = manifest.resources
    hc = manifest.healthcheck
    port = manifest.internal_port
    probe = (
        "import urllib.request,sys;"
        f"urllib.request.urlopen('http://127.0.0.1:{port}{hc.path}',timeout={hc.timeout_s})"
    )
    return ContainerSpec(
        name=container_name(manifest),
        image=manifest.image,
        user=manifest.user,
        read_only=manifest.read_only_root,
        cap_drop=[manifest.cap_drop],
        security_opt=["no-new-privileges:true"],
        network=manifest.network,
        mem_limit=f"{resources.memory_mb}m",
        memswap_limit=f"{resources.memory_mb}m",
        nano_cpus=int(resources.cpus * 1_000_000_000),
        pids_limit=resources.pids,
        tmpfs={"/tmp": f"rw,noexec,nosuid,nodev,size={resources.tmpfs_mb}m"},
        volumes={
            v.name: {"bind": v.mount_path, "mode": "ro" if v.read_only else "rw"}
            for v in manifest.volumes
        },
        environment={
            **manifest.env,
            **({"DATABASE_URL": database_url} if database_url else {}),
        },
        labels={
            APP_LABEL: manifest.slug,
            "eos.version": str(manifest.version),
            "eos.manifest_hash": manifest.manifest_hash(),
        },
        healthcheck={
            "test": ["CMD", "python", "-c", probe],
            "interval": hc.interval_s * 1_000_000_000,
            "timeout": hc.timeout_s * 1_000_000_000,
            "retries": hc.retries,
        },
        restart_policy={"Name": "unless-stopped"},
    )
