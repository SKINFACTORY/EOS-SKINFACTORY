"""Despliegue de extremo a extremo contra un daemon Docker real.

No necesita registro de imágenes: la base se construye con el propio intérprete
de Python del test. Se omite si no hay daemon.
"""

import io
import os
import subprocess
import sys
import sysconfig
import tarfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from eos_core.apps.manifest import DeploymentManifest
from eos_deployer.docker_runtime import (
    APPS_NETWORK,
    DockerRuntime,
    ForeignResourceError,
)
from eos_deployer.policy import DeploymentState
from eos_deployer.service import Deployer

docker = pytest.importorskip("docker")

BASE_TAG = "eos-itest-base:latest"
SLUG = "itest-app"
SERVER = """\
import http.server, os
with open("/data/starts", "a") as f:
    f.write("start\\n")
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/healthz" else 404)
        self.end_headers()
        self.wfile.write(b"ok")
    def log_message(self, *a):
        pass
http.server.ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
"""


def _shared_libraries(binary: str) -> list[str]:
    result = subprocess.run(  # noqa: S603
        ["ldd", binary], capture_output=True, text=True, check=False
    )
    output = result.stdout
    paths = []
    for line in output.splitlines():
        for token in line.split():
            if token.startswith("/") and os.path.exists(token):
                paths.append(token)
    return paths


_SKIPPED_PARTS = {
    "site-packages",
    "test",
    "tests",
    "idlelib",
    "tkinter",
    "turtledemo",
    "lib2to3",
    "ensurepip",
    "pydoc_data",
    "__pycache__",
    "config-3.12-x86_64-linux-gnu",
}


