import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from requests.exceptions import ReadTimeout

from eos_worker import sandbox
from eos_worker.audit import append_audit_event
from eos_worker.commands import (
    CommandRejected,
    CommandRequest,
    RiskClass,
    classify_command,
    resolve_command,
)
from eos_worker.sandbox_exec import command_argv, resolve_workspace_path


@pytest.mark.parametrize(
    ("command", "risk", "execution"),
    [
        (
            "read_file",
            RiskClass.READ,
            ["python", "-m", "eos_worker.sandbox_exec", "read_file", "notes.txt"],
        ),
        (
            "create_directory",
            RiskClass.WRITE,
            ["python", "-m", "eos_worker.sandbox_exec", "create_directory", "output"],
        ),
        (
            "create_file",
            RiskClass.WRITE,
            ["python", "-m", "eos_worker.sandbox_exec", "create_file", "result.txt"],
        ),
    ],
)
def test_allowlisted_commands_map_to_fixed_binaries(
    command: str,
    risk: RiskClass,
    execution: list[str],
) -> None:
    request = CommandRequest(command=command, args=[execution[-1]])

    assert resolve_command(request) == (risk, execution)


@pytest.mark.parametrize(
    ("command", "risk"),
    [
        ("delete_file", RiskClass.DESTRUCTIVE),
        ("run_as_root", RiskClass.PRIVILEGED),
    ],
)
def test_destructive_and_privileged_commands_are_classified_but_blocked(
    command: str,
    risk: RiskClass,
) -> None:
    assert classify_command(command) is risk
    with pytest.raises(CommandRejected, match="disabled"):
        resolve_command(CommandRequest(command=command, args=["notes.txt"]))


@pytest.mark.parametrize("path", ["/etc/passwd", "../secret", "a/../../secret", ""])
def test_paths_cannot_escape_the_workspace(path: str) -> None:
    with pytest.raises(CommandRejected, match="workspace"):
        resolve_command(CommandRequest(command="read_file", args=[path]))


def test_sandbox_execution_rejects_symlink_escape(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("not in workspace")
    (workspace / "link").symlink_to(outside)

    with pytest.raises(ValueError, match="outside the workspace"):
        resolve_workspace_path("link", workspace)


def test_sandbox_execution_maps_only_fixed_binaries(tmp_path: Path) -> None:
    assert command_argv("create_file", tmp_path / "result.txt") == [
        "/usr/bin/touch",
        "--",
        str(tmp_path / "result.txt"),
    ]
    with pytest.raises(ValueError, match="not allowlisted"):
        command_argv("sh", tmp_path / "result.txt")


def test_unknown_commands_and_extra_fields_are_rejected() -> None:
    with pytest.raises(CommandRejected, match="not classified"):
        resolve_command(CommandRequest(command="sh", args=["-c"]))
    with pytest.raises(ValidationError):
        CommandRequest.model_validate(
            {"command": "read_file", "args": ["notes.txt"], "shell": True}
        )


def test_audit_events_are_appended_without_replacing_prior_events(
    tmp_path: Path,
) -> None:
    audit_path = str(tmp_path / "audit" / "events.jsonl")
    append_audit_event(
        audit_path,
        command="create_file",
        risk=RiskClass.WRITE.value,
        outcome="started",
        execution_id="task-1",
    )
    append_audit_event(
        audit_path,
        command="create_file",
        risk=RiskClass.WRITE.value,
        outcome="succeeded",
        execution_id="task-1",
        exit_code=0,
        output_sha256="hash",
    )

    events = [json.loads(line) for line in Path(audit_path).read_text().splitlines()]
    assert [event["outcome"] for event in events] == ["started", "succeeded"]
    assert {event["execution_id"] for event in events} == {"task-1"}


def test_sandbox_container_is_ephemeral_and_resource_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: dict[str, object] = {}

    class FakeContainer:
        def start(self) -> None:
            pass

        def wait(self, timeout: int) -> dict[str, int]:
            assert timeout == sandbox.COMMAND_TIMEOUT_SECONDS
            return {"StatusCode": 0}

        def logs(self, *, stdout: bool, stderr: bool) -> bytes:
            assert stdout and stderr
            return b"done"

        def remove(self, *, force: bool) -> None:
            assert force
            observed["removed"] = True

    class FakeContainers:
        def create(self, **kwargs: object) -> FakeContainer:
            observed.update(kwargs)
            return FakeContainer()

    class FakeClient:
        containers = FakeContainers()

        def close(self) -> None:
            observed["client_closed"] = True

    monkeypatch.setattr(sandbox.docker, "from_env", lambda **kwargs: FakeClient())
    exit_code, output = sandbox._run_container(
        [
            "python",
            "-m",
            "eos_worker.sandbox_exec",
            "read_file",
            "file.txt",
        ],
        "workspace",
    )

    assert exit_code == 0
    assert output == b"done"
    assert observed["image"] == "eos-sandbox:local"
    assert observed["network_mode"] == "none"
    assert observed["user"] == "10001:10001"
    assert observed["mem_limit"] == "256m"
    assert observed["nano_cpus"] == 500_000_000
    assert observed["security_opt"] == ["no-new-privileges:true"]
    assert observed["read_only"] is True
    assert observed["cap_drop"] == ["ALL"]
    assert observed["pids_limit"] == 32
    assert observed["removed"] is True
    assert observed["client_closed"] is True


def test_nonzero_exit_is_audited_as_failed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    audit_path = tmp_path / "events.jsonl"
    monkeypatch.setattr(
        sandbox,
        "get_sandbox_settings",
        lambda: SimpleNamespace(
            audit_path=str(audit_path),
            sandbox_workspace_volume="workspace",
        ),
    )
    monkeypatch.setattr(sandbox, "_run_container", lambda *_args: (2, b"missing"))

    response = TestClient(sandbox.create_app()).post(
        "/run",
        json={"command": "read_file", "args": ["missing.txt"]},
    )

    assert response.status_code == 200
    assert response.json()["exit_code"] == 2
    events = [json.loads(line) for line in audit_path.read_text().splitlines()]
    assert [event["outcome"] for event in events] == ["started", "failed"]
    assert events[0]["execution_id"] == events[1]["execution_id"]


def test_docker_transport_failure_is_audited_and_returned_as_502(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    audit_path = tmp_path / "events.jsonl"
    monkeypatch.setattr(
        sandbox,
        "get_sandbox_settings",
        lambda: SimpleNamespace(
            audit_path=str(audit_path),
            sandbox_workspace_volume="workspace",
        ),
    )

    def fail_execution(*_args: object) -> tuple[int, bytes]:
        raise ReadTimeout("daemon did not respond")

    monkeypatch.setattr(sandbox, "_run_container", fail_execution)
    response = TestClient(sandbox.create_app()).post(
        "/run",
        json={"command": "create_file", "args": ["output.txt"]},
    )

    assert response.status_code == 502
    events = [json.loads(line) for line in audit_path.read_text().splitlines()]
    assert [event["outcome"] for event in events] == ["started", "failed"]
