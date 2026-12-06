"""Acciones 3-5 de la Fase 3: build limitada, dependencias extra y base por app."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from test_deployer import FakeRuntime, manifest

from eos_core.apps.manifest import DeploymentManifest, ExtraRequirement
from eos_core.apps.templates import load_template, manifest_from_template
from eos_deployer.context import EXTRA_FILE, build_context
from eos_deployer.database import PostgresAppDatabases, db_identifier, derive_password
from eos_deployer.docker_runtime import DockerRuntime
from eos_deployer.policy import DeploymentState
from eos_deployer.service import Deployer
from eos_deployer.spec import build_spec

H = "b" * 64
EXTRA = {"name": "itsdangerous", "version": "2.2.0", "hashes": [H]}


def test_build_uses_dedicated_network_and_mirror_args(tmp_path: Path) -> None:
    client = MagicMock()
    runtime = DockerRuntime(
        client,
        routes_dir=tmp_path,
        build_network="eos_build_net",
        build_args={"PIP_INDEX_URL": "http://pypi-mirror:3141/simple"},
    )
    runtime.build_image(tmp_path, "eos-app/mi-app:1")
    kwargs = client.images.build.call_args.kwargs
    assert kwargs["network_mode"] == "eos_build_net"
    assert kwargs["buildargs"] == {"PIP_INDEX_URL": "http://pypi-mirror:3141/simple"}


def test_build_defaults_do_not_change_network(tmp_path: Path) -> None:
    client = MagicMock()
    DockerRuntime(client, routes_dir=tmp_path).build_image(tmp_path, "eos-app/a:1")
    kwargs = client.images.build.call_args.kwargs
    assert "network_mode" not in kwargs and "buildargs" not in kwargs


@pytest.mark.parametrize(
    "change",
    [
        {"version": ">=2"},
        {"version": "2.*"},
        {"name": "Bad Name"},
        {"name": "x; rm -rf /"},
        {"hashes": []},
        {"hashes": ["abc"]},
        {"hashes": [H, H]},
    ],
)
def test_extra_requirement_rejects_unpinned_or_malformed(
    change: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        ExtraRequirement.model_validate({**EXTRA, **change})


def test_extra_requirements_change_the_approval_hash_but_not_legacy_hashes() -> None:
    base = manifest()
    assert "extra_requirements" not in base.canonical_json()
    with_extra = manifest(extra_requirements=[EXTRA])
    assert with_extra.manifest_hash() != base.manifest_hash()
    assert "database" not in base.canonical_json()


def test_extra_requirements_must_be_unique() -> None:
    with pytest.raises(ValidationError):
        manifest(extra_requirements=[EXTRA, {**EXTRA, "version": "2.1.0"}])


def test_build_context_writes_hashed_requirements(tmp_path: Path) -> None:
    src = tmp_path / "tpl"
    src.mkdir()
    (src / "Dockerfile").write_text("FROM scratch\n")
    target = manifest(extra_requirements=[EXTRA])
    with build_context(src, target) as ctx:
        text = (ctx / EXTRA_FILE).read_text()
        assert text == f"itsdangerous==2.2.0 --hash=sha256:{H}\n"
        assert (ctx / "Dockerfile").exists()
    assert not ctx.exists()
    assert not (src / EXTRA_FILE).exists()
    with build_context(src, manifest()) as ctx2:
        assert ctx2 == src


def test_deployer_builds_from_the_prepared_context(tmp_path: Path) -> None:
    src = tmp_path / "tpl"
    src.mkdir()
    seen: list[bool] = []

    class Rt(FakeRuntime):
        def build_image(self, context: Path, tag: str) -> None:
            seen.append((context / EXTRA_FILE).exists())
            super().build_image(context, tag)

    target = manifest(extra_requirements=[EXTRA])
    result = Deployer(Rt(), max_total_memory_mb=1024, audit=lambda *_: None).deploy(
        target, approved_hash=target.manifest_hash(), source_dir=src
    )
    assert result.state is DeploymentState.LIVE
    assert seen == [True]


def test_database_url_is_reserved_in_manifest() -> None:
    with pytest.raises(ValidationError):
        manifest(env={"DATABASE_URL": "postgresql://x"})


def test_spec_requires_database_url_only_for_postgres() -> None:
    with pytest.raises(ValueError):
        build_spec(manifest(database="postgres"))
    with pytest.raises(ValueError):
        build_spec(manifest(), database_url="postgresql://x")
    spec = build_spec(
        manifest(database="postgres"), database_url="postgresql://u:p@h/d"
    )
    assert spec.environment["DATABASE_URL"] == "postgresql://u:p@h/d"
    assert "postgresql" not in str(spec.labels)


class FakeDatabases:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.slugs: list[str] = []

    def ensure(self, slug: str) -> str:
        if self.fail:
            raise RuntimeError("down")
        self.slugs.append(slug)
        return f"postgresql://app_x:SECRETPW@apps-postgres:5432/{slug}"


def _deploy(databases: FakeDatabases | None, events: list[Any]) -> Any:
    target = manifest(database="postgres")
    runtime = FakeRuntime()
    result = Deployer(
        runtime,
        max_total_memory_mb=1024,
        audit=lambda n, f: events.append((n, f)),
        databases=databases,
    ).deploy(target, approved_hash=target.manifest_hash(), source_dir=Path("/src"))
    return result, runtime


def test_deploy_provisions_database_without_leaking_credentials() -> None:
    events: list[Any] = []
    dbs = FakeDatabases()
    result, _ = _deploy(dbs, events)
    assert result.state is DeploymentState.LIVE
    assert dbs.slugs == ["mi-app"]
    assert "SECRETPW" not in repr(events)


@pytest.mark.parametrize("dbs", [None, FakeDatabases(fail=True)])
def test_deploy_fails_closed_when_database_is_unavailable(
    dbs: FakeDatabases | None,
) -> None:
    result, runtime = _deploy(dbs, [])
    assert result.error_code == "database_unavailable"
    assert "build_image" not in runtime.ops()


def test_database_identifiers_and_passwords() -> None:
    assert db_identifier("mi-app") == "app_mi_app"
    with pytest.raises(ValueError):
        db_identifier('x"; drop')
    secret = "s" * 40
    assert derive_password(secret, "a-b") == derive_password(secret, "a-b")
    assert derive_password(secret, "a-b") != derive_password(secret, "a-c")
    assert len(derive_password(secret, "a-b")) == 48
    with pytest.raises(ValueError):
        PostgresAppDatabases("postgresql://x", "short")


def test_template_database_support_is_opt_in() -> None:
    spec = load_template(
        Path(__file__).resolve().parents[2] / "templates" / "web-login"
    )
    common: dict[str, Any] = {
        "slug": "mi-app",
        "version": 1,
        "domain": "apps.local",
        "source": "sha256:" + "a" * 64,
    }
    with pytest.raises(ValueError):
        manifest_from_template(
            spec.model_copy(update={"supports_database": False}),
            database="postgres",
            **common,
        )
    ok = manifest_from_template(
        spec,
        database="postgres",
        extra_requirements=[ExtraRequirement.model_validate(EXTRA)],
        **common,
    )
    assert isinstance(ok, DeploymentManifest)
    assert ok.database == "postgres" and len(ok.extra_requirements) == 1
