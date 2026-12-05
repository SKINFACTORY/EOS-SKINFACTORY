from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from eos_core.apps.manifest import DeploymentManifest
from eos_core.apps.templates import load_template, manifest_from_template, source_hash
from eos_deployer.api import DeployerSettings, create_app

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
TOKEN = "t" * 24


class FakeRuntime:
    def __init__(self, *, healthy: bool = True, previous: str | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.healthy = healthy
        self.previous = previous

    def running_memory_mb(self) -> int:
        return 0

    def build_image(self, context: Path, tag: str) -> None:
        self.calls.append(("build", tag))

    def start(self, spec: Any) -> None:
        self.calls.append(("start", spec.name))

    def wait_healthy(self, name: str, timeout_s: int) -> bool:
        return self.healthy

    def switch_route(self, manifest: DeploymentManifest, container: str) -> None:
        self.calls.append(("route", container))

    def stop_and_remove(self, name: str) -> None:
        self.calls.append(("stop", name))

    def retire(self, slug: str) -> list[str]:
        self.calls.append(("retire", slug))
        return [f"eos-app-{slug}-v1"]

    def running_container(self, slug: str, *, exclude: str | None = None) -> str | None:
        return self.previous


def make_manifest(version: int = 2) -> DeploymentManifest:
    source = TEMPLATES / "web-login"
    return manifest_from_template(
        load_template(source),
        slug="mi-app",
        version=version,
        domain="apps.local",
        source=source_hash(source),
        params={"cookie_secure": "false"},
    )


def client(runtime: FakeRuntime) -> TestClient:
    settings = DeployerSettings(
        token=TOKEN,  # type: ignore[arg-type]
        templates_dir=TEMPLATES,
        routes_dir=Path("/unused"),
    )
    return TestClient(create_app(settings, runtime_factory=lambda _s: runtime))


def body(manifest: DeploymentManifest, approved: str | None = None) -> dict[str, Any]:
    return {
        "manifest": manifest.model_dump(mode="json"),
        "approved_hash": approved or manifest.manifest_hash(),
    }


def headers(token: str = TOKEN) -> dict[str, str]:
    return {"X-EOS-Deployer-Token": token}


def test_requires_token() -> None:
    http = client(FakeRuntime())
    response = http.post("/deployments", json=body(make_manifest()))
    assert response.status_code == 401
    bad = http.post("/deployments", json=body(make_manifest()), headers=headers("x"))
    assert bad.status_code == 401


def test_refuses_to_start_without_token() -> None:
    with pytest.raises(RuntimeError):
        create_app(DeployerSettings(token=""))  # type: ignore[arg-type]


def test_deploys_approved_manifest_and_stops_previous() -> None:
    runtime = FakeRuntime(previous="eos-app-mi-app-v1")
    response = client(runtime).post(
        "/deployments", json=body(make_manifest()), headers=headers()
    )
    assert response.status_code == 200
    assert response.json() == {
        "state": "LIVE",
        "error_code": None,
        "container": "eos-app-mi-app-v2",
    }
    assert ("stop", "eos-app-mi-app-v1") in runtime.calls


def test_rejects_hash_not_approved() -> None:
    runtime = FakeRuntime()
    response = client(runtime).post(
        "/deployments",
        json=body(make_manifest(), approved="sha256:" + "0" * 64),
        headers=headers(),
    )
    assert response.json()["state"] == "FAILED"
    assert response.json()["error_code"] == "manifest_changed_after_approval"
    assert runtime.calls == []


def test_unhealthy_release_is_reported_failed() -> None:
    response = client(FakeRuntime(healthy=False)).post(
        "/deployments", json=body(make_manifest()), headers=headers()
    )
    assert response.json()["error_code"] == "healthcheck_failed"
    assert response.json()["container"] is None


def test_source_changed_is_conflict() -> None:
    manifest = make_manifest().model_copy(update={"source_hash": "sha256:" + "1" * 64})
    response = client(FakeRuntime()).post(
        "/deployments", json=body(manifest), headers=headers()
    )
    assert response.status_code == 409


def test_unknown_template_is_404() -> None:
    manifest = make_manifest().model_copy(update={"template": "nope"})
    response = client(FakeRuntime()).post(
        "/deployments", json=body(manifest), headers=headers()
    )
    assert response.status_code == 404


def test_retire_requires_token_and_a_valid_slug() -> None:
    runtime = FakeRuntime()
    api = client(runtime)
    assert api.delete("/deployments/mi-app").status_code == 401
    assert api.delete("/deployments/eos", headers=headers()).status_code == 422
    assert api.delete("/deployments/Mala_Slug", headers=headers()).status_code == 422
    assert not [c for c in runtime.calls if c[0] == "retire"]


def test_retire_removes_containers_of_the_slug() -> None:
    runtime = FakeRuntime()
    response = client(runtime).delete("/deployments/mi-app", headers=headers())
    assert response.status_code == 200
    assert response.json() == {"removed": ["eos-app-mi-app-v1"]}
    assert ("retire", "mi-app") in runtime.calls
