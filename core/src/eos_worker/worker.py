from typing import Any

import httpx
from arq.connections import RedisSettings

from eos_core.queue import ACTION_QUEUE_NAME
from eos_core.worker import process_action, shutdown, startup
from eos_worker.commands import CommandRequest, resolve_command
from eos_worker.settings import get_worker_settings


async def execute_command(
    context: dict[str, Any],
    command_payload: dict[str, object],
) -> dict[str, object]:
    del context
    request = CommandRequest.model_validate(command_payload)
    resolve_command(request)
    settings = get_worker_settings()
    async with httpx.AsyncClient(
        base_url=settings.sandbox_url,
        timeout=20,
    ) as client:
        response = await client.post("/run", json=request.model_dump())
        response.raise_for_status()
        result = response.json()
    if not isinstance(result, dict):
        raise TypeError("Sandbox returned an invalid response")
    exit_code = result.get("exit_code")
    if type(exit_code) is not int:
        raise TypeError("Sandbox returned an invalid exit code")
    if exit_code != 0:
        raise RuntimeError(f"Sandbox command failed with exit code {exit_code}")
    return result


class WorkerSettings:
    functions = [process_action]
    on_startup = startup
    on_shutdown = shutdown
    queue_name = ACTION_QUEUE_NAME
    keep_result = 0
    keep_result_forever = False
    log_results = False
    _settings = get_worker_settings()
    redis_settings = RedisSettings(
        host=_settings.redis_host,
        port=_settings.redis_port,
        database=_settings.redis_database,
        password=_settings.redis_password.get_secret_value(),
    )
