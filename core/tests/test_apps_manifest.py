import json
from typing import Any

import pytest
from pydantic import ValidationError

from eos_core.apps.manifest import DeploymentManifest

HASH = "sha256:" + "a" * 64


def valid() -> dict[str, Any]:
    return {
        "slug": "mi-app",
        "template": "web-login",
        "template_version": "1.0.0",
        "version": 3,
        "source_hash": HASH,
        "image": "eos-app/mi-app:3",
        "internal_port": 8000,
        "resources": {"memory_mb": 192, "cpus": 0.5, "pids": 64, "tmpfs_mb": 16},
        "volumes": [{"name": "eos-app-mi-app-data", "mount_path": "/data"}],
        "env": {"APP_DB_PATH": "/data/app.db", "APP_TITLE": "Mi app"},
        "secrets": [],
        "healthcheck": {
            "path": "/healthz",
            "interval_s": 10,
            "timeout_s": 3,
            "retries": 3,
        },
        "host": "mi-app.apps.local",
    }


def build(**changes: Any) -> DeploymentManifest:
    return DeploymentManifest.model_validate_json(json.dumps({**valid(), **changes}))


def test_valid_manifest_has_fixed_hardening() -> None:
    manifest = build()
    assert manifest.user == "10001"
    assert manifest.read_only_root is True
    assert manifest.cap_drop == "ALL"
    assert manifest.no_new_privileges is True
    assert manifest.network == "apps_net"
    assert manifest.published_ports == []


def test_hash_is_deterministic_and_ignores_key_order() -> None:
    reordered = dict(reversed(list(valid().items())))
    first = DeploymentManifest.model_validate_json(json.dumps(valid()))
    second = DeploymentManifest.model_validate_json(json.dumps(reordered))
    assert first.manifest_hash() == second.manifest_hash()
    assert first.manifest_hash().startswith("sha256:")
    assert len(first.manifest_hash()) == len("sha256:") + 64


@pytest.mark.parametrize(
    "changes",
    [
        {"version": 4, "image": "eos-app/mi-app:3"},
        {"internal_port": 8001},
        {"source_hash": "sha256:" + "b" * 64},
        {"env": {"APP_DB_PATH": "/data/other.db", "APP_TITLE": "Mi app"}},
        {"host": "mi-app.other.local"},
        {"resources": {"memory_mb": 256, "cpus": 0.5, "pids": 64, "tmpfs_mb": 16}},
        {"template_version": "1.0.1"},
    ],
)
def test_any_change_alters_the_approval_hash(changes: dict[str, Any]) -> None:
    original = build().manifest_hash()
    if "version" in changes:
        changed = build(version=4, image="eos-app/mi-app:4")
    else:
        changed = build(**changes)
    assert changed.manifest_hash() != original