def _keep_stdlib_file(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    return None if _SKIPPED_PARTS & set(info.name.split("/")) else info


def _base_rootfs(destination: Path) -> None:
    """Rootfs mínimo con el Python del test, en las mismas rutas absolutas."""
    interpreter = os.path.realpath(sys.executable)
    stdlib = sysconfig.get_path("stdlib")
    with tarfile.open(destination, "w", dereference=True) as tar:
        for directory, uid in (("tmp", 0), ("data", 10001), ("usr", 0), ("usr/bin", 0)):
            info = tarfile.TarInfo(directory)
            info.type, info.mode, info.uid, info.gid = tarfile.DIRTYPE, 0o777, uid, uid
            tar.addfile(info)
        link = tarfile.TarInfo("usr/bin/python")
        link.type, link.linkname, link.mode = tarfile.SYMTYPE, interpreter, 0o755
        tar.addfile(link)
        extensions = [
            str(p) for p in Path(stdlib, "lib-dynload").glob("*.so")
        ]  # p.ej. zlib necesita libz.so.1
        libraries = {
            lib
            for binary in (interpreter, *extensions)
            for lib in _shared_libraries(binary)
        }
        for path in {interpreter, *libraries}:
            tar.add(path, arcname=path.lstrip("/"), recursive=False)
        tar.add(stdlib, arcname=stdlib.lstrip("/"), filter=_keep_stdlib_file)


@pytest.fixture(scope="module")
def client() -> Iterator[Any]:
    try:
        connection = docker.from_env()
        connection.ping()
    except Exception:  # noqa: BLE001
        if os.environ.get("EOS_REQUIRE_DOCKER"):
            pytest.fail("EOS_REQUIRE_DOCKER is set but no Docker daemon is available")
        pytest.skip("no Docker daemon available")
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def base_image(client: Any, tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    tarball = tmp_path_factory.mktemp("base") / "rootfs.tar"
    _base_rootfs(tarball)
    client.api.import_image_from_file(
        str(tarball), repository="eos-itest-base", tag="latest"
    )
    yield
    client.images.remove(BASE_TAG, force=True)


@pytest.fixture
def context(tmp_path: Path) -> Path:
    directory = tmp_path / "src"
    directory.mkdir()
    (directory / "server.py").write_text(SERVER)
    (directory / "Dockerfile").write_text(
        f"FROM {BASE_TAG}\nCOPY server.py /server.py\n"
        'CMD ["/usr/bin/python", "/server.py"]\n'
    )
    return directory


def manifest(version: int) -> DeploymentManifest:
    return DeploymentManifest.model_validate(
        {
            "slug": SLUG,
            "template": "web-login",
            "template_version": "1.0.0",
            "version": version,
            "source_hash": "sha256:" + "a" * 64,
            "image": f"eos-app/{SLUG}:{version}",
            "internal_port": 8000,
            "resources": {"memory_mb": 64, "cpus": 0.5, "pids": 64, "tmpfs_mb": 8},
            "volumes": [{"name": f"eos-app-{SLUG}-data", "mount_path": "/data"}],
            "env": {"APP_TITLE": "titulo-privado-xyz"},
            "secrets": [],
            "healthcheck": {
                "path": "/healthz",
                "interval_s": 5,
                "timeout_s": 3,
                "retries": 2,
            },
            "host": f"{SLUG}.apps.local",
        },
        strict=False,
    )


@pytest.fixture
def cleanup(client: Any) -> Iterator[None]:
    network_existed = bool(client.networks.list(names=[APPS_NETWORK]))
    yield
    for container in client.containers.list(all=True, filters={"label": "eos.app"}):
        container.remove(force=True)
    for name in (f"eos-app-{SLUG}-data",):
        try:
            client.volumes.get(name).remove(force=True)
        except docker.errors.NotFound:
            pass
    for version in (1, 2, 3):
        try:
            client.images.remove(f"eos-app/{SLUG}:{version}", force=True)
        except docker.errors.ImageNotFound:
            pass
    if not network_existed:
        for network in client.networks.list(names=[APPS_NETWORK]):
            network.remove()


def test_deploy_redeploy_and_reject_with_a_real_daemon(
    client: Any,
    base_image: None,
    context: Path,
    cleanup: None,
    tmp_path: Path,
) -> None:
    routes = tmp_path / "routes"
    routes.mkdir()
    events: list[tuple[str, dict[str, str]]] = []
    runtime = DockerRuntime(client, routes_dir=routes, poll_interval_s=0.5)
    deployer = Deployer(
        runtime,
        max_total_memory_mb=1024,
        audit=lambda name, fields: events.append((name, fields)),
        health_timeout_s=60,
    )

    first, second = manifest(1), manifest(2)
    result = deployer.deploy(
        first, approved_hash=first.manifest_hash(), source_dir=context
    )
    assert result.state is DeploymentState.LIVE, (result, events, runtime.last_failure)
    assert f"eos-app-{SLUG}-v1" in (routes / f"{SLUG}.yml").read_text()

    inspected = client.api.inspect_container(f"eos-app-{SLUG}-v1")
    host = inspected["HostConfig"]
    assert inspected["Config"]["User"] == "10001"
    assert host["ReadonlyRootfs"] is True
    assert host["CapDrop"] == ["ALL"]
    assert host["Memory"] == 64 * 1024 * 1024
    assert host["PidsLimit"] == 64
    assert host["NetworkMode"] == APPS_NETWORK
    assert host["PortBindings"] == {}
    assert runtime.running_memory_mb() == 64

    result = deployer.deploy(
        second,
        approved_hash=second.manifest_hash(),
        source_dir=context,
        previous_container=f"eos-app-{SLUG}-v1",
    )
    assert result.state is DeploymentState.LIVE, (result, events, runtime.last_failure)
    assert f"eos-app-{SLUG}-v2" in (routes / f"{SLUG}.yml").read_text()
    names = [c.name for c in client.containers.list(filters={"label": "eos.app"})]
    assert names == [f"eos-app-{SLUG}-v2"]
    # El volumen de datos sobrevive al redespliegue: v1 y v2 escribieron en él.
    starts = client.containers.get(f"eos-app-{SLUG}-v2").exec_run(
        ["/usr/bin/python", "-c", "print(open('/data/starts').read().count('start'))"]
    )
    assert starts.output.decode().strip() == "2"

    third = manifest(3)
    result = deployer.deploy(third, approved_hash=None, source_dir=context)
    assert result.error_code == "not_approved"
    assert not client.containers.list(all=True, filters={"name": f"eos-app-{SLUG}-v3"})
    assert not client.images.list(name=f"eos-app/{SLUG}:3")
    assert all(
        "APP_TITLE" not in str(fields) and "titulo-privado-xyz" not in str(fields)
        for _, fields in events
    )


def test_unhealthy_release_is_removed_and_previous_keeps_serving(
    client: Any,
    base_image: None,
    context: Path,
    cleanup: None,
    tmp_path: Path,
) -> None:
    routes = tmp_path / "routes"
    routes.mkdir()
    runtime = DockerRuntime(client, routes_dir=routes, poll_interval_s=0.5)
    deployer = Deployer(
        runtime, max_total_memory_mb=1024, audit=lambda *_: None, health_timeout_s=60
    )
    first = manifest(1)
    assert (
        deployer.deploy(
            first, approved_hash=first.manifest_hash(), source_dir=context
        ).state
        is DeploymentState.LIVE
    )
    (context / "server.py").write_text("raise SystemExit(1)\n")
    second = manifest(2)
    result = deployer.deploy(
        second,
        approved_hash=second.manifest_hash(),
        source_dir=context,
        previous_container=f"eos-app-{SLUG}-v1",
    )
    assert result.state is DeploymentState.FAILED
    assert result.error_code == "healthcheck_failed"
    names = [
        c.name for c in client.containers.list(all=True, filters={"label": "eos.app"})
    ]
    assert names == [f"eos-app-{SLUG}-v1"]
    assert f"eos-app-{SLUG}-v1" in (routes / f"{SLUG}.yml").read_text()


def test_runtime_refuses_to_touch_foreign_containers(
    client: Any, base_image: None, cleanup: None, tmp_path: Path
) -> None:
    foreign = client.containers.create(
        BASE_TAG, command=["/usr/bin/python", "-c", "pass"], name="eos-itest-foreign"
    )
    try:
        runtime = DockerRuntime(client, routes_dir=tmp_path)
        with pytest.raises(ForeignResourceError):
            runtime.stop_and_remove("eos-itest-foreign")
        assert client.containers.get("eos-itest-foreign")
    finally:
        foreign.remove(force=True)


def test_tar_helper_is_valid() -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w"):
        pass
    assert buffer.tell() > 0


def test_retire_removes_containers_and_route_but_keeps_the_data_volume(
    client: Any,
    base_image: None,
    context: Path,
    cleanup: None,
    tmp_path: Path,
) -> None:
    routes = tmp_path / "routes"
    routes.mkdir()
    (routes / "eos.yml").write_text("control-plane\n")
    runtime = DockerRuntime(client, routes_dir=routes, poll_interval_s=0.5)
    deployer = Deployer(
        runtime, max_total_memory_mb=1024, audit=lambda *_: None, health_timeout_s=60
    )
    first = manifest(1)
    result = deployer.deploy(
        first, approved_hash=first.manifest_hash(), source_dir=context
    )
    assert result.state is DeploymentState.LIVE, (result, runtime.last_failure)
    assert (routes / f"{SLUG}.yml").exists()

    assert runtime.retire(SLUG) == [f"eos-app-{SLUG}-v1"]
    assert not client.containers.list(all=True, filters={"label": "eos.app"})
    assert not (routes / f"{SLUG}.yml").exists()
    assert (routes / "eos.yml").read_text() == "control-plane\n"
    assert client.volumes.get(f"eos-app-{SLUG}-data")
