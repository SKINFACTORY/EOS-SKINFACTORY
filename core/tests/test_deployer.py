from pathlib import Path
from typing import Any

import pytest

from eos_core.apps.manifest import DeploymentManifest
from eos_deployer.policy import (
    DeploymentState,
    PolicyError,
    check_approval,
    check_memory_budget,
    check_transition,
)
from eos_deployer.service import Deployer
from eos_deployer.spec import ContainerSpec, build_spec, container_name

HASH = "sha256:" + "a" * 64


def manifest(**changes: Any) -> DeploymentManifest:
    data: dict[str, Any] = {
        "slug": "mi-app",
        "template": "web-login",
        "template_version": "1.0.0",
        "version": 2,
        "source_hash": HASH,
        "image": "eos-app/mi-app:2",
        "internal_port": 8000,
        "resources": {"memory_mb": 192, "cpus": 0.5, "pids": 64, "tmpfs_mb": 16},
        "volumes": [{"name": "eos-app-mi-app-data", "mount_path": "/data"}],
        "env": {"APP_DB_PATH": "/data/app.db"},
        "secrets": [],
        "healthcheck": {
            "path": "/healthz",
            "interval_s": 10,
            "timeout_s": 3,
            "retries": 3,
        },
        "host": "mi-app.apps.local",
        **changes,
    }
    return DeploymentManifest.model_validate(data, strict=False)


class FakeRuntime:
    def __init__(
        self,
        *,
        running_mb: int = 0,
        healthy: bool = True,
        fail_on: str | None = None,
    ) -> None:
        self.calls: list[tuple[str, str]] = []
        self.running_mb = running_mb
        self.healthy = healthy
        self.fail_on = fail_on

    def _record(self, op: str, arg: str = "") -> None:
        self.calls.append((op, arg))
        if self.fail_on == op:
            raise RuntimeError(op)

    def running_memory_mb(self) -> int:
        self._record("running_memory_mb")
        return self.running_mb

    def build_image(self, context: Path, tag: str) -> None:
        self._record("build_image", tag)

    def start(self, spec: ContainerSpec) -> None:
        self._record("start", spec.name)

    def wait_healthy(self, name: str, timeout_s: int) -> bool:
        self._record("wait_healthy", name)
        return self.healthy

    def switch_route(self, manifest: DeploymentManifest, container: str) -> None:
        self._record("switch_route", container)

    def stop_and_remove(self, name: str) -> None:
        self._record("stop_and_remove", name)

    def ops(self) -> list[str]:
        return [op for op, _ in self.calls]


def deployer(runtime: FakeRuntime, events: list[Any], limit: int = 1024) -> Deployer:
    return Deployer(
        runtime,
        max_total_memory_mb=limit,
        audit=lambda name, fields: events.append((name, fields)),
    )


def run(
    runtime: FakeRuntime,
    *,
    approved: str | None = "auto",
    previous: str | None = None,
    events: list[Any] | None = None,
    limit: int = 1024,
    target: DeploymentManifest | None = None,
) -> Any:
    target = target or manifest()
    approved_hash = target.manifest_hash() if approved == "auto" else approved
    return deployer(runtime, events if events is not None else [], limit).deploy(
        target,
        approved_hash=approved_hash,
        source_dir=Path("/src"),
        previous_container=previous,
    )


def test_happy_path_order_and_previous_stopped_last() -> None:
    runtime = FakeRuntime()
    result = run(runtime, previous="eos-app-mi-app-v1")
    assert result.state is DeploymentState.LIVE
    assert runtime.calls == [
        ("running_memory_mb", ""),
        ("build_image", "eos-app/mi-app:2"),
        ("start", "eos-app-mi-app-v2"),
        ("wait_healthy", "eos-app-mi-app-v2"),
        ("switch_route", "eos-app-mi-app-v2"),
        ("stop_and_remove", "eos-app-mi-app-v1"),
    ]


def test_without_approval_nothing_touches_docker() -> None:
    runtime = FakeRuntime()
    result = run(runtime, approved=None)
    assert result.state is DeploymentState.FAILED
    assert result.error_code == "not_approved"
    assert runtime.calls == []


