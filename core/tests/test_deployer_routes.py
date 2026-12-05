import json
from pathlib import Path

from eos_core.apps.manifest import DeploymentManifest
from eos_deployer.routes import APP_ROUTER_PRIORITY, render_route, write_route

HASH = "sha256:" + "a" * 64


def manifest(slug: str = "mi-app") -> DeploymentManifest:
    return DeploymentManifest.model_validate(
        {
            "slug": slug,
            "template": "web-login",
            "template_version": "1.0.0",
            "version": 1,
            "source_hash": HASH,
            "image": f"eos-app/{slug}:1",
            "internal_port": 8000,
            "resources": {"memory_mb": 192, "cpus": 0.5, "pids": 64, "tmpfs_mb": 16},
            "volumes": [],
            "env": {},
            "secrets": [],
            "healthcheck": {
                "path": "/healthz",
                "interval_s": 10,
                "timeout_s": 3,
                "retries": 3,
            },
            "host": f"{slug}.apps.local",
        },
        strict=False,
    )


def test_route_matches_by_host_and_points_at_the_container() -> None:
    document = json.loads(render_route(manifest(), "eos-app-mi-app-v1"))
    router = document["http"]["routers"]["app-mi-app"]
    service = document["http"]["services"]["app-mi-app"]
    assert router["rule"] == "Host(`mi-app.apps.local`)"
    assert router["entryPoints"] == ["web"]
    assert router["service"] == "app-mi-app"
    assert service["loadBalancer"]["servers"] == [
        {"url": "http://eos-app-mi-app-v1:8000"}
    ]


def test_app_routers_outrank_the_control_plane_routers() -> None:
    # /api/actions tiene prioridad 200, /api 100 y el panel 1; ninguna filtra
    # por host y interceptarían /api/... de la app si ganaran.
    assert APP_ROUTER_PRIORITY > 200
    router = json.loads(render_route(manifest(), "c"))["http"]["routers"]["app-mi-app"]
    assert router["priority"] == APP_ROUTER_PRIORITY


def test_write_route_is_atomic_and_replaces_the_previous_release(
    tmp_path: Path,
) -> None:
    write_route(tmp_path, manifest(), "eos-app-mi-app-v1")
    target = write_route(tmp_path, manifest(), "eos-app-mi-app-v2")
    assert target == tmp_path / "mi-app.yml"
    assert "eos-app-mi-app-v2" in target.read_text()
    assert "eos-app-mi-app-v1" not in target.read_text()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["mi-app.yml"]


def test_each_app_gets_its_own_file(tmp_path: Path) -> None:
    write_route(tmp_path, manifest("app-uno"), "c1")
    write_route(tmp_path, manifest("app-dos"), "c2")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["app-dos.yml", "app-uno.yml"]
