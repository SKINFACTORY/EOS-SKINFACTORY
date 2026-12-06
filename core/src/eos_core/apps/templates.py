"""Plantillas de apps (Fase 3): metadatos, hash del código y manifiesto.

Una plantilla es un directorio del repositorio con un ``template.json``. Los
parámetros del usuario se convierten en variables de entorno validadas; nunca
cambian el ``Dockerfile`` ni las dependencias, que salen de la plantilla.
"""

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from eos_core.apps.manifest import (
    DeploymentManifest,
    ExtraRequirement,
    HealthCheck,
    Resources,
    Semver,
    TemplateName,
)

TEMPLATE_FILE = "template.json"
_IGNORED_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
_IGNORED_SUFFIXES = {".pyc", ".pyo"}
_ENV_NAME = r"^[A-Z][A-Z0-9_]{0,63}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ParameterSpec(_Strict):
    env: Annotated[str, StringConstraints(pattern=_ENV_NAME)]
    default: str
    max_length: int = Field(ge=1, le=256)
    pattern: str | None = None


class VolumeSpec(_Strict):
    suffix: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,30}$")]
    mount_path: str


class TemplateSpec(_Strict):
    name: TemplateName
    version: Semver
    description: str = Field(max_length=200)
    internal_port: int
    healthcheck: HealthCheck
    resources: Resources
    volumes: list[VolumeSpec]
    env: dict[str, str]
    secrets: list[str]
    parameters: dict[str, ParameterSpec]
    # La plantilla sabe leer DATABASE_URL (PostgreSQL por app).
    supports_database: bool = False


def load_template(directory: Path) -> TemplateSpec:
    raw = (directory / TEMPLATE_FILE).read_text(encoding="utf-8")
    spec = TemplateSpec.model_validate(json.loads(raw))
    if spec.name != directory.name:
        raise ValueError("template name must match its directory name")
    return spec


def source_hash(directory: Path) -> str:
    """Hash determinista del árbol de la plantilla (rutas y contenidos)."""
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        relative = path.relative_to(directory)
        if (
            set(relative.parts) & _IGNORED_DIRS
            or path.suffix in _IGNORED_SUFFIXES
            or path.is_dir()
        ):
            continue
        if path.is_symlink():
            raise ValueError(f"symlinks are not allowed in templates: {relative}")
        content = hashlib.sha256(path.read_bytes()).hexdigest()
        digest.update(f"{relative.as_posix()}\0{content}\n".encode())
    return f"sha256:{digest.hexdigest()}"


def manifest_from_template(
    spec: TemplateSpec,
    *,
    slug: str,
    version: int,
    domain: str,
    source: str,
    params: Mapping[str, str] | None = None,
    extra_requirements: Sequence[ExtraRequirement] = (),
    database: Literal["none", "postgres"] = "none",
) -> DeploymentManifest:
    """Construye el manifiesto de una release; los parámetros son opcionales."""
    if database != "none" and not spec.supports_database:
        raise ValueError("template does not support a database")
    values = _resolve_parameters(spec, params or {})
    env = {**spec.env, **{spec.parameters[k].env: v for k, v in values.items()}}
    return DeploymentManifest.model_validate(
        {
            "slug": slug,
            "template": spec.name,
            "template_version": spec.version,
            "version": version,
            "source_hash": source,
            "image": f"eos-app/{slug}:{version}",
            "internal_port": spec.internal_port,
            "resources": spec.resources.model_dump(),
            "volumes": [
                {"name": f"eos-app-{slug}-{v.suffix}", "mount_path": v.mount_path}
                for v in spec.volumes
            ],
            "extra_requirements": [r.model_dump() for r in extra_requirements],
            "database": database,
            "env": env,
            "secrets": spec.secrets,
            "healthcheck": spec.healthcheck.model_dump(),
            "host": f"{slug}.{domain}",
        },
        strict=False,
    )


def _resolve_parameters(
    spec: TemplateSpec, params: Mapping[str, str]
) -> dict[str, str]:
    unknown = set(params) - set(spec.parameters)
    if unknown:
        raise ValueError(f"unknown parameters: {sorted(unknown)}")
    values: dict[str, str] = {}
    for name, definition in spec.parameters.items():
        value = params.get(name, definition.default)
        if len(value) > definition.max_length or not value.strip():
            raise ValueError(f"parameter {name!r} has an invalid length")
        if definition.pattern and not re.fullmatch(definition.pattern, value):
            raise ValueError(f"parameter {name!r} has an invalid format")
        values[name] = value
    return values
