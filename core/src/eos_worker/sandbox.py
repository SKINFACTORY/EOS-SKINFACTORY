import asyncio
from hashlib import sha256
from typing import Literal
from uuid import uuid4

import docker
from docker.errors import DockerException
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from requests.exceptions import RequestException

from eos_worker.audit import append_audit_event
from eos_worker.commands import (
    CommandRejected,
    CommandRequest,
    RiskClass,
    classify_command,
    resolve_command,
)
from eos_worker.settings import get_sandbox_settings

OUTPUT_LIMIT_BYTES = 65536
COMMAND_TIMEOUT_SECONDS = 60


class SandboxResponse(BaseModel):
    command: str
    risk: RiskClass
    exit_code: int
    output: str


def _audit_arguments(request: CommandRequest) -> list[str]:
    # Never write file content to the audit trail: keep only its hash and size.
    if request.command != "write_file":
        return request.args
    if len(request.args) < 2:
        return request.args[:1]
    data = request.args[1].encode(errors="replace")
    return [request.args[0], f"sha256:{sha256(data).hexdigest()}", f"bytes:{len(data)}"]


def _run_container(command: list[str], workspace_volume: str) -> tuple[int, bytes]:
    settings = get_sandbox_settings()
    client = docker.from_env(timeout=COMMAND_TIMEOUT_SECONDS, version="auto")
    container = None
    try:
        container = client.containers.create(
            image=settings.sandbox_image,
            command=command,
            user="10001:10001",
            working_dir="/workspace",
            network_mode="none",
            mem_limit="256m",
            nano_cpus=500_000_000,
            pids_limit=32,
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            tmpfs={"/tmp": "rw,noexec,nosuid,size=16m"},
            volumes={
                workspace_volume: {
                    "bind": "/workspace",
                    "mode": "rw",
                }
            },
            tty=True,
            detach=True,
            labels={"io.eos.sandbox": "true"},
        )
        container.start()
        status = container.wait(timeout=COMMAND_TIMEOUT_SECONDS)
        output = container.logs(stdout=True, stderr=True)[:OUTPUT_LIMIT_BYTES]
        return int(status["StatusCode"]), output
    finally:
        try:
            if container is not None:
                container.remove(force=True)
        finally:
            client.close()


def create_app() -> FastAPI:
    app = FastAPI(title="EOS sandbox broker", docs_url=None, redoc_url=None)

    @app.get("/healthz")
    async def healthcheck() -> dict[str, str]:
        def ping_docker() -> None:
            client = docker.from_env()
            try:
                client.ping()
            finally:
                client.close()

        try:
            await asyncio.to_thread(ping_docker)
        except DockerException as exc:
            raise HTTPException(
                status_code=503, detail="Docker is unavailable"
            ) from exc
        return {"status": "ok"}

    @app.post("/run", response_model=SandboxResponse)
    async def run_command(request: CommandRequest) -> SandboxResponse:
        try:
            risk, command = resolve_command(request)
        except CommandRejected as exc:
            try:
                risk_name = classify_command(request.command).value
            except CommandRejected:
                risk_name = "UNKNOWN"
            settings = get_sandbox_settings()
            await asyncio.to_thread(
                append_audit_event,
                settings.audit_path,
                command=request.command,
                risk=risk_name,
                outcome="rejected",
                arguments=_audit_arguments(request),
            )
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        settings = get_sandbox_settings()
        execution_id = str(uuid4())
        await asyncio.to_thread(
            append_audit_event,
            settings.audit_path,
            execution_id=execution_id,
            command=request.command,
            risk=risk.value,
            outcome="started",
            arguments=_audit_arguments(request),
        )
        try:
            exit_code, output = await asyncio.to_thread(
                _run_container,
                command,
                settings.sandbox_workspace_volume,
            )
        except (DockerException, RequestException, OSError, TimeoutError) as exc:
            await asyncio.to_thread(
                append_audit_event,
                settings.audit_path,
                execution_id=execution_id,
                command=request.command,
                risk=risk.value,
                outcome="failed",
                arguments=_audit_arguments(request),
            )
            raise HTTPException(
                status_code=502, detail="Sandbox execution failed"
            ) from exc

        outcome: Literal["succeeded", "failed"] = (
            "succeeded" if exit_code == 0 else "failed"
        )
        await asyncio.to_thread(
            append_audit_event,
            settings.audit_path,
            execution_id=execution_id,
            command=request.command,
            risk=risk.value,
            outcome=outcome,
            arguments=_audit_arguments(request),
            exit_code=exit_code,
            output_bytes=len(output),
            output_sha256=sha256(output).hexdigest(),
        )
        return SandboxResponse(
            command=request.command,
            risk=risk,
            exit_code=exit_code,
            output=output.decode("utf-8", errors="replace"),
        )

    return app


app = create_app()