@pytest.mark.parametrize(
    "slug", ["eos", "ab", "-abc", "abc-", "ABC", "a_b_c", "a" * 33, "a b"]
)
def test_invalid_slugs_are_rejected(slug: str) -> None:
    with pytest.raises(ValidationError):
        build(slug=slug, image=f"eos-app/{slug}:3", host=f"{slug}.apps.local")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("image", "eos-app/other:3"),
        ("image", "eos-app/mi-app:latest"),
        ("image", "docker.io/library/alpine:3"),
        ("source_hash", "sha256:abc"),
        ("source_hash", "md5:" + "a" * 32),
        ("host", "other.apps.local"),
        ("host", "mi-app"),
        ("host", "mi-app.apps_local"),
        ("internal_port", 80),
        ("internal_port", 70000),
        ("template_version", "1.0"),
        ("version", 0),
    ],
)
def test_invalid_fields_are_rejected(field: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        build(**{field: value})


@pytest.mark.parametrize(
    "resources",
    [
        {"memory_mb": 0, "cpus": 0.5, "pids": 64, "tmpfs_mb": 16},
        {"memory_mb": 4096, "cpus": 0.5, "pids": 64, "tmpfs_mb": 16},
        {"memory_mb": 192, "cpus": 0, "pids": 64, "tmpfs_mb": 16},
        {"memory_mb": 192, "cpus": 8, "pids": 64, "tmpfs_mb": 16},
        {"memory_mb": 192, "cpus": 0.5, "pids": 100000, "tmpfs_mb": 16},
        {"memory_mb": 192, "cpus": 0.5, "pids": 64, "tmpfs_mb": 512},
        {"memory_mb": 192, "cpus": 0.5, "pids": 64},
    ],
)
def test_resource_limits_are_mandatory_and_bounded(resources: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        build(resources=resources)


@pytest.mark.parametrize(
    "override",
    [
        {"user": "0"},
        {"user": "root"},
        {"read_only_root": False},
        {"cap_drop": "NONE"},
        {"no_new_privileges": False},
        {"network": "host"},
        {"network": "bridge"},
        {"published_ports": [8000]},
        {"privileged": True},
        {"extra": "field"},
    ],
)
def test_hardening_cannot_be_weakened(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        build(**override)


@pytest.mark.parametrize(
    "mount",
    [
        {"name": "eos-app-mi-app-data", "mount_path": "/"},
        {"name": "eos-app-mi-app-data", "mount_path": "/etc"},
        {"name": "eos-app-mi-app-data", "mount_path": "/var/run/docker.sock"},
        {"name": "eos-app-mi-app-data", "mount_path": "/data/../etc"},
        {"name": "eos-app-mi-app-data", "mount_path": "/data/"},
        {"name": "eos-app-mi-app-data", "mount_path": "data"},
        {"name": "eos-app-mi-app-data", "mount_path": "/database"},
        {"name": "/host/path", "mount_path": "/data"},
        {"name": "eos-app-other-data", "mount_path": "/data"},
        {"name": "eos-app-mi-app-", "mount_path": "/data"},
        {"name": "data", "mount_path": "/data"},
    ],
)
def test_volumes_must_be_named_and_under_data(mount: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        build(volumes=[mount])


def test_duplicate_volumes_are_rejected() -> None:
    mount = {"name": "eos-app-mi-app-data", "mount_path": "/data"}
    with pytest.raises(ValidationError):
        build(volumes=[mount, mount])
    with pytest.raises(ValidationError):
        build(volumes=[mount, {**mount, "name": "eos-app-mi-app-more"}])


def test_nested_data_volume_is_allowed() -> None:
    manifest = build(
        volumes=[{"name": "eos-app-mi-app-uploads", "mount_path": "/data/uploads"}]
    )
    assert manifest.volumes[0].mount_path == "/data/uploads"


@pytest.mark.parametrize(
    "env",
    [
        {"DB_PASSWORD": "x"},
        {"SECRET_KEY": "x"},
        {"API_TOKEN": "x"},
        {"openai_api_key": "x"},
        {"lower": "x"},
        {"1BAD": "x"},
        {"A": "line\nbreak"},
        {"A": "nul\x00byte"},
        {"A": "x" * 257},
    ],
)
def test_env_rejects_secrets_and_bad_values(env: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        build(env=env)


def test_env_and_secret_limits() -> None:
    with pytest.raises(ValidationError):
        build(env={f"V{i}": "x" for i in range(33)})
    with pytest.raises(ValidationError):
        build(secrets=["SESSION_KEY", "SESSION_KEY"])
    with pytest.raises(ValidationError):
        build(env={"SESSION_KEY": "x"}, secrets=["SESSION_KEY"])
    assert build(secrets=["SESSION_KEY"]).secrets == ["SESSION_KEY"]


@pytest.mark.parametrize(
    "healthcheck",
    [
        {"path": "healthz", "interval_s": 10, "timeout_s": 3, "retries": 3},
        {"path": "/../etc", "interval_s": 10, "timeout_s": 3, "retries": 3},
        {"path": "/health?x=1", "interval_s": 10, "timeout_s": 3, "retries": 3},
        {"path": "/healthz", "interval_s": 10, "timeout_s": 10, "retries": 3},
        {"path": "/healthz", "interval_s": 1, "timeout_s": 1, "retries": 3},
        {"path": "/healthz", "interval_s": 10, "timeout_s": 3, "retries": 0},
    ],
)
def test_healthcheck_is_validated(healthcheck: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        build(healthcheck=healthcheck)


def test_manifest_is_immutable() -> None:
    manifest = build()
    with pytest.raises(ValidationError):
        manifest.slug = "otra"  # type: ignore[misc]


def test_roundtrip_through_stored_json_keeps_the_hash() -> None:
    manifest = build()
    stored = manifest.model_dump_json()
    assert DeploymentManifest.model_validate_json(stored).manifest_hash() == (
        manifest.manifest_hash()
    )
