from __future__ import annotations

import importlib
import json
import logging
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from arq.worker import Worker
from fastapi.testclient import TestClient
from pydantic import ValidationError
from requests.exceptions import ReadTimeout

from eos_worker import sandbox, sandbox_exec
from eos_worker.audit import append_audit_event
from eos_worker.commands import (
    CommandRejected,
    CommandRequest,
    RiskClass,
    classify_command,
    resolve_command,
)
from eos_worker.sandbox_exec import (
    WRITE_FILE_MAX_BYTES,
    command_argv,
    resolve_workspace_path,
    write_new_file,
)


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
    sensitive_output = b"SENSITIVE_CONTENT_SHOULD_NOT_APPEAR"
    monkeypatch.setattr(
        sandbox,
        "_run_container",
        lambda *_args: (2, sensitive_output),
    )

    response = TestClient(sandbox.create_app()).post(
        "/run",
        json={"command": "read_file", "args": ["missing.txt"]},
    )

    assert response.status_code == 200
    assert response.json()["exit_code"] == 2
    events = [json.loads(line) for line in audit_path.read_text().splitlines()]
    assert [event["outcome"] for event in events] == ["started", "failed"]
    assert events[0]["execution_id"] == events[1]["execution_id"]
    assert sensitive_output.decode() not in audit_path.read_text()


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


def test_worker_consumes_the_action_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EOS_REDIS_PASSWORD", "test-only-password")
    worker_settings = importlib.import_module("eos_worker.worker").WorkerSettings
    from eos_core.queue import ACTION_QUEUE_NAME

    assert worker_settings.queue_name == ACTION_QUEUE_NAME


