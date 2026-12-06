"""Contexto de build de una release: plantilla + dependencias extra aprobadas."""

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from eos_core.apps.manifest import DeploymentManifest

EXTRA_FILE = "requirements-extra.txt"


@contextmanager
def build_context(source_dir: Path, manifest: DeploymentManifest) -> Iterator[Path]:
    """Sin extras usa la plantilla tal cual; con extras, una copia temporal.

    El fichero se genera solo desde el manifiesto aprobado, nunca desde texto libre.
    """
    if not manifest.extra_requirements:
        yield source_dir
        return
    with tempfile.TemporaryDirectory(prefix="eos-build-") as tmp:
        context = Path(tmp) / "ctx"
        shutil.copytree(source_dir, context, symlinks=False)
        lines = [r.requirements_line() for r in manifest.extra_requirements]
        (context / EXTRA_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
        yield context