def test_changing_the_manifest_after_approval_invalidates_it() -> None:
    runtime = FakeRuntime()
    approved = manifest().manifest_hash()
    changed = manifest(env={"APP_DB_PATH": "/data/other.db"})
    result = run(runtime, approved=approved, target=changed)
    assert result.error_code == "manifest_changed_after_approval"
    assert runtime.calls == []


def test_memory_budget_is_checked_before_building() -> None:
    runtime = FakeRuntime(running_mb=900)
    result = run(runtime, limit=1024)
    assert result.error_code == "memory_budget_exceeded"
    assert runtime.ops() == ["running_memory_mb"]


def test_memory_budget_boundary_is_inclusive() -> None:
    assert run(FakeRuntime(running_mb=832), limit=1024).state is DeploymentState.LIVE
    failed = run(FakeRuntime(running_mb=833), limit=1024)
    assert failed.error_code == "memory_budget_exceeded"


def test_secrets_are_rejected_until_supported() -> None:
    runtime = FakeRuntime()
    result = run(runtime, target=manifest(secrets=["SESSION_KEY"]))
    assert result.error_code == "invalid_manifest"
    assert runtime.calls == []


def test_build_failure_leaves_previous_running() -> None:
    runtime = FakeRuntime(fail_on="build_image")
    result = run(runtime, previous="eos-app-mi-app-v1")
    assert result.error_code == "build_failed"
    assert "start" not in runtime.ops()
    assert ("stop_and_remove", "eos-app-mi-app-v1") not in runtime.calls


def test_unhealthy_release_is_removed_and_previous_keeps_serving() -> None:
    runtime = FakeRuntime(healthy=False)
    result = run(runtime, previous="eos-app-mi-app-v1")
    assert result.error_code == "healthcheck_failed"
    assert "switch_route" not in runtime.ops()
    assert runtime.calls[-1] == ("stop_and_remove", "eos-app-mi-app-v2")
    assert ("stop_and_remove", "eos-app-mi-app-v1") not in runtime.calls


@pytest.mark.parametrize(
    ("fail_on", "code"),
    [("start", "start_failed"), ("switch_route", "route_failed")],
)
def test_runtime_failures_clean_up_the_new_container(fail_on: str, code: str) -> None:
    runtime = FakeRuntime(fail_on=fail_on)
    result = run(runtime, previous="eos-app-mi-app-v1")
    assert result.error_code == code
    assert ("stop_and_remove", "eos-app-mi-app-v2") in runtime.calls
    assert ("stop_and_remove", "eos-app-mi-app-v1") not in runtime.calls


def test_failed_cleanup_is_audited_not_raised() -> None:
    events: list[Any] = []
    runtime = FakeRuntime(healthy=False, fail_on="stop_and_remove")
    result = run(runtime, events=events)
    assert result.error_code == "healthcheck_failed"
    assert ("deployment.cleanup_failed", {"container": "eos-app-mi-app-v2"}) in events


def test_every_transition_is_audited_with_hashes_only() -> None:
    events: list[Any] = []
    target = manifest()
    run(FakeRuntime(), events=events, target=target)
    transitions = [f["to"] for n, f in events if n == "deployment.transition"]
    assert transitions == ["APPROVED", "BUILDING", "STARTING", "LIVE"]
    assert events[-1][0] == "deployment.live"
    for _, fields in events:
        assert fields["hash"] == target.manifest_hash()
        assert set(fields) <= {"slug", "from", "to", "hash", "error", "container"}
        assert "APP_DB_PATH" not in str(fields)


def test_failed_deployment_is_audited_with_error_code() -> None:
    events: list[Any] = []
    run(FakeRuntime(), approved=None, events=events)
    assert events == [
        (
            "deployment.failed",
            {
                "slug": "mi-app",
                "from": "PENDING_APPROVAL",
                "error": "not_approved",
                "hash": manifest().manifest_hash(),
            },
        )
    ]


