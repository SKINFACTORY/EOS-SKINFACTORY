from enum import StrEnum
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, Field


class RiskClass(StrEnum):
    READ = "READ"
    WRITE = "WRITE"
    DESTRUCTIVE = "DESTRUCTIVE"
    PRIVILEGED = "PRIVILEGED"


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    command: str = Field(min_length=1, max_length=32)
    args: list[str] = Field(max_length=1)


class CommandRejected(ValueError):
    pass


_RISK_BY_COMMAND = {
    "read_file": RiskClass.READ,
    "create_directory": RiskClass.WRITE,
    "create_file": RiskClass.WRITE,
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

    if len(request.args) != 1:
        raise CommandRejected("Exactly one workspace-relative path is required")

    path = PurePosixPath(request.args[0])
    if (
        not request.args[0]
        or path.is_absolute()
        or any(part in {".", ".."} for part in path.parts)
        or "\x00" in request.args[0]
    ):
        raise CommandRejected("Path must stay within the workspace")

    return risk, [
        "python",
        "-m",
        "eos_worker.sandbox_exec",
        request.command,
        request.args[0],
    ]
