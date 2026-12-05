import os
import sys
from pathlib import Path

WORKSPACE_ROOT = Path("/workspace")
WRITE_FILE_MAX_BYTES = 65536


def resolve_workspace_path(relative_path: str, workspace: Path) -> Path:
    root = workspace.resolve()
    resolved = (root / relative_path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Path resolves outside the workspace")
    return resolved


def command_argv(command: str, target: Path) -> list[str]:
    path = str(target)
    if command == "read_file":
        return ["/usr/bin/head", "-c", "65536", "--", path]
    if command == "create_directory":
        return ["/bin/mkdir", "--", path]
    if command == "create_file":
        return ["/usr/bin/touch", "--", path]
    raise ValueError(f"Command is not allowlisted: {command}")


def write_new_file(target: Path, content: str) -> None:
    data = content.encode()
    if len(data) > WRITE_FILE_MAX_BYTES:
        raise ValueError("Content exceeds the write_file size limit")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    try:
        descriptor = os.open(target, flags, 0o644)
    except OSError as exc:
        raise ValueError("File cannot be created") from exc
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    expected_args = 4 if command == "write_file" else 3
    if len(sys.argv) != expected_args:
        raise SystemExit("Expected a command and workspace-relative arguments")
    try:
        target = resolve_workspace_path(sys.argv[2], WORKSPACE_ROOT)
        if command == "write_file":
            write_new_file(target, sys.argv[3])
            return
        executable = command_argv(command, target)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    os.execv(executable[0], executable)


if __name__ == "__main__":
    main()