def test_spec_applies_every_manifest_limit_and_hardening() -> None:
    spec = build_spec(manifest())
    kwargs = spec.to_docker_kwargs()
    assert spec.name == container_name(manifest()) == "eos-app-mi-app-v2"
    assert kwargs["user"] == "10001"
    assert kwargs["read_only"] is True
    assert kwargs["cap_drop"] == ["ALL"]
    assert kwargs["security_opt"] == ["no-new-privileges:true"]
    assert kwargs["network"] == "apps_net"
    assert kwargs["mem_limit"] == kwargs["memswap_limit"] == "192m"
    assert kwargs["nano_cpus"] == 500_000_000
    assert kwargs["pids_limit"] == 64
    assert kwargs["tmpfs"] == {"/tmp": "rw,noexec,nosuid,nodev,size=16m"}
    assert kwargs["privileged"] is False


def test_spec_never_exposes_ports_or_host_paths() -> None:
    kwargs = build_spec(manifest()).to_docker_kwargs()
    assert "ports" not in kwargs
    assert "network_mode" not in kwargs
    assert "devices" not in kwargs
    assert "extra_hosts" not in kwargs
    for name, mount in kwargs["volumes"].items():
        assert not name.startswith(("/", ".", "~"))
        assert mount["bind"].startswith("/data")
    assert kwargs["volumes"] == {"eos-app-mi-app-data": {"bind": "/data", "mode": "rw"}}


def test_spec_labels_identify_app_version_and_manifest() -> None:
    target = manifest()
    labels = build_spec(target).labels
    assert labels == {
        "eos.app": "mi-app",
        "eos.version": "2",
        "eos.manifest_hash": target.manifest_hash(),
    }


def test_spec_healthcheck_probes_the_declared_path() -> None:
    health = build_spec(manifest()).healthcheck
    assert "127.0.0.1:8000/healthz" in health["test"][-1]
    assert health["interval"] == 10_000_000_000
    assert health["retries"] == 3


@pytest.mark.parametrize(
    ("current", "new", "allowed"),
    [
        (DeploymentState.PENDING_APPROVAL, DeploymentState.APPROVED, True),
        (DeploymentState.PENDING_APPROVAL, DeploymentState.BUILDING, False),
        (DeploymentState.PENDING_APPROVAL, DeploymentState.LIVE, False),
        (DeploymentState.APPROVED, DeploymentState.BUILDING, True),
        (DeploymentState.BUILDING, DeploymentState.STARTING, True),
        (DeploymentState.BUILDING, DeploymentState.LIVE, False),
        (DeploymentState.STARTING, DeploymentState.LIVE, True),
        (DeploymentState.LIVE, DeploymentState.ROLLED_BACK, True),
        (DeploymentState.FAILED, DeploymentState.APPROVED, False),
        (DeploymentState.STOPPED, DeploymentState.LIVE, False),
        (DeploymentState.ROLLED_BACK, DeploymentState.LIVE, False),
    ],
)
def test_state_machine(
    current: DeploymentState, new: DeploymentState, allowed: bool
) -> None:
    if allowed:
        check_transition(current, new)
    else:
        with pytest.raises(PolicyError):
            check_transition(current, new)


def test_policy_functions_report_stable_codes() -> None:
    target = manifest()
    with pytest.raises(PolicyError) as missing:
        check_approval(target, None)
    assert missing.value.code == "not_approved"
    with pytest.raises(PolicyError) as mismatch:
        check_approval(target, "sha256:" + "0" * 64)
    assert mismatch.value.code == "manifest_changed_after_approval"
    check_approval(target, target.manifest_hash())
    with pytest.raises(PolicyError):
        check_memory_budget(target, 900, 1024)
    check_memory_budget(target, 832, 1024)


def test_previous_release_is_stopped_only_after_the_drain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = FakeRuntime()
    monkeypatch.setattr(
        "eos_deployer.service.time.sleep",
        lambda seconds: runtime.calls.append(("sleep", str(seconds))),
    )
    target = manifest()
    result = Deployer(
        runtime, max_total_memory_mb=1024, audit=lambda *_: None, drain_s=3.0
    ).deploy(
        target,
        approved_hash=target.manifest_hash(),
        source_dir=Path("/src"),
        previous_container="eos-app-mi-app-v1",
    )
    assert result.state is DeploymentState.LIVE
    assert runtime.calls[-3:] == [
        ("switch_route", "eos-app-mi-app-v2"),
        ("sleep", "3.0"),
        ("stop_and_remove", "eos-app-mi-app-v1"),
    ]
