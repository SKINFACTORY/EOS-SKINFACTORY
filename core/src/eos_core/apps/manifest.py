"""Manifiesto de despliegue de apps (Fase 3).

Describe exactamente qué se desplegará. La aprobación humana queda ligada al
hash canónico de este documento: cualquier cambio produce otro hash y obliga a
aprobar de nuevo. Los ajustes de endurecimiento son ``Literal`` para que no se
puedan desactivar ni siquiera con un manifiesto válido.
"""

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

SLUG_PATTERN = r"^[a-z0-9][a-z0-9-]{1,30}[a-z0-9]$"
SHA256_PATTERN = r"^sha256:[0-9a-f]{64}$"
DATA_ROOT = "/data"
MAX_ENV_VARS = 32
MAX_VOLUMES = 4
MAX_EXTRA_REQUIREMENTS = 8

# Los secretos los genera y guarda eos-deployer; nunca viajan en el manifiesto.
_SECRET_NAME = re.compile(
    r"(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE|CREDENTIAL)", re.IGNORECASE
)
_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
_VOLUME_SUFFIX = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
_HOST_LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

_PKG_NAME = re.compile(r"^[a-z0-9]([a-z0-9._-]{0,62}[a-z0-9])?$")
_PKG_VERSION = re.compile(r"^\d{1,4}(\.\d{1,4}){0,3}([a-z]{1,3}\d{1,3})?$")
_SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")

