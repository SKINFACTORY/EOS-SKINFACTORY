"""Rutas de Traefik por app (proveedor ``directory``, un archivo por app)."""

import json
import os
from pathlib import Path

from eos_core.apps.manifest import DeploymentManifest

ENTRY_POINT = "web"
# Debe ganar a los routers del panel, la API y /api/actions (prioridad 200):
# la regla de una app es por host, pero esas reglas no filtran por host y
# interceptarían /api/... de la app.
APP_ROUTER_PRIORITY = 1000


def render_route(manifest: DeploymentManifest, container: str) -> str:
    """JSON válido como YAML; todos los valores salen del manifiesto validado."""
    name = f"app-{manifest.slug}"
    document = {
        "http": {
            "routers": {
                name: {
                    "rule": f"Host(`{manifest.host}`)",
                    "entryPoints": [ENTRY_POINT],
                    "service": name,
                    "priority": APP_ROUTER_PRIORITY,
                }
            },
            "services": {
                name: {
                    "loadBalancer": {
                        "servers": [
                            {"url": f"http://{container}:{manifest.internal_port}"}
                        ]
                    }
                }
            },
        }
    }
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


def write_route(routes_dir: Path, manifest: DeploymentManifest, container: str) -> Path:
    """Escritura atómica: Traefik nunca lee un archivo a medias."""
    target = routes_dir / f"{manifest.slug}.yml"
    temporary = routes_dir / f".{manifest.slug}.tmp"
    temporary.write_text(render_route(manifest, container), encoding="utf-8")
    os.replace(temporary, target)
    return target


def remove_route(routes_dir: Path, slug: str) -> None:
    """Quita la ruta de una app (solo ``<slug>.yml``; nunca eos.yml)."""
    if slug == "eos":
        raise ValueError("slug is reserved")
    (routes_dir / f"{slug}.yml").unlink(missing_ok=True)
