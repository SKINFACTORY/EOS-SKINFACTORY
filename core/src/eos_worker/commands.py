from enum import StrEnum
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, Field

from eos_worker.sandbox_exec import WRITE_FILE_MAX_BYTES


class RiskClass(StrEnum):
    READ = "READ"
    WRITE = "WRITE"
    DESTRUCTIVE = "DESTRUCTIVE"
    PRIVILEGED = "PRIVILEGED"


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    command: str = Field(min_length=1, max_length=32)
    args: list[str] = Field(max_length=2)


class CommandRejected(ValueError):
    pass


_RISK_BY_COMMAND = {
    "read_file": RiskClass.READ,
    "create_directory": RiskClass.WRITE,
    "create_file": RiskClass.WRITE,
    "write_file": RiskClass.WRITE,
    "delete_file": RiskClass.DESTRUCTIVE,
    "run_as_root": RiskClass.PRIVILEGED,
}


def classify_command(command: str) -> RiskClass:
    try:
        return _RISK_BY_COMMAND[command]
    except KeyError as exc:
        raise CommandRejected(f"Command is not classified: {command}") from exc


def resolve_command(request: CommandRequest) -> tuple[RiskClass, list[str]]:
    risk = classify_command(request.command)
    if risk in {RiskClass.DESTRUCTIVE, RiskClass.PRIVILEGED}:
        raise CommandRejected(f"{risk.value} commands are disabled")

    expected_args = 2 if request.command == "write_file" else 1
    if len(request.args) != expected_args:
        raise CommandRejected(
            "write_file requires a workspace-relative path and its content"
            if expected_args == 2
            else "Exactly one workspace-relative path is required"
        )

    path = PurePosixPath(request.args[0])
    if (
        not request.args[0]
        or path.is_absolute()
        or any(part in {".", ".."} for part in path.parts)
        or "\x00" in request.args[0]
    ):
        raise CommandRejected("Path must stay within the workspace")

    if request.command == "write_file":
        _validate_file_content(request.args[1])

    return risk, [
        "python",
        "-m",
        "eos_worker.sandbox_exec",
        request.command,
        *request.args,
    ]


def _validate_file_content(content: str) -> None:
    try:
        size = len(content.encode())
    except UnicodeEncodeError as exc:
        raise CommandRejected("File content must be valid UTF-8 text") from exc
    if "\x00" in content:
        raise CommandRejected("File content must not contain NUL bytes")
    if size > WRITE_FILE_MAX_BYTES:
        raise CommandRejected(f"File content exceeds {WRITE_FILE_MAX_BYTES} bytes")
