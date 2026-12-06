"""Trabajo de clúster: tipado, sin shell libre y con hash de aprobación."""

import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Tipos de trabajo vetados; cada uno se traduce a un comando fijo en el backend.
ALLOWED_KINDS = frozenset({"llm_batch", "embed_documents", "benchmark"})

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
_REL_PATH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")

MAX_CPUS = 64
MAX_MEMORY_GB = 512
MAX_GPUS = 8
MAX_WALLTIME_MIN = 24 * 60


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class JobResources(_Strict):
    cpus: int = Field(ge=1, le=MAX_CPUS)
    memory_gb: int = Field(ge=1, le=MAX_MEMORY_GB)
    gpus: int = Field(default=0, ge=0, le=MAX_GPUS)
    walltime_min: int = Field(ge=1, le=MAX_WALLTIME_MIN)


def _check_path(value: str) -> str:
    if not _REL_PATH.match(value) or ".." in value.split("/") or "//" in value:
        raise ValueError("path must be a relative path without '..'")
    return value


class ClusterJob(_Strict):
    """Lo que la persona aprueba: tipo vetado, entradas/salidas y recursos."""

    job_id: str
    kind: Literal["llm_batch", "embed_documents", "benchmark"]
    input_path: str
    output_path: str
    resources: JobResources

    def model_post_init(self, _context: object) -> None:
        if not _ID.match(self.job_id):
            raise ValueError("invalid job_id")
        _check_path(self.input_path)
        _check_path(self.output_path)
        if self.input_path == self.output_path:
            raise ValueError("input and output paths must differ")

    def canonical_json(self) -> str:
        return json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )

    def job_hash(self) -> str:
        digest = hashlib.sha256(self.canonical_json().encode("ascii")).hexdigest()
        return f"sha256:{digest}"