@pytest.mark.asyncio
async def test_sensitive_job_result_is_not_logged_or_stored_in_redis(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("EOS_REDIS_PASSWORD", "test-only-password")
    worker_settings = importlib.import_module("eos_worker.worker").WorkerSettings
    sensitive_content = "sensitive file contents"
    redis_operations: list[tuple[object, ...]] = []
    now_ms = int(time.time() * 1000)

    class FakePipeline:
        def __init__(self, *, first: bool) -> None:
            self.first = first

        async def __aenter__(self) -> FakePipeline:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        def get(self, key: str) -> FakePipeline:
            redis_operations.append(("get", key))
            return self

        def incr(self, key: str) -> FakePipeline:
            redis_operations.append(("incr", key))
            return self

        def expire(self, key: str, seconds: int) -> FakePipeline:
            redis_operations.append(("expire", key, seconds))
            return self

        def zrem(self, key: str, member: str) -> FakePipeline:
            redis_operations.append(("zrem", key, member))
            return self

        def delete(self, *keys: str) -> FakePipeline:
            redis_operations.append(("delete", *keys))
            return self

        def set(self, key: str, value: bytes, *, px: int | None = None) -> FakePipeline:
            redis_operations.append(("set", key, value, px))
            return self

        async def execute(self) -> list[object]:
            if self.first:
                return [b"queued job", 1, 1]
            return []

    class FakeRedis:
        pipeline_count = 0

        def pipeline(self, *, transaction: bool) -> FakePipeline:
            assert transaction
            self.pipeline_count += 1
            return FakePipeline(first=self.pipeline_count == 1)

    async def read_sensitive_file(_context: dict[str, object]) -> str:
        return sensitive_content

    monkeypatch.setattr(
        "arq.worker.deserialize_job_raw",
        lambda *_args, **_kwargs: (
            "read_sensitive_file",
            (),
            {},
            None,
            now_ms,
        ),
    )
    worker = Worker(
        [read_sensitive_file],
        queue_name=worker_settings.queue_name,
        redis_pool=FakeRedis(),
        keep_result=worker_settings.keep_result,
        keep_result_forever=worker_settings.keep_result_forever,
        log_results=worker_settings.log_results,
        handle_signals=False,
    )

    with caplog.at_level(logging.INFO):
        await worker.run_job("sensitive-job", now_ms)

    assert worker.keep_result_s == 0
    assert worker.keep_result_forever is False
    assert worker.log_results is False
    assert not any(operation[0] == "set" for operation in redis_operations)
    assert sensitive_content not in caplog.text


def test_sandbox_timeout_tolerates_slow_container_startup() -> None:
    # Cold container start on the NAS takes ~18s under load.
    assert sandbox.COMMAND_TIMEOUT_SECONDS >= 60


def test_write_file_is_a_write_command_with_path_and_content() -> None:
    request = CommandRequest(command="write_file", args=["app/main.py", "print(1)\n"])

    assert resolve_command(request) == (
        RiskClass.WRITE,
        [
            "python",
            "-m",
            "eos_worker.sandbox_exec",
            "write_file",
            "app/main.py",
            "print(1)\n",
        ],
    )


@pytest.mark.parametrize(
    ("command", "args"),
    [
        ("write_file", ["app/main.py"]),
        ("write_file", []),
        ("create_file", ["a.txt", "extra"]),
        ("read_file", ["a.txt", "extra"]),
    ],
)
def test_argument_count_is_enforced_per_command(
    command: str,
    args: list[str],
) -> None:
    with pytest.raises(CommandRejected):
        resolve_command(CommandRequest(command=command, args=args))


@pytest.mark.parametrize("path", ["/etc/passwd", "../secret", "a/../b", ""])
def test_write_file_paths_cannot_escape_the_workspace(path: str) -> None:
    with pytest.raises(CommandRejected, match="workspace"):
        resolve_command(CommandRequest(command="write_file", args=[path, "x"]))


def test_write_file_content_limits_count_bytes_not_characters() -> None:
    at_limit = "a" * WRITE_FILE_MAX_BYTES
    resolve_command(CommandRequest(command="write_file", args=["ok.txt", at_limit]))

    for content in (at_limit + "a", "é" * (WRITE_FILE_MAX_BYTES // 2 + 1)):
        with pytest.raises(CommandRejected, match="exceeds"):
            resolve_command(CommandRequest(command="write_file", args=["big", content]))


@pytest.mark.parametrize("content", ["a\x00b", "\ud800"])
def test_write_file_rejects_nul_and_invalid_text(content: str) -> None:
    with pytest.raises(CommandRejected):
        resolve_command(CommandRequest(command="write_file", args=["f.txt", content]))


def test_write_new_file_creates_exclusively_and_never_overwrites(
    tmp_path: Path,
) -> None:
    target = tmp_path / "hello.txt"
    write_new_file(target, "hola ñ")
    assert target.read_text() == "hola ñ"

    with pytest.raises(ValueError, match="cannot be created"):
        write_new_file(target, "otro")
    assert target.read_text() == "hola ñ"


def test_write_new_file_does_not_follow_symlinks_or_create_parents(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("original")
    link = tmp_path / "link.txt"
    link.symlink_to(outside)

    with pytest.raises(ValueError, match="cannot be created"):
        write_new_file(link, "pwned")
    with pytest.raises(ValueError, match="cannot be created"):
        write_new_file(tmp_path / "missing" / "f.txt", "x")
    assert outside.read_text() == "original"
    assert not (tmp_path / "missing").exists()


def test_write_new_file_enforces_the_size_limit(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="size limit"):
        write_new_file(tmp_path / "big.txt", "a" * (WRITE_FILE_MAX_BYTES + 1))
    assert not (tmp_path / "big.txt").exists()


def test_sandbox_exec_main_writes_inside_the_workspace_only(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "escape").symlink_to(tmp_path)
    monkeypatch.setattr(sandbox_exec, "WORKSPACE_ROOT", workspace)

    monkeypatch.setattr(
        "sys.argv", ["sandbox_exec", "write_file", "ok.txt", "contenido"]
    )
    sandbox_exec.main()
    assert (workspace / "ok.txt").read_text() == "contenido"

    monkeypatch.setattr(
        "sys.argv", ["sandbox_exec", "write_file", "escape/bad.txt", "x"]
    )
    with pytest.raises(SystemExit, match="outside the workspace"):
        sandbox_exec.main()
    assert not (tmp_path / "bad.txt").exists()

    monkeypatch.setattr("sys.argv", ["sandbox_exec", "write_file", "solo-ruta"])
    with pytest.raises(SystemExit, match="Expected"):
        sandbox_exec.main()


def test_write_file_content_is_never_written_to_the_audit_trail(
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
    monkeypatch.setattr(sandbox, "_run_container", lambda *_args: (0, b""))
    secret = "SECRET_FILE_CONTENT_SHOULD_NOT_APPEAR"
    client = TestClient(sandbox.create_app())

    ok = client.post("/run", json={"command": "write_file", "args": ["a.txt", secret]})
    rejected = client.post(
        "/run", json={"command": "write_file", "args": ["/abs.txt", secret]}
    )

    assert ok.status_code == 200
    assert rejected.status_code == 422
    log = audit_path.read_text()
    assert secret not in log
    events = [json.loads(line) for line in log.splitlines()]
    assert [event["outcome"] for event in events] == [
        "started",
        "succeeded",
        "rejected",
    ]
    assert events[0]["arguments"][0] == "a.txt"
    assert events[0]["arguments"][2] == f"bytes:{len(secret)}"