RESERVED_SLUGS = frozenset({"eos"})
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
Sha256Ref = Annotated[str, StringConstraints(pattern=SHA256_PATTERN)]
TemplateName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,30}$")]
Semver = Annotated[str, StringConstraints(pattern=r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Resources(_Strict):
    """Límites obligatorios; no existe valor «sin límite»."""

    memory_mb: int = Field(ge=32, le=1024)
    cpus: float = Field(ge=0.1, le=2.0)
    pids: int = Field(ge=16, le=512)
    tmpfs_mb: int = Field(ge=1, le=64)


class VolumeMount(_Strict):
    """Volumen con nombre para los datos de la app (nunca bind mounts)."""

    name: str
    mount_path: str
    read_only: bool = False

    @model_validator(mode="after")
    def _check(self) -> Self:
        path = PurePosixPath(self.mount_path)
        if (
            not path.is_absolute()
            or ".." in path.parts
            or str(path) != self.mount_path
            or not (path == PurePosixPath(DATA_ROOT) or path.is_relative_to(DATA_ROOT))
        ):
            raise ValueError(f"mount_path must be {DATA_ROOT} or live under it")
        return self


class HealthCheck(_Strict):
    path: str = Field(pattern=r"^/[A-Za-z0-9/_.-]{0,63}$")
    interval_s: int = Field(ge=5, le=60)
    timeout_s: int = Field(ge=1, le=30)
    retries: int = Field(ge=1, le=10)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if ".." in self.path:
            raise ValueError("healthcheck path must not contain '..'")
        if self.timeout_s >= self.interval_s:
            raise ValueError("timeout_s must be lower than interval_s")
        return self


class ExtraRequirement(_Strict):
    """Dependencia pip adicional pedida por el usuario: versión y hashes fijos.

    Se instala con ``--require-hashes``, así que hay que declarar también las
    dependencias transitivas. Forma parte del hash que aprueba la persona.
    """

    name: str
    version: str
    hashes: list[str] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not _PKG_NAME.match(self.name):
            raise ValueError("invalid package name")
        if not _PKG_VERSION.match(self.version):
            raise ValueError("version must be an exact release (no ranges)")
        if len(set(self.hashes)) != len(self.hashes) or not all(
            _SHA256_HEX.match(h) for h in self.hashes
        ):
            raise ValueError("hashes must be unique sha256 hex digests")
        return self

    def requirements_line(self) -> str:
        hashes = " ".join(f"--hash=sha256:{h}" for h in self.hashes)
        return f"{self.name}=={self.version} {hashes}"


class DeploymentManifest(_Strict):
    schema_version: Literal[1] = 1
    slug: Slug
    template: TemplateName
    template_version: Semver
    version: int = Field(ge=1, le=1_000_000)
    source_hash: Sha256Ref
    image: str
    internal_port: int = Field(ge=1024, le=65535)
    resources: Resources
    volumes: list[VolumeMount] = Field(max_length=MAX_VOLUMES)
    extra_requirements: list[ExtraRequirement] = Field(
        default=[], max_length=MAX_EXTRA_REQUIREMENTS
    )
    # `postgres`: eos-deployer crea rol y base propios y da DATABASE_URL a la app;
    # la credencial nunca viaja en el manifiesto.
    database: Literal["none", "postgres"] = "none"
    env: dict[str, str] = Field(max_length=MAX_ENV_VARS)
    secrets: list[str] = Field(max_length=MAX_ENV_VARS)
    healthcheck: HealthCheck
    host: str = Field(max_length=253)
    # Endurecimiento fijo: el valor es parte del documento que se aprueba.
    user: Literal["10001"] = "10001"
    read_only_root: Literal[True] = True
    cap_drop: Literal["ALL"] = "ALL"
    no_new_privileges: Literal[True] = True
    network: Literal["apps_net"] = "apps_net"
    published_ports: Annotated[list[int], Field(max_length=0)] = []

    @model_validator(mode="after")
    def _slug_is_not_reserved(self) -> "DeploymentManifest":
        # `eos.yml` es la configuración del plano de control de Traefik y comparte
        # directorio con las rutas de las apps (`<slug>.yml`).
        if self.slug in RESERVED_SLUGS:
            raise ValueError("slug is reserved")
        return self

    @model_validator(mode="after")
    def _check(self) -> Self:
        expected_image = f"eos-app/{self.slug}:{self.version}"
        if self.image != expected_image:
            raise ValueError(f"image must be {expected_image}")
        self._check_host()
        self._check_volumes()
        self._check_env()
        names = [r.name.replace("_", "-").lower() for r in self.extra_requirements]
        if len(set(names)) != len(names):
            raise ValueError("extra_requirements must be unique")
        return self

    def _check_host(self) -> None:
        labels = self.host.split(".")
        if len(labels) < 2 or labels[0] != self.slug:
            raise ValueError("host must be <slug>.<domain>")
        if not all(_HOST_LABEL.match(label) for label in labels):
            raise ValueError("host is not a valid DNS name")

    def _check_volumes(self) -> None:
        paths = [v.mount_path for v in self.volumes]
        names = [v.name for v in self.volumes]
        if len(set(paths)) != len(paths) or len(set(names)) != len(names):
            raise ValueError("volumes must have unique names and paths")
        prefix = f"eos-app-{self.slug}-"
        for name in names:
            suffix = name.removeprefix(prefix)
            if not name.startswith(prefix) or not _VOLUME_SUFFIX.match(suffix):
                raise ValueError(f"volume names must be {prefix}<name>")

    def _check_env(self) -> None:
        if "DATABASE_URL" in self.env or "DATABASE_URL" in self.secrets:
            raise ValueError("DATABASE_URL is reserved for the provisioned database")
        for key, value in self.env.items():
            if not _ENV_NAME.match(key) or _SECRET_NAME.search(key):
                raise ValueError(f"env var {key!r} is not allowed in the manifest")
            if len(value) > 256 or any(c in value for c in "\x00\r\n"):
                raise ValueError(f"env var {key!r} has an invalid value")
        for name in self.secrets:
            if not _ENV_NAME.match(name):
                raise ValueError(f"secret name {name!r} is not valid")
        if len(set(self.secrets)) != len(self.secrets):
            raise ValueError("secrets must be unique")
        if set(self.secrets) & set(self.env):
            raise ValueError("a name cannot be both env and secret")

    def canonical_json(self) -> str:
        """Serialización determinista usada para el hash de aprobación."""
        data = self.model_dump(mode="json")
        if not self.extra_requirements:
            # Compatibilidad: los manifiestos anteriores conservan su hash.
            data.pop("extra_requirements")
        if self.database == "none":
            data.pop("database")
        return json.dumps(
            data,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )

    def manifest_hash(self) -> str:
        digest = hashlib.sha256(self.canonical_json().encode("ascii")).hexdigest()
        return f"sha256:{digest}"
