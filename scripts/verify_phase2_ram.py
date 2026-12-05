"""Opt-in, isolated Docker Compose RSS measurement for the Phase 2 services."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = "deploy/compose/docker-compose.yml"
REQUIRED_SERVICES = ("postgres", "redis", "api", "eos-core", "eos-worker", "ui")
OLLAMA_SERVICE = "ollama"
MEMORY_LIMIT_BYTES = 3_000_000_000
_MEMORY_PATTERN = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)")
_UNIT_SCALE = {
    "B": 1,
    "kB": 1000,
    "KB": 1000,
    "MB": 1000**2,
    "GB": 1000**3,
    "KiB": 1024,
    "MiB": 1024**2,
    "GiB": 1024**3,
    "TiB": 1024**4,
}


def memory_bytes(value: str) -> int:
    match = _MEMORY_PATTERN.match(value)
    if match is None:
        raise ValueError(f"Unrecognized Docker memory value: {value!r}")
    amount, unit = match.groups()
    try:
        scale = _UNIT_SCALE[unit]
    except KeyError as error:
        raise ValueError(f"Unrecognized Docker memory unit: {unit}") from error
    return round(float(amount) * scale)


def parse_stats(output: str) -> dict[str, int]:
    totals: dict[str, int] = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        _container_id, service, usage = line.split("\t", maxsplit=2)
        if service in totals:
            raise ValueError(f"Duplicate Docker stats entry for service {service}")
        totals[service] = memory_bytes(usage.split("/", maxsplit=1)[0].strip())
    return totals


def _run(
    arguments: list[str], *, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        arguments,
        cwd=ROOT,
        check=check,
        capture_output=True,
        text=True,
    )


def _environment_file() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (ROOT / ".env").read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip("\"'")
    values.update(
        {
            key: value
            for key, value in os.environ.items()
            if key.startswith("EOS_") or key == "OLLAMA_KEEP_ALIVE"
        }
    )
    return values


def _available_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_json(
    url: str,
    *,
    payload: dict[str, object] | None = None,
    token: str | None = None,
    timeout: int = 30,
    method: str | None = None,
) -> tuple[int, dict[str, object]]:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["X-EOS-Approval-Token"] = token
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read())
    except HTTPError as error:
        return error.code, json.loads(error.read())
    except http.client.HTTPException as error:
        raise RuntimeError(f"The EOS Core HTTP request failed: {error!r}") from error
    except OSError as error:
        raise RuntimeError(f"The EOS Core endpoint is unavailable: {url} {error!r}") from error


def _verify_action_flow(project: str, image: str, port: int, token: str) -> str:
    base_url = f"http://127.0.0.1:{port}/api/actions"
    filename = f"phase2-check-{secrets.token_hex(4)}.txt"
    status_code, action = _http_json(
        base_url,
        payload={"intent": f"Create an empty file named {filename} in the workspace"},
        # El planificador carga el modelo de Ollama en frío (CPU, sin GPU).
        timeout=300,
    )
    if status_code != 202 or action.get("status") != "PENDING_APPROVAL":
        raise RuntimeError("E2E planner did not create an approval-pending action")
    action_id = action.get("id")
    if not isinstance(action_id, str):
        raise TypeError("EOS Core returned an invalid action identifier")
    action_id = str(UUID(action_id))

    invalid_status, _ = _http_json(
        f"{base_url}/{action_id}/approve",
        token="invalid-token",
        method="POST",
    )
    if invalid_status != 401:
        raise RuntimeError("EOS Core accepted an invalid approval token")

    approved_status, approved = _http_json(
        f"{base_url}/{action_id}/approve",
        token=token,
        method="POST",
    )
    if approved_status != 200 or approved.get("status") != "APPROVED":
        raise RuntimeError("EOS Core did not enqueue the human-approved action")

    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        status_code, result = _http_json(f"{base_url}/{action_id}")
        if status_code == 200 and result.get("status") in {"EXECUTED", "FAILED"}:
            if result.get("status") != "EXECUTED":
                raise RuntimeError("The approved sandbox action did not execute")
            break
        time.sleep(2)
    else:
        raise TimeoutError("The approved action did not finish in time")

    _run(
        _compose(
            project,
            image,
            "exec",
            "-T",
            "eos-sandbox",
            "python",
            "-c",
            (
                "from pathlib import Path; "
                f"assert Path('/workspace/{filename}').is_file()"
            ),
        )
    )
    query = (
        "SELECT event_type FROM audit_logs "
        f"WHERE action_id = '{action_id}'::uuid ORDER BY created_at, id"
    )
    audit = _run(
        _compose(
            project,
            image,
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "eos",
            "-d",
            "eos",
            "-A",
            "-t",
            "-c",
            query,
        )
    )
    events = set(audit.stdout.splitlines())
    required = {
        "action.requested",
        "action.approved",
        "execution.started",
        "execution.reviewed",
    }
    if not required.issubset(events):
        raise RuntimeError("PostgreSQL audit_logs is missing expected E2E events")
    return action_id


def _wait_ollama_idle(project: str, image: str, timeout: int = 600) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = _run(
            _compose(project, image, "exec", "-T", OLLAMA_SERVICE, "ollama", "ps"),
            check=False,
        )
        lines = [line for line in result.stdout.splitlines() if line.strip()]
        loaded_models = (
            lines[1:]
            if lines and lines[0].strip().upper().startswith("NAME")
            else lines
        )
        if result.returncode == 0 and not loaded_models:
            return result.stdout.strip()
        time.sleep(5)
    raise TimeoutError("Ollama did not unload all models before the RAM measurement")


def _compose(project: str, image: str, *arguments: str) -> list[str]:
    return [
        "docker",
        "compose",
        "--env-file",
        ".env",
        "-f",
        COMPOSE_FILE,
        "-p",
        project,
        *arguments,
    ]


def _services(project: str, image: str) -> dict[str, dict[str, str]]:
    result = _run(_compose(project, image, "ps", "--format", "json"))
    services: dict[str, dict[str, str]] = {}
    content = result.stdout.strip()
    if not content:
        return services
    decoder = json.JSONDecoder()
    rows: list[dict[str, str]] = []
    position = 0
    try:
        while position < len(content):
            value, position = decoder.raw_decode(content, position)
            rows.extend(value if isinstance(value, list) else [value])
            while position < len(content) and content[position].isspace():
                position += 1
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"Cannot parse 'docker compose ps' output: {content[:300]!r}"
        ) from error
    for row in rows:
        services[row["Service"]] = row
    return services


def _wait_healthy(
    project: str,
    image: str,
    timeout: int,
    required: tuple[str, ...] = REQUIRED_SERVICES,
) -> None:
    deadline = time.monotonic() + timeout
    pending = set(required)
    while time.monotonic() < deadline:
        services = _services(project, image)
        pending = {
            name
            for name in required
            if name not in services
            or services[name].get("State", "").lower() != "running"
            or services[name].get("Health", "").lower() != "healthy"
        }
        if not pending:
            return
        time.sleep(5)
    raise TimeoutError(
        f"Compose services were not healthy: {', '.join(sorted(pending))}"
    )


def _assert_ollama_idle(project: str, image: str) -> str:
    output = _run(
        _compose(project, image, "exec", "-T", OLLAMA_SERVICE, "ollama", "ps")
    )
    lines = [line for line in output.stdout.splitlines() if line.strip()]
    loaded_models = (
        lines[1:] if lines and lines[0].strip().upper().startswith("NAME") else lines
    )
    if loaded_models:
        raise RuntimeError("Ollama has a model loaded; stop and retry after it unloads")
    return output.stdout.strip()


def _container_ids(project: str, image: str) -> dict[str, str]:
    ids: dict[str, str] = {}
    for service in REQUIRED_SERVICES:
        result = _run(_compose(project, image, "ps", "-q", service))
        container_id = result.stdout.strip()
        if not container_id:
            raise RuntimeError(f"No running container found for service {service}")
        ids[container_id] = service
    return ids


def _measure(project: str, image: str) -> dict[str, int]:
    containers = _container_ids(project, image)
    result = _run(
        [
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.ID}}\t{{.Name}}\t{{.MemUsage}}",
            *containers,
        ]
    )
    readings: dict[str, int] = {}
    for line in result.stdout.splitlines():
        container_id, _name, usage = line.split("\t", maxsplit=2)
        service = next(
            (
                service_name
                for full_id, service_name in containers.items()
                if full_id.startswith(container_id)
            ),
            None,
        )
        if service is None:
            raise RuntimeError("Docker stats returned a container outside this project")
        readings[service] = memory_bytes(usage.split("/", maxsplit=1)[0].strip())
    missing = set(REQUIRED_SERVICES) - readings.keys()
    if missing:
        raise RuntimeError(
            f"Docker stats omitted services: {', '.join(sorted(missing))}"
        )
    return readings


def measure(
    *,
    stabilization_seconds: int,
    health_timeout_seconds: int,
    evidence_path: Path | None,
) -> dict[str, object]:
    project = f"eos-phase2-ram-{secrets.token_hex(4)}"
    image = f"eos-sandbox:phase2-{secrets.token_hex(4)}"
    os.environ["EOS_SANDBOX_IMAGE"] = image
    os.environ["EOS_BIND_ADDRESS"] = "127.0.0.1"
    os.environ["EOS_HTTP_PORT"] = str(_available_port())
    os.environ["OLLAMA_KEEP_ALIVE"] = "30s"
    values = _environment_file()
    token = values.get("EOS_APPROVAL_TOKEN", "")
    if len(token) < 24:
        raise RuntimeError("EOS_APPROVAL_TOKEN must be configured in the root .env")
    admin_password = values.get("POSTGRES_PASSWORD", "")
    if not admin_password:
        raise RuntimeError("POSTGRES_PASSWORD must be configured in the root .env")
    os.environ["EOS_MIGRATION_DATABASE_URL"] = (
        f"postgresql+asyncpg://eos:{admin_password}@postgres:5432/eos"
    )
    port = int(os.environ["EOS_HTTP_PORT"])
    started = True
    try:
        _run(_compose(project, image, "build"))
        _run(
            _compose(
                project,
                image,
                "up",
                "-d",
                "--wait",
                "postgres",
                "redis",
                "ollama",
                "eos-sandbox",
            )
        )
        _run(
            _compose(
                project,
                image,
                "exec",
                "-T",
                "postgres",
                "/docker-entrypoint-initdb.d/10-create-app-role.sh",
            )
        )
        _run(_compose(project, image, "up", "-d", "ollama-init"))
        _run(
            _compose(
                project,
                image,
                "run",
                "--rm",
                "--no-deps",
                "-e",
                "EOS_MIGRATION_DATABASE_URL",
                "api",
                "alembic",
                "upgrade",
                "head",
            )
        )
        _run(_compose(project, image, "up", "-d", "--build"))
        _wait_healthy(project, image, health_timeout_seconds)
        # El puerto publicado acepta conexiones antes de que Traefik responda.
        _wait_healthy(project, image, health_timeout_seconds, ("traefik",))
        action_id = _verify_action_flow(project, image, port, token)
        ollama_status = _wait_ollama_idle(project, image)
        time.sleep(stabilization_seconds)
        ollama_status = _assert_ollama_idle(project, image)
        readings = _measure(project, image)
        total_bytes = sum(readings.values())
        report: dict[str, object] = {
            "measured_at": datetime.now(UTC).isoformat(),
            "docker_context": _run(["docker", "context", "show"]).stdout.strip(),
            "compose_project": project,
            "method": "docker stats --no-stream MemUsage",
            "e2e_action_id": action_id,
            "audit_events_verified": [
                "action.requested",
                "action.approved",
                "execution.started",
                "execution.reviewed",
            ],
            "services_bytes": readings,
            "total_bytes": total_bytes,
            "total_gib": round(total_bytes / 1024**3, 3),
            "limit_gb_decimal": 3.0,
            "below_limit": total_bytes < MEMORY_LIMIT_BYTES,
            "ollama_loaded_models": 0,
            "ollama_ps_header": ollama_status.splitlines()[0] if ollama_status else "",
            "ollama_model_was_unloaded": True,
            "stabilization_seconds": stabilization_seconds,
            "configured_mem_limits_are_not_measurements": True,
        }
        if evidence_path is not None:
            evidence_path.write_text(json.dumps(report, indent=2) + "\n")
        return report
    finally:
        if started:
            cleanup = _run(
                _compose(project, image, "down", "--remove-orphans"),
                check=False,
            )
            if cleanup.returncode != 0:
                print(
                    "Compose cleanup failed; no volumes were removed. "
                    f"Inspect project {project!r}: {cleanup.stderr.strip()}",
                    file=sys.stderr,
                )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm-isolated-daemon",
        action="store_true",
        help="Confirm this dedicated Docker daemon can run an isolated Compose project.",
    )
    parser.add_argument("--stabilization-seconds", type=int, default=120)
    parser.add_argument("--health-timeout-seconds", type=int, default=600)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if not args.confirm_isolated_daemon:
        parser.error(
            "Refusing to start containers without --confirm-isolated-daemon; "
            "this script builds images and starts a unique Compose project."
        )
    if args.stabilization_seconds < 30:
        parser.error("--stabilization-seconds must be at least 30")
    if args.health_timeout_seconds < 60:
        parser.error("--health-timeout-seconds must be at least 60")
    if not (ROOT / ".env").is_file():
        parser.error(
            "Copy deploy/compose/.env.example to the root .env before measuring"
        )

    try:
        report = measure(
            stabilization_seconds=args.stabilization_seconds,
            health_timeout_seconds=args.health_timeout_seconds,
            evidence_path=args.evidence,
        )
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.CalledProcessError,
        TimeoutError,
    ) as error:
        print(f"RAM measurement failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["below_limit"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
