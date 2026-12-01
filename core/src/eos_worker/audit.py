import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4


def append_audit_event(
    path: str,
    *,
    command: str,
    risk: str,
    outcome: Literal["started", "succeeded", "failed", "rejected"],
    execution_id: str | None = None,
    arguments: list[str] | None = None,
    exit_code: int | None = None,
    output_bytes: int | None = None,
    output_sha256: str | None = None,
) -> None:
    event = {
        "event_id": str(uuid4()),
        "execution_id": execution_id or str(uuid4()),
        "occurred_at": datetime.now(UTC).isoformat(),
        "command": command,
        "arguments": arguments or [],
        "risk": risk,
        "outcome": outcome,
        "exit_code": exit_code,
        "output_bytes": output_bytes,
        "output_sha256": output_sha256,
    }
    audit_path = Path(path)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(
        audit_path,
        os.O_WRONLY | os.O_CREAT | os.O_APPEND,
        0o600,
    )
    try:
        os.write(descriptor, (json.dumps(event, sort_keys=True) + "\n").encode())
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
