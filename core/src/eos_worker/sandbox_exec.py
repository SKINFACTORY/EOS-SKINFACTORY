import os
import sys
from pathlib import Path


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


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Expected a command and workspace-relative path")
    try:
        target = resolve_workspace_path(sys.argv[2], Path("/workspace"))
        executable = command_argv(sys.argv[1], target)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    os.execv(executable[0], executable)


if __name__ == "__main__":
    main()
